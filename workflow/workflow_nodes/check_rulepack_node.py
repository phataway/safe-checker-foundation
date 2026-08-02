import json
import logging
import re
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from typing import Any, Dict, List, Optional

from models.chat_state import ChatState, TaskAction
from orm.Evidence import Evidence
from prompt.check_prompt_manager import L5_ADJUDICATION_PROMPT
from vlm import get_vlm_client

logger = logging.getLogger(__name__)


def process_single_rulepack(
    hyp,
    rulepack,
    evidence_set,
    vlm_client,
    iteration_count,
    max_iterations,
    frame_image_data,
    frame_image_path,
):
    hyp_id = hyp.hypothesis_id
    try:
        logger.info("正在使用规则包裁决假设: %s", hyp_id)
        prompt = _build_l5_prompt(
            hyp, rulepack, evidence_set, iteration_count, max_iterations
        )
        response = vlm_client.call_model(
            prompt=prompt,
            image_data=frame_image_data,
            image_url=frame_image_path if not frame_image_data else None,
            temperature=0.0,
        )
        parsed_result = _parse_vlm_json(response)
        return {
            "success": True,
            "hyp": hyp,
            "rulepack": rulepack,
            "verdict": _normalize_verdict(parsed_result.get("verdict")),
            "rationale_chain": parsed_result.get("rationale_chain", []),
            "citations": parsed_result.get("citations", []),
            "next_actions": parsed_result.get("next_actions", []),
            "gaps": parsed_result.get("gaps", []),
            "parsed_result": parsed_result,
        }
    except Exception as exc:
        logger.error(
            "假设 %s 使用规则包 %s 裁决执行失败: %s",
            hyp_id,
            rulepack.get("rulepack_id"),
            exc,
        )
        return {"success": False, "hyp": hyp, "rulepack": rulepack, "error_msg": str(exc)}


