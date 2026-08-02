from __future__ import annotations

import math
import os
import re
from datetime import datetime
from typing import Any, Dict, Iterable, List, Optional, Sequence


VERDICT_PRIORITY = {
    "Pass": 0,
    "Uncertain": 1,
    "Violation": 2,
}


def now_iso() -> str:
    return datetime.now().isoformat()


def ensure_directory(path: str) -> str:
    os.makedirs(path, exist_ok=True)
    return path


def normalize_text(value: Any) -> str:
    if value is None:
        return ""
    text = str(value).strip().lower()
    text = re.sub(r"\s+", " ", text)
    text = re.sub(r"[\W_]+", "", text, flags=re.UNICODE)
    return text


def normalize_rulepack_id(value: Any) -> str:
    if value is None:
        return ""
    return str(value).strip()


def normalize_verdict(value: Any) -> str:
    raw = str(value or "").strip().upper()
    if raw in {"VIOLATION", "NON_COMPLIANT", "FAIL"}:
        return "Violation"
    if raw in {"PASS", "COMPLIANT"}:
        return "Pass"
    return "Uncertain"


def normalize_final_result(value: Any) -> str:
    raw = str(value or "").strip().upper()
    if raw in {"NON_COMPLIANT", "VIOLATION"}:
        return "NON_COMPLIANT"
    if raw in {"COMPLIANT", "PASS"}:
        return "COMPLIANT"
    return "DOUBTFUL"


def expected_final_result(rule_entries: Sequence[Dict[str, Any]]) -> str:
    verdicts = [
        normalize_verdict(item.get("verdict") or item.get("judge_result"))
        for item in rule_entries
    ]
    if any(item == "Violation" for item in verdicts):
        return "NON_COMPLIANT"
    if any(item == "Uncertain" for item in verdicts):
        return "DOUBTFUL"
    return "COMPLIANT"


def recompute_statistics(rule_entries: Sequence[Dict[str, Any]]) -> Dict[str, int]:
    stats = {
        "compliant": 0,
        "non_compliant": 0,
        "doubtful": 0,
        "total": 0,
    }
    for item in rule_entries:
        verdict = normalize_verdict(item.get("verdict") or item.get("judge_result"))
        if verdict == "Violation":
            stats["non_compliant"] += 1
        elif verdict == "Pass":
            stats["compliant"] += 1
        else:
            stats["doubtful"] += 1
    stats["total"] = len(rule_entries)
    return stats


def safe_divide(numerator: float, denominator: float) -> Optional[float]:
    if denominator == 0:
        return None
    return numerator / denominator


def mean(values: Iterable[Optional[float]]) -> Optional[float]:
    filtered = [value for value in values if value is not None]
    if not filtered:
        return None
    return sum(filtered) / len(filtered)


def percentile(values: Sequence[float], q: float) -> Optional[float]:
    if not values:
        return None
    if len(values) == 1:
        return float(values[0])
    ordered = sorted(float(value) for value in values)
    position = (len(ordered) - 1) * q
    lower = math.floor(position)
    upper = math.ceil(position)
    if lower == upper:
        return ordered[lower]
    lower_value = ordered[lower]
    upper_value = ordered[upper]
    return lower_value + (upper_value - lower_value) * (position - lower)


def jaccard_similarity(left: Sequence[str], right: Sequence[str]) -> float:
    left_set = {item for item in left if item}
    right_set = {item for item in right if item}
    if not left_set and not right_set:
        return 1.0
    if not left_set or not right_set:
        return 0.0
    intersection = left_set.intersection(right_set)
    union = left_set.union(right_set)
    return len(intersection) / len(union)


def pearson_correlation(xs: Sequence[float], ys: Sequence[float]) -> Optional[float]:
    if len(xs) != len(ys) or len(xs) < 2:
        return None
    mean_x = sum(xs) / len(xs)
    mean_y = sum(ys) / len(ys)
    centered_x = [item - mean_x for item in xs]
    centered_y = [item - mean_y for item in ys]
    denominator_x = math.sqrt(sum(item * item for item in centered_x))
    denominator_y = math.sqrt(sum(item * item for item in centered_y))
    if denominator_x == 0 or denominator_y == 0:
        return None
    numerator = sum(item_x * item_y for item_x, item_y in zip(centered_x, centered_y))
    return numerator / (denominator_x * denominator_y)


def normalize_bbox(value: Optional[Dict[str, Any]]) -> Optional[Dict[str, float]]:
    if not value or not isinstance(value, dict):
        return None
    if {"x", "y", "width", "height"} - set(value.keys()):
        return None
    try:
        return {
            "x": float(value["x"]),
            "y": float(value["y"]),
            "width": float(value["width"]),
            "height": float(value["height"]),
        }
    except (TypeError, ValueError):
        return None


