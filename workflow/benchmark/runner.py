from __future__ import annotations
import logging

import os
import subprocess
import time
from dataclasses import replace
from typing import Any, Callable, Dict, List, Optional

from RulePack.rulepack_manager import get_rulepack_manager
from config import settings
from models.chat_state import ChatState
from orm.Hypothesis import Hypothesis
from workflow.benchmark.artifact_writer import BenchmarkArtifactWriter
from workflow.benchmark.benchmark_types import (
    BenchmarkRunConfig,
    BenchmarkRunResult,
    BenchmarkSample,
    PredictionRecord,
)
from workflow.benchmark.dataset_loader import BenchmarkDatasetLoader
from workflow.benchmark.evaluator import BenchmarkEvaluator
from workflow.benchmark.utils import (
    build_fallback_report,
    ensure_directory,
    normalize_rulepack_id,
    report_readable,
    report_required_fields_complete,
)
from workflow.workflow_nodes.check_rulepack_node import check_rulepack_node
from workflow.workflow_nodes.ensemble_query_node import ensemble_query_node
from workflow.workflow_nodes.evidence_collection_node import evidence_collection_node
from workflow.workflow_nodes.output_judgeresult_node import output_judgeresult_node
from workflow.workflow_nodes.planning_node import planning_node
from workflow.workflow_nodes.predict_hypothesis_node import predict_hypothesis_node
from workflow.workflow_nodes.triggers_match_node import triggers_match_node


class _BenchmarkExecutionError(RuntimeError):
    def __init__(self, stage: str, message: str) -> None:
        super().__init__(message)
        self.stage = stage


logger = logging.getLogger(__name__)


