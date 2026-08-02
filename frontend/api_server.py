from fastapi import FastAPI, Request, HTTPException, UploadFile, File, Form,Security
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
import sys
import os
import uuid
import base64
import io
import re
from PIL import Image
from fastapi import Header, Depends, HTTPException
import json
import logging
from datetime import date, datetime

# 配置日志
logging.basicConfig(
    level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)


# 将图片转换为base64编码
def image_to_base64(image_path):
    """
    将本地图片转换为base64编码
    Args:
        image_path: 本地图片路径
    Returns:
        str: base64编码的图片数据
    """
    try:
        if not os.path.exists(image_path):
            logger.error(f"图片文件不存在: {image_path}")
            return None

        # 打开并处理图片
        with Image.open(image_path) as img:
            # 确保图片是RGB模式
            if img.mode != "RGB":
                img = img.convert("RGB")

            # 将图片保存到内存缓冲区
            buffer = io.BytesIO()
            img.save(buffer, format="JPEG", quality=90)

            # 转换为base64编码
            img_bytes = buffer.getvalue()
            base64_data = base64.b64encode(img_bytes).decode("utf-8")

            return base64_data
    except Exception as e:
        logger.error(f"转换图片为base64时出错: {str(e)}")
        return None


SESSIONS = {}
# 添加项目根目录到Python路径
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# 项目根目录（用于落盘报告等）
REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# 导入现有的workflow_manager和ChatState
try:
    from models.chat_state import ChatState
    from workflow.workflow_manager import WorkflowManager
except ImportError as e:
    logger.error(f"无法导入模块: {e}")
    exit(1)

# 创建FastAPI应用实例
app = FastAPI(
    title="施工安全助手 API", description="智能施工安全助手后端API服务", version="1.0.0"
)

# 配置CORS以允许前端访问
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 创建WorkflowManager实例
workflow_manager = WorkflowManager()

# === [核心修复] 增强版报告格式化函数 ===
# 修改 safe_checker/frontend/api_server.py


