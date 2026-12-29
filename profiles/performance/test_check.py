#!/usr/bin/env python3
"""Self-contained tests for the offline performance gate."""

from __future__ import annotations

import contextlib
import csv
import io
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

import check

HERE = Path(__file__).resolve().parent
EXAMPLES = HERE / "examples"


def run_gate(root: Path) -> tuple[int, dict]:
    buffer = io.StringIO()
    with contextlib.redirect_stdout(buffer):
        code = check.main(["--root", str(root), "--json"])
    payload = json.loads(buffer.getvalue())
    return code, payload


def rules(payload: dict) -> set[str]:
    return {item["rule"] for item in payload.get("findings", [])}


def copy_example(name: str, tmp: Path) -> Path:
    target = tmp / name
    shutil.copytree(EXAMPLES / name, target)
    return target


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, data: object) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def write_samples(path: Path, count: int = 100, failed_last: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=[
                "iteration_id",
                "scenario",
                "start_ms",
                "end_ms",
                "latency_ms",
                "status",
                "success",
                "warmup",
            ],
        )
        writer.writeheader()
        for i in range(1, count + 1):
            latency = i
            start = 1000 + (i - 1) * 100
            success = not (failed_last and i == count)
            writer.writerow(
                {
                    "iteration_id": f"iter-{i:04d}",
                    "scenario": "checkout",
                    "start_ms": start,
                    "end_ms": start + latency,
                    "latency_ms": latency,
                    "status": "200" if success else "500",
                    "success": "true" if success else "false",
                    "warmup": "false",
                }
            )


class ExampleTests(unittest.TestCase):
    def test_baseline_example_passes(self) -> None:
        code, payload = run_gate(EXAMPLES / "baseline")
        self.assertEqual(code, 0)
        self.assertEqual(payload["profile"], "performance")
        self.assertEqual(payload["status"], "pass")
        self.assertGreater(payload["checked"], 0)
        self.assertEqual(payload["findings"], [])
        self.assertEqual(payload["expected_conclusion"], "baseline_established")
        self.assertEqual(payload["metrics"]["latency_ms"], {"p50": 50.0, "p75": 75.0, "p95": 95.0, "p99": 99.0})
        self.assertEqual(payload["metrics"]["error_rate"], 0.01)

    def test_acceptance_example_passes(self) -> None:
        code, payload = run_gate(EXAMPLES / "acceptance")
        self.assertEqual(code, 0)
        self.assertEqual(payload["status"], "pass")
        self.assertEqual(payload["expected_conclusion"], "pass")
        self.assertEqual(payload["findings"], [])

    def test_not_applicable_example(self) -> None:
        code, payload = run_gate(EXAMPLES / "not-applicable")
        self.assertEqual(code, 3)
        self.assertEqual(payload["status"], "not_applicable")
        self.assertEqual(payload["checked"], 0)
        self.assertEqual(payload["findings"], [])

    def test_fail_averaged_percentiles_example(self) -> None:
        code, payload = run_gate(EXAMPLES / "fail-averaged-percentiles")
        self.assertEqual(code, 1)
        self.assertEqual(payload["status"], "fail")
        self.assertIn("PERF-STAT-02", rules(payload))
        self.assertIn("PERF-STAT-03", rules(payload))
        self.assertEqual(payload["expected_conclusion"], "invalid")
        self.assertEqual(payload["metrics"]["latency_ms"]["p95"], 290.0)

    def test_fail_dropped_iterations_example(self) -> None:
        code, payload = run_gate(EXAMPLES / "fail-dropped-iterations")
        self.assertEqual(code, 1)
        self.assertIn("PERF-OPEN-02", rules(payload))
        self.assertEqual(payload["expected_conclusion"], "invalid")

    def test_fail_loadgen_saturated_example(self) -> None:
        code, payload = run_gate(EXAMPLES / "fail-loadgen-saturated")
        self.assertEqual(code, 1)
        self.assertIn("PERF-LOADGEN-02", rules(payload))
        self.assertIn("PERF-LOADGEN-03", rules(payload))
        self.assertEqual(payload["expected_conclusion"], "invalid")

    def test_fail_missing_baseline_example(self) -> None:
        code, payload = run_gate(EXAMPLES / "fail-missing-baseline")
        self.assertEqual(code, 1)
        self.assertIn("PERF-BASE-01", rules(payload))
        self.assertEqual(payload["expected_conclusion"], "insufficient_evidence")

    def test_root_can_be_performance_directory(self) -> None:
        code, payload = run_gate(EXAMPLES / "baseline" / "performance")
        self.assertEqual(code, 0)
        self.assertEqual(payload["status"], "pass")

    def test_json_contract(self) -> None:
        code, payload = run_gate(EXAMPLES / "fail-dropped-iterations")
        self.assertEqual(code, 1)
        for key in ("profile", "status", "checked", "findings"):
            self.assertIn(key, payload)
        self.assertIsInstance(payload["checked"], int)
        self.assertGreaterEqual(payload["checked"], 0)
        for item in payload["findings"]:
            self.assertEqual(set(item.keys()), {"rule", "path", "line", "message"})
            self.assertIsInstance(item["line"], int)


class NegativeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="perf-gate-test-"))

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_invalid_json_returns_error(self) -> None:
        root = copy_example("baseline", self.tmp)
        (root / "performance" / "plan.json").write_text("{not json", encoding="utf-8")
        code, payload = run_gate(root)
        self.assertEqual(code, 2)
        self.assertEqual(payload["status"], "error")
        self.assertIn("PERF-ERROR", rules(payload))

    def test_missing_root_returns_error(self) -> None:
        code, payload = run_gate(self.tmp / "does-not-exist")
        self.assertEqual(code, 2)
        self.assertEqual(payload["status"], "error")

    def test_missing_budget_fails(self) -> None:
        root = copy_example("baseline", self.tmp)
        (root / "performance" / "budget.json").unlink()
        code, payload = run_gate(root)
        self.assertEqual(code, 1)
        self.assertIn("PERF-BUDGET-01", rules(payload))

    def test_placeholder_threshold_fails(self) -> None:
        root = copy_example("acceptance", self.tmp)
        plan_path = root / "performance" / "plan.json"
        plan = read_json(plan_path)
        plan["thresholds"][0]["value"] = "TBD"
        write_json(plan_path, plan)
        code, payload = run_gate(root)
        self.assertEqual(code, 1)
        self.assertIn("PERF-THRESH-02", rules(payload))

    def test_missing_raw_fails(self) -> None:
        root = copy_example("baseline", self.tmp)
        (root / "performance" / "raw" / "samples.csv").unlink()
        code, payload = run_gate(root)
        self.assertEqual(code, 1)
        self.assertIn("PERF-RAW-01", rules(payload))
        self.assertEqual(payload["expected_conclusion"], "insufficient_evidence")

    def test_warmup_not_excluded_fails(self) -> None:
        root = copy_example("baseline", self.tmp)
        plan_path = root / "performance" / "plan.json"
        plan = read_json(plan_path)
        plan["workload"]["warmup_seconds"] = 5
        write_json(plan_path, plan)
        result_path = root / "performance" / "result.json"
        result = read_json(result_path)
        result["warmup_excluded"] = False
        write_json(result_path, result)
        code, payload = run_gate(root)
        self.assertEqual(code, 1)
        self.assertIn("PERF-RAW-04", rules(payload))
        self.assertEqual(payload["expected_conclusion"], "invalid")

    def test_closed_model_dropped_fails(self) -> None:
        root = copy_example("baseline", self.tmp)
        plan_path = root / "performance" / "plan.json"
        plan = read_json(plan_path)
        plan["workload"]["model"] = "closed"
        plan["workload"]["vus"] = 10
        plan["workload"].pop("arrival_rate_rps", None)
        plan["workload"].pop("scheduled_iterations", None)
        write_json(plan_path, plan)
        result_path = root / "performance" / "result.json"
        result = read_json(result_path)
        result["dropped_iterations"] = 1
        write_json(result_path, result)
        code, payload = run_gate(root)
        self.assertEqual(code, 1)
        self.assertIn("PERF-OPEN-03", rules(payload))

    def test_retest_missing_fails(self) -> None:
        root = copy_example("baseline", self.tmp)
        plan_path = root / "performance" / "plan.json"
        plan = read_json(plan_path)
        plan["retest"] = {"of_run_id": "run-0", "reason": "fix regression"}
        write_json(plan_path, plan)
        code, payload = run_gate(root)
        self.assertEqual(code, 1)
        self.assertIn("PERF-RETEST-01", rules(payload))
        self.assertEqual(payload["expected_conclusion"], "insufficient_evidence")

    def test_retest_valid_passes(self) -> None:
        root = copy_example("baseline", self.tmp)
        plan_path = root / "performance" / "plan.json"
        plan = read_json(plan_path)
        plan["retest"] = {"of_run_id": "run-0", "reason": "fix regression"}
        write_json(plan_path, plan)
        write_json(
            root / "performance" / "retest.json",
            {
                "schema_version": 1,
                "retest_of": "run-0",
                "reason": "fix regression",
                "change": "added composite index",
                "same_environment": True,
                "environment_fingerprint": "sha256:synthetic-env-a",
                "result_path": "result.json",
            },
        )
        code, payload = run_gate(root)
        self.assertEqual(code, 0)
        self.assertEqual(payload["status"], "pass")

    def test_report_missing_fails(self) -> None:
        root = copy_example("baseline", self.tmp)
        (root / "performance" / "report.md").unlink()
        code, payload = run_gate(root)
        self.assertEqual(code, 1)
        self.assertIn("PERF-REPORT-01", rules(payload))
        self.assertEqual(payload["expected_conclusion"], "insufficient_evidence")

    def test_report_missing_limits_fails(self) -> None:
        root = copy_example("baseline", self.tmp)
        (root / "performance" / "report.md").write_text("# 报告\n\n## 结论\n\nbaseline_established\n", encoding="utf-8")
        code, payload = run_gate(root)
        self.assertEqual(code, 1)
        self.assertIn("PERF-REPORT-02", rules(payload))

    def test_path_traversal_rejected(self) -> None:
        root = copy_example("baseline", self.tmp)
        outside = self.tmp / "outside.csv"
        write_samples(outside, count=100)
        result_path = root / "performance" / "result.json"
        result = read_json(result_path)
        result["raw_path"] = "../outside.csv"
        write_json(result_path, result)
        code, payload = run_gate(root)
        self.assertEqual(code, 1)
        self.assertIn("PERF-RAW-01", rules(payload))

    def test_threshold_failure_marks_fail(self) -> None:
        root = copy_example("acceptance", self.tmp)
        plan_path = root / "performance" / "plan.json"
        plan = read_json(plan_path)
        plan["thresholds"][0]["value"] = 90
        write_json(plan_path, plan)
        result_path = root / "performance" / "result.json"
        result = read_json(result_path)
        result["threshold_results"][0]["value"] = 90
        result["threshold_results"][0]["passed"] = False
        write_json(result_path, result)
        code, payload = run_gate(root)
        self.assertEqual(code, 1)
        self.assertIn("PERF-THRESH-04", rules(payload))
        self.assertEqual(payload["expected_conclusion"], "fail")

    def test_baseline_environment_mismatch_fails(self) -> None:
        root = copy_example("acceptance", self.tmp)
        baseline_path = root / "performance" / "baseline.json"
        baseline = read_json(baseline_path)
        baseline["environment_fingerprint"] = "sha256:other-env"
        write_json(baseline_path, baseline)
        code, payload = run_gate(root)
        self.assertEqual(code, 1)
        self.assertIn("PERF-BASE-02", rules(payload))
        self.assertEqual(payload["expected_conclusion"], "insufficient_evidence")

    def test_baseline_raw_missing_fails(self) -> None:
        root = copy_example("acceptance", self.tmp)
        (root / "performance" / "raw" / "baseline.csv").unlink()
        code, payload = run_gate(root)
        self.assertEqual(code, 1)
        self.assertIn("PERF-BASE-03", rules(payload))
        self.assertEqual(payload["expected_conclusion"], "insufficient_evidence")

    def test_sla_without_baseline_passes(self) -> None:
        root = copy_example("acceptance", self.tmp)
        perf = root / "performance"
        (perf / "sla.txt").write_text("SLA-2026: p95 <= 110ms, error rate <= 1%\n", encoding="utf-8")
        budget_path = perf / "budget.json"
        budget = read_json(budget_path)
        budget["budgets"][0].update({"source": "sla", "evidence": "sla.txt"})
        budget["budgets"][1].update({"source": "sla", "evidence": "sla.txt"})
        write_json(budget_path, budget)
        plan_path = perf / "plan.json"
        plan = read_json(plan_path)
        plan["baseline"] = {"required": False, "path": "baseline.json"}
        plan["thresholds"][0].update({"source": "sla", "evidence": "sla.txt"})
        plan["thresholds"][1].update({"source": "sla", "evidence": "sla.txt"})
        plan["thresholds"] = [t for t in plan["thresholds"] if t.get("comparison") != "relative_to_baseline"]
        write_json(plan_path, plan)
        result_path = perf / "result.json"
        result = read_json(result_path)
        result["threshold_results"] = [t for t in result["threshold_results"] if t.get("id") != "T6"]
        write_json(result_path, result)
        (perf / "baseline.json").unlink()
        code, payload = run_gate(root)
        self.assertEqual(code, 0)
        self.assertEqual(payload["status"], "pass")
        self.assertEqual(payload["expected_conclusion"], "pass")

    def test_team_threshold_requires_note(self) -> None:
        root = copy_example("baseline", self.tmp)
        budget_path = root / "performance" / "budget.json"
        budget = read_json(budget_path)
        budget["budgets"][0].pop("note", None)
        write_json(budget_path, budget)
        code, payload = run_gate(root)
        self.assertEqual(code, 1)
        self.assertIn("PERF-BUDGET-03", rules(payload))

    def test_unknown_metric_fails(self) -> None:
        root = copy_example("baseline", self.tmp)
        budget_path = root / "performance" / "budget.json"
        budget = read_json(budget_path)
        budget["budgets"][0]["metric"] = "not_a_metric"
        write_json(budget_path, budget)
        code, payload = run_gate(root)
        self.assertEqual(code, 1)
        self.assertIn("PERF-BUDGET-02", rules(payload))

    def test_acceptance_without_baseline_and_without_sla_fails(self) -> None:
        root = copy_example("acceptance", self.tmp)
        perf = root / "performance"
        plan_path = perf / "plan.json"
        plan = read_json(plan_path)
        plan["baseline"] = {"required": False, "path": "baseline.json"}
        plan["thresholds"] = [t for t in plan["thresholds"] if t.get("comparison") != "relative_to_baseline"]
        write_json(plan_path, plan)
        result_path = perf / "result.json"
        result = read_json(result_path)
        result["threshold_results"] = [t for t in result["threshold_results"] if t.get("id") != "T6"]
        write_json(result_path, result)
        (perf / "baseline.json").unlink()
        code, payload = run_gate(root)
        self.assertEqual(code, 1)
        self.assertIn("PERF-BASE-01", rules(payload))
        self.assertEqual(payload["expected_conclusion"], "insufficient_evidence")

    def test_threshold_looser_than_budget_fails(self) -> None:
        root = copy_example("acceptance", self.tmp)
        plan_path = root / "performance" / "plan.json"
        plan = read_json(plan_path)
        plan["thresholds"][0]["value"] = 200
        write_json(plan_path, plan)
        code, payload = run_gate(root)
        self.assertEqual(code, 1)
        self.assertIn("PERF-BUDGET-04", rules(payload))

    def test_budget_baseline_evidence_missing_fails(self) -> None:
        root = copy_example("acceptance", self.tmp)
        budget_path = root / "performance" / "budget.json"
        budget = read_json(budget_path)
        budget["budgets"][0]["evidence"] = "missing-sla.txt"
        write_json(budget_path, budget)
        code, payload = run_gate(root)
        self.assertEqual(code, 1)
        self.assertIn("PERF-BUDGET-03", rules(payload))

    def test_duration_string_fails(self) -> None:
        root = copy_example("baseline", self.tmp)
        result_path = root / "performance" / "result.json"
        result = read_json(result_path)
        result["duration_seconds"] = "10"
        write_json(result_path, result)
        code, payload = run_gate(root)
        self.assertEqual(code, 1)
        self.assertIn("PERF-RESULT-02", rules(payload))

    def test_threshold_results_extra_id_fails(self) -> None:
        root = copy_example("acceptance", self.tmp)
        result_path = root / "performance" / "result.json"
        result = read_json(result_path)
        result["threshold_results"].append(
            {"id": "T-extra", "metric": "latency_ms", "stat": "p95", "op": "<=", "value": 1, "actual": 1, "passed": True}
        )
        write_json(result_path, result)
        code, payload = run_gate(root)
        self.assertEqual(code, 1)
        self.assertIn("PERF-THRESH-03", rules(payload))

    def test_relative_threshold_failure(self) -> None:
        root = copy_example("acceptance", self.tmp)
        plan_path = root / "performance" / "plan.json"
        plan = read_json(plan_path)
        for threshold in plan["thresholds"]:
            if threshold["id"] == "T6":
                threshold["value"] = 0.90
        write_json(plan_path, plan)
        result_path = root / "performance" / "result.json"
        result = read_json(result_path)
        for item in result["threshold_results"]:
            if item["id"] == "T6":
                item["value"] = 0.90
                item["limit"] = 85.5
                item["passed"] = False
        write_json(result_path, result)
        code, payload = run_gate(root)
        self.assertEqual(code, 1)
        self.assertIn("PERF-THRESH-04", rules(payload))
        self.assertEqual(payload["expected_conclusion"], "fail")

    def test_absolute_budget_still_applies_to_relative_threshold(self) -> None:
        root = copy_example("acceptance", self.tmp)
        budget_path = root / "performance" / "budget.json"
        budget = read_json(budget_path)
        budget["budgets"][0]["target"] = 90
        write_json(budget_path, budget)
        plan_path = root / "performance" / "plan.json"
        plan = read_json(plan_path)
        for threshold in plan["thresholds"]:
            if threshold["id"] == "T1":
                threshold["value"] = 90
        write_json(plan_path, plan)
        result_path = root / "performance" / "result.json"
        result = read_json(result_path)
        for item in result["threshold_results"]:
            if item["id"] == "T1":
                item["value"] = 90
                item["passed"] = False
            if item["id"] == "T6":
                item["passed"] = False
        write_json(result_path, result)
        code, payload = run_gate(root)
        self.assertEqual(code, 1)
        self.assertIn("PERF-THRESH-04", rules(payload))
        self.assertEqual(payload["expected_conclusion"], "fail")

    def test_data_fingerprint_mismatch_fails(self) -> None:
        root = copy_example("acceptance", self.tmp)
        baseline_path = root / "performance" / "baseline.json"
        baseline = read_json(baseline_path)
        baseline["data_fingerprint"] = "sha256:other-data"
        write_json(baseline_path, baseline)
        code, payload = run_gate(root)
        self.assertEqual(code, 1)
        self.assertIn("PERF-BASE-02", rules(payload))
        self.assertEqual(payload["expected_conclusion"], "insufficient_evidence")

    def test_production_isolation_fails(self) -> None:
        root = copy_example("baseline", self.tmp)
        plan_path = root / "performance" / "plan.json"
        plan = read_json(plan_path)
        plan["isolation"]["production"] = True
        write_json(plan_path, plan)
        code, payload = run_gate(root)
        self.assertEqual(code, 1)
        self.assertIn("PERF-PLAN-12", rules(payload))

    def test_missing_system_metrics_fails(self) -> None:
        root = copy_example("baseline", self.tmp)
        result_path = root / "performance" / "result.json"
        result = read_json(result_path)
        result.pop("system_metrics", None)
        write_json(result_path, result)
        code, payload = run_gate(root)
        self.assertEqual(code, 1)
        self.assertIn("PERF-RESULT-05", rules(payload))

    def test_invalid_test_type_fails(self) -> None:
        root = copy_example("baseline", self.tmp)
        plan_path = root / "performance" / "plan.json"
        plan = read_json(plan_path)
        plan["test_type"] = "unknown"
        write_json(plan_path, plan)
        code, payload = run_gate(root)
        self.assertEqual(code, 1)
        self.assertIn("PERF-PLAN-11", rules(payload))

    def test_invalid_cache_state_fails(self) -> None:
        root = copy_example("baseline", self.tmp)
        plan_path = root / "performance" / "plan.json"
        plan = read_json(plan_path)
        plan["workload"]["cache_state"] = "hot"
        write_json(plan_path, plan)
        code, payload = run_gate(root)
        self.assertEqual(code, 1)
        self.assertIn("PERF-PLAN-08", rules(payload))

    def test_missing_stop_conditions_fails(self) -> None:
        root = copy_example("baseline", self.tmp)
        plan_path = root / "performance" / "plan.json"
        plan = read_json(plan_path)
        plan.pop("stop_conditions", None)
        write_json(plan_path, plan)
        code, payload = run_gate(root)
        self.assertEqual(code, 1)
        self.assertIn("PERF-PLAN-12", rules(payload))

    def test_missing_observability_fails(self) -> None:
        root = copy_example("baseline", self.tmp)
        plan_path = root / "performance" / "plan.json"
        plan = read_json(plan_path)
        plan.pop("observability", None)
        write_json(plan_path, plan)
        code, payload = run_gate(root)
        self.assertEqual(code, 1)
        self.assertIn("PERF-PLAN-12", rules(payload))

    def test_frontend_threshold_failure(self) -> None:
        root = copy_example("acceptance", self.tmp)
        result_path = root / "performance" / "result.json"
        result = read_json(result_path)
        result["frontend_metrics"]["lcp_ms"] = 3000
        for item in result["threshold_results"]:
            if item["id"] == "T7":
                item["actual"] = 3000
                item["passed"] = False
        write_json(result_path, result)
        code, payload = run_gate(root)
        self.assertEqual(code, 1)
        self.assertIn("PERF-THRESH-04", rules(payload))
        self.assertEqual(payload["expected_conclusion"], "fail")

    def test_malformed_types_do_not_crash(self) -> None:
        root = copy_example("baseline", self.tmp)
        plan_path = root / "performance" / "plan.json"
        plan = read_json(plan_path)
        plan["mode"] = ["baseline"]
        plan["workload"]["model"] = {"open": True}
        plan["thresholds"] = [{"id": ["x"], "metric": ["latency_ms"], "stat": ["p95"], "op": ["<="], "value": "TBD", "unit": "ms", "source": ["team"]}]
        write_json(plan_path, plan)
        code, payload = run_gate(root)
        self.assertEqual(code, 1)
        self.assertEqual(payload["status"], "fail")


class UnitTests(unittest.TestCase):
    def test_percentile_nearest_rank(self) -> None:
        values = [1.0, 2.0, 3.0, 4.0, 5.0]
        self.assertEqual(check.percentile(values, 50, "nearest_rank"), 3.0)
        self.assertEqual(check.percentile(values, 95, "nearest_rank"), 5.0)
        self.assertEqual(check.percentile([1.0, 2.0, 3.0, 4.0], 50, "nearest_rank"), 2.0)

    def test_percentile_linear(self) -> None:
        values = [1.0, 2.0, 3.0, 4.0]
        self.assertAlmostEqual(check.percentile(values, 95, "linear"), 3.85, places=6)
        self.assertAlmostEqual(check.percentile(values, 50, "linear"), 2.5, places=6)

    def test_parse_bool(self) -> None:
        self.assertTrue(check.parse_bool("true"))
        self.assertTrue(check.parse_bool("1"))
        self.assertFalse(check.parse_bool("false"))
        self.assertFalse(check.parse_bool("0"))
        self.assertIsNone(check.parse_bool("maybe"))


if __name__ == "__main__":
    unittest.main()