def check_rulepack_node(state: ChatState) -> ChatState:
    try:
        logger.info(
            "=== 进入 L5 校验与裁决层 (Iteration: %s) ===", state.iteration_count
        )
        state.need_replan = False

        hypotheses = state.hypotheses
        evidence_list = state.collected_evidence
        if not hypotheses:
            logger.warning("L5: 无风险假设，跳过裁决")
            state.check_results = []
            return state

        check_results = []
        new_tasks: List[TaskAction] = []
        vlm_client = get_vlm_client()
        normalized_evidence_map = _normalize_evidence(evidence_list, hypotheses)
        all_tasks = []

        for hyp in hypotheses:
            hyp_id = hyp.hypothesis_id
            logger.info("准备裁决假设: %s | %s...", hyp_id, hyp.risk_proposition[:20])
            hyp_evidence_map = normalized_evidence_map.get(hyp_id, {})
            rulepacks = hyp.get_rulepacks_info()

            if not rulepacks:
                logger.warning("假设 %s 无关联规则包，跳过", hyp_id)
                check_results.append(_create_error_result(hyp, {}, "无关联的规则包"))
                continue

            for rule_idx, rulepack in enumerate(rulepacks):
                rulepack_id = rulepack.get("rulepack_id")
                evidence_set = hyp_evidence_map.get(rulepack_id, [])
                logger.info(
                    "假设 %s 使用规则包 %s，关联证据数: %s",
                    hyp_id,
                    rulepack_id,
                    len(evidence_set),
                )
                all_tasks.append(
                    {
                        "hyp": hyp,
                        "rulepack": rulepack,
                        "evidence_set": evidence_set,
                        "hyp_id": hyp_id,
                        "rule_idx": rule_idx,
                    }
                )

        with ThreadPoolExecutor(max_workers=5) as executor:
            future_to_task = {
                executor.submit(
                    process_single_rulepack,
                    task["hyp"],
                    task["rulepack"],
                    task["evidence_set"],
                    vlm_client,
                    state.iteration_count,
                    state.max_iterations,
                    state.frame_image_data,
                    state.frame_image_path,
                ): task
                for task in all_tasks
            }

            for future in as_completed(future_to_task):
                task = future_to_task[future]
                hyp = task["hyp"]
                rulepack = task["rulepack"]
                hyp_id = task["hyp_id"]
                rule_idx = task["rule_idx"]
                result = future.result()

                if not result["success"]:
                    check_results.append(
                        _create_error_result(hyp, rulepack, result["error_msg"])
                    )
                    continue

                verdict = result["verdict"]
                citations = result["citations"]
                next_actions = result["next_actions"]
                gaps = result["gaps"]
                rationale_chain = result["rationale_chain"]
                parsed_result = result["parsed_result"]

                if (
                    verdict == "DOUBTFUL"
                    and next_actions
                    and state.iteration_count < state.max_iterations
                ):
                    logger.info("假设 %s 裁决存疑，触发补证: %s", hyp_id, next_actions)
                    for action_desc in next_actions:
                        new_tasks.append(
                            TaskAction(
                                task_id=f"REPLAN-{hyp_id[-4:]}-{uuid.uuid4().hex[:4]}",
                                action_type="SUPPLEMENTARY",
                                description=f"【L5补证要求】针对假设[{hyp.risk_proposition}]：{action_desc}",
                                target_region={
                                    "hypothesis_id": hyp_id,
                                    "rulepack_id": rulepack.get("rulepack_id"),
                                },
                                status="PENDING",
                            )
                        )

                check_results.append(
                    {
                        "result_id": f"RES-{hyp_id}-{rule_idx}",
                        "rulepack_id": rulepack.get("rulepack_id"),
                        "hypothesis_id": hyp_id,
                        "spec_code": rulepack.get("spec_code"),
                        "spec_name": rulepack.get("spec_name"),
                        "spec_clause": rulepack.get("spec_clause"),
                        "clause_text": rulepack.get("clause_text"),
                        "judge_dimension": rulepack.get("judge_dimension"),
                        "judge_result": verdict,
                        "judge_basis": _format_rationale(rationale_chain),
                        "judge_confidence": float(parsed_result.get("confidence", 0.0)),
                        "selected_citations": _select_citation_evidence(
                            citations, task["evidence_set"]
                        ),
                        "evidence_chain": [ev.to_dict() for ev in task["evidence_set"]],
                        "metadata": {
                            "iteration": state.iteration_count,
                            "raw_citations": citations,
                            "gaps": gaps,
                            "next_actions": next_actions,
                            "rationale_chain": rationale_chain,
                            "verifier_status": parsed_result.get(
                                "verifier_status", {}
                            ),
                        },
                        "judge_time": datetime.now().isoformat(),
                    }
                )

        state.check_results = check_results
        state.pending_tasks = new_tasks
        state.need_replan = bool(new_tasks)
        if new_tasks:
            logger.info("L5 产出 %s 个补证任务，准备进入下一轮迭代", len(new_tasks))
        return state
    except Exception as exc:
        logger.error("L5 节点严重错误: %s", exc, exc_info=True)
        state.error = str(exc)
        return state


def _normalize_evidence(
    evidence_list: List[Evidence], hypotheses: List
) -> Dict[str, Dict[str, List[Evidence]]]:
    grouped = {hyp.hypothesis_id: {} for hyp in hypotheses}

    for evidence in evidence_list:
        if evidence.dimension == "ERROR" or not evidence.raw_content:
            continue

        hyp_id = (
            evidence.metadata.get("hypothesis_id")
            or evidence.bounding_box.get("hypothesis_id")
            if evidence.bounding_box
            else None
        )
        rulepack_id = evidence.rulepack_id or (
            evidence.metadata.get("rulepack_id")
            or evidence.bounding_box.get("rulepack_id")
            if evidence.bounding_box
            else None
        )

        if hyp_id and hyp_id in grouped:
            grouped[hyp_id].setdefault(rulepack_id, []).append(evidence)

    return grouped


def _build_l5_prompt(hyp, rule, evidence_set, current_iter, max_iter) -> str:
    if not evidence_set:
        evidence_str = "（当前无特写证据，仅有全景图）"
    else:
        evidence_str = ""
        for evidence in evidence_set:
            evidence_str += f"- 证据ID: {evidence.evidence_id}\n"
            evidence_str += f"  类型: {evidence.dimension}\n"
            evidence_str += f"  内容: {evidence.raw_content}\n"

    boundaries = rule.get("judge_boundary", {})
    return L5_ADJUDICATION_PROMPT.format(
        risk_proposition=hyp.risk_proposition,
        spec_name=rule.get("spec_name", ""),
        spec_clause=rule.get("spec_clause", ""),
        clause_text=rule.get("clause_text", ""),
        non_compliant=boundaries.get("non_compliant", "未定义"),
        compliant=boundaries.get("compliant", "未定义"),
        doubtful=boundaries.get("doubtful", "未定义"),
        evidence_str=evidence_str,
        current_iter=current_iter,
        max_iter=max_iter,
    )