def format_report(report):
    """
    将报告对象转换为标准 Markdown 格式，对齐 .md 文件风格
    """
    if not report:
        return ""

    try:

        def _as_list(x):
            if x is None:
                return []
            if isinstance(x, list):
                return [i for i in x if i is not None and str(i).strip()]
            if isinstance(x, str):
                # 允许用分号/换行分隔
                parts = []
                for seg in x.replace("；", ";").split("\n"):
                    for p in seg.split(";"):
                        p = p.strip()
                        if p:
                            parts.append(p)
                return parts
            return [str(x)]

        def _split_lines(text: str) -> list[str]:
            if not text:
                return []
            # 将多行文本拆成适合 markdown 列表的行
            raw_lines = [ln.rstrip() for ln in str(text).splitlines()]
            out = []
            for ln in raw_lines:
                ln = ln.strip()
                if not ln:
                    continue
                out.append(ln)
            return out

        def _sanitize_inline(text: str) -> str:
            """
            清理嵌入到列表/段落中的“二级编号/标题痕迹”，避免出现视觉层级如“1. ... 一、...”
            仅用于展示，不改变原始数据结构。
            """
            if text is None:
                return ""
            s = str(text).strip()
            if not s:
                return ""

            # 去掉 markdown 标题符号（避免在列表内看起来像“子章节”）
            s = re.sub(r"^\s{0,3}#{1,6}\s*", "", s)
            # 去掉常见加粗标记
            s = s.replace("**", "")

            # 去掉常见中文序号前缀：一、二、三、... 十、等
            s = re.sub(r"^(?:[一二三四五六七八九十]+、)\s*", "", s)
            # 去掉中文括号序号：（一）（二）...
            s = re.sub(r"^(?:（[一二三四五六七八九十]+）)\s*", "", s)
            # 去掉阿拉伯序号+顿号：1、2、...
            s = re.sub(r"^(?:\d+、)\s*", "", s)

            # 压缩多余空白
            s = " ".join(s.split())
            return s

        def _verdict_badge(v: str) -> str:
            v = str(v or "")
            if v in ("Violation", "NON_COMPLIANT"):
                return "❌ 违规 (Violation)"
            if v in ("Pass", "COMPLIANT"):
                return "✅ 合规 (Pass)"
            if v in ("Uncertain", "DOUBTFUL"):
                return "⚠️ 存疑 (Uncertain)"
            return v

        def _compact_stats(stats: dict) -> str:
            if not isinstance(stats, dict) or not stats:
                return ""
            c = stats.get("compliant")
            n = stats.get("non_compliant")
            d = stats.get("doubtful")
            t = stats.get("total")
            parts = []
            if c is not None:
                parts.append(f"合规 {c}")
            if n is not None:
                parts.append(f"违规 {n}")
            if d is not None:
                parts.append(f"存疑 {d}")
            if t is not None:
                parts.append(f"总计 {t}")
            return " | ".join(parts)

        def _clause_inline(text: str, limit: int = 160) -> str:
            if not text:
                return ""
            s = _sanitize_inline(text)
            if len(s) > limit:
                return s[:limit] + "..."
            return s

        # 1. 预处理：确保 report 是字典
        if isinstance(report, str):
            try:
                report = json.loads(report)
            except:
                return report
        if not isinstance(report, dict):
            return str(report)

        lines = []

        # === 标题与摘要 ===
        frame_id = report.get("frame_id", "Unknown")
        lines.append(f"# 裁决报告 ({frame_id})")
        lines.append("")

        lines.append("## 摘要")
        # 汉化与图标映射
        res_map = {
            "COMPLIANT": "✅ 合规",
            "NON_COMPLIANT": "❌ 违规（不合规）",
            "DOUBTFUL": "⚠️ 存疑/需人工复核",
        }
        final_res = report.get("final_result", "UNKNOWN")

        level_map = {"HIGH": "🔴 高", "MEDIUM": "🟡 中", "LOW": "🟢 低"}
        priority = report.get("priority_level", "LOW")

        lines.append(f"- **Frame ID**: {frame_id}")
        lines.append(f"- **最终结论**: {res_map.get(final_res, final_res)}")
        lines.append(f"- **优先级**: {level_map.get(priority, priority)}")
        if report.get("priority_basis"):
            lines.append(f"- **优先级依据**: {report.get('priority_basis')}")
        # 统计信息（仍归入摘要，避免改变整体结构）
        stats_line = _compact_stats(report.get("result_statistics") or {})
        if stats_line:
            lines.append(f"- **统计**: {stats_line}")
        gen_time = report.get("report_generate_time")
        if gen_time:
            lines.append(f"- **生成时间**: {gen_time}")
        lines.append("")

        # === 场景描述 (如有) ===
        # 注意：需要确保 L6 输出了 frame_desc 字段
        frame_desc = report.get("frame_desc")
        if frame_desc:
            lines.append("## 场景描述")
            # 简单处理一下描述文本，使其更易读
            lines.append(frame_desc)
            lines.append("")

        # === 详细规则裁决 ===
        rule_adjudications = report.get("rule_adjudications") or []
        # 容错处理
        if isinstance(rule_adjudications, str):
            try:
                rule_adjudications = json.loads(rule_adjudications)
            except:
                rule_adjudications = []

        if rule_adjudications:
            lines.append("## 详细规则裁决")

            for idx, r in enumerate(rule_adjudications, 1):
                if isinstance(r, str):
                    continue

                verdict = r.get("verdict", "")
                # 根据 verdict 选择图标
                icon = "✅"
                if verdict == "Violation" or verdict == "NON_COMPLIANT":
                    icon = "❌"
                elif verdict == "Uncertain" or verdict == "DOUBTFUL":
                    icon = "⚠️"
                elif verdict == "Pass" or verdict == "COMPLIANT":
                    icon = "✅"

                # 标题行：图标 + ID + 规则名
                rule_id = r.get("rulepack_id", r.get("spec_code", "规则"))
                spec_name = r.get("spec_name", "")
                spec_clause = r.get("spec_clause") or ""
                clause_suffix = f"（{spec_clause}）" if spec_clause else ""
                title_str = f"{rule_id} {spec_name}{clause_suffix}"
                lines.append(f"### {icon} {idx}. {title_str}")

                # 引用块：条款内容
                if r.get("clause_text"):
                    lines.append(f"> **条款**: {r.get('clause_text')}")

                # 列表内容
                lines.append(f"- **裁决**: {_verdict_badge(verdict)}")

                # 核心依据 (Analysis/Rationale)
                rationale = r.get("rationale") or r.get("judge_basis")
                if rationale:
                    rationale_lines = _split_lines(rationale)
                    if len(rationale_lines) <= 1:
                        single = _sanitize_inline(
                            rationale_lines[0] if rationale_lines else str(rationale)
                        )
                        lines.append(f"- **分析**: {single}")
                    else:
                        lines.append("- **分析**:")
                        for ln in rationale_lines:
                            lines.append(f"  - {_sanitize_inline(ln)}")

                # 证据引用
                citations = r.get("citations") or []
                if citations:
                    lines.append(f"- **证据引用** ({len(citations)} 条):")
                    for ev_idx, ev in enumerate(citations, 1):
                        if not isinstance(ev, dict):
                            continue

                        # 证据基础信息
                        ev_id = ev.get("evidence_id", f"证据{ev_idx}")
                        ev_dimension = ev.get("dimension", "UNKNOWN")
                        ev_content = ev.get("content") or ev.get("description", "")

                        # 证据关联信息
                        ev_hypothesis = ev.get("hypothesis_id")
                        ev_task = ev.get("task_id")
                        ev_frame = ev.get("source_frame_id")

                        # 证据定位信息
                        ev_location = ev.get("location", {})
                        ev_confidence = ev.get("confidence", 1.0)

                        # 更易读的分层列表
                        lines.append(f"  - **[{ev_dimension}] {ev_id}**")
                        if ev_content:
                            clean_content = _sanitize_inline(ev_content)
                            content_preview = (
                                clean_content[:160] + "..."
                                if len(clean_content) > 160
                                else clean_content
                            )
                            lines.append(f"    - **内容**: {content_preview}")
                        if ev_hypothesis or ev_task or ev_frame:
                            assoc_parts = []
                            if ev_hypothesis:
                                assoc_parts.append(f"假设 {ev_hypothesis}")
                            if ev_task:
                                assoc_parts.append(f"任务 {ev_task}")
                            if ev_frame:
                                assoc_parts.append(f"帧 {ev_frame}")
                            if assoc_parts:
                                lines.append(
                                    f"    - **关联**: {'；'.join(assoc_parts)}"
                                )
                        if isinstance(ev_location, dict) and any(ev_location.values()):
                            loc_parts = []
                            if ev_location.get("label"):
                                loc_parts.append(f"标签 {ev_location['label']}")
                            if (
                                ev_location.get("x") is not None
                                and ev_location.get("y") is not None
                            ):
                                loc_parts.append(
                                    f"位置 ({ev_location['x']}, {ev_location['y']})"
                                )
                            if loc_parts:
                                lines.append(f"    - **定位**: {'；'.join(loc_parts)}")
                        try:
                            conf_f = float(ev_confidence)
                        except Exception:
                            conf_f = 1.0
                        if conf_f < 1.0:
                            lines.append(f"    - **置信度**: {conf_f:.2f}")

                # 缺口与动作 (仅存疑时显示)
                if verdict == "Uncertain" or verdict == "DOUBTFUL":
                    gaps = _as_list(r.get("gaps") or [])
                    actions = _as_list(r.get("next_actions") or [])

                    if gaps:
                        lines.append("- **❓ 缺口**:")
                        for g in gaps:
                            lines.append(f"  - {_sanitize_inline(g)}")

                    if actions:
                        lines.append("- **💡 建议动作**:")
                        for a in actions:
                            lines.append(f"  - {_sanitize_inline(a)}")

                lines.append("")  # 规则间空行

        # 构建 rulepack_id -> clause_text 的索引，用于“综合处理建议”引用条款
        clause_by_rulepack_id = {}
        for r in rule_adjudications if isinstance(rule_adjudications, list) else []:
            if isinstance(r, dict):
                rid = r.get("rulepack_id")
                ct = r.get("clause_text")
                if rid and ct and rid not in clause_by_rulepack_id:
                    clause_by_rulepack_id[rid] = ct

        # === 综合建议 ===
        suggestion = report.get("comprehensive_suggestion")
        if suggestion:
            lines.append("## 综合处理建议")
            # 如果本来就是分行编号，直接保留；否则按行拆分提高可读性
            sug_lines = _split_lines(suggestion)
            if sug_lines:
                already_numbered = any(
                    re.match(r"^\s*\d+\.\s+", ln) for ln in sug_lines
                )
                auto_idx = 1
                for ln in sug_lines:
                    original_ln = ln
                    # 兼容用户/旧版本用“- ”作列表前缀的情况
                    ln = ln.lstrip()
                    if ln.startswith("- "):
                        ln = ln[2:].lstrip()
                    # 清理行内“子标题/中文序号”，避免呈现为 1. 的下级编号
                    ln = _sanitize_inline(ln)

                    # 对“违规”建议行：自动补充引用条款内容（不改变原有结构，只增强展示）
                    # 支持两种格式：
                    # - "[违规] RULEID: ..."
                    # - "1. [违规] RULEID: ..."
                    m = re.search(r"\[违规\]\s*([A-Za-z0-9_.()\\-]+)", ln)
                    if m and "条款" not in ln:
                        rid = m.group(1)
                        ct = clause_by_rulepack_id.get(rid)
                        if ct:
                            ln = ln.replace(
                                rid, f"{rid}（条款：{_clause_inline(ct)}）", 1
                            )
                    # 若原文未编号，则自动补齐连续编号，解决“标号缺失/不一致”问题
                    if not already_numbered:
                        ln = f"{auto_idx}. {ln}"
                        auto_idx += 1
                    lines.append(ln)
            else:
                lines.append(str(suggestion))

        return "\n".join(lines)

    except Exception as e:
        logger.error(f"格式化报告内部错误: {str(e)}", exc_info=True)
        return str(report)


