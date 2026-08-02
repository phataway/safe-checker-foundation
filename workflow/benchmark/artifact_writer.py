from __future__ import annotations

import csv
import json
import os
from typing import Any, Dict, Iterable, List, Sequence

from workflow.benchmark.benchmark_types import BenchmarkArtifacts, PredictionRecord
from workflow.benchmark.utils import ensure_directory


class BenchmarkArtifactWriter:
    def write(
        self,
        run_dir: str,
        artifacts: BenchmarkArtifacts,
        records: Sequence[PredictionRecord],
    ) -> None:
        ensure_directory(run_dir)
        self._write_json(os.path.join(run_dir, "metrics_overall.json"), artifacts.metrics_overall)
        self._write_json(os.path.join(run_dir, "metrics_by_slice.json"), artifacts.metrics_by_slice)
        self._write_csv(
            os.path.join(run_dir, "confusion_matrix.csv"),
            artifacts.confusion_matrix_rows,
            ["true_label", "predicted_label", "count"],
        )
        self._write_markdown(
            os.path.join(run_dir, "critical_failures.md"),
            artifacts.critical_failures_markdown,
        )
        self._write_json(os.path.join(run_dir, "run_metadata.json"), artifacts.run_metadata)
        self._write_csv(
            os.path.join(run_dir, "regression_pairs.csv"),
            artifacts.regression_pairs_rows,
            [
                "pair_id",
                "before_sample_id",
                "after_sample_id",
                "risk_all_before",
                "risk_all_after",
                "risk_wo_ledger_before",
                "risk_wo_ledger_after",
                "delta_risk_all",
                "delta_risk_wo_ledger",
                "rmr_pass",
                "rmr_wo_ledger_pass",
                "rrr_pass",
                "rule_set_churn",
                "ledger_dominant_regression",
                "new_violation_non_ledger_count",
                "new_uncertain_non_ledger_count",
            ],
        )
        self._write_markdown(
            os.path.join(run_dir, "scope_drift_report.md"),
            artifacts.scope_drift_report_markdown,
        )
        self._write_json(
            os.path.join(run_dir, "dual_risk_summary.json"),
            artifacts.dual_risk_summary,
        )
        self._write_csv(
            os.path.join(run_dir, "new_violation_non_ledger.csv"),
            artifacts.new_violation_non_ledger_rows,
            ["pair_id", "sample_id", "rulepack_id", "before_verdict", "after_verdict"],
        )
        self._write_csv(
            os.path.join(run_dir, "new_uncertain_non_ledger.csv"),
            artifacts.new_uncertain_non_ledger_rows,
            ["pair_id", "sample_id", "rulepack_id", "before_verdict", "after_verdict"],
        )
        self._write_jsonl(
            os.path.join(run_dir, "predictions.jsonl"),
            [record.to_dict() for record in records],
        )

    @staticmethod
    def _write_json(path: str, payload: Dict[str, Any]) -> None:
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2)

    @staticmethod
    def _write_markdown(path: str, content: str) -> None:
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content or "")

    @staticmethod
    def _write_jsonl(path: str, rows: Iterable[Dict[str, Any]]) -> None:
        with open(path, "w", encoding="utf-8") as handle:
            for row in rows:
                handle.write(json.dumps(row, ensure_ascii=False))
                handle.write("\n")

    @staticmethod
    def _write_csv(path: str, rows: Sequence[Dict[str, Any]], fieldnames: List[str]) -> None:
        header = list(fieldnames)
        for row in rows:
            for key in row.keys():
                if key not in header:
                    header.append(key)
        with open(path, "w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=header)
            writer.writeheader()
            for row in rows:
                writer.writerow(row)