def _parse_vlm_json(text: str) -> Dict[str, Any]:
    try:
        match = re.search(r"\{[\s\S]*\}", text)
        return json.loads(match.group(0)) if match else json.loads(text)
    except Exception:
        logger.warning("VLM JSON 解析失败，原始文本: %s...", text[:100])
        return {"verdict": "DOUBTFUL", "rationale_chain": ["解析失败，原始响应非 JSON"]}


def _normalize_verdict(value: str) -> str:
    verdict = str(value).upper()
    if "VIOLATION" in verdict or "NON_COMPLIANT" in verdict or "FAIL" in verdict:
        return "NON_COMPLIANT"
    if "PASS" in verdict or "COMPLIANT" in verdict:
        return "COMPLIANT"
    return "DOUBTFUL"


def _format_rationale(chain: List[str]) -> str:
    return "\n".join(chain)


def _select_citation_evidence(
    citation_refs: List[Any], evidence_set: List[Evidence]
) -> List[Dict[str, Any]]:
    evidence_dicts = []
    for evidence in evidence_set or []:
        if hasattr(evidence, "to_dict"):
            evidence_dicts.append(evidence.to_dict())
        elif isinstance(evidence, dict):
            evidence_dicts.append(evidence)

    selected: List[Dict[str, Any]] = []
    seen_evidence_ids = set()
    for citation_ref in citation_refs or []:
        ref_candidates = _normalize_citation_ref(citation_ref)
        if not ref_candidates:
            continue
        matched = _match_citation_to_evidence(ref_candidates, evidence_dicts)
        if not matched:
            continue
        evidence_id = matched.get("evidence_id")
        if evidence_id in seen_evidence_ids:
            continue
        seen_evidence_ids.add(evidence_id)
        selected.append(matched)
    return selected


def _normalize_citation_ref(citation_ref: Any) -> List[str]:
    if citation_ref is None:
        return []
    if isinstance(citation_ref, dict):
        candidates = [
            citation_ref.get("evidence_id"),
            citation_ref.get("content"),
            citation_ref.get("description"),
        ]
        return [_normalize_text(candidate) for candidate in candidates if candidate]
    if isinstance(citation_ref, list):
        return [_normalize_text(item) for item in citation_ref if item]
    return [_normalize_text(citation_ref)]


def _match_citation_to_evidence(
    ref_candidates: List[str], evidence_dicts: List[Dict[str, Any]]
) -> Optional[Dict[str, Any]]:
    for ref in ref_candidates:
        if not ref:
            continue
        for evidence in evidence_dicts:
            evidence_id = _normalize_text(evidence.get("evidence_id"))
            if evidence_id and (ref == evidence_id or ref in evidence_id or evidence_id in ref):
                return evidence

    for ref in ref_candidates:
        if not ref:
            continue
        for evidence in evidence_dicts:
            blob = _normalize_text(
                " ".join(
                    [
                        str(evidence.get("content") or ""),
                        str(evidence.get("description") or ""),
                    ]
                )
            )
            if blob and ref in blob:
                return evidence
    return None


def _normalize_text(value: Any) -> str:
    text = str(value or "").strip().lower()
    text = re.sub(r"\s+", " ", text)
    text = re.sub(r"[\W_]+", "", text, flags=re.UNICODE)
    return text


def _create_error_result(hyp, rule, err_msg):
    return {
        "result_id": f"ERR-{hyp.hypothesis_id}",
        "rulepack_id": rule.get("rulepack_id"),
        "judge_result": "DOUBTFUL",
        "judge_basis": f"裁决过程发生系统错误: {err_msg}",
        "selected_citations": [],
        "evidence_info": {"type": "error"},
    }
