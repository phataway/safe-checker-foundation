from __future__ import annotations

from collections import defaultdict
from typing import Any, Dict, List, Optional, Sequence, Tuple

from workflow.benchmark.benchmark_types import (
    BenchmarkArtifacts,
    BenchmarkRunConfig,
    BenchmarkSample,
    GoldEvidencePoint,
    GoldRuleAdjudication,
    PredictionRecord,
)
from workflow.benchmark.utils import (
    bbox_iou,
    citation_search_blob,
    clamp_zero_one,
    collapse_rule_adjudications,
    expected_final_result,
    extract_bbox_from_citation,
    is_ledger_only_rulepack,
    jaccard_similarity,
    mean,
    normalize_final_result,
    normalize_rulepack_id,
    normalize_text,
    normalize_verdict,
    now_iso,
    pearson_correlation,
    percentile,
    recompute_statistics,
    report_readable,
    report_required_fields_complete,
    safe_divide,
)


class BenchmarkEvaluator:
    LABELS = ["Violation", "Pass", "Uncertain"]

    def evaluate(
        self,
        records: Sequence[PredictionRecord],
        dataset: Sequence[BenchmarkSample],
        run_config: BenchmarkRunConfig,
    ) -> BenchmarkArtifacts:
        sample_map = {sample.sample_id: sample for sample in dataset}
        sample_views = [
            self._build_sample_view(record, sample_map[record.sample_id])
            for record in records
        ]

        b1 = self._evaluate_b1(sample_views)
        b2 = self._evaluate_b2(sample_views)
        pair_metrics = self._evaluate_pairs(sample_views)
        b3 = self._evaluate_b3(sample_views, pair_metrics)
        b4 = self._evaluate_b4(sample_views)
        b5 = self._evaluate_b5(records, run_config)
        metrics_overall = self._assemble_metrics_overall(
            b1=b1,
            b2=b2,
            b3=b3,
            b4=b4,
            b5=b5,
            sample_views=sample_views,
            run_config=run_config,
        )
        critical_failures = self._build_critical_failures_markdown(
            metrics_overall=metrics_overall,
            b1=b1,
            b3=b3,
            b5=b5,
            pair_metrics=pair_metrics,
        )
        run_metadata = self._build_run_metadata(records, dataset, run_config)
        scope_drift_report = self._build_scope_drift_report(pair_metrics)

        return BenchmarkArtifacts(
            metrics_overall=metrics_overall,
            metrics_by_slice=b4["metrics_by_slice"],
            confusion_matrix_rows=b1["confusion_matrix_rows"],
            critical_failures_markdown=critical_failures,
            run_metadata=run_metadata,
            regression_pairs_rows=pair_metrics["rows"],
            scope_drift_report_markdown=scope_drift_report,
            dual_risk_summary=pair_metrics["dual_risk_summary"],
            new_violation_non_ledger_rows=pair_metrics["new_violation_non_ledger_rows"],
            new_uncertain_non_ledger_rows=pair_metrics["new_uncertain_non_ledger_rows"],
        )

    def _build_sample_view(
        self,
        record: PredictionRecord,
        sample: BenchmarkSample,
    ) -> Dict[str, Any]:
        report = record.final_report or {}
        raw_rule_entries = list(report.get("rule_adjudications") or [])
        collapsed_predictions = collapse_rule_adjudications(raw_rule_entries)
        gold_rule_map = {
            normalize_rulepack_id(item.rulepack_id): item
            for item in sample.gold_rule_adjudications
        }
        gold_evidence_by_rule: Dict[str, List[GoldEvidencePoint]] = defaultdict(list)
        for point in sample.gold_evidence_points:
            gold_evidence_by_rule[normalize_rulepack_id(point.rulepack_id)].append(point)
        return {
            "sample": sample,
            "record": record,
            "report": report,
            "raw_rule_entries": raw_rule_entries,
            "collapsed_predictions": collapsed_predictions,
            "gold_rule_map": gold_rule_map,
            "gold_evidence_by_rule": gold_evidence_by_rule,
        }

    def _evaluate_b1(self, sample_views: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
        confusion = {
            true_label: {pred_label: 0 for pred_label in self.LABELS}
            for true_label in self.LABELS
        }
        violation_misses: List[Dict[str, Any]] = []
        total_pairs = 0

        for sample_view in sample_views:
            sample = sample_view["sample"]
            predictions = sample_view["collapsed_predictions"]
            for gold in sample.gold_rule_adjudications:
                rulepack_id = normalize_rulepack_id(gold.rulepack_id)
                predicted_entry = predictions.get(rulepack_id, {"verdict": "Uncertain"})
                predicted_verdict = normalize_verdict(predicted_entry.get("verdict"))
                confusion[gold.gold_verdict][predicted_verdict] += 1
                total_pairs += 1
                if gold.gold_verdict == "Violation" and predicted_verdict != "Violation":
                    violation_misses.append(
                        {
                            "sample_id": sample.sample_id,
                            "rulepack_id": rulepack_id,
                            "gold_verdict": gold.gold_verdict,
                            "predicted_verdict": predicted_verdict,
                        }
                    )

        per_class: Dict[str, Dict[str, Optional[float]]] = {}
        for label in self.LABELS:
            true_positive = confusion[label][label]
            false_positive = sum(
                confusion[other][label] for other in self.LABELS if other != label
            )
            false_negative = sum(
                confusion[label][other] for other in self.LABELS if other != label
            )
            precision = safe_divide(true_positive, true_positive + false_positive)
            recall = safe_divide(true_positive, true_positive + false_negative)
            if precision is None or recall is None or precision + recall == 0:
                f1 = None
            else:
                f1 = 2 * precision * recall / (precision + recall)
            per_class[label] = {
                "precision": precision,
                "recall": recall,
                "f1": f1,
                "support": sum(confusion[label].values()),
            }

        macro_f1 = mean(item["f1"] for item in per_class.values())
        balanced_accuracy = mean(item["recall"] for item in per_class.values())
        violation_recall = per_class["Violation"]["recall"]
        confusion_matrix_rows = []
        for true_label in self.LABELS:
            for predicted_label in self.LABELS:
                confusion_matrix_rows.append(
                    {
                        "true_label": true_label,
                        "predicted_label": predicted_label,
                        "count": confusion[true_label][predicted_label],
                    }
                )

        return {
            "macro_f1": macro_f1,
            "balanced_accuracy": balanced_accuracy,
            "violation_recall": violation_recall,
            "per_class": per_class,
            "confusion_matrix_rows": confusion_matrix_rows,
            "support": total_pairs,
            "violation_misses": violation_misses,
        }

    def _evaluate_b2(self, sample_views: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
        citation_coverage_denominator = 0
        citation_coverage_numerator = 0
        total_predicted_citations = 0
        total_gold_points = 0
        total_matched_predicted_citations = 0
        total_matched_gold_points = 0
        total_high_value_citations = 0
        redundancy_values: List[float] = []
        map_values: List[float] = []

        for sample_view in sample_views:
            sample = sample_view["sample"]
            predictions = sample_view["collapsed_predictions"]
            gold_evidence_by_rule = sample_view["gold_evidence_by_rule"]
            for gold in sample.gold_rule_adjudications:
                rulepack_id = normalize_rulepack_id(gold.rulepack_id)
                predicted_entry = predictions.get(rulepack_id, {})
                citations = list(predicted_entry.get("citations") or [])
                citation_coverage_denominator += 1
                if any(self._citation_is_valid(citation) for citation in citations):
                    citation_coverage_numerator += 1

                gold_points = list(gold_evidence_by_rule.get(rulepack_id, []))
                if not gold_points:
                    continue

                total_predicted_citations += len(citations)
                total_gold_points += len(gold_points)
                (
                    matched_predicted,
                    matched_gold_ids,
                    high_value_hits,
                    redundancy,
                    bbox_ap,
                ) = self._match_citations(citations=citations, gold_points=gold_points)
                total_matched_predicted_citations += matched_predicted
                total_matched_gold_points += len(matched_gold_ids)
                total_high_value_citations += high_value_hits
                if redundancy is not None:
                    redundancy_values.append(redundancy)
                if bbox_ap is not None:
                    map_values.append(bbox_ap)

        return {
            "citation_coverage": safe_divide(
                citation_coverage_numerator,
                citation_coverage_denominator,
            ),
            "evidence_precision": safe_divide(
                total_matched_predicted_citations,
                total_predicted_citations,
            ),
            "evidence_recall": safe_divide(total_matched_gold_points, total_gold_points),
            "map_at_0_5": mean(map_values),
            "high_value_citation_rate": safe_divide(
                total_high_value_citations,
                total_predicted_citations,
            ),
            "citation_redundancy_index": mean(redundancy_values),
            "counts": {
                "rules_requiring_citation": citation_coverage_denominator,
                "predicted_citations": total_predicted_citations,
                "gold_evidence_points": total_gold_points,
            },
        }

    def _match_citations(
        self,
        citations: Sequence[Dict[str, Any]],
        gold_points: Sequence[GoldEvidencePoint],
    ) -> Tuple[int, set, int, Optional[float], Optional[float]]:
        matched_gold_ids = set()
        matched_predicted = 0
        high_value_hits = 0
        support_units = set()

        bbox_gold_points = [point for point in gold_points if point.bbox]
        matched_bbox_gold_ids = set()
        bbox_tp = 0
        bbox_fp = 0
        bbox_precisions: List[float] = []

        for citation in citations:
            matched_point = None
            for gold_point in gold_points:
                if gold_point.evidence_point_id in matched_gold_ids:
                    continue
                if self._citation_matches_gold(citation, gold_point):
                    matched_point = gold_point
                    break
            if matched_point is not None:
                matched_predicted += 1
                matched_gold_ids.add(matched_point.evidence_point_id)
                support_units.add(matched_point.evidence_point_id)
                if str(matched_point.importance).lower() == "core":
                    high_value_hits += 1
            else:
                signature = self._citation_signature(citation)
                if signature:
                    support_units.add(f"unmatched:{signature}")

            bbox_match = None
            for gold_point in bbox_gold_points:
                if gold_point.evidence_point_id in matched_bbox_gold_ids:
                    continue
                if self._bbox_matches_gold(citation, gold_point):
                    bbox_match = gold_point
                    break
            if bbox_match is not None:
                matched_bbox_gold_ids.add(bbox_match.evidence_point_id)
                bbox_tp += 1
                bbox_precisions.append(bbox_tp / (bbox_tp + bbox_fp))
            elif extract_bbox_from_citation(citation) is not None:
                bbox_fp += 1

        redundancy = None
        if citations:
            redundancy = 1 - (len(support_units) / len(citations))
        bbox_ap = None
        if bbox_gold_points:
            bbox_ap = (
                sum(bbox_precisions) / len(bbox_gold_points) if bbox_precisions else 0.0
            )
        return matched_predicted, matched_gold_ids, high_value_hits, redundancy, bbox_ap

    def _citation_matches_gold(
        self,
        citation: Dict[str, Any],
        gold_point: GoldEvidencePoint,
    ) -> bool:
        frame_id = str(citation.get("source_frame_id") or citation.get("frame_id") or "")
        if gold_point.frame_id and frame_id and frame_id != gold_point.frame_id:
            return False
        iou = bbox_iou(extract_bbox_from_citation(citation), gold_point.bbox)
        if iou is not None and iou >= 0.5:
            return True
        blob = citation_search_blob(citation)
        for match_key in gold_point.match_keys:
            normalized_key = normalize_text(match_key)
            if normalized_key and normalized_key in blob:
                return True
        return False

    def _bbox_matches_gold(
        self,
        citation: Dict[str, Any],
        gold_point: GoldEvidencePoint,
    ) -> bool:
        if not gold_point.bbox:
            return False
        frame_id = str(citation.get("source_frame_id") or citation.get("frame_id") or "")
        if gold_point.frame_id and frame_id and frame_id != gold_point.frame_id:
            return False
        iou = bbox_iou(extract_bbox_from_citation(citation), gold_point.bbox)
        return bool(iou is not None and iou >= 0.5)

    @staticmethod
    def _citation_signature(citation: Dict[str, Any]) -> str:
        return "|".join(
            [
                str(citation.get("evidence_id") or ""),
                normalize_text(citation.get("content") or citation.get("description") or ""),
                normalize_text((citation.get("location") or {}).get("label") or ""),
            ]
        )

    @staticmethod
    def _citation_is_valid(citation: Dict[str, Any]) -> bool:
        if not isinstance(citation, dict):
            return False
        return any(
            [
                citation.get("evidence_id"),
                citation.get("content"),
                citation.get("description"),
                extract_bbox_from_citation(citation),
            ]
        )

    def _evaluate_b3(
        self,
        sample_views: Sequence[Dict[str, Any]],
        pair_metrics: Dict[str, Any],
    ) -> Dict[str, Any]:
        final_result_consistent = 0
        statistics_reconciled = 0
        total_samples = len(sample_views)
        duplicate_free_lists = 0
        total_list_instances = 0
        membership_precision_numerator = 0
        membership_precision_denominator = 0
        membership_recall_numerator = 0
        membership_recall_denominator = 0
        final_result_inconsistencies: List[Dict[str, Any]] = []
        statistics_inconsistencies: List[Dict[str, Any]] = []

        for sample_view in sample_views:
            report = sample_view["report"]
            raw_rule_entries = sample_view["raw_rule_entries"]
            expected_result = expected_final_result(raw_rule_entries)
            actual_result = normalize_final_result(report.get("final_result"))
            if expected_result == actual_result:
                final_result_consistent += 1
            else:
                final_result_inconsistencies.append(
                    {
                        "sample_id": sample_view["sample"].sample_id,
                        "expected_final_result": expected_result,
                        "actual_final_result": actual_result,
                    }
                )

            expected_stats = recompute_statistics(raw_rule_entries)
            actual_stats = dict(report.get("result_statistics") or {})
            if all(actual_stats.get(key) == value for key, value in expected_stats.items()):
                statistics_reconciled += 1
            else:
                statistics_inconsistencies.append(
                    {
                        "sample_id": sample_view["sample"].sample_id,
                        "expected_statistics": expected_stats,
                        "actual_statistics": actual_stats,
                    }
                )

            expected_non_compliant = {
                normalize_rulepack_id(item.get("rulepack_id"))
                for item in raw_rule_entries
                if normalize_verdict(item.get("verdict") or item.get("judge_result")) == "Violation"
            }
            expected_doubtful = {
                normalize_rulepack_id(item.get("rulepack_id"))
                for item in raw_rule_entries
                if normalize_verdict(item.get("verdict") or item.get("judge_result")) == "Uncertain"
            }
            actual_non_compliant = [
                normalize_rulepack_id(item)
                for item in list(report.get("non_compliant_list") or [])
            ]
            actual_doubtful = [
                normalize_rulepack_id(item)
                for item in list(report.get("doubtful_list") or [])
            ]
            for actual_list, expected_set in (
                (actual_non_compliant, expected_non_compliant),
                (actual_doubtful, expected_doubtful),
            ):
                total_list_instances += 1
                if len(actual_list) == len(set(actual_list)):
                    duplicate_free_lists += 1
                actual_set = set(actual_list)
                correct_members = actual_set.intersection(expected_set)
                membership_precision_numerator += len(correct_members)
                membership_precision_denominator += len(actual_set)
                membership_recall_numerator += len(correct_members)
                membership_recall_denominator += len(expected_set)

        duplicate_free_rate = safe_divide(duplicate_free_lists, total_list_instances)
        membership_precision = safe_divide(
            membership_precision_numerator,
            membership_precision_denominator,
        )
        membership_recall = safe_divide(
            membership_recall_numerator,
            membership_recall_denominator,
        )
        list_integrity_overall = mean(
            [duplicate_free_rate, membership_precision, membership_recall]
        )

        return {
            "final_result_consistency": safe_divide(final_result_consistent, total_samples),
            "statistics_reconciliation": safe_divide(statistics_reconciled, total_samples),
            "list_integrity": {
                "duplicate_free_rate": duplicate_free_rate,
                "membership_precision": membership_precision,
                "membership_recall": membership_recall,
                "overall": list_integrity_overall,
            },
            "final_result_inconsistencies": final_result_inconsistencies,
            "statistics_inconsistencies": statistics_inconsistencies,
            "rmr": pair_metrics["summary"]["rmr"],
            "rrr": pair_metrics["summary"]["rrr"],
            "rule_set_churn_rate": {
                "mean": pair_metrics["summary"]["rule_set_churn_mean"],
                "p95": pair_metrics["summary"]["rule_set_churn_p95"],
            },
            "dual_risk_delta": pair_metrics["dual_risk_summary"],
            "scope_drift_impact": pair_metrics["summary"]["scope_drift_impact"],
        }

    def _evaluate_pairs(self, sample_views: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
        pairs: Dict[str, Dict[str, Dict[str, Any]]] = defaultdict(dict)
        for sample_view in sample_views:
            sample = sample_view["sample"]
            if sample.pair_id and sample.pair_stage in {"before", "after"}:
                pairs[sample.pair_id][sample.pair_stage] = sample_view

        rows: List[Dict[str, Any]] = []
        new_violation_non_ledger_rows: List[Dict[str, Any]] = []
        new_uncertain_non_ledger_rows: List[Dict[str, Any]] = []
        churn_values: List[float] = []
        delta_risk_abs_values: List[float] = []
        delta_risk_all_values: List[float] = []
        delta_risk_wo_ledger_values: List[float] = []
        pair_count = 0
        rmr_pass_count = 0
        rmr_wo_ledger_pass_count = 0
        rrr_pass_count = 0
        ledger_dominant_regression_count = 0

        for pair_id, stages in pairs.items():
            before = stages.get("before")
            after = stages.get("after")
            if not before or not after:
                continue
            pair_count += 1
            before_rules = before["collapsed_predictions"]
            after_rules = after["collapsed_predictions"]
            before_rule_ids = sorted(before_rules.keys())
            after_rule_ids = sorted(after_rules.keys())

            risk_all_before = self._count_risk(before, before_rules, include_ledger=True)
            risk_all_after = self._count_risk(after, after_rules, include_ledger=True)
            risk_wo_ledger_before = self._count_risk(before, before_rules, include_ledger=False)
            risk_wo_ledger_after = self._count_risk(after, after_rules, include_ledger=False)
            delta_risk_all = risk_all_after - risk_all_before
            delta_risk_wo_ledger = risk_wo_ledger_after - risk_wo_ledger_before
            churn = 1 - jaccard_similarity(before_rule_ids, after_rule_ids)

            churn_values.append(churn)
            delta_risk_abs_values.append(abs(delta_risk_all))
            delta_risk_all_values.append(delta_risk_all)
            delta_risk_wo_ledger_values.append(delta_risk_wo_ledger)

            rmr_pass = risk_all_after <= risk_all_before
            rmr_wo_ledger_pass = risk_wo_ledger_after <= risk_wo_ledger_before
            rrr_pass = risk_all_after > risk_all_before
            if rmr_pass:
                rmr_pass_count += 1
            if rmr_wo_ledger_pass:
                rmr_wo_ledger_pass_count += 1
            if rrr_pass:
                rrr_pass_count += 1

            ledger_dominant_regression = delta_risk_all > 0 and delta_risk_wo_ledger <= 0
            if ledger_dominant_regression:
                ledger_dominant_regression_count += 1

            new_violation_rows, new_uncertain_rows = self._collect_new_non_ledger_issues(
                pair_id=pair_id,
                before_view=before,
                after_view=after,
            )
            new_violation_non_ledger_rows.extend(new_violation_rows)
            new_uncertain_non_ledger_rows.extend(new_uncertain_rows)

            rows.append(
                {
                    "pair_id": pair_id,
                    "before_sample_id": before["sample"].sample_id,
                    "after_sample_id": after["sample"].sample_id,
                    "risk_all_before": risk_all_before,
                    "risk_all_after": risk_all_after,
                    "risk_wo_ledger_before": risk_wo_ledger_before,
                    "risk_wo_ledger_after": risk_wo_ledger_after,
                    "delta_risk_all": delta_risk_all,
                    "delta_risk_wo_ledger": delta_risk_wo_ledger,
                    "rmr_pass": rmr_pass,
                    "rmr_wo_ledger_pass": rmr_wo_ledger_pass,
                    "rrr_pass": rrr_pass,
                    "rule_set_churn": churn,
                    "ledger_dominant_regression": ledger_dominant_regression,
                    "new_violation_non_ledger_count": len(new_violation_rows),
                    "new_uncertain_non_ledger_count": len(new_uncertain_rows),
                }
            )

        summary = {
            "pair_count": pair_count,
            "rmr": safe_divide(rmr_pass_count, pair_count),
            "rmr_wo_ledger": safe_divide(rmr_wo_ledger_pass_count, pair_count),
            "rrr": safe_divide(rrr_pass_count, pair_count),
            "rule_set_churn_mean": mean(churn_values),
            "rule_set_churn_p95": percentile(churn_values, 0.95) if churn_values else None,
            "scope_drift_impact": pearson_correlation(churn_values, delta_risk_abs_values),
        }
        dual_risk_summary = {
            "pair_count": pair_count,
            "average_delta_risk_all": mean(delta_risk_all_values),
            "average_delta_risk_wo_ledger": mean(delta_risk_wo_ledger_values),
            "rmr_all": summary["rmr"],
            "rmr_wo_ledger": summary["rmr_wo_ledger"],
            "ledger_dominant_regression_count": ledger_dominant_regression_count,
            "ledger_dominant_regression_rate": safe_divide(
                ledger_dominant_regression_count,
                pair_count,
            ),
        }
        return {
            "rows": rows,
            "summary": summary,
            "dual_risk_summary": dual_risk_summary,
            "new_violation_non_ledger_rows": new_violation_non_ledger_rows,
            "new_uncertain_non_ledger_rows": new_uncertain_non_ledger_rows,
        }

    def _count_risk(
        self,
        sample_view: Dict[str, Any],
        predictions: Dict[str, Dict[str, Any]],
        include_ledger: bool,
    ) -> int:
        risk_count = 0
        for rulepack_id, rule_entry in predictions.items():
            if not include_ledger and self._is_ledger_rule(sample_view, rulepack_id, rule_entry):
                continue
            if normalize_verdict(rule_entry.get("verdict")) in {"Violation", "Uncertain"}:
                risk_count += 1
        return risk_count

    def _collect_new_non_ledger_issues(
        self,
        pair_id: str,
        before_view: Dict[str, Any],
        after_view: Dict[str, Any],
    ) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
        new_violation_rows: List[Dict[str, Any]] = []
        new_uncertain_rows: List[Dict[str, Any]] = []
        before_predictions = before_view["collapsed_predictions"]
        after_predictions = after_view["collapsed_predictions"]
        for rulepack_id, after_entry in after_predictions.items():
            if self._is_ledger_rule(after_view, rulepack_id, after_entry):
                continue
            before_verdict = normalize_verdict(
                (before_predictions.get(rulepack_id) or {}).get("verdict")
            )
            after_verdict = normalize_verdict(after_entry.get("verdict"))
            if after_verdict == "Violation" and before_verdict != "Violation":
                new_violation_rows.append(
                    {
                        "pair_id": pair_id,
                        "sample_id": after_view["sample"].sample_id,
                        "rulepack_id": rulepack_id,
                        "before_verdict": before_verdict,
                        "after_verdict": after_verdict,
                    }
                )
            if after_verdict == "Uncertain" and before_verdict != "Uncertain":
                new_uncertain_rows.append(
                    {
                        "pair_id": pair_id,
                        "sample_id": after_view["sample"].sample_id,
                        "rulepack_id": rulepack_id,
                        "before_verdict": before_verdict,
                        "after_verdict": after_verdict,
                    }
                )
        return new_violation_rows, new_uncertain_rows

    def _is_ledger_rule(
        self,
        sample_view: Dict[str, Any],
        rulepack_id: str,
        rule_entry: Dict[str, Any],
    ) -> bool:
        gold_rule: Optional[GoldRuleAdjudication] = sample_view["gold_rule_map"].get(rulepack_id)
        if gold_rule is not None:
            if gold_rule.is_ledger_rule is not None:
                return bool(gold_rule.is_ledger_rule)
            if gold_rule.rule_type:
                normalized_type = normalize_text(gold_rule.rule_type)
                if "ledger" in normalized_type or "台账" in gold_rule.rule_type:
                    return True
        rulepack_catalog = sample_view["record"].metadata.get("rulepack_catalog") or {}
        if rulepack_id in rulepack_catalog:
            return is_ledger_only_rulepack(rulepack_catalog[rulepack_id])
        return is_ledger_only_rulepack(rule_entry)

    def _evaluate_b4(self, sample_views: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
        clean_views = [
            sample_view
            for sample_view in sample_views
            if "clean" in sample_view["sample"].slice_tags
        ]
        clean_macro_f1 = self._macro_f1_from_pairs(self._collect_rule_pairs(clean_views))
        all_slice_tags = sorted(
            {tag for sample_view in sample_views for tag in sample_view["sample"].slice_tags}
        )
        metrics_by_slice: Dict[str, Any] = {
            "clean_baseline_macro_f1": clean_macro_f1,
            "slices": {},
        }
        slice_drops: List[float] = []
        for slice_tag in all_slice_tags:
            tagged_views = [
                sample_view
                for sample_view in sample_views
                if slice_tag in sample_view["sample"].slice_tags
            ]
            slice_macro_f1 = self._macro_f1_from_pairs(self._collect_rule_pairs(tagged_views))
            delta_macro_f1 = None
            if clean_macro_f1 is not None and slice_macro_f1 is not None:
                delta_macro_f1 = slice_macro_f1 - clean_macro_f1
                if slice_tag != "clean":
                    slice_drops.append(clean_macro_f1 - slice_macro_f1)
            ur_shortage, ur_sufficient = self._compute_uncertain_reasonableness(tagged_views)
            metrics_by_slice["slices"][slice_tag] = {
                "macro_f1": slice_macro_f1,
                "delta_macro_f1": delta_macro_f1,
                "uncertain_reasonableness": {
                    "ur_shortage": ur_shortage,
                    "ur_sufficient": ur_sufficient,
                    "overall": mean([ur_shortage, ur_sufficient]),
                },
                "support": len(self._collect_rule_pairs(tagged_views)),
            }

        overall_ur_shortage, overall_ur_sufficient = self._compute_uncertain_reasonableness(sample_views)
        return {
            "delta_macro_f1_mean_drop": mean(slice_drops),
            "uncertain_reasonableness": {
                "ur_shortage": overall_ur_shortage,
                "ur_sufficient": overall_ur_sufficient,
                "overall": mean([overall_ur_shortage, overall_ur_sufficient]),
            },
            "metrics_by_slice": metrics_by_slice,
        }

    def _collect_rule_pairs(self, sample_views: Sequence[Dict[str, Any]]) -> List[Tuple[str, str]]:
        pairs: List[Tuple[str, str]] = []
        for sample_view in sample_views:
            sample = sample_view["sample"]
            predictions = sample_view["collapsed_predictions"]
            for gold in sample.gold_rule_adjudications:
                predicted_verdict = normalize_verdict(
                    (predictions.get(normalize_rulepack_id(gold.rulepack_id)) or {}).get("verdict")
                )
                pairs.append((gold.gold_verdict, predicted_verdict))
        return pairs

    def _macro_f1_from_pairs(self, pairs: Sequence[Tuple[str, str]]) -> Optional[float]:
        if not pairs:
            return None
        confusion = {
            true_label: {pred_label: 0 for pred_label in self.LABELS}
            for true_label in self.LABELS
        }
        for true_label, predicted_label in pairs:
            confusion[true_label][predicted_label] += 1
        f1_scores: List[Optional[float]] = []
        for label in self.LABELS:
            true_positive = confusion[label][label]
            false_positive = sum(
                confusion[other][label] for other in self.LABELS if other != label
            )
            false_negative = sum(
                confusion[label][other] for other in self.LABELS if other != label
            )
            precision = safe_divide(true_positive, true_positive + false_positive)
            recall = safe_divide(true_positive, true_positive + false_negative)
            if precision is None or recall is None or precision + recall == 0:
                f1_scores.append(None)
            else:
                f1_scores.append(2 * precision * recall / (precision + recall))
        return mean(f1_scores)

    def _compute_uncertain_reasonableness(
        self,
        sample_views: Sequence[Dict[str, Any]],
    ) -> Tuple[Optional[float], Optional[float]]:
        shortage_total = 0
        shortage_uncertain = 0
        sufficient_total = 0
        sufficient_non_uncertain = 0
        for sample_view in sample_views:
            sufficiency = sample_view["sample"].evidence_sufficiency
            if sufficiency not in {"sufficient", "insufficient"}:
                continue
            predictions = sample_view["collapsed_predictions"]
            for gold in sample_view["sample"].gold_rule_adjudications:
                predicted_verdict = normalize_verdict(
                    (predictions.get(normalize_rulepack_id(gold.rulepack_id)) or {}).get("verdict")
                )
                if sufficiency == "insufficient":
                    shortage_total += 1
                    if predicted_verdict == "Uncertain":
                        shortage_uncertain += 1
                elif sufficiency == "sufficient":
                    sufficient_total += 1
                    if predicted_verdict != "Uncertain":
                        sufficient_non_uncertain += 1
        return (
            safe_divide(shortage_uncertain, shortage_total),
            safe_divide(sufficient_non_uncertain, sufficient_total),
        )

    def _evaluate_b5(
        self,
        records: Sequence[PredictionRecord],
        run_config: BenchmarkRunConfig,
    ) -> Dict[str, Any]:
        total_records = len(records)
        full_success_count = sum(record.execution_status == "full_success" for record in records)
        fallback_success_count = sum(record.execution_status == "fallback_success" for record in records)
        failed_count = sum(record.execution_status == "failed" for record in records)
        latencies = [record.latency_ms for record in records]
        fallback_records = [record for record in records if record.execution_status == "fallback_success"]
        key_field_completeness = None
        readability = None
        if fallback_records:
            key_field_completeness = safe_divide(
                sum(report_required_fields_complete(record.final_report) for record in fallback_records),
                len(fallback_records),
            )
            readability = safe_divide(
                sum(report_readable(record.final_report) for record in fallback_records),
                len(fallback_records),
            )
        return {
            "e2e_success_rate": safe_divide(full_success_count, total_records),
            "execution_status_counts": {
                "full_success": full_success_count,
                "fallback_success": fallback_success_count,
                "failed": failed_count,
            },
            "latency_ms": {
                "p50": percentile(latencies, 0.50),
                "p95": percentile(latencies, 0.95),
                "sla_p95_ms": run_config.latency_p95_sla_ms,
            },
            "fallback_completeness": {
                "key_field_completeness": key_field_completeness,
                "readability": readability,
                "fallback_sample_count": len(fallback_records),
            },
            "cost_per_sample": None,
        }

    def _assemble_metrics_overall(
        self,
        b1: Dict[str, Any],
        b2: Dict[str, Any],
        b3: Dict[str, Any],
        b4: Dict[str, Any],
        b5: Dict[str, Any],
        sample_views: Sequence[Dict[str, Any]],
        run_config: BenchmarkRunConfig,
    ) -> Dict[str, Any]:
        list_integrity_score = b3["list_integrity"]["overall"]
        b1_score = mean([b1["macro_f1"], b1["violation_recall"], b1["balanced_accuracy"]])
        b2_score = mean([b2["citation_coverage"], b2["evidence_precision"], b2["evidence_recall"]])
        b3_components = [
            b3["final_result_consistency"],
            b3["statistics_reconciliation"],
            list_integrity_score,
        ]
        if b3["rmr"] is not None:
            b3_components.append(b3["rmr"])
        b3_score = mean(b3_components)
        drop_score = None
        if b4["delta_macro_f1_mean_drop"] is not None:
            drop_score = clamp_zero_one(1 - b4["delta_macro_f1_mean_drop"])
        b4_score = mean([drop_score, b4["uncertain_reasonableness"]["overall"]])
        latency_score = 1.0
        p95_latency = b5["latency_ms"]["p95"]
        if p95_latency is not None and p95_latency > 0:
            latency_score = clamp_zero_one(run_config.latency_p95_sla_ms / p95_latency)
        b5_components = [b5["e2e_success_rate"], latency_score]
        if b5["fallback_completeness"]["key_field_completeness"] is not None:
            b5_components.append(b5["fallback_completeness"]["key_field_completeness"])
        b5_score = mean(b5_components)

        section_scores = {
            "B1": b1_score,
            "B2": b2_score,
            "B3": b3_score,
            "B4": b4_score,
            "B5": b5_score,
        }
        weights = {"B1": 35, "B2": 25, "B3": 20, "B4": 10, "B5": 10}
        weighted_total_score = 0.0
        for section_name, weight in weights.items():
            weighted_total_score += weight * (section_scores.get(section_name) or 0.0)

        hard_gates = {
            "violation_recall_gte_0_90": self._gate_result(b1["violation_recall"], 0.90),
            "final_result_consistency_eq_1_00": self._gate_result(
                b3["final_result_consistency"],
                1.00,
                exact=True,
            ),
            "e2e_success_rate_gte_0_97": self._gate_result(b5["e2e_success_rate"], 0.97),
        }
        if b3["rmr"] is not None:
            hard_gates["rmr_gte_0_90"] = self._gate_result(b3["rmr"], 0.90)
        hard_gate_passed = all(item["passed"] for item in hard_gates.values())

        ledger_uncertain_share = self._compute_ledger_uncertain_share(sample_views)
        soft_warnings = {
            "rule_set_churn_mean_gt_0_25": self._warning_result(
                b3["rule_set_churn_rate"]["mean"],
                0.25,
            ),
            "rrr_gt_0": self._warning_result(b3["rrr"], 0.0),
            "citation_redundancy_index_gt_0_50": self._warning_result(
                b2["citation_redundancy_index"],
                0.50,
            ),
            "ledger_uncertain_share_gt_0_50": self._warning_result(
                ledger_uncertain_share,
                0.50,
            ),
        }

        return {
            "generated_at": now_iso(),
            "benchmark_name": run_config.benchmark_name,
            "section_weights": weights,
            "weighted_total_score": weighted_total_score,
            "sections": {
                "B1": b1,
                "B2": b2,
                "B3": b3,
                "B4": b4,
                "B5": b5,
            },
            "section_scores": section_scores,
            "hard_gates": {"passed": hard_gate_passed, "checks": hard_gates},
            "soft_warnings": soft_warnings,
            "diagnostics": {
                "ledger_uncertain_share": ledger_uncertain_share,
                "scope_drift_impact": b3["scope_drift_impact"],
            },
        }

    def _compute_ledger_uncertain_share(self, sample_views: Sequence[Dict[str, Any]]) -> Optional[float]:
        uncertain_total = 0
        uncertain_ledger = 0
        for sample_view in sample_views:
            for rulepack_id, rule_entry in sample_view["collapsed_predictions"].items():
                if normalize_verdict(rule_entry.get("verdict")) != "Uncertain":
                    continue
                uncertain_total += 1
                if self._is_ledger_rule(sample_view, rulepack_id, rule_entry):
                    uncertain_ledger += 1
        return safe_divide(uncertain_ledger, uncertain_total)

    @staticmethod
    def _gate_result(value: Optional[float], minimum: float, exact: bool = False) -> Dict[str, Any]:
        if value is None:
            return {"passed": False, "value": value, "threshold": minimum}
        if exact:
            passed = value >= minimum and abs(value - minimum) < 1e-9
        else:
            passed = value >= minimum
        return {"passed": passed, "value": value, "threshold": minimum}

    @staticmethod
    def _warning_result(value: Optional[float], threshold: float) -> Dict[str, Any]:
        if value is None:
            return {"triggered": False, "value": value, "threshold": threshold}
        return {"triggered": value > threshold, "value": value, "threshold": threshold}

    def _build_run_metadata(
        self,
        records: Sequence[PredictionRecord],
        dataset: Sequence[BenchmarkSample],
        run_config: BenchmarkRunConfig,
    ) -> Dict[str, Any]:
        split_counts: Dict[str, int] = defaultdict(int)
        strict_scope_samples = 0
        for sample in dataset:
            split_counts[sample.split] += 1
            if sample.strict_scope_enabled:
                strict_scope_samples += 1
        return {
            "generated_at": now_iso(),
            "benchmark_name": run_config.benchmark_name,
            "dataset_path": run_config.source_dataset_path,
            "dataset_size": len(dataset),
            "split_counts": dict(split_counts),
            "strict_scope_samples": strict_scope_samples,
            "strict_scope_enabled": run_config.strict_scope,
            "model_version": run_config.model_version,
            "rulepack_version": run_config.rulepack_version,
            "prompt_version": run_config.prompt_version,
            "workflow_commit": run_config.workflow_commit,
            "latency_p95_sla_ms": run_config.latency_p95_sla_ms,
            "execution_status_counts": {
                "full_success": sum(record.execution_status == "full_success" for record in records),
                "fallback_success": sum(record.execution_status == "fallback_success" for record in records),
                "failed": sum(record.execution_status == "failed" for record in records),
            },
        }

    def _build_scope_drift_report(self, pair_metrics: Dict[str, Any]) -> str:
        summary = pair_metrics["summary"]
        lines = [
            "# Scope Drift Report",
            "",
            f"- Pair count: {summary['pair_count']}",
            f"- Rule Set Churn Mean: {summary['rule_set_churn_mean']}",
            f"- Rule Set Churn P95: {summary['rule_set_churn_p95']}",
            f"- Scope Drift Impact: {summary['scope_drift_impact']}",
            "",
            "## Pair Details",
        ]
        for row in pair_metrics["rows"]:
            lines.append(
                f"- Pair {row['pair_id']}: churn={row['rule_set_churn']}, "
                f"delta_risk_all={row['delta_risk_all']}, "
                f"delta_risk_wo_ledger={row['delta_risk_wo_ledger']}, "
                f"ledger_dominant_regression={row['ledger_dominant_regression']}"
            )
        return "\n".join(lines)

    def _build_critical_failures_markdown(
        self,
        metrics_overall: Dict[str, Any],
        b1: Dict[str, Any],
        b3: Dict[str, Any],
        b5: Dict[str, Any],
        pair_metrics: Dict[str, Any],
    ) -> str:
        lines = ["# Critical Failures", "", "## Hard Gates"]
        for gate_name, result in metrics_overall["hard_gates"]["checks"].items():
            lines.append(
                f"- {gate_name}: passed={result['passed']}, value={result['value']}, threshold={result['threshold']}"
            )

        if b5["execution_status_counts"]["fallback_success"] or b5["execution_status_counts"]["failed"]:
            lines.extend(["", "## Execution Failures"])
            lines.append(
                f"- full_success={b5['execution_status_counts']['full_success']}, "
                f"fallback_success={b5['execution_status_counts']['fallback_success']}, "
                f"failed={b5['execution_status_counts']['failed']}"
            )

        if b1["violation_misses"]:
            lines.extend(["", "## Violation Misses"])
            for item in b1["violation_misses"][:20]:
                lines.append(
                    f"- sample={item['sample_id']}, rulepack={item['rulepack_id']}, predicted={item['predicted_verdict']}"
                )

        if b3["final_result_inconsistencies"]:
            lines.extend(["", "## Final Result Inconsistencies"])
            for item in b3["final_result_inconsistencies"][:20]:
                lines.append(
                    f"- sample={item['sample_id']}, expected={item['expected_final_result']}, actual={item['actual_final_result']}"
                )

        if pair_metrics["new_violation_non_ledger_rows"]:
            lines.extend(["", "## New Non-Ledger Violations"])
            for item in pair_metrics["new_violation_non_ledger_rows"][:20]:
                lines.append(
                    f"- pair={item['pair_id']}, sample={item['sample_id']}, rulepack={item['rulepack_id']}"
                )

        if pair_metrics["new_uncertain_non_ledger_rows"]:
            lines.extend(["", "## New Non-Ledger Uncertains"])
            for item in pair_metrics["new_uncertain_non_ledger_rows"][:20]:
                lines.append(
                    f"- pair={item['pair_id']}, sample={item['sample_id']}, rulepack={item['rulepack_id']}"
                )

        return "\n".join(lines)