def _safe_filename_part(value: str, fallback: str = "unknown") -> str:
    """
    将任意字符串转换为可用于文件名的一部分（跨平台安全）。
    """
    if value is None:
        value = ""
    value = str(value).strip()
    if not value:
        value = fallback
    # 仅保留字母数字、下划线、短横线、点号
    cleaned = []
    for ch in value:
        if ch.isalnum() or ch in ("_", "-", "."):
            cleaned.append(ch)
        else:
            cleaned.append("_")
    # 压缩连续下划线
    s = "".join(cleaned)
    while "__" in s:
        s = s.replace("__", "_")
    return s[:80]  # 防止过长


def save_report_markdown(
    report: dict, markdown_text: str, user_name: str = "", reports_dir: str = None
) -> str:
    """
    将 Markdown 报告保存到 reports 目录，返回保存后的绝对路径。

    命名规则：{timestamp}_{user}_{frame_id}.md
    """
    try:
        frame_id = ""
        if isinstance(report, dict):
            frame_id = report.get("frame_id", "")

        ts = datetime.now().strftime("%Y%m%d-%H%M%S")
        user_part = _safe_filename_part(user_name, fallback="user")
        frame_part = _safe_filename_part(frame_id, fallback="frame")

        base_dir = reports_dir or os.path.join(REPO_ROOT, "reports")
        os.makedirs(base_dir, exist_ok=True)

        filename = f"{ts}_{user_part}_{frame_part}.md"
        path = os.path.join(base_dir, filename)

        with open(path, "w", encoding="utf-8") as f:
            f.write(markdown_text or "")

        return os.path.abspath(path)
    except Exception as e:
        logger.error(f"保存报告失败: {e}", exc_info=True)
        return ""


