from __future__ import annotations

import json
import os
from typing import Any, Dict, List

from RulePack.rulepack_manager import get_rulepack_manager
from workflow.benchmark.benchmark_types import (
    BenchmarkHypothesis,
    BenchmarkSample,
    GoldEvidencePoint,
    GoldRuleAdjudication,
    VALID_EVIDENCE_SUFFICIENCY,
    VALID_GOLD_VERDICTS,
    VALID_PAIR_STAGES,
)
from workflow.benchmark.utils import normalize_rulepack_id


class BenchmarkDatasetLoader:
    def __init__(self) -> None:
        self.rulepack_manager = get_rulepack_manager()

    def load(self, path: str) -> List[BenchmarkSample]:
        dataset_path = os.path.abspath(path)
        dataset_dir = os.path.dirname(dataset_path)
        samples: List[BenchmarkSample] = []
        seen_sample_ids = set()

        with open(dataset_path, "r", encoding="utf-8") as handle:
            for line_number, raw_line in enumerate(handle, start=1):
                line = raw_line.strip()
                if not line:
                    continue
                payload = json.loads(line)
                sample = self._parse_sample(payload, dataset_dir, line_number)
                if sample.sample_id in seen_sample_ids:
                    raise ValueError(f"Duplicate sample_id at line {line_number}: {sample.sample_id}")
                seen_sample_ids.add(sample.sample_id)
                samples.append(sample)
        return samples

    def _parse_sample(self, payload: Dict[str, Any], dataset_dir: str, line_number: int) -> BenchmarkSample:
        required_fields = ["sample_id", "split", "image_path", "query", "gold_rule_adjudications"]
        missing = [field for field in required_fields if field not in payload]
        if missing:
            raise ValueError(f"Line {line_number} missing required fields: {missing}")

        image_path = payload["image_path"]
        if not os.path.isabs(image_path):
            image_path = os.path.abspath(os.path.join(dataset_dir, image_path))
        if not os.path.exists(image_path):
            raise ValueError(f"Line {line_number} references missing image_path: {image_path}")

        pair_stage = payload.get("pair_stage")
        if pair_stage is not None and pair_stage not in VALID_PAIR_STAGES:
            raise ValueError(f"Line {line_number} has invalid pair_stage: {pair_stage}")

        evidence_sufficiency = payload.get("evidence_sufficiency")
        if (
            evidence_sufficiency is not None
            and evidence_sufficiency not in VALID_EVIDENCE_SUFFICIENCY
        ):
            raise ValueError(
                f"Line {line_number} has invalid evidence_sufficiency: {evidence_sufficiency}"
            )

        benchmark_hypotheses = self._parse_benchmark_hypotheses(
            payload.get("benchmark_hypotheses") or [],
            line_number=line_number,
        )
        gold_rule_adjudications = self._parse_gold_rule_adjudications(
            payload.get("gold_rule_adjudications") or [],
            line_number=line_number,
        )
        gold_evidence_points = self._parse_gold_evidence_points(
            payload.get("gold_evidence_points") or [],
            sample_id=str(payload["sample_id"]),
            line_number=line_number,
        )

        consumed_fields = {
            "sample_id",
            "split",
            "image_path",
            "query",
            "slice_tags",
            "pair_id",
            "pair_stage",
            "evidence_sufficiency",
            "benchmark_hypotheses",
            "gold_rule_adjudications",
            "gold_evidence_points",
        }
        metadata = {
            key: value for key, value in payload.items() if key not in consumed_fields
        }

        return BenchmarkSample(
            sample_id=str(payload["sample_id"]),
            split=str(payload["split"]),
            image_path=image_path,
            query=str(payload["query"]),
            slice_tags=self._coerce_string_list(payload.get("slice_tags")),
            pair_id=self._coerce_optional_string(payload.get("pair_id")),
            pair_stage=pair_stage,
            evidence_sufficiency=evidence_sufficiency,
            benchmark_hypotheses=benchmark_hypotheses,
            gold_rule_adjudications=gold_rule_adjudications,
            gold_evidence_points=gold_evidence_points,
            metadata=metadata,
        )

    def _parse_benchmark_hypotheses(
        self,
        payload: List[Dict[str, Any]],
        line_number: int,
    ) -> List[BenchmarkHypothesis]:
        hypotheses: List[BenchmarkHypothesis] = []
        seen_hypothesis_ids = set()
        seen_rulepack_ids = set()
        for index, item in enumerate(payload):
            if not isinstance(item, dict):
                raise ValueError(f"Line {line_number} benchmark_hypotheses[{index}] must be an object")
            hypothesis_id = str(item.get("hypothesis_id") or "").strip()
            risk_proposition = str(item.get("risk_proposition") or "").strip()
            candidate_rulepack_ids = [
                normalize_rulepack_id(rulepack_id)
                for rulepack_id in self._coerce_string_list(item.get("candidate_rulepack_ids"))
            ]
            if not hypothesis_id or not risk_proposition or not candidate_rulepack_ids:
                raise ValueError(
                    f"Line {line_number} benchmark_hypotheses[{index}] requires hypothesis_id, risk_proposition and candidate_rulepack_ids"
                )
            if hypothesis_id in seen_hypothesis_ids:
                raise ValueError(
                    f"Line {line_number} benchmark_hypotheses duplicate hypothesis_id: {hypothesis_id}"
                )
            seen_hypothesis_ids.add(hypothesis_id)
            for rulepack_id in candidate_rulepack_ids:
                if rulepack_id in seen_rulepack_ids:
                    raise ValueError(
                        f"Line {line_number} benchmark_hypotheses reuses candidate rulepack_id: {rulepack_id}"
                    )
                seen_rulepack_ids.add(rulepack_id)
                if self.rulepack_manager.get_rulepack_by_id(rulepack_id) is None:
                    raise ValueError(
                        f"Line {line_number} benchmark_hypotheses references missing rulepack_id: {rulepack_id}"
                    )
            metadata = {
                key: value
                for key, value in item.items()
                if key not in {"hypothesis_id", "risk_proposition", "candidate_rulepack_ids"}
            }
            hypotheses.append(
                BenchmarkHypothesis(
                    hypothesis_id=hypothesis_id,
                    risk_proposition=risk_proposition,
                    candidate_rulepack_ids=candidate_rulepack_ids,
                    metadata=metadata,
                )
            )
        return hypotheses

    def _parse_gold_rule_adjudications(
        self,
        payload: List[Dict[str, Any]],
        line_number: int,
    ) -> List[GoldRuleAdjudication]:
        if not payload:
            raise ValueError(f"Line {line_number} requires at least one gold_rule_adjudication")
        adjudications: List[GoldRuleAdjudication] = []
        seen_rulepack_ids = set()
        for index, item in enumerate(payload):
            if not isinstance(item, dict):
                raise ValueError(f"Line {line_number} gold_rule_adjudications[{index}] must be an object")
            rulepack_id = normalize_rulepack_id(item.get("rulepack_id"))
            gold_verdict = str(item.get("gold_verdict") or "").strip()
            if gold_verdict not in VALID_GOLD_VERDICTS:
                raise ValueError(
                    f"Line {line_number} gold_rule_adjudications[{index}] has invalid gold_verdict: {gold_verdict}"
                )
            if not rulepack_id:
                raise ValueError(
                    f"Line {line_number} gold_rule_adjudications[{index}] requires rulepack_id"
                )
            if rulepack_id in seen_rulepack_ids:
                raise ValueError(
                    f"Line {line_number} gold_rule_adjudications duplicate rulepack_id: {rulepack_id}"
                )
            seen_rulepack_ids.add(rulepack_id)
            should_trigger_uncertain = bool(item.get("should_trigger_uncertain", False))
            metadata = {
                key: value
                for key, value in item.items()
                if key
                not in {
                    "rulepack_id",
                    "gold_verdict",
                    "should_trigger_uncertain",
                    "rule_type",
                    "is_ledger_rule",
                }
            }
            adjudications.append(
                GoldRuleAdjudication(
                    rulepack_id=rulepack_id,
                    gold_verdict=gold_verdict,
                    should_trigger_uncertain=should_trigger_uncertain,
                    rule_type=self._coerce_optional_string(item.get("rule_type")),
                    is_ledger_rule=item.get("is_ledger_rule"),
                    metadata=metadata,
                )
            )
        return adjudications

    def _parse_gold_evidence_points(
        self,
        payload: List[Dict[str, Any]],
        sample_id: str,
        line_number: int,
    ) -> List[GoldEvidencePoint]:
        points: List[GoldEvidencePoint] = []
        for index, item in enumerate(payload):
            if not isinstance(item, dict):
                raise ValueError(f"Line {line_number} gold_evidence_points[{index}] must be an object")
            rulepack_id = normalize_rulepack_id(item.get("rulepack_id"))
            match_keys = self._coerce_string_list(item.get("match_keys"))
            if not rulepack_id:
                raise ValueError(
                    f"Line {line_number} gold_evidence_points[{index}] requires rulepack_id"
                )
            if not match_keys and not item.get("bbox"):
                raise ValueError(
                    f"Line {line_number} gold_evidence_points[{index}] requires match_keys or bbox"
                )
            metadata = {
                key: value
                for key, value in item.items()
                if key not in {"rulepack_id", "match_keys", "bbox", "frame_id", "importance"}
            }
            points.append(
                GoldEvidencePoint(
                    evidence_point_id=f"{sample_id}:{rulepack_id}:{index}",
                    rulepack_id=rulepack_id,
                    match_keys=match_keys,
                    bbox=item.get("bbox"),
                    frame_id=self._coerce_optional_string(item.get("frame_id")),
                    importance=str(item.get("importance") or "supporting"),
                    metadata=metadata,
                )
            )
        return points

    @staticmethod
    def _coerce_string_list(value: Any) -> List[str]:
        if value is None:
            return []
        if isinstance(value, list):
            return [str(item).strip() for item in value if str(item).strip()]
        coerced = str(value).strip()
        return [coerced] if coerced else []

    @staticmethod
    def _coerce_optional_string(value: Any) -> Any:
        if value is None:
            return None
        coerced = str(value).strip()
        return coerced or None