class BenchmarkRunner:
    def __init__(
        self,
        dataset_loader: Optional[BenchmarkDatasetLoader] = None,
        evaluator: Optional[BenchmarkEvaluator] = None,
    ) -> None:
        self.dataset_loader = dataset_loader or BenchmarkDatasetLoader()
        self.evaluator = evaluator or BenchmarkEvaluator()
        self.rulepack_manager = get_rulepack_manager()
        self.artifact_writer = BenchmarkArtifactWriter()

    def run(
        self,
        dataset_path: str,
        output_dir: str,
        run_config: BenchmarkRunConfig,
    ) -> BenchmarkRunResult:
        resolved_run_config = self._resolve_run_config(
            replace(run_config, source_dataset_path=os.path.abspath(dataset_path))
        )
        dataset = self.dataset_loader.load(dataset_path)
        run_dir = ensure_directory(os.path.abspath(output_dir))
        records = [
            self._run_single_sample(sample=sample, run_config=resolved_run_config)
            for sample in dataset
        ]
        artifacts = self.evaluator.evaluate(records, dataset, resolved_run_config)
        artifacts.run_metadata["run_dir"] = run_dir
        self.artifact_writer.write(run_dir, artifacts, records)
        return BenchmarkRunResult(
            run_dir=run_dir,
            dataset_path=os.path.abspath(dataset_path),
            records=records,
            artifacts=artifacts,
        )

    def _run_single_sample(
        self,
        sample: BenchmarkSample,
        run_config: BenchmarkRunConfig,
    ) -> PredictionRecord:
        start_time = time.perf_counter()
        state = ChatState(
            user_id=run_config.user_id,
            user_name=run_config.user_name,
            session_id=run_config.session_id,
            frame_image_path=sample.image_path,
            frame_id=sample.sample_id,
            frame_description=str(sample.metadata.get("frame_description") or ""),
            query=sample.query,
        )
        if run_config.max_iterations is not None:
            state.max_iterations = run_config.max_iterations

        error_stage: Optional[str] = None
        error_message: Optional[str] = None
        used_benchmark_hypotheses = bool(
            run_config.strict_scope and sample.strict_scope_enabled
        )
        auto_hypotheses: List[Dict[str, Any]] = []
        trigger_hits: List[Dict[str, Any]] = []
        rulepack_catalog: Dict[str, Dict[str, Any]] = {}

        try:
            state = self._run_node("l0_input", ensemble_query_node, state)
            state = self._run_node("l1_trigger", triggers_match_node, state)
            trigger_hits = [item.to_dict() for item in state.trigger_hits]
            state = self._run_node("l2_hypothesis", predict_hypothesis_node, state)
            auto_hypotheses = [item.to_dict() for item in state.hypotheses]
            if used_benchmark_hypotheses:
                rulepack_catalog = self._apply_strict_scope_override(state, sample)
            state = self._execute_l3_l5_loop(state)
            if used_benchmark_hypotheses:
                state.check_results = self._ensure_strict_scope_results(
                    state.check_results,
                    sample,
                    rulepack_catalog,
                )
            state = self._run_node("l6_output", output_judgeresult_node, state)
        except _BenchmarkExecutionError as exc:
            error_stage = exc.stage
            error_message = str(exc)
        except Exception as exc:  # pragma: no cover - defensive fallback
            error_stage = error_stage or "unknown"
            error_message = str(exc)

        latency_ms = (time.perf_counter() - start_time) * 1000
        final_report = getattr(state, "final_report", None)
        check_results = list(getattr(state, "check_results", []) or [])
        if state.error and not error_message:
            error_stage = error_stage or "workflow"
            error_message = state.error

        full_success = (
            error_message is None
            and report_required_fields_complete(final_report)
            and report_readable(final_report)
        )
        fallback_used = False
        execution_status = "full_success" if full_success else "fallback_success"

        if not full_success:
            fallback_used = True
            frame_desc = str(sample.metadata.get("frame_description") or "")
            final_report = build_fallback_report(
                frame_id=sample.sample_id,
                frame_desc=frame_desc,
                check_results=check_results,
                error_message=error_message,
            )
            if not report_required_fields_complete(final_report):
                execution_status = "failed"

        metadata = {
            "rulepack_catalog": rulepack_catalog,
            "strict_scope_enabled": used_benchmark_hypotheses,
        }
        return PredictionRecord(
            sample_id=sample.sample_id,
            split=sample.split,
            slice_tags=list(sample.slice_tags),
            pair_id=sample.pair_id,
            pair_stage=sample.pair_stage,
            evidence_sufficiency=sample.evidence_sufficiency,
            execution_status=execution_status,
            latency_ms=latency_ms,
            error_stage=error_stage,
            error_message=error_message,
            used_benchmark_hypotheses=used_benchmark_hypotheses,
            fallback_used=fallback_used,
            final_report=final_report,
            check_results=check_results,
            auto_hypotheses=auto_hypotheses,
            trigger_hits=trigger_hits,
            metadata=metadata,
        )

    def _run_node(
        self,
        stage: str,
        node: Callable[[ChatState], Any],
        state: ChatState,
    ) -> ChatState:
        try:
            result = node(state)
        except Exception as exc:  # pragma: no cover
            raise _BenchmarkExecutionError(stage, str(exc)) from exc
        state = self._merge_state(state, result)
        if state.error:
            raise _BenchmarkExecutionError(stage, state.error)
        return state

    @staticmethod
    def _merge_state(state: ChatState, result: Any) -> ChatState:
        if isinstance(result, ChatState):
            return result
        if isinstance(result, dict):
            for key, value in result.items():
                setattr(state, key, value)
        return state

    def _execute_l3_l5_loop(self, state: ChatState) -> ChatState:
        state = self._run_node("l3_planning", planning_node, state)
        while True:
            while state.pending_tasks:
                state = self._run_node("l4_evidence", evidence_collection_node, state)
                state = self._run_node("l3_planning", planning_node, state)
            state = self._run_node("l5_execute_judge", check_rulepack_node, state)
            if not state.pending_tasks:
                return state

    def _apply_strict_scope_override(
        self,
        state: ChatState,
        sample: BenchmarkSample,
    ) -> Dict[str, Dict[str, Any]]:
        hypotheses: List[Hypothesis] = []
        rulepack_catalog: Dict[str, Dict[str, Any]] = {}
        for benchmark_hypothesis in sample.benchmark_hypotheses:
            rulepacks: List[Dict[str, Any]] = []
            for rulepack_id in benchmark_hypothesis.candidate_rulepack_ids:
                rulepack = self.rulepack_manager.get_rulepack_by_id(rulepack_id)
                if rulepack is None:
                    raise _BenchmarkExecutionError(
                        "strict_scope_override",
                        f"Missing rulepack during strict scope override: {rulepack_id}",
                    )
                rulepack_dict = rulepack.to_dict()
                rulepacks.append(rulepack_dict)
                rulepack_catalog[normalize_rulepack_id(rulepack_id)] = rulepack_dict
            hypotheses.append(
                Hypothesis(
                    hypothesis_id=benchmark_hypothesis.hypothesis_id,
                    risk_proposition=benchmark_hypothesis.risk_proposition,
                    rulepack_ids=list(benchmark_hypothesis.candidate_rulepack_ids),
                    rulepacks=rulepacks,
                    risk_level="MEDIUM",
                    description=str(
                        benchmark_hypothesis.metadata.get("description")
                        or benchmark_hypothesis.risk_proposition
                    ),
                    related_triggers=[],
                )
            )
        state.metadata["benchmark_auto_hypotheses"] = [
            item.to_dict() for item in state.hypotheses
        ]
        state.metadata["benchmark_hypotheses"] = [
            item.to_dict() for item in sample.benchmark_hypotheses
        ]
        state.hypotheses = hypotheses
        return rulepack_catalog

    def _ensure_strict_scope_results(
        self,
        check_results: List[Dict[str, Any]],
        sample: BenchmarkSample,
        rulepack_catalog: Dict[str, Dict[str, Any]],
    ) -> List[Dict[str, Any]]:
        ordered_rulepack_ids: List[str] = []
        for benchmark_hypothesis in sample.benchmark_hypotheses:
            ordered_rulepack_ids.extend(benchmark_hypothesis.candidate_rulepack_ids)

        filtered_map: Dict[str, Dict[str, Any]] = {}
        for result in check_results:
            if not isinstance(result, dict):
                continue
            rulepack_id = normalize_rulepack_id(result.get("rulepack_id"))
            if rulepack_id not in ordered_rulepack_ids:
                continue
            filtered_map[rulepack_id] = result

        normalized_results: List[Dict[str, Any]] = []
        for rulepack_id in ordered_rulepack_ids:
            existing = filtered_map.get(rulepack_id)
            if existing is not None:
                normalized_results.append(existing)
                continue
            rulepack = rulepack_catalog.get(rulepack_id, {})
            normalized_results.append(
                {
                    "result_id": f"BENCHMARK-PLACEHOLDER-{sample.sample_id}-{rulepack_id}",
                    "rulepack_id": rulepack_id,
                    "hypothesis_id": "BENCHMARK_PLACEHOLDER",
                    "spec_code": rulepack.get("spec_code"),
                    "spec_name": rulepack.get("spec_name"),
                    "spec_clause": rulepack.get("spec_clause"),
                    "clause_text": rulepack.get("clause_text"),
                    "judge_dimension": rulepack.get("judge_dimension"),
                    "judge_result": "DOUBTFUL",
                    "judge_basis": "Benchmark strict-scope placeholder: candidate rulepack was not returned by L5.",
                    "judge_confidence": 0.0,
                    "selected_citations": [],
                    "evidence_chain": [],
                    "metadata": {
                        "benchmark_placeholder": True,
                        "raw_citations": [],
                        "gaps": [
                            "L5 did not produce a result for a candidate rulepack."
                        ],
                        "next_actions": [],
                        "rationale_chain": [],
                        "verifier_status": {},
                    },
                    "judge_time": None,
                }
            )
        return normalized_results

    def _resolve_run_config(self, run_config: BenchmarkRunConfig) -> BenchmarkRunConfig:
        model_version = run_config.model_version or getattr(
            settings, "DASHSCOPE_VLM_MODEL", None
        )
        prompt_version = run_config.prompt_version or "safe_checker_prompt_unversioned"
        rulepack_version = (
            run_config.rulepack_version or self._resolve_rulepack_version()
        )
        workflow_commit = run_config.workflow_commit or self._resolve_workflow_commit()
        return replace(
            run_config,
            model_version=model_version,
            prompt_version=prompt_version,
            rulepack_version=rulepack_version,
            workflow_commit=workflow_commit,
        )

    @staticmethod
    def _resolve_rulepack_version() -> Optional[str]:
        sqlite_path = os.path.abspath(
            os.path.join(
                os.path.dirname(__file__),
                "..",
                "..",
                "RulePack",
                "rulepack.sqlite3",
            )
        )
        if not os.path.exists(sqlite_path):
            return None
        modified_at = int(os.path.getmtime(sqlite_path))
        return f"rulepack.sqlite3@{modified_at}"

    @staticmethod
    def _resolve_workflow_commit() -> Optional[str]:
        repo_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
        try:
            output = subprocess.check_output(
                ["git", "-C", repo_root, "rev-parse", "HEAD"],
                stderr=subprocess.DEVNULL,
                text=True,
            )
            commit = output.strip()
            return commit or None
        except Exception:
            return None