def _json_safe(value):
    """
    将 workflow 中的对象转换为可写入 JSON 的基础类型。
    """
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, list):
        return [_json_safe(item) for item in value]
    if isinstance(value, tuple):
        return [_json_safe(item) for item in value]
    if isinstance(value, dict):
        return {str(key): _json_safe(item) for key, item in value.items()}
    if hasattr(value, "to_dict"):
        try:
            return _json_safe(value.to_dict())
        except Exception:
            logger.warning("对象 to_dict 序列化失败: %s", type(value).__name__)
    if hasattr(value, "model_dump"):
        try:
            return _json_safe(value.model_dump())
        except Exception:
            logger.warning("对象 model_dump 序列化失败: %s", type(value).__name__)
    if hasattr(value, "dict"):
        try:
            return _json_safe(value.dict())
        except Exception:
            logger.warning("对象 dict 序列化失败: %s", type(value).__name__)
    return str(value)


def _query_for_history(query):
    """
    保存结构化 query，但不落盘 base64 图像数据，避免 history 文件过大。
    """
    query_data = _json_safe(query)
    if isinstance(query_data, dict) and query_data.get("video_frame"):
        query_data["video_frame"] = "[base64 image data omitted]"
    return query_data


def _planner_traces_from_evidence(evidence_items):
    """
    从 Evidence 中恢复已执行的 planner 任务痕迹。

    当前 workflow 中 pending_tasks 会被 L4 消费并清空，因此最终状态里主要通过
    Evidence.metadata.source_task_id、description 和 bounding_box 追踪任务来源。
    """
    traces = []
    seen_task_ids = set()
    for evidence in evidence_items or []:
        evidence_data = _json_safe(evidence)
        if not isinstance(evidence_data, dict):
            continue
        metadata = evidence_data.get("metadata") or {}
        task_id = metadata.get("source_task_id")
        if not task_id or task_id in seen_task_ids:
            continue
        seen_task_ids.add(task_id)
        traces.append(
            {
                "task_id": task_id,
                "action_type": evidence_data.get("dimension")
                or evidence_data.get("type"),
                "description": evidence_data.get("description"),
                "target_region": evidence_data.get("bounding_box") or {},
                "status": metadata.get("status"),
                "evidence_id": evidence_data.get("evidence_id"),
            }
        )
    return traces