def bbox_iou(
    left: Optional[Dict[str, Any]],
    right: Optional[Dict[str, Any]],
) -> Optional[float]:
    box_left = normalize_bbox(left)
    box_right = normalize_bbox(right)
    if not box_left or not box_right:
        return None
    left_x1 = box_left["x"]
    left_y1 = box_left["y"]
    left_x2 = left_x1 + box_left["width"]
    left_y2 = left_y1 + box_left["height"]
    right_x1 = box_right["x"]
    right_y1 = box_right["y"]
    right_x2 = right_x1 + box_right["width"]
    right_y2 = right_y1 + box_right["height"]

    inter_x1 = max(left_x1, right_x1)
    inter_y1 = max(left_y1, right_y1)
    inter_x2 = min(left_x2, right_x2)
    inter_y2 = min(left_y2, right_y2)

    if inter_x2 <= inter_x1 or inter_y2 <= inter_y1:
        return 0.0

    intersection = (inter_x2 - inter_x1) * (inter_y2 - inter_y1)
    left_area = box_left["width"] * box_left["height"]
    right_area = box_right["width"] * box_right["height"]
    union = left_area + right_area - intersection
    if union <= 0:
        return 0.0
    return intersection / union


def is_ledger_only_rulepack(rulepack: Optional[Dict[str, Any]]) -> bool:
    if not isinstance(rulepack, dict):
        return False
    judge_dimension = str(rulepack.get("judge_dimension") or "")
    clause_text = str(rulepack.get("clause_text") or "")
    if (
        "\u4ec5\u53f0\u8d26" in judge_dimension
        or "\u53f0\u8d26\u6761\u4ef6" in judge_dimension
    ):
        return True
    triggers = rulepack.get("triggers") or []
    for trigger in triggers:
        if not isinstance(trigger, dict):
            continue
        if "\u53f0\u8d26" in str(trigger.get("visibility_tag") or ""):
            return True
    text_blob = f"{judge_dimension} {clause_text}"
    ledger_keywords = [
        "\u53f0\u8d26",
        "\u8bb0\u5f55",
        "\u68c0\u6d4b\u62a5\u544a",
        "\u8bd5\u9a8c\u9891\u6b21",
        "\u7535\u963b\u503c",
        "\u6d4b\u91cf\u6570\u636e",
        "ledger",
        "record",
        "report",
    ]
    return any(keyword in text_blob for keyword in ledger_keywords)


