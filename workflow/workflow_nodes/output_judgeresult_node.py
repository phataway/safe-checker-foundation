from typing import Dict, Any, List
from models.chat_state import ChatState
import logging
import uuid
from datetime import datetime
import re

logger = logging.getLogger(__name__)


def output_judgeresult_node(state: ChatState) -> ChatState:
    """
    L6 结果输出层 (Formatter)
    职责：将 L5 (VLM) 产出的 check_results 转换为前端可渲染的 final_report 格式。
    注意：本节点不再进行二次裁决，仅做数据结构适配。
    """
    try:
        check_results = state.check_results
        if not check_results:
            logger.warning("L6: 未找到检查结果，生成空报告")
            # 即使为空也生成一个基本报告结构，避免前端报错
            state.final_report = _create_empty_report(state)
            return state

        frame_id = state.frame_id or f"FRAME-{str(uuid.uuid4())[:8].upper()}"
        state.frame_id = frame_id
        frame_description = state.frame_description or ""
        work_type = (state.new_query.work_type if state.new_query else None) or ""

        # --- 1. 数据适配 (Adapter) ---
        # 将 CheckResult (L5格式) -> RuleAdjudication (前端格式)
        rule_adjudications = []
        non_compliant_list = []
        doubtful_list = []

        # 统计计数
        stats = {"compliant": 0, "non_compliant": 0, "doubtful": 0}

        for res in check_results:
            # 1.1 映射裁决结果
            # L5: NON_COMPLIANT / COMPLIANT / DOUBTFUL
            # Front: Violation / Pass / Uncertain
            l5_result = res.get("judge_result", "DOUBTFUL")
            verdict = "Uncertain"
            if l5_result == "NON_COMPLIANT":
                verdict = "Violation"
                stats["non_compliant"] += 1
                non_compliant_list.append(res.get("rulepack_id"))
            elif l5_result == "COMPLIANT":
                verdict = "Pass"
                stats["compliant"] += 1
            else:
                verdict = "Uncertain"
                stats["doubtful"] += 1
                doubtful_list.append(res.get("rulepack_id"))

            # 1.2 提取元数据
            meta = res.get("metadata", {})

            # 1.3 构建前端需要的对象结构
            adjudication_item = {
                "rulepack_id": res.get("rulepack_id"),
                "spec_name": res.get("spec_name"),
                "spec_code": res.get("spec_code"),
                "spec_clause": res.get("spec_clause"),
                "clause_text": res.get("clause_text"),
                "judge_dimension": res.get("judge_dimension"),
                "verdict": verdict,
                # citations 仅保留模型实际引用到的证据，供 benchmark 做 grounding 评估
                "citations": _format_evidence_chain(res.get("selected_citations", [])),
                # evidence_pool 保留完整证据池，供调试与回放
                "evidence_pool": _format_evidence_chain(res.get("evidence_chain", [])),
                # 缺口与动作
                "gaps": meta.get("gaps", []),
                "next_actions": meta.get("next_actions", []),
                # 推理链 (可选，前端若需要展示可加上)
                "rationale": res.get("judge_basis"),
                "work_type": work_type,
            }
            rule_adjudications.append(adjudication_item)

        stats["total"] = len(check_results)

        # --- 2. 确定最终结论 ---
        if stats["non_compliant"] > 0:
            final_result = "NON_COMPLIANT"
            priority_level = "HIGH"
            priority_basis = f"发现 {stats['non_compliant']} 项违规，建议立即整改。"
        elif stats["doubtful"] > 0:
            final_result = "DOUBTFUL"
            priority_level = "MEDIUM"
            priority_basis = (
                f"有 {stats['doubtful']} 项存疑，建议人工复核或进一步补证。"
            )
        else:
            final_result = "COMPLIANT"
            priority_level = "LOW"
            priority_basis = "未发现明显违规项。"

        # --- 3. 生成综合建议文本 ---
        suggestions = []
        idx = 1
        # 门未开时：把“打开配电箱/拍内部”类补证建议聚合为 1 条
        door_open = work_type == "TEMPORARY_ELECTRICITY" and _is_door_open_from_trigger_hits(
            getattr(state, "trigger_hits", [])
        )
        internal_openbox_rule_ids: List[str] = []

        for adj in rule_adjudications:
            rid = adj.get("rulepack_id", "未知规则")
            if adj["verdict"] == "Violation":
                suggestions.append(f"{idx}. [违规] {rid}: 建议立即整改。")
                idx += 1
            elif adj["verdict"] == "Uncertain":
                actions = adj.get("next_actions", [])
                # 仅在“门未开”时聚合“开箱/拍内部”类动作
                if (
                    work_type == "TEMPORARY_ELECTRICITY"
                    and (not door_open)
                    and actions
                    and _is_open_box_action(actions[0])
                ):
                    internal_openbox_rule_ids.append(rid)
                    continue

                action_text = f"，建议：{actions[0]}" if actions else ""
                suggestions.append(f"{idx}. [存疑] {rid}{action_text}")
                idx += 1

        # 统一补证建议（门未开且存在内部核验条款）
        if (
            work_type == "TEMPORARY_ELECTRICITY"
            and (not door_open)
            and internal_openbox_rule_ids
        ):
            # 展示少量示例，避免过长
            uniq = list(dict.fromkeys(internal_openbox_rule_ids))
            example = "、".join(uniq[:3])
            more = f"等{len(uniq)}项" if len(uniq) > 3 else f"共{len(uniq)}项"
            suggestions.append(
                f"{idx}. [存疑] 内部核验条款（{example}{'...' if len(uniq)>3 else ''}，{more}）："
                f"建议打开配电箱补拍内部照片（开关/漏保参数、RCD试验按钮、N/PE汇流排、接线端子/PE连接点等），以完成核验。"
            )
            idx += 1

        comprehensive_suggestion = (
            "\n".join(suggestions) if suggestions else "现场状况良好。"
        )

        # --- 4. 组装 Final Report ---
        final_report = {
            "final_report_id": f"REPORT_{frame_id}",
            "frame_id": frame_id,
            "frame_desc": frame_description,
            "report_generate_time": datetime.now().isoformat(),
            "final_result": final_result,
            "result_statistics": stats,
            "priority_level": priority_level,
            "priority_basis": priority_basis,
            "non_compliant_list": list(dict.fromkeys(non_compliant_list)),  # 去重
            "doubtful_list": list(dict.fromkeys(doubtful_list)),
            "comprehensive_suggestion": comprehensive_suggestion,
            # 核心数据：前端渲染主要依赖这个列表
            "rule_adjudications": rule_adjudications,
            # 保留 L5 元数据供调试
            "l5_metadata": {"iteration": state.iteration_count},
            "work_type": work_type,
        }

        state.final_report = final_report
        logger.info(f"L6 报告生成完成: {final_result}, 统计: {stats}")

    except Exception as e:
        logger.error(f"生成裁决报告时出错: {str(e)}", exc_info=True)
        state.error = f"报告生成错误: {str(e)}"

    return state