def save_detection_history(
    workflow_result,
    *,
    user_id: str,
    user_name: str,
    question: str,
    uploaded_image_path: str,
    uploaded_image_filename: str,
    original_image_filename: str,
    report_path: str = "",
    experiment_name: str = "",
    version: str = "",
    note: str = "",
    history_dir: str = None,
) -> str:
    """
    将一次完整检测的输入、核心中间状态和最终输出保存为 JSON history 文件。
    保存失败只记录日志，不影响接口正常返回。
    """
    try:
        result = workflow_result if isinstance(workflow_result, dict) else workflow_result.dict()
        new_query = result.get("new_query")
        collected_evidence = result.get("collected_evidence") or []
        history_id = str(uuid.uuid4())
        saved_at = datetime.now().isoformat()

        record = {
            "history_id": history_id,
            "saved_at": saved_at,
            "input": {
                "user_id": user_id,
                "user_name": user_name,
                "question": question,
                "uploaded_image_path": uploaded_image_path,
                "uploaded_image_filename": uploaded_image_filename,
                "original_image_filename": original_image_filename,
            },
            "experiment": {
                "experiment_name": experiment_name or "",
                "version": version or "",
                "note": note or "",
            },
            "workflow": {
                "query": _query_for_history(new_query),
                "work_type": getattr(new_query, "work_type", None)
                if new_query is not None
                else None,
                "trigger_hits": _json_safe(result.get("trigger_hits") or []),
                "hypotheses": _json_safe(result.get("hypotheses") or []),
                "planner": {
                    "pending_tasks": _json_safe(result.get("pending_tasks") or []),
                    "executed_task_traces_from_evidence": _planner_traces_from_evidence(
                        collected_evidence
                    ),
                },
                "rulepack_check_results": _json_safe(result.get("check_results") or []),
                "evidence": _json_safe(collected_evidence),
                "critic_report_path": result.get("critic_report_path"),
                "error": result.get("error"),
            },
            "final_report": _json_safe(result.get("final_report") or {}),
            "artifacts": {
                "markdown_report_path": report_path or "",
            },
        }

        base_dir = history_dir or os.path.join(REPO_ROOT, "reports", "history")
        os.makedirs(base_dir, exist_ok=True)

        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"report_{ts}_{history_id[:8]}.json"
        path = os.path.join(base_dir, filename)

        with open(path, "w", encoding="utf-8") as f:
            json.dump(record, f, ensure_ascii=False, indent=2)

        logger.info("检测历史已保存: %s", path)
        return os.path.abspath(path)
    except Exception as e:
        logger.error(f"保存检测历史失败: {e}", exc_info=True)
        return ""


