import logging
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any, Dict, List

from models.chat_state import ChatState, TaskAction
from orm.Hypothesis import Hypothesis

logger = logging.getLogger(__name__)

DEFAULT_WORK_TYPE = "TEMPORARY_ELECTRICITY"


def _get_capability_matrix(work_type: str) -> Dict[str, Dict[str, Any]]:
    if work_type == "WORK_AT_HEIGHT":
        return {
            "OCR": {
                "keywords": [
                    "高处作业",
                    "当心坠落",
                    "警示标识",
                    "警示牌",
                    "禁令",
                    "注意",
                    "作业票",
                    "审批",
                    "交底",
                    "台账",
                    "检查记录",
                    "签字",
                    "日期",
                    "编号",
                    "证书",
                    "特种作业",
                    "培训",
                    "验收记录",
                ],
                "desc_template": "请寻找并提取与高处作业相关的文字、标识或记录信息，重点读取警示内容与关键台账字段（日期/签字/结论）。",
                "expect": "需清晰输出标识文字或记录字段内容",
            },
            "VISUAL_DETAIL": {
                "keywords": [
                    "安全带",
                    "安全绳",
                    "挂点",
                    "挂设",
                    "高挂低用",
                    "低挂高用",
                    "连接",
                    "卡扣",
                    "锁扣",
                    "生命线",
                    "防坠器",
                    "防护栏杆细节",
                    "踢脚板",
                    "洞口盖板",
                    "脚手板",
                    "探头板",
                    "破损",
                    "松动",
                    "缺失",
                    "梯子固定",
                    "扶手",
                    "支撑点",
                    "节点",
                    "局部",
                    "特写",
                    "细节",
                ],
                "desc_template": "请对高处作业关键防护部位进行特写检查（如安全带挂设、挂点连接、洞口/临边防护构件、脚手板与梯子细节）。",
                "expect": "需清晰展示关键防护构件的局部连接与物理状态",
            },
            "GEOMETRY": {
                "keywords": [
                    "高度",
                    "高处",
                    "离地",
                    "临边",
                    "洞口",
                    "边缘",
                    "距离",
                    "间距",
                    "相对位置",
                    "站位",
                    "坠落高度",
                    "通道宽度",
                    "作业面",
                    "开口尺寸",
                    "垂直",
                    "水平",
                    "角度",
                    "梯子角度",
                    "倾斜",
                    "空间关系",
                ],
                "desc_template": "请评估人员、作业面与临边/洞口之间的相对空间关系，必要时结合参照物估计高度或距离。",
                "expect": "需展示并说明关键对象之间的空间位置与距离关系",
            },
            "VISUAL_CHECK": {
                "keywords": [
                    "临边防护",
                    "栏杆",
                    "围栏",
                    "防护网",
                    "安全网",
                    "洞口防护",
                    "盖板",
                    "封闭",
                    "作业平台",
                    "脚手架",
                    "立杆",
                    "横杆",
                    "连墙件",
                    "通道",
                    "梯子",
                    "爬梯",
                    "作业人员",
                    "是否佩戴",
                    "是否具备",
                    "是否设置",
                    "完整",
                    "缺失",
                    "存在",
                    "整体",
                    "外观",
                    "环境",
                ],
                "desc_template": "请检查高处作业区域的整体防护状态与人员行为可见性，包括临边/洞口/平台/脚手架/梯子等关键对象是否具备基本防护。",
                "expect": "需明确关键防护对象是否存在及其整体状态",
            },
        }

    return {
        "OCR": {
            "keywords": [
                "ip",
                "防尘",
                "防水",
                "漏保",
                "电流",
                "时间",
                "铭牌",
                "参数",
                "标识",
                "警示",
                "标牌",
                "字样",
                "标明",
                "名称",
                "编号",
                "记录",
                "台账",
                "证书",
                "日期",
                "文字",
                "读取",
                "字",
            ],
            "desc_template": "请寻找并提取画面中相关的文字、数字、型号或警示语内容。",
            "expect": "需清晰输出文字/数字内容",
        },
        "VISUAL_DETAIL": {
            "keywords": [
                "接线",
                "端子",
                "排",
                "线",
                "压接",
                "破损",
                "绝缘",
                "隔板",
                "护板",
                "铜排",
                "接触",
                "固定",
                "材质",
                "颜色",
                "锈蚀",
                "熔体",
                "电缆",
                "裸露",
                "局部",
                "特写",
                "细节",
                "放大",
                "内部",
                "仔细",
            ],
            "desc_template": "请对该部位的内部细节、连接状态、材质颜色或破损情况进行特写检查。",
            "expect": "需清晰展示局部细节及物理状态",
        },
        "GEOMETRY": {
            "keywords": [
                "高度",
                "距离",
                "尺寸",
                "离地",
                "间距",
                "空间",
                "狭窄",
                "通道",
                "间隙",
                "厚度",
                "位置",
                "远近",
                "长度",
            ],
            "desc_template": "请评估物体之间的相对位置、高度或距离。如果可能，寻找参照物进行判断。",
            "expect": "需展示空间相对位置或预估距离",
        },
        "VISUAL_CHECK": {
            "keywords": [
                "门",
                "锁",
                "防雨",
                "遮挡",
                "外壳",
                "安装",
                "环境",
                "固定",
                "完整",
                "变形",
                "设置",
                "放置",
                "配置",
                "具备",
                "外观",
                "整体",
                "宏观",
            ],
            "desc_template": "请检查该设备的整体外观、物理状态（如开启/关闭/损坏）及周围环境。",
            "expect": "需明确物体的整体存在性与宏观状态",
        },
    }


