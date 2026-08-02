from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional


VALID_GOLD_VERDICTS = {"Violation", "Pass", "Uncertain"}
VALID_PAIR_STAGES = {"before", "after"}
VALID_EVIDENCE_SUFFICIENCY = {"sufficient", "insufficient"}


@dataclass
class BenchmarkHypothesis:
    hypothesis_id: str
    risk_proposition: str
    candidate_rulepack_ids: List[str]
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class GoldRuleAdjudication:
    rulepack_id: str
    gold_verdict: str
    should_trigger_uncertain: bool
    rule_type: Optional[str] = None
    is_ledger_rule: Optional[bool] = None
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class GoldEvidencePoint:
    evidence_point_id: str
    rulepack_id: str
    match_keys: List[str]
    bbox: Optional[Dict[str, Any]] = None
    frame_id: Optional[str] = None
    importance: str = "supporting"
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class BenchmarkSample:
    sample_id: str
    split: str
    image_path: str
    query: str
    slice_tags: List[str] = field(default_factory=list)
    pair_id: Optional[str] = None
    pair_stage: Optional[str] = None
    evidence_sufficiency: Optional[str] = None
    benchmark_hypotheses: List[BenchmarkHypothesis] = field(default_factory=list)
    gold_rule_adjudications: List[GoldRuleAdjudication] = field(default_factory=list)
    gold_evidence_points: List[GoldEvidencePoint] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)

    @property
    def strict_scope_enabled(self) -> bool:
        return bool(self.benchmark_hypotheses)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "sample_id": self.sample_id,
            "split": self.split,
            "image_path": self.image_path,
            "query": self.query,
            "slice_tags": list(self.slice_tags),
            "pair_id": self.pair_id,
            "pair_stage": self.pair_stage,
            "evidence_sufficiency": self.evidence_sufficiency,
            "benchmark_hypotheses": [item.to_dict() for item in self.benchmark_hypotheses],
            "gold_rule_adjudications": [
                item.to_dict() for item in self.gold_rule_adjudications
            ],
            "gold_evidence_points": [item.to_dict() for item in self.gold_evidence_points],
            "metadata": dict(self.metadata),
        }


@dataclass
class PredictionRecord:
    sample_id: str
    split: str
    slice_tags: List[str]
    pair_id: Optional[str]
    pair_stage: Optional[str]
    evidence_sufficiency: Optional[str]
    execution_status: str
    latency_ms: float
    error_stage: Optional[str] = None
    error_message: Optional[str] = None
    used_benchmark_hypotheses: bool = False
    fallback_used: bool = False
    final_report: Optional[Dict[str, Any]] = None
    check_results: List[Dict[str, Any]] = field(default_factory=list)
    auto_hypotheses: List[Dict[str, Any]] = field(default_factory=list)
    trigger_hits: List[Dict[str, Any]] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class BenchmarkRunConfig:
    benchmark_name: str = "SafeChecker-Bench v2"
    strict_scope: bool = True
    user_id: str = "benchmark"
    user_name: str = "benchmark"
    session_id: str = "benchmark_session"
    max_iterations: Optional[int] = None
    model_version: Optional[str] = None
    rulepack_version: Optional[str] = None
    prompt_version: Optional[str] = None
    workflow_commit: Optional[str] = None
    latency_p95_sla_ms: int = 8000
    source_dataset_path: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class BenchmarkArtifacts:
    metrics_overall: Dict[str, Any]
    metrics_by_slice: Dict[str, Any]
    confusion_matrix_rows: List[Dict[str, Any]]
    critical_failures_markdown: str
    run_metadata: Dict[str, Any]
    regression_pairs_rows: List[Dict[str, Any]]
    scope_drift_report_markdown: str
    dual_risk_summary: Dict[str, Any]
    new_violation_non_ledger_rows: List[Dict[str, Any]]
    new_uncertain_non_ledger_rows: List[Dict[str, Any]]


@dataclass
class BenchmarkRunResult:
    run_dir: str
    dataset_path: str
    records: List[PredictionRecord]
    artifacts: BenchmarkArtifacts