# 定义请求和响应模型
class LoginRequest(BaseModel):
    username: str


class LoginResponse(BaseModel):
    success: bool
    user_name: str
    message: str
    token: str = ""
    user_id: str = ""


class ChatRequest(BaseModel):
    message: str


# 健康检查端点
@app.get("/health")
async def health_check():
    return {"status": "healthy", "service": "施工安全助手 API"}


# 登录端点
@app.post("/api/login", response_model=LoginResponse)
async def login(request: LoginRequest):
    try:
        if not request.username or not request.username.strip():
            return LoginResponse(success=False, user_name="", message="用户名不能为空")

        token = str(uuid.uuid4())
        SESSIONS[token] = {
            "user_name": request.username,
            "user_id": str(uuid.uuid5(uuid.NAMESPACE_DNS, request.username)),
        }
        logger.info(f"Session已创建: user={request.username}")
        return LoginResponse(
            success=True,
            user_name=request.username,
            user_id=SESSIONS[token]["user_id"],
            message="登录成功",
            token=token,
        )
    except Exception as e:
        return LoginResponse(success=False, user_name="", message=f"登录失败: {str(e)}")


security = HTTPBearer()


async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security)
):
    token = credentials.credentials

    user_data = SESSIONS.get(token)

    if not user_data:
        raise HTTPException(
            status_code=401,
            detail="Token 无效或已过期"
        )

    return user_data


@app.get("/api/me")
async def get_me(user_data: dict = Depends(get_current_user)):
    return {"success": True, **user_data}


# === [接口1] 纯文本聊天接口 ===
@app.post("/api/chat")
async def chat(request: ChatRequest, user_data: dict = Depends(get_current_user)):
    try:
        user_name = user_data["user_name"]
        user_id = user_data["user_id"]

        logger.info(f">>> 进入 [纯文本] 接口: user={user_name}, msg={request.message}")

        chat_state = ChatState(
            user_id=user_id,
            user_name=user_name,
            session_id=user_id,
            query=request.message,
        )

        if workflow_manager.app is None:
            workflow_manager.get_compiled_workflow()

        result = workflow_manager.execute_workflow(chat_state)

        if isinstance(result, dict) and result.get("error"):
            return {"success": False, "message": f"分析出错: {result['error']}"}

        final_report = (
            result.get("final_report")
            if isinstance(result, dict)
            else getattr(result, "final_report", None)
        )

        report_path = ""
        if final_report:
            message = f"{format_report(final_report)}"
            report_path = save_report_markdown(
                final_report, message, user_name=user_name
            )
        else:
            message = "收到。未匹配到相关安全规则或无需检查。"

        return {"success": True, "message": message, "report_path": report_path}

    except Exception as e:
        logger.error(f"API 错误: {e}")
        return {"success": False, "message": f"聊天失败: {str(e)}"}