def planning_node(state: ChatState) -> ChatState:
    try:
        logger.info("=== 进入 L3 规划节点 (Iteration: %s) ===", state.iteration_count)

        hypotheses = state.hypotheses
        evidence = state.collected_evidence
        current_tasks: List[TaskAction] = []
        work_type = (state.new_query.work_type if state.new_query else None) or DEFAULT_WORK_TYPE

        if state.iteration_count >= state.max_iterations:
            logger.warning("达到最大迭代次数 (%s)，停止规划", state.max_iterations)
            state.pending_tasks = []
            return state

        if state.iteration_count > 0:
            logger.info("启动补证规划模式")
            for l5_task in state.pending_tasks or []:
                current_tasks.extend(
                    _refine_supplementary_task(l5_task, hypotheses, work_type)
                )
            if not state.pending_tasks:
                logger.warning("补证轮次未接收到 pending_tasks")
        else:
            logger.info("启动初次规划模式")
            if not hypotheses:
                logger.info("无风险假设，无需规划")
                state.pending_tasks = []
                return state

            max_workers = min(10, len(hypotheses))
            with ThreadPoolExecutor(max_workers=max_workers) as executor:
                futures = [
                    executor.submit(_process_hypothesis, hyp, evidence, work_type)
                    for hyp in hypotheses
                ]
                for future in as_completed(futures):
                    try:
                        result = future.result()
                        if result:
                            current_tasks.extend(result)
                    except Exception as exc:
                        logger.error("处理风险假设时出错: %s", exc)

        unique_tasks: List[TaskAction] = []
        seen_task_ids = set()
        for task in current_tasks:
            if task.task_id in seen_task_ids:
                continue
            unique_tasks.append(task)
            seen_task_ids.add(task.task_id)

        state.pending_tasks = unique_tasks
        state.iteration_count += 1
        logger.info(
            "L3 规划完成。输出待办任务数: %s，当前 Iteration=%s",
            len(unique_tasks),
            state.iteration_count,
        )
    except Exception as exc:
        logger.error("L3 规划节点发生异常: %s", exc, exc_info=True)
        state.error = f"Planning Error: {exc}"
        state.pending_tasks = []

    return state


