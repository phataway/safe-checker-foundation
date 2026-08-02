from __future__ import annotations

import argparse
import os
from datetime import datetime

from workflow.benchmark.benchmark_types import BenchmarkRunConfig
from workflow.benchmark.runner import BenchmarkRunner


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="SafeChecker benchmark CLI")
    subparsers = parser.add_subparsers(dest="command", required=True)

    run_parser = subparsers.add_parser("run", help="Run benchmark on a dataset")
    run_parser.add_argument(
        "--dataset", required=False, help="Path to benchmark JSONL dataset"
    )
    run_parser.add_argument(
        "--output",
        help="Run output directory. Defaults to workflow/benchmark/runs/<timestamp>",
    )
    run_parser.add_argument(
        "--no-strict-scope",
        action="store_true",
        help="Disable strict candidate rulepack override",
    )
    run_parser.add_argument("--model-version", help="Override model version metadata")
    run_parser.add_argument(
        "--rulepack-version", help="Override rulepack version metadata"
    )
    run_parser.add_argument("--prompt-version", help="Override prompt version metadata")
    run_parser.add_argument(
        "--workflow-commit", help="Override workflow commit metadata"
    )
    run_parser.add_argument(
        "--latency-p95-sla-ms",
        type=int,
        default=8000,
        help="SLA used to score P95 latency",
    )
    run_parser.add_argument(
        "--max-iterations",
        type=int,
        help="Override workflow max_iterations during benchmark runs",
    )
    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    # if args.command != "run":
    # raise SystemExit(2)

    dataset = args.dataset
    if not dataset:
        dataset = os.path.join(
            "workflow", "benchmark", "datasets", "benchmark_data.jsonl"
        )

    output_dir = args.output
    if not output_dir:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        output_dir = os.path.join("workflow", "benchmark", "runs", timestamp)

    run_config = BenchmarkRunConfig(
        strict_scope=not args.no_strict_scope,
        model_version=args.model_version,
        rulepack_version=args.rulepack_version,
        prompt_version=args.prompt_version,
        workflow_commit=args.workflow_commit,
        latency_p95_sla_ms=args.latency_p95_sla_ms,
        max_iterations=args.max_iterations,
    )
    print(run_config)
    runner = BenchmarkRunner()
    result = runner.run(dataset, output_dir, run_config)
    print(f"Benchmark completed. Artifacts written to: {result.run_dir}")


if __name__ == "__main__":
    main()