def merge_unique_items(
    existing: Sequence[Dict[str, Any]],
    incoming: Sequence[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    merged: List[Dict[str, Any]] = []
    seen = set()
    for item in list(existing) + list(incoming):
        if not isinstance(item, dict):
            continue
        signature = (
            str(item.get("evidence_id") or ""),
            normalize_text(item.get("content") or item.get("description") or ""),
            normalize_text(item.get("source_frame_id") or ""),
        )
        if signature in seen:
            continue
        seen.add(signature)
        merged.append(item)
    return merged


def collapse_rule_adjudications(
    rule_entries: Sequence[Dict[str, Any]],
) -> Dict[str, Dict[str, Any]]:
    collapsed: Dict[str, Dict[str, Any]] = {}
    for entry in rule_entries:
        if not isinstance(entry, dict):
            continue
        rulepack_id = normalize_rulepack_id(entry.get("rulepack_id"))
        if not rulepack_id:
            continue
        verdict = normalize_verdict(entry.get("verdict") or entry.get("judge_result"))
        current = collapsed.get(rulepack_id)
        entry_copy = dict(entry)
        entry_copy["rulepack_id"] = rulepack_id
        entry_copy["verdict"] = verdict
        entry_copy["citations"] = list(
            entry.get("citations") or entry.get("selected_citations") or []
        )
        entry_copy["evidence_pool"] = list(
            entry.get("evidence_pool") or entry.get("evidence_chain") or []
        )
        if current is None:
            collapsed[rulepack_id] = entry_copy
            continue
        current_rank = VERDICT_PRIORITY.get(current["verdict"], -1)
        incoming_rank = VERDICT_PRIORITY.get(verdict, -1)
        if incoming_rank > current_rank:
            entry_copy["citations"] = merge_unique_items(
                current.get("citations", []),
                entry_copy["citations"],
            )
            entry_copy["evidence_pool"] = merge_unique_items(
                current.get("evidence_pool", []),
                entry_copy["evidence_pool"],
            )
            collapsed[rulepack_id] = entry_copy
            continue
        current["citations"] = merge_unique_items(
            current.get("citations", []),
            entry_copy["citations"],
        )
        current["evidence_pool"] = merge_unique_items(
            current.get("evidence_pool", []),
            entry_copy["evidence_pool"],
        )
    return collapsed


def report_required_fields_complete(report: Optional[Dict[str, Any]]) -> bool:
    if not isinstance(report, dict):
        return False
    required_fields = [
        "final_result",
        "result_statistics",
        "priority_level",
        "priority_basis",
        "comprehensive_suggestion",
        "rule_adjudications",
    ]
    for field in required_fields:
        if field not in report:
            return False
    if not isinstance(report.get("result_statistics"), dict):
        return False
    required_stats = {"compliant", "non_compliant", "doubtful", "total"}
    if required_stats - set(report.get("result_statistics", {}).keys()):
        return False
    if not isinstance(report.get("rule_adjudications"), list):
        return False
    return True


def report_readable(report: Optional[Dict[str, Any]]) -> bool:
    if not report_required_fields_complete(report):
        return False
    text_fields = [
        str(report.get("final_result") or ""),
        str(report.get("priority_level") or ""),
        str(report.get("priority_basis") or ""),
        str(report.get("comprehensive_suggestion") or ""),
    ]
    if any(not value.strip() for value in text_fields):
        return False
    mojibake_markers = ["\ufffd", "\u951f"]
    if any(marker in value for value in text_fields for marker in mojibake_markers):
        return False
    return True


def build_fallback_report(
    frame_id: str,
    frame_desc: str,
    check_results: Optional[Sequence[Dict[str, Any]]] = None,
    error_message: Optional[str] = None,
) -> Dict[str, Any]:
    rule_adjudications: List[Dict[str, Any]] = []
    for result in check_results or []:
        if not isinstance(result, dict):
            continue
        verdict = normalize_verdict(result.get("judge_result") or result.get("verdict"))
        rule_adjudications.append(
            {
                "rulepack_id": normalize_rulepack_id(result.get("rulepack_id")),
                "spec_name": result.get("spec_name"),
                "spec_code": result.get("spec_code"),
                "spec_clause": result.get("spec_clause"),
                "clause_text": result.get("clause_text"),
                "judge_dimension": result.get("judge_dimension"),
                "verdict": verdict,
                "citations": list(result.get("selected_citations") or []),
                "evidence_pool": list(result.get("evidence_chain") or []),
                "gaps": list((result.get("metadata") or {}).get("gaps", [])),
                "next_actions": list(
                    (result.get("metadata") or {}).get("next_actions", [])
                ),
                "rationale": result.get("judge_basis"),
            }
        )
    stats = recompute_statistics(rule_adjudications)
    final_result = expected_final_result(rule_adjudications)
    if stats["non_compliant"] > 0:
        priority_level = "HIGH"
        priority_basis = (
            f"Fallback report detected {stats['non_compliant']} violation items."
        )
    elif stats["doubtful"] > 0:
        priority_level = "MEDIUM"
        priority_basis = (
            f"Fallback report detected {stats['doubtful']} uncertain items."
        )
    else:
        priority_level = "LOW"
        priority_basis = "Fallback report generated without completed adjudications."
    suggestion = (
        error_message
        or "Benchmark fallback report generated because the workflow did not "
        "return a complete final_report."
    )
    return {
        "final_report_id": f"REPORT_{frame_id}",
        "frame_id": frame_id,
        "frame_desc": frame_desc,
        "report_generate_time": now_iso(),
        "final_result": final_result,
        "result_statistics": stats,
        "priority_level": priority_level,
        "priority_basis": priority_basis,
        "non_compliant_list": [
            item["rulepack_id"]
            for item in rule_adjudications
            if item["verdict"] == "Violation"
        ],
        "doubtful_list": [
            item["rulepack_id"]
            for item in rule_adjudications
            if item["verdict"] == "Uncertain"
        ],
        "comprehensive_suggestion": suggestion,
        "rule_adjudications": rule_adjudications,
    }


def extract_bbox_from_citation(citation: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    if not isinstance(citation, dict):
        return None
    bbox = citation.get("bounding_box")
    if bbox:
        return bbox
    location = citation.get("location")
    if location:
        return location
    return None


def citation_search_blob(citation: Dict[str, Any]) -> str:
    if not isinstance(citation, dict):
        return ""
    parts = [
        citation.get("evidence_id"),
        citation.get("content"),
        citation.get("description"),
    ]
    location = citation.get("location") or {}
    if isinstance(location, dict):
        parts.append(location.get("label"))
    return normalize_text(" ".join(str(item or "") for item in parts))


def clamp_zero_one(value: Optional[float]) -> Optional[float]:
    if value is None:
        return None
    if value < 0:
        return 0.0
    if value > 1:
        return 1.0
    return value