def _refine_supplementary_task(
    l5_task: TaskAction, hypotheses: List[Hypothesis], work_type: str
) -> List[TaskAction]:
    target = l5_task.target_region or {}
    hyp_id = target.get("hypothesis_id")
    rulepack_id = target.get("rulepack_id")
    hyp_key = str(hyp_id or "unknown")
    rulepack_key = str(rulepack_id or "rule")

    hyp = next((item for item in hypotheses if item.hypothesis_id == hyp_id), None)
    if not hyp:
        return [l5_task]

    rulepack_info = next(
        (
            rulepack
            for rulepack in hyp.get_rulepacks_info()
            if rulepack.get("rulepack_id") == rulepack_id
        ),
        {},
    )

    capability_matrix = _get_capability_matrix(work_type)
    text_context = (l5_task.description or "").lower()
    matched_capabilities = [
        (cap_name, cap_info)
        for cap_name, cap_info in capability_matrix.items()
        if any(keyword in text_context for keyword in cap_info["keywords"])
    ]

    if not matched_capabilities:
        matched_capabilities.append(("VISUAL_DETAIL", capability_matrix["VISUAL_DETAIL"]))

    refined_tasks: List[TaskAction] = []
    for index, (action_type, cap_info) in enumerate(matched_capabilities):
        refined_tasks.append(
            TaskAction(
                task_id=(
                    f"REPLAN-{hyp_key[-4:]}-{rulepack_key[-4:]}-"
                    f"{action_type}-{index}-{uuid.uuid4().hex[:2]}"
                ),
                action_type=action_type,
                description=(
                    f"【背景】前置裁决存疑：{hyp.risk_proposition}\n"
                    f"【L5补证痛点】{l5_task.description}\n"
                    f"【采证动作目标】{cap_info['desc_template']}"
                ),
                target_region={
                    "hypothesis_id": hyp_id,
                    "rulepack_id": rulepack_id,
                    "judge_dimension": rulepack_info.get("judge_dimension", "存疑复核"),
                    "expect_evidence": cap_info["expect"],
                    "compliant_criteria": rulepack_info.get("judge_boundary", {}).get(
                        "compliant", ""
                    ),
                },
                status="PENDING",
            )
        )
    return refined_tasks


def _process_hypothesis(
    hyp: Hypothesis, evidence: List[Any], work_type: str
) -> List[TaskAction]:
    tasks: List[TaskAction] = []
    logger.info("分析风险假设: %s | %s...", hyp.hypothesis_id, hyp.risk_proposition[:30])

    rulepacks = hyp.get_rulepacks_info()
    if not rulepacks:
        logger.warning("假设 %s 缺少关联规则包，跳过", hyp.hypothesis_id)
        return tasks

    for rulepack in rulepacks:
        tasks.extend(
            _generate_evidence_tasks(
                hyp=hyp,
                rulepack_id=rulepack.get("rulepack_id"),
                judge_dimension=rulepack.get("judge_dimension", "通用检查"),
                clause_text=rulepack.get("clause_text", ""),
                judge_boundary=rulepack.get("judge_boundary", {}),
                existing_evidence=evidence,
                work_type=work_type,
            )
        )
    return tasks


def _generate_evidence_tasks(
    hyp: Hypothesis,
    rulepack_id: str,
    judge_dimension: str,
    clause_text: str,
    judge_boundary: Dict[str, str],
    existing_evidence: List[Any],
    work_type: str,
) -> List[TaskAction]:
    del existing_evidence

    capability_matrix = _get_capability_matrix(work_type)
    rulepack_key = str(rulepack_id or "rule")
    text_context = (
        f"{judge_dimension} | {clause_text} | {judge_boundary.get('compliant', '')}"
    ).lower()

    matched_capabilities = [
        (cap_name, cap_info)
        for cap_name, cap_info in capability_matrix.items()
        if any(keyword in text_context for keyword in cap_info["keywords"])
    ]

    if not matched_capabilities:
        logger.info("规则 [%s] 未命中特定特征，触发兜底双视角", rulepack_id)
        matched_capabilities = [
            ("VISUAL_CHECK", capability_matrix["VISUAL_CHECK"]),
            ("VISUAL_DETAIL", capability_matrix["VISUAL_DETAIL"]),
        ]

    tasks: List[TaskAction] = []
    for index, (action_type, cap_info) in enumerate(matched_capabilities):
        tasks.append(
            TaskAction(
                task_id=f"T-{hyp.hypothesis_id[-4:]}-{rulepack_key[-4:]}-{action_type}-{index}",
                action_type=action_type,
                description=(
                    f"【背景】疑似风险：{hyp.risk_proposition}\n"
                    f"【目标】{cap_info['desc_template']}\n"
                    f"【合规标准】{clause_text}"
                ),
                target_region={
                    "hypothesis_id": hyp.hypothesis_id,
                    "rulepack_id": rulepack_id,
                    "judge_dimension": judge_dimension,
                    "expect_evidence": cap_info["expect"],
                    "compliant_criteria": judge_boundary.get("compliant", ""),
                },
                status="PENDING",
            )
        )
    return tasks