def _create_empty_report(state):
    return {
        "final_result": "DOUBTFUL",
        "priority_level": "LOW",
        "priority_basis": "未执行检查",
        "result_statistics": {},
        "comprehensive_suggestion": "系统未返回有效检查结果。",
        "rule_adjudications": [],
    }


def _format_evidence_chain(evidence_chain: List[Any]) -> List[Dict]:
    """
    格式化证据链，提取证据维度、关联、定位等信息供前端展示

    Args:
        evidence_chain: 证据链列表，每个元素可能是Evidence对象或Evidence.to_dict()的结果

    Returns:
        List[Dict]: 格式化后的证据列表，包含维度、关联、定位等信息
    """
    formatted_evidence = []

    for evidence in evidence_chain:
        if not evidence:
            continue

        # 检查evidence是否为Evidence对象，如果是，调用to_dict()方法转换为字典
        if hasattr(evidence, "to_dict"):
            evidence = evidence.to_dict()

        formatted_item = {
            # 基础信息
            "evidence_id": evidence.get("evidence_id", ""),
            "dimension": evidence.get("dimension") or evidence.get("type", "UNKNOWN"),
            "description": evidence.get("description", ""),
            "content": evidence.get("content") or evidence.get("raw_content", ""),
            # 证据质量信息
            "confidence": evidence.get("confidence", 1.0),
            # 证据关联信息
            "source_frame_id": evidence.get("source_frame_id", ""),
            "hypothesis_id": None,
            "task_id": None,
            # 证据定位信息
            "location": {},
            "bounding_box": evidence.get("bounding_box", {}),
            # 元数据
            "metadata": evidence.get("metadata", {}),
        }

        # 从metadata中提取关联信息
        metadata = evidence.get("metadata", {})
        if metadata:
            formatted_item["hypothesis_id"] = metadata.get("hypothesis_id")
            formatted_item["task_id"] = metadata.get("source_task_id")

            # 如果bounding_box中有定位信息，提取到location字段
            bbox = evidence.get("bounding_box", {})
            if bbox:
                formatted_item["location"] = {
                    "x": bbox.get("x"),
                    "y": bbox.get("y"),
                    "width": bbox.get("width"),
                    "height": bbox.get("height"),
                    "label": bbox.get("label", ""),
                }

        formatted_evidence.append(formatted_item)

    return formatted_evidence


def _is_door_open_from_trigger_hits(trigger_hits: List[Any]) -> bool:
    """
    依据触发器命中判断“门是否打开”：
    - 触发器 14-18 属于“内部细节（需开门可见）”，若任一命中，则认为门已开。
    """
    internal_ids = {f"触发器 {i}" for i in range(14, 19)} | {
        f"触发器{i}" for i in range(14, 19)
    }
    for hit in trigger_hits or []:
        if hasattr(hit, "to_dict"):
            h = hit.to_dict()
        elif isinstance(hit, dict):
            h = hit
        else:
            continue
        tid = str(h.get("trigger_id") or "")
        if tid in internal_ids:
            return True
    return False


def _is_open_box_action(action: str) -> bool:
    """
    粗粒度识别“打开配电箱/拍内部”类补证动作，用于综合建议聚合。
    """
    if not action:
        return False
    s = str(action)
    # 关键词覆盖报告中常见措辞
    patterns = [
        r"打开配电箱",
        r"打开配电箱门",
        r"拍摄内部",
        r"内部接线",
        r"汇流排",
        r"端子",
        r"RCD",
        r"试验按钮",
    ]
    return any(re.search(p, s) for p in patterns)