# === [接口2] 图片+文本聊天接口 ===
@app.post("/api/chat-with-image")
async def chat_with_image(
    image: UploadFile = File(...),
    message: str = Form(""),
    experiment_name: str = Form(""),
    version: str = Form(""),
    note: str = Form(""),
    user_data: dict = Depends(get_current_user),
):
    try:
        user_name = user_data["user_name"]
        user_id = user_data["user_id"]

        logger.info(f">>> 进入 [图片] 接口: file={image.filename}, msg={message}")

        # 1. 保存图片
        if not image.content_type.startswith("image/"):
            return {"success": False, "message": "请上传图片文件"}

        upload_dir = "uploaded_images"
        if not os.path.exists(upload_dir):
            os.makedirs(upload_dir)

        unique_filename = f"{uuid.uuid4()}{os.path.splitext(image.filename)[1]}"
        file_path = os.path.join(upload_dir, unique_filename)

        with open(file_path, "wb") as buffer:
            buffer.write(await image.read())

        # 2. 将图片转换为base64编码并存储
        frame_image_data = image_to_base64(file_path)
        logger.info(
            f"图片转换为base64成功: {frame_image_data[:50]}..."
            if frame_image_data
            else "图片转换为base64失败"
        )

        query_text = (
            message if message and message.strip() else "请分析图片中的施工安全隐患"
        )

        # 3. 初始化状态，同时存储图片路径和base64数据
        chat_state = ChatState(
            user_id=user_id,
            user_name=user_name,
            session_id=user_id,
            frame_image_path=file_path,
            frame_image_data=frame_image_data,
            frame_id=unique_filename,
            query=query_text,
        )

        # 3. 执行工作流
        if workflow_manager.app is None:
            workflow_manager.create_workflow()

        result = workflow_manager.execute_workflow(chat_state)

        # 4. 提取结果
        res_dict = result if isinstance(result, dict) else result.dict()
        final_report = res_dict.get("final_report")
        error_msg = res_dict.get("error")
        report_path = ""

        if error_msg:
            response_msg = f"分析出错: {error_msg}"
        elif final_report:
            # 使用增强的格式化函数
            formatted = format_report(final_report)
            response_msg = formatted
            report_path = save_report_markdown(
                final_report, formatted, user_name=user_name
            )
        else:
            response_msg = "分析完成，未发现明显违规或未知错误。"

        save_detection_history(
            result,
            user_id=user_id,
            user_name=user_name,
            question=query_text,
            uploaded_image_path=file_path,
            uploaded_image_filename=unique_filename,
            original_image_filename=image.filename,
            report_path=report_path,
            experiment_name=experiment_name,
            version=version,
            note=note,
        )

        return {
            "success": True,
            "message": response_msg,
            "filename": unique_filename,
            "file_path": file_path,
            "report_path": report_path,
        }

    except Exception as e:
        logger.error(f"处理图片失败: {str(e)}", exc_info=True)
        return {"success": False, "message": f"处理失败: {str(e)}"}


# 配置静态文件服务
app.mount("/", StaticFiles(directory=".", html=True), name="static")

if __name__ == "__main__":
    import uvicorn

    uvicorn.run("api_server:app", host="0.0.0.0", port=8000, reload=False)
