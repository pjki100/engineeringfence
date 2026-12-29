#!/usr/bin/env python3
"""Self-contained tests for the offline API latency gate (API-3S)."""

from __future__ import annotations

import contextlib
import csv
import io
import json
import shutil
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

import check

HERE = Path(__file__).resolve().parent
EXAMPLES = HERE / "examples"


def iso(days: int) -> str:
    return (datetime.now(timezone.utc) + timedelta(days=days)).replace(microsecond=0).isoformat()


def run_gate(root: Path, *extra: str) -> tuple[int, dict]:
    buffer = io.StringIO()
    with contextlib.redirect_stdout(buffer):
        code = check.main(["--root", str(root), "--json", *extra])
    return code, json.loads(buffer.getvalue())


def rules(payload: dict) -> set[str]:
    return {item["rule"] for item in payload.get("findings", [])}


def write_csv(path: Path, header: list[str], rows: list[list[object]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(header)
        for row in rows:
            writer.writerow(row)


def write_json(path: Path, data: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def make_root(
    tmp: Path,
    inventory: list[tuple[str, str, str]] | None = None,
    samples: list[tuple[object, ...]] | None = None,
    plans: dict[str, object] | None = None,
    approvals: object | None = None,
    *,
    write_inventory: bool = True,
    write_samples: bool = True,
) -> Path:
    root = tmp / "case"
    root.mkdir(parents=True, exist_ok=True)
    if write_inventory and inventory is not None:
        write_csv(
            root / "api-inventory.csv",
            ["method", "route", "owner"],
            [list(row) for row in inventory],
        )
    if write_samples and samples is not None:
        write_csv(
            root / "api-samples.csv",
            [
                "method",
                "route",
                "sample_id",
                "elapsed_ms",
                "http_status",
                "business_ok",
                "timed_out",
            ],
            [list(row) for row in samples],
        )
    for rel, data in (plans or {}).items():
        write_json(root / rel, data)
    if approvals is not None:
        write_json(root / "api-latency-approvals.json", approvals)
    return root


def sample(
    method: str = "GET",
    route: str = "/api/orders/{id}",
    sample_id: str = "s1",
    elapsed: object = "100",
    http_status: object = "200",
    business_ok: object = "true",
    timed_out: object = "false",
) -> tuple[object, ...]:
    return (method, route, sample_id, elapsed, http_status, business_ok, timed_out)


def plan(
    *,
    plan_id: str = "plan-1",
    version: str = "1.0",
    status: str = "effective",
    source: str = "docs/performance-testing.md#api-3s",
    approved_by: str = "human-reviewer",
    approved_at: str | None = None,
    expires_at: str | None = None,
    scope: object = None,
    response_time: object = None,
    **extra: object,
) -> dict:
    data: dict[str, object] = {
        "schema_version": 1,
        "plan_id": plan_id,
        "version": version,
        "status": status,
        "source": source,
        "approved_by": approved_by,
        "approved_at": approved_at if approved_at is not None else iso(-1),
        "expires_at": expires_at if expires_at is not None else iso(30),
        "scope": scope
        if scope is not None
        else {"interfaces": [{"method": "GET", "route": "/api/orders/{id}"}]},
    }
    if response_time is not None:
        data["response_time"] = response_time
    data.update(extra)
    return data


def approval(
    *,
    method: str = "GET",
    route: str = "/api/orders/{id}",
    approver: str = "human-reviewer",
    basis: str = "业务负责人确认该接口允许 5s 上限",
    approved_at: str | None = None,
    expires_at: str | None = None,
    max_ms: object = "5000",
    **extra: object,
) -> dict:
    data: dict[str, object] = {
        "method": method,
        "route": route,
        "approver": approver,
        "basis": basis,
        "approved_at": approved_at if approved_at is not None else iso(-1),
        "expires_at": expires_at if expires_at is not None else iso(30),
    }
    if max_ms is not None:
        data["max_ms"] = max_ms
    data.update(extra)
    return data


def approvals_doc(items: list[object]) -> dict:
    return {"schema_version": 1, "approvals": items}


class ExampleTests(unittest.TestCase):
    def test_pass_fallback_example(self) -> None:
        code, payload = run_gate(EXAMPLES / "pass-fallback")
        self.assertEqual(code, 0)
        self.assertEqual(payload["profile"], "api_latency")
        self.assertEqual(payload["status"], "pass")
        self.assertEqual(payload["checked"], 2)
        self.assertEqual(payload["findings"], [])
        self.assertEqual(payload["summary"]["interfaces_missing"], 0)
        self.assertEqual(payload["summary"]["samples_over_limit"], 0)
        self.assertEqual(payload["expected_conclusion"], "pass")

    def test_pass_plan_p95_example(self) -> None:
        code, payload = run_gate(EXAMPLES / "pass-plan-p95")
        self.assertEqual(code, 0)
        self.assertEqual(payload["status"], "pass")
        self.assertEqual(payload["summary"]["samples_over_limit"], 1)
        self.assertEqual(payload["summary"]["time_failures"], 0)
        self.assertEqual(payload["interfaces"][0]["basis_type"], "plan")
        self.assertEqual(payload["interfaces"][0]["statistic"], "p95")
        self.assertIn("p95=", payload["interfaces"][0]["actual_result"])

    def test_pass_approval_example(self) -> None:
        code, payload = run_gate(EXAMPLES / "pass-approval")
        self.assertEqual(code, 0)
        self.assertEqual(payload["status"], "pass")
        self.assertEqual(payload["summary"]["exceptions"], 1)
        self.assertEqual(payload["summary"]["exceptions_used"], 1)
        self.assertEqual(payload["interfaces"][0]["basis_type"], "approval")
        self.assertEqual(payload["interfaces"][0]["threshold_ms"], "5000")

    def test_fail_fallback_slow_example(self) -> None:
        code, payload = run_gate(EXAMPLES / "fail-fallback-slow")
        self.assertEqual(code, 1)
        self.assertEqual(payload["status"], "fail")
        self.assertIn("API-TIME-001", rules(payload))
        self.assertEqual(payload["summary"]["interfaces_failed"], 1)
        self.assertEqual(payload["summary"]["samples_over_limit"], 1)
        self.assertEqual(payload["interfaces"][0]["status"], "fail")
        self.assertTrue(payload["interfaces"][0]["failing_samples"])

    def test_fail_timeout_business_example(self) -> None:
        code, payload = run_gate(EXAMPLES / "fail-timeout-business")
        self.assertEqual(code, 1)
        self.assertIn("API-TIMEOUT-001", rules(payload))
        self.assertIn("API-HTTP-001", rules(payload))
        self.assertIn("API-BUSINESS-001", rules(payload))
        self.assertEqual(payload["summary"]["samples_timeout"], 1)
        self.assertEqual(payload["summary"]["samples_http_failed"], 1)
        self.assertEqual(payload["summary"]["samples_business_failed"], 1)

    def test_fail_missing_example(self) -> None:
        code, payload = run_gate(EXAMPLES / "fail-missing")
        self.assertEqual(code, 1)
        self.assertIn("API-MISSING-001", rules(payload))
        self.assertEqual(payload["summary"]["interfaces_missing"], 1)
        self.assertEqual(payload["summary"]["interfaces_covered"], 1)

    def test_fail_invalid_approval_example(self) -> None:
        code, payload = run_gate(EXAMPLES / "fail-invalid-approval")
        self.assertEqual(code, 1)
        self.assertIn("API-APPROVAL-001", rules(payload))
        self.assertIn("API-PENDING-001", rules(payload))
        self.assertEqual(payload["summary"]["invalid_exceptions"], 1)
        self.assertEqual(payload["summary"]["exceptions"], 0)

    def test_fail_plan_conflict_example(self) -> None:
        code, payload = run_gate(EXAMPLES / "fail-plan-conflict")
        self.assertEqual(code, 1)
        self.assertIn("API-PENDING-001", rules(payload))
        self.assertEqual(payload["summary"]["plans_conflicting"], 1)
        self.assertEqual(payload["summary"]["interfaces_pending"], 1)

    def test_fail_plan_invalid_example(self) -> None:
        code, payload = run_gate(EXAMPLES / "fail-plan-invalid")
        self.assertEqual(code, 1)
        self.assertIn("API-PLAN-001", rules(payload))
        self.assertIn("API-PENDING-001", rules(payload))
        self.assertEqual(payload["summary"]["plans_invalid"], 1)

    def test_fail_plan_evidence_example(self) -> None:
        code, payload = run_gate(EXAMPLES / "fail-plan-evidence")
        self.assertEqual(code, 1)
        self.assertIn("API-PENDING-001", rules(payload))
        self.assertEqual(payload["interfaces"][0]["status"], "pending_verification")
        self.assertIn("证据不足", payload["interfaces"][0]["rejection_reason"])

    def test_not_applicable_example(self) -> None:
        code, payload = run_gate(EXAMPLES / "not-applicable")
        self.assertEqual(code, 3)
        self.assertEqual(payload["status"], "not_applicable")
        self.assertEqual(payload["checked"], 0)
        self.assertEqual(payload["findings"], [])


class FallbackTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="api-latency-test-"))

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_exactly_3000_passes(self) -> None:
        root = make_root(
            self.tmp,
            [("GET", "/api/orders/{id}", "owner-a")],
            [sample(elapsed="3000", sample_id="s1")],
        )
        code, payload = run_gate(root)
        self.assertEqual(code, 0)
        self.assertEqual(payload["status"], "pass")
        self.assertEqual(payload["interfaces"][0]["threshold_ms"], "3000")
        self.assertEqual(payload["interfaces"][0]["comparator"], "<=")
        self.assertEqual(payload["interfaces"][0]["statistic"], "per_sample")
        self.assertEqual(payload["interfaces"][0]["basis_type"], "fallback")

    def test_3000_decimal_forms(self) -> None:
        root = make_root(
            self.tmp,
            [("GET", "/api/orders/{id}", "owner-a")],
            [
                sample(elapsed="3000.000", sample_id="s1"),
                sample(elapsed="2999.999", sample_id="s2"),
            ],
        )
        code, payload = run_gate(root)
        self.assertEqual(code, 0)
        self.assertEqual(payload["status"], "pass")

    def test_3000_001_fails(self) -> None:
        root = make_root(
            self.tmp,
            [("GET", "/api/orders/{id}", "owner-a")],
            [sample(elapsed="3000.001", sample_id="s1")],
        )
        code, payload = run_gate(root)
        self.assertEqual(code, 1)
        self.assertEqual(payload["status"], "fail")
        self.assertIn("API-TIME-001", rules(payload))
        self.assertEqual(payload["interfaces"][0]["over_limit_count"], 1)
        self.assertEqual(payload["summary"]["samples_over_limit"], 1)
        self.assertIn("3000.001", payload["interfaces"][0]["rejection_reason"])

    def test_mean_and_p95_cannot_hide_single_slow_sample(self) -> None:
        rows = [sample(elapsed="100", sample_id=f"s{i}") for i in range(1, 20)]
        rows.append(sample(elapsed="4000", sample_id="s20"))
        root = make_root(
            self.tmp,
            [("GET", "/api/orders/{id}", "owner-a")],
            rows,
        )
        code, payload = run_gate(root)
        self.assertEqual(code, 1)
        self.assertEqual(payload["status"], "fail")
        self.assertEqual(payload["interfaces"][0]["statistic"], "per_sample")
        self.assertEqual(payload["interfaces"][0]["over_limit_count"], 1)
        self.assertEqual(payload["summary"]["samples_over_limit"], 1)
        self.assertEqual(payload["summary"]["time_failures"], 1)
        failing = payload["interfaces"][0]["failing_samples"]
        self.assertEqual([f["sample_id"] for f in failing], ["s20"])
        self.assertIn("耗时 4000ms 超过阈值 3000ms", failing[0]["reasons"][0])

    def test_timeout_fails_even_with_fast_elapsed(self) -> None:
        root = make_root(
            self.tmp,
            [("GET", "/api/orders/{id}", "owner-a")],
            [sample(elapsed="10", http_status="", timed_out="true")],
        )
        code, payload = run_gate(root)
        self.assertEqual(code, 1)
        self.assertIn("API-TIMEOUT-001", rules(payload))
        self.assertEqual(payload["summary"]["samples_timeout"], 1)
        self.assertEqual(payload["interfaces"][0]["timeout_count"], 1)

    def test_http_non_2xx_fails(self) -> None:
        for status in ("301", "400", "404", "500", "503"):
            with self.subTest(status=status):
                root = make_root(
                    self.tmp / status,
                    [("GET", "/api/orders/{id}", "owner-a")],
                    [sample(http_status=status)],
                )
                code, payload = run_gate(root)
                self.assertEqual(code, 1)
                self.assertIn("API-HTTP-001", rules(payload))
                self.assertEqual(payload["summary"]["samples_http_failed"], 1)

    def test_http_2xx_passes(self) -> None:
        for status in ("200", "201", "204", "299"):
            with self.subTest(status=status):
                root = make_root(
                    self.tmp / status,
                    [("GET", "/api/orders/{id}", "owner-a")],
                    [sample(http_status=status)],
                )
                code, payload = run_gate(root)
                self.assertEqual(code, 0)
                self.assertEqual(payload["status"], "pass")

    def test_business_assertion_failure_fails(self) -> None:
        root = make_root(
            self.tmp,
            [("GET", "/api/orders/{id}", "owner-a")],
            [sample(business_ok="false")],
        )
        code, payload = run_gate(root)
        self.assertEqual(code, 1)
        self.assertIn("API-BUSINESS-001", rules(payload))
        self.assertEqual(payload["summary"]["samples_business_failed"], 1)

    def test_missing_interface_fails(self) -> None:
        root = make_root(
            self.tmp,
            [
                ("GET", "/api/orders/{id}", "owner-a"),
                ("POST", "/api/orders", "owner-b"),
            ],
            [sample()],
        )
        code, payload = run_gate(root)
        self.assertEqual(code, 1)
        self.assertIn("API-MISSING-001", rules(payload))
        self.assertEqual(payload["summary"]["interfaces_total"], 2)
        self.assertEqual(payload["summary"]["interfaces_covered"], 1)
        self.assertEqual(payload["summary"]["interfaces_missing"], 1)
        missing = [ir for ir in payload["interfaces"] if ir["missing"]]
        self.assertEqual(len(missing), 1)
        self.assertEqual(missing[0]["method"], "POST")
        self.assertEqual(missing[0]["owner"], "owner-b")
        self.assertEqual(missing[0]["status"], "missing")
        self.assertIn("漏测", missing[0]["rejection_reason"])

    def test_missing_samples_file_fails(self) -> None:
        root = make_root(
            self.tmp,
            [("GET", "/api/orders/{id}", "owner-a")],
            None,
            write_samples=False,
        )
        code, payload = run_gate(root)
        self.assertEqual(code, 1)
        self.assertIn("API-MISSING-001", rules(payload))
        self.assertEqual(payload["summary"]["interfaces_missing"], 1)

    def test_empty_samples_file_fails(self) -> None:
        root = make_root(
            self.tmp,
            [("GET", "/api/orders/{id}", "owner-a")],
            [],
        )
        code, payload = run_gate(root)
        self.assertEqual(code, 1)
        self.assertIn("API-MISSING-001", rules(payload))

    def test_not_applicable_empty_directory(self) -> None:
        root = self.tmp / "empty"
        root.mkdir()
        code, payload = run_gate(root)
        self.assertEqual(code, 3)
        self.assertEqual(payload["status"], "not_applicable")

    def test_backend_indicator_without_evidence_is_error(self) -> None:
        root = self.tmp / "backend-project"
        root.mkdir()
        (root / "pom.xml").write_text("<project/>\n", encoding="utf-8")
        code, payload = run_gate(root)
        self.assertEqual(code, 2)
        self.assertEqual(payload["status"], "error")
        self.assertIn("api-inventory.csv", payload["errors"][0])

    def test_backend_src_indicator_without_evidence_is_error(self) -> None:
        root = self.tmp / "backend-src"
        (root / "backend" / "src" / "main" / "java").mkdir(parents=True)
        code, payload = run_gate(root)
        self.assertEqual(code, 2)
        self.assertEqual(payload["status"], "error")

    def test_missing_inventory_with_samples_is_error(self) -> None:
        root = make_root(
            self.tmp,
            None,
            [sample()],
            write_inventory=False,
        )
        code, payload = run_gate(root)
        self.assertEqual(code, 2)
        self.assertEqual(payload["status"], "error")
        self.assertIn("api-inventory.csv", payload["errors"][0])

    def test_invalid_inventory_rows_are_errors(self) -> None:
        cases = {
            "duplicate": [
                ("GET", "/api/a", "owner-a"),
                ("GET", "/api/a", "owner-b"),
            ],
            "lowercase_method": [("get", "/api/a", "owner-a")],
            "wildcard_route": [("GET", "/api/*", "owner-a")],
            "query_route": [("GET", "/api/a?id=1", "owner-a")],
            "empty_owner": [("GET", "/api/a", "")],
        }
        for name, inventory in cases.items():
            with self.subTest(name=name):
                root = make_root(self.tmp / name, inventory, [])
                code, payload = run_gate(root)
                self.assertEqual(code, 2)
                self.assertEqual(payload["status"], "error")

    def test_invalid_sample_rows_are_errors(self) -> None:
        cases = {
            "duplicate_sample_id": [sample(sample_id="s1"), sample(sample_id="s1")],
            "unknown_interface": [sample(route="/api/other")],
            "negative_elapsed": [sample(elapsed="-1")],
            "nan_elapsed": [sample(elapsed="NaN")],
            "bad_bool": [sample(business_ok="yes")],
            "blank_http_not_timeout": [sample(http_status="", timed_out="false")],
            "bad_http": [sample(http_status="99")],
            "bad_http_text": [sample(http_status="ok")],
        }
        for name, rows in cases.items():
            with self.subTest(name=name):
                root = make_root(
                    self.tmp / name,
                    [("GET", "/api/orders/{id}", "owner-a")],
                    rows,
                )
                code, payload = run_gate(root)
                self.assertEqual(code, 2)
                self.assertEqual(payload["status"], "error")

    def test_bad_csv_header_is_error(self) -> None:
        root = self.tmp / "bad-header"
        root.mkdir()
        (root / "api-inventory.csv").write_text("method,route\nGET,/api/a\n", encoding="utf-8")
        (root / "api-samples.csv").write_text(
            "method,route,sample_id,elapsed_ms,http_status,business_ok,timed_out\n",
            encoding="utf-8",
        )
        code, payload = run_gate(root)
        self.assertEqual(code, 2)
        self.assertEqual(payload["status"], "error")

    def test_root_missing_is_error(self) -> None:
        code, payload = run_gate(self.tmp / "does-not-exist")
        self.assertEqual(code, 2)
        self.assertEqual(payload["status"], "error")

    def test_multiple_interfaces_are_sorted_and_counted(self) -> None:
        root = make_root(
            self.tmp,
            [
                ("POST", "/api/orders", "owner-b"),
                ("GET", "/api/orders/{id}", "owner-a"),
            ],
            [
                sample("POST", "/api/orders", "s1", "100"),
                sample("GET", "/api/orders/{id}", "s2", "200"),
            ],
        )
        code, payload = run_gate(root)
        self.assertEqual(code, 0)
        self.assertEqual(payload["checked"], 2)
        self.assertEqual(
            [(ir["method"], ir["route"]) for ir in payload["interfaces"]],
            [("GET", "/api/orders/{id}"), ("POST", "/api/orders")],
        )


class PlanTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="api-latency-plan-test-"))

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_plan_p95_pass_with_single_over_3s(self) -> None:
        rows = [sample(elapsed="100", sample_id=f"s{i}") for i in range(1, 20)]
        rows.append(sample(elapsed="4000", sample_id="s20"))
        root = make_root(
            self.tmp,
            [("GET", "/api/orders/{id}", "owner-a")],
            rows,
            plans={
                "api-latency-plan.json": plan(
                    response_time={
                        "threshold_ms": "3000",
                        "comparator": "<=",
                        "statistic": "p95",
                    }
                )
            },
        )
        code, payload = run_gate(root)
        self.assertEqual(code, 0)
        self.assertEqual(payload["status"], "pass")
        ir = payload["interfaces"][0]
        self.assertEqual(ir["basis_type"], "plan")
        self.assertEqual(ir["statistic"], "p95")
        self.assertEqual(ir["threshold_ms"], "3000")
        self.assertEqual(ir["over_limit_count"], 1)
        self.assertEqual(payload["summary"]["samples_over_limit"], 1)
        self.assertEqual(payload["summary"]["time_failures"], 0)
        self.assertEqual(ir["failing_samples"], [])
        self.assertIn("p95=", ir["actual_result"])
        self.assertEqual(payload["plans"][0]["plan_id"], "plan-1")

    def test_plan_p95_fail_with_two_over_3s(self) -> None:
        rows = [sample(elapsed="100", sample_id=f"s{i}") for i in range(1, 19)]
        rows.append(sample(elapsed="4000", sample_id="s19"))
        rows.append(sample(elapsed="4000", sample_id="s20"))
        root = make_root(
            self.tmp,
            [("GET", "/api/orders/{id}", "owner-a")],
            rows,
            plans={
                "api-latency-plan.json": plan(
                    response_time={
                        "threshold_ms": "3000",
                        "comparator": "<=",
                        "statistic": "p95",
                    }
                )
            },
        )
        code, payload = run_gate(root)
        self.assertEqual(code, 1)
        self.assertEqual(payload["status"], "fail")
        ir = payload["interfaces"][0]
        self.assertEqual(ir["time_status"], "fail")
        self.assertEqual(ir["over_limit_count"], 2)
        self.assertEqual(len(ir["failing_samples"]), 2)
        self.assertIn("p95", ir["rejection_reason"])

    def test_plan_p99_fails_with_single_over_3s(self) -> None:
        rows = [sample(elapsed="100", sample_id=f"s{i}") for i in range(1, 20)]
        rows.append(sample(elapsed="4000", sample_id="s20"))
        root = make_root(
            self.tmp,
            [("GET", "/api/orders/{id}", "owner-a")],
            rows,
            plans={
                "api-latency-plan.json": plan(
                    response_time={
                        "threshold_ms": "3000",
                        "comparator": "<=",
                        "statistic": "p99",
                    }
                )
            },
        )
        code, payload = run_gate(root)
        self.assertEqual(code, 1)
        self.assertEqual(payload["interfaces"][0]["time_status"], "fail")

    def test_plan_mean_pass_with_single_over_3s(self) -> None:
        rows = [sample(elapsed="100", sample_id=f"s{i}") for i in range(1, 20)]
        rows.append(sample(elapsed="4000", sample_id="s20"))
        root = make_root(
            self.tmp,
            [("GET", "/api/orders/{id}", "owner-a")],
            rows,
            plans={
                "api-latency-plan.json": plan(
                    response_time={
                        "threshold_ms": "2000",
                        "comparator": "<=",
                        "statistic": "mean",
                    }
                )
            },
        )
        code, payload = run_gate(root)
        self.assertEqual(code, 0)
        self.assertEqual(payload["interfaces"][0]["statistic"], "mean")
        self.assertEqual(payload["interfaces"][0]["over_limit_count"], 1)
        self.assertIn("mean=295ms", payload["interfaces"][0]["actual_result"])

    def test_plan_mean_fail(self) -> None:
        rows = [sample(elapsed="100", sample_id=f"s{i}") for i in range(1, 20)]
        rows.append(sample(elapsed="4000", sample_id="s20"))
        root = make_root(
            self.tmp,
            [("GET", "/api/orders/{id}", "owner-a")],
            rows,
            plans={
                "api-latency-plan.json": plan(
                    response_time={
                        "threshold_ms": "200",
                        "comparator": "<=",
                        "statistic": "mean",
                    }
                )
            },
        )
        code, payload = run_gate(root)
        self.assertEqual(code, 1)
        self.assertEqual(payload["interfaces"][0]["time_status"], "fail")
        self.assertEqual(len(payload["interfaces"][0]["failing_samples"]), 1)

    def test_plan_max_fail(self) -> None:
        root = make_root(
            self.tmp,
            [("GET", "/api/orders/{id}", "owner-a")],
            [sample(elapsed="4000")],
            plans={
                "api-latency-plan.json": plan(
                    response_time={
                        "threshold_ms": "3000",
                        "comparator": "<=",
                        "statistic": "max",
                    }
                )
            },
        )
        code, payload = run_gate(root)
        self.assertEqual(code, 1)
        self.assertEqual(payload["interfaces"][0]["time_status"], "fail")

    def test_plan_per_sample_fail(self) -> None:
        root = make_root(
            self.tmp,
            [("GET", "/api/orders/{id}", "owner-a")],
            [sample(elapsed="4000")],
            plans={
                "api-latency-plan.json": plan(
                    response_time={
                        "threshold_ms": "3000",
                        "comparator": "<=",
                        "statistic": "per_sample",
                    }
                )
            },
        )
        code, payload = run_gate(root)
        self.assertEqual(code, 1)
        self.assertEqual(payload["interfaces"][0]["time_status"], "fail")

    def test_plan_stricter_than_3s(self) -> None:
        root = make_root(
            self.tmp,
            [("GET", "/api/orders/{id}", "owner-a")],
            [sample(elapsed="1500")],
            plans={
                "api-latency-plan.json": plan(
                    response_time={
                        "threshold_ms": "1000",
                        "comparator": "<=",
                        "statistic": "per_sample",
                    }
                )
            },
        )
        code, payload = run_gate(root)
        self.assertEqual(code, 1)
        self.assertEqual(payload["interfaces"][0]["threshold_ms"], "1000")
        self.assertEqual(payload["interfaces"][0]["time_status"], "fail")

    def test_plan_wider_than_3s(self) -> None:
        root = make_root(
            self.tmp,
            [("GET", "/api/orders/{id}", "owner-a")],
            [sample(elapsed="4500")],
            plans={
                "api-latency-plan.json": plan(
                    response_time={
                        "threshold_ms": "5000",
                        "comparator": "<=",
                        "statistic": "per_sample",
                    }
                )
            },
        )
        code, payload = run_gate(root)
        self.assertEqual(code, 0)
        self.assertEqual(payload["status"], "pass")
        self.assertEqual(payload["interfaces"][0]["threshold_ms"], "5000")
        self.assertEqual(payload["interfaces"][0]["basis_type"], "plan")

    def test_plan_strict_comparator(self) -> None:
        root = make_root(
            self.tmp,
            [("GET", "/api/orders/{id}", "owner-a")],
            [sample(elapsed="3000")],
            plans={
                "api-latency-plan.json": plan(
                    response_time={
                        "threshold_ms": "3000",
                        "comparator": "<",
                        "statistic": "per_sample",
                    }
                )
            },
        )
        code, payload = run_gate(root)
        self.assertEqual(code, 1)
        self.assertEqual(payload["interfaces"][0]["comparator"], "<")
        self.assertEqual(payload["interfaces"][0]["time_status"], "fail")

    def test_plan_without_response_time_falls_back_to_3s(self) -> None:
        root = make_root(
            self.tmp,
            [("GET", "/api/orders/{id}", "owner-a")],
            [sample(elapsed="4000")],
            plans={"api-latency-plan.json": plan(response_time=None)},
        )
        code, payload = run_gate(root)
        self.assertEqual(code, 1)
        self.assertEqual(payload["interfaces"][0]["basis_type"], "fallback")
        self.assertEqual(payload["interfaces"][0]["threshold_ms"], "3000")
        self.assertTrue(any("未规定响应时间" in w for w in payload["warnings"]))

    def test_plan_without_response_time_uses_valid_approval(self) -> None:
        root = make_root(
            self.tmp,
            [("GET", "/api/orders/{id}", "owner-a")],
            [sample(elapsed="4500")],
            plans={"api-latency-plan.json": plan(response_time=None)},
            approvals=approvals_doc([approval(max_ms="5000")]),
        )
        code, payload = run_gate(root)
        self.assertEqual(code, 0)
        self.assertEqual(payload["interfaces"][0]["basis_type"], "approval")
        self.assertEqual(payload["summary"]["exceptions_used"], 1)

    def test_plan_response_time_wins_over_approval(self) -> None:
        root = make_root(
            self.tmp,
            [("GET", "/api/orders/{id}", "owner-a")],
            [sample(elapsed="4000")],
            plans={
                "api-latency-plan.json": plan(
                    response_time={
                        "threshold_ms": "3000",
                        "comparator": "<=",
                        "statistic": "per_sample",
                    }
                )
            },
            approvals=approvals_doc([approval(max_ms="5000")]),
        )
        code, payload = run_gate(root)
        self.assertEqual(code, 1)
        self.assertEqual(payload["interfaces"][0]["basis_type"], "plan")
        self.assertEqual(payload["summary"]["exceptions_used"], 0)
        self.assertTrue(any("按方案判定" in w for w in payload["warnings"]))

    def test_plan_partial_scope_other_interface_falls_back(self) -> None:
        root = make_root(
            self.tmp,
            [
                ("GET", "/api/orders/{id}", "owner-a"),
                ("POST", "/api/orders", "owner-b"),
            ],
            [
                sample("GET", "/api/orders/{id}", "s1", "4500"),
                sample("POST", "/api/orders", "s2", "4000"),
            ],
            plans={
                "api-latency-plan.json": plan(
                    scope={"interfaces": [{"method": "GET", "route": "/api/orders/{id}"}]},
                    response_time={
                        "threshold_ms": "5000",
                        "comparator": "<=",
                        "statistic": "per_sample",
                    },
                )
            },
        )
        code, payload = run_gate(root)
        self.assertEqual(code, 1)
        by_key = {(ir["method"], ir["route"]): ir for ir in payload["interfaces"]}
        self.assertEqual(by_key[("GET", "/api/orders/{id}")]["basis_type"], "plan")
        self.assertEqual(by_key[("GET", "/api/orders/{id}")]["status"], "pass")
        self.assertEqual(by_key[("POST", "/api/orders")]["basis_type"], "fallback")
        self.assertEqual(by_key[("POST", "/api/orders")]["status"], "fail")

    def test_plan_scope_unknown_interface_invalidates_plan(self) -> None:
        root = make_root(
            self.tmp,
            [("GET", "/api/orders/{id}", "owner-a")],
            [sample(elapsed="100")],
            plans={
                "api-latency-plan.json": plan(
                    scope={"interfaces": [{"method": "GET", "route": "/api/unknown"}]},
                    response_time={
                        "threshold_ms": "5000",
                        "comparator": "<=",
                        "statistic": "per_sample",
                    },
                )
            },
        )
        code, payload = run_gate(root)
        self.assertEqual(code, 1)
        self.assertIn("API-PLAN-001", rules(payload))
        self.assertEqual(payload["summary"]["plans_invalid"], 1)
        self.assertEqual(payload["interfaces"][0]["status"], "pass")

    def test_plan_conditions_min_samples_insufficient_is_pending(self) -> None:
        root = make_root(
            self.tmp,
            [("GET", "/api/orders/{id}", "owner-a")],
            [sample(elapsed="100", sample_id="s1"), sample(elapsed="100", sample_id="s2")],
            plans={
                "api-latency-plan.json": plan(
                    response_time={
                        "threshold_ms": "3000",
                        "comparator": "<=",
                        "statistic": "p95",
                        "conditions": {"min_samples": 20},
                    }
                )
            },
        )
        code, payload = run_gate(root)
        self.assertEqual(code, 1)
        self.assertIn("API-PENDING-001", rules(payload))
        ir = payload["interfaces"][0]
        self.assertEqual(ir["status"], "pending_verification")
        self.assertEqual(ir["time_status"], "pending_verification")
        self.assertEqual(ir["basis_type"], "pending")
        self.assertIn("证据不足", ir["rejection_reason"])
        self.assertIn("待核实", ir["actual_result"])

    def test_plan_conditions_min_samples_met(self) -> None:
        rows = [sample(elapsed="100", sample_id=f"s{i}") for i in range(1, 21)]
        root = make_root(
            self.tmp,
            [("GET", "/api/orders/{id}", "owner-a")],
            rows,
            plans={
                "api-latency-plan.json": plan(
                    response_time={
                        "threshold_ms": "3000",
                        "comparator": "<=",
                        "statistic": "p95",
                        "conditions": {"min_samples": 20},
                    }
                )
            },
        )
        code, payload = run_gate(root)
        self.assertEqual(code, 0)
        self.assertEqual(payload["interfaces"][0]["status"], "pass")

    def test_plan_conditions_cannot_relax_correctness(self) -> None:
        root = make_root(
            self.tmp,
            [("GET", "/api/orders/{id}", "owner-a")],
            [sample(elapsed="100", business_ok="false")],
            plans={
                "api-latency-plan.json": plan(
                    response_time={
                        "threshold_ms": "5000",
                        "comparator": "<=",
                        "statistic": "per_sample",
                        "conditions": {"require_business_ok": True},
                    }
                )
            },
        )
        code, payload = run_gate(root)
        self.assertEqual(code, 1)
        self.assertIn("API-BUSINESS-001", rules(payload))

    def test_plan_conditions_cannot_disable_business_check(self) -> None:
        root = make_root(
            self.tmp,
            [("GET", "/api/orders/{id}", "owner-a")],
            [sample(elapsed="100")],
            plans={
                "api-latency-plan.json": plan(
                    response_time={
                        "threshold_ms": "5000",
                        "comparator": "<=",
                        "statistic": "per_sample",
                        "conditions": {"require_business_ok": False},
                    }
                )
            },
        )
        code, payload = run_gate(root)
        self.assertEqual(code, 1)
        self.assertIn("API-PLAN-001", rules(payload))
        self.assertIn("API-PENDING-001", rules(payload))

    def test_plan_conditions_unknown_condition_is_pending(self) -> None:
        root = make_root(
            self.tmp,
            [("GET", "/api/orders/{id}", "owner-a")],
            [sample(elapsed="100")],
            plans={
                "api-latency-plan.json": plan(
                    response_time={
                        "threshold_ms": "5000",
                        "comparator": "<=",
                        "statistic": "per_sample",
                        "conditions": {"environment": "prod"},
                    }
                )
            },
        )
        code, payload = run_gate(root)
        self.assertEqual(code, 1)
        self.assertIn("API-PLAN-001", rules(payload))
        self.assertIn("API-PENDING-001", rules(payload))
        self.assertEqual(payload["interfaces"][0]["status"], "pending_verification")

    def test_plan_conditions_min_samples_zero_invalid(self) -> None:
        root = make_root(
            self.tmp,
            [("GET", "/api/orders/{id}", "owner-a")],
            [sample(elapsed="100")],
            plans={
                "api-latency-plan.json": plan(
                    response_time={
                        "threshold_ms": "5000",
                        "comparator": "<=",
                        "statistic": "per_sample",
                        "conditions": {"min_samples": 0},
                    }
                )
            },
        )
        code, payload = run_gate(root)
        self.assertEqual(code, 1)
        self.assertIn("API-PLAN-001", rules(payload))

    def test_non_effective_plans_are_ignored(self) -> None:
        for status in ("draft", "superseded", "example", "revoked"):
            with self.subTest(status=status):
                root = make_root(
                    self.tmp / status,
                    [("GET", "/api/orders/{id}", "owner-a")],
                    [sample(elapsed="4000")],
                    plans={"api-latency-plan.json": plan(status=status)},
                )
                code, payload = run_gate(root)
                self.assertEqual(code, 1)
                self.assertEqual(payload["summary"]["plans_ignored"], 1)
                self.assertEqual(payload["summary"]["plans_effective"], 0)
                self.assertNotIn("API-PLAN-001", rules(payload))
                self.assertEqual(payload["interfaces"][0]["basis_type"], "fallback")
                self.assertTrue(any("已忽略" in w for w in payload["warnings"]))

    def test_non_effective_plan_does_not_override_fallback(self) -> None:
        root = make_root(
            self.tmp,
            [("GET", "/api/orders/{id}", "owner-a")],
            [sample(elapsed="100")],
            plans={"api-latency-plan.json": plan(status="draft")},
        )
        code, payload = run_gate(root)
        self.assertEqual(code, 0)
        self.assertEqual(payload["interfaces"][0]["basis_type"], "fallback")

    def test_plan_conflict_is_pending(self) -> None:
        root = make_root(
            self.tmp,
            [("GET", "/api/orders/{id}", "owner-a")],
            [sample(elapsed="100")],
            plans={
                "api-latency-plan.json": plan(
                    plan_id="plan-a",
                    response_time={
                        "threshold_ms": "3000",
                        "comparator": "<=",
                        "statistic": "per_sample",
                    },
                ),
                "api-latency-plans/plan-b.json": plan(
                    plan_id="plan-b",
                    response_time={
                        "threshold_ms": "5000",
                        "comparator": "<=",
                        "statistic": "per_sample",
                    },
                ),
            },
        )
        code, payload = run_gate(root)
        self.assertEqual(code, 1)
        self.assertIn("API-PENDING-001", rules(payload))
        self.assertEqual(payload["summary"]["plans_conflicting"], 1)
        self.assertEqual(payload["summary"]["interfaces_pending"], 1)
        self.assertEqual(payload["interfaces"][0]["status"], "pending_verification")
        self.assertIn("要求冲突", payload["interfaces"][0]["rejection_reason"])

    def test_plan_conflict_only_when_both_cover_interface(self) -> None:
        root = make_root(
            self.tmp,
            [
                ("GET", "/api/orders/{id}", "owner-a"),
                ("POST", "/api/orders", "owner-b"),
            ],
            [
                sample("GET", "/api/orders/{id}", "s1", "100"),
                sample("POST", "/api/orders", "s2", "100"),
            ],
            plans={
                "api-latency-plan.json": plan(
                    plan_id="plan-a",
                    scope={"interfaces": [{"method": "GET", "route": "/api/orders/{id}"}]},
                    response_time={
                        "threshold_ms": "3000",
                        "comparator": "<=",
                        "statistic": "per_sample",
                    },
                ),
                "api-latency-plans/plan-b.json": plan(
                    plan_id="plan-b",
                    scope={"interfaces": [{"method": "POST", "route": "/api/orders"}]},
                    response_time={
                        "threshold_ms": "5000",
                        "comparator": "<=",
                        "statistic": "per_sample",
                    },
                ),
            },
        )
        code, payload = run_gate(root)
        self.assertEqual(code, 0)
        self.assertEqual(payload["summary"]["plans_conflicting"], 0)

    def test_invalid_plan_fields_are_pending_not_fallback(self) -> None:
        base_rt = {
            "threshold_ms": "5000",
            "comparator": "<=",
            "statistic": "per_sample",
        }
        cases = {
            "missing_scope": plan(scope={}, response_time=base_rt),
            "unknown_status": plan(status="active", response_time=base_rt),
            "unknown_field": plan(response_time=base_rt, extra_field="x"),
            "unknown_response_field": plan(
                response_time={**base_rt, "drop_failures": True}
            ),
            "unknown_scope_field": plan(
                scope={
                    "interfaces": [{"method": "GET", "route": "/api/orders/{id}"}],
                    "all": True,
                },
                response_time=base_rt,
            ),
            "bad_threshold_zero": plan(
                response_time={**base_rt, "threshold_ms": "0"}
            ),
            "bad_threshold_negative": plan(
                response_time={**base_rt, "threshold_ms": "-1"}
            ),
            "bad_threshold_text": plan(
                response_time={**base_rt, "threshold_ms": "fast"}
            ),
            "bad_comparator": plan(
                response_time={**base_rt, "comparator": ">="}
            ),
            "bad_statistic": plan(
                response_time={**base_rt, "statistic": "p100"}
            ),
            "owner_self_approval": plan(
                approved_by="owner-a", response_time=base_rt
            ),
            "non_human_approver": plan(
                approved_by="worker", response_time=base_rt
            ),
            "placeholder_source": plan(source="TBD", response_time=base_rt),
            "placeholder_version": plan(version="<version>", response_time=base_rt),
            "placeholder_plan_id": plan(plan_id="example", response_time=base_rt),
            "expired": plan(
                approved_at=iso(-10), expires_at=iso(-1), response_time=base_rt
            ),
            "future_approved_at": plan(
                approved_at=iso(1), expires_at=iso(30), response_time=base_rt
            ),
            "expires_before_approved": plan(
                approved_at=iso(-1), expires_at=iso(-2), response_time=base_rt
            ),
            "bad_schema_version": plan(response_time=base_rt, schema_version=2),
            "scope_duplicate": plan(
                scope={
                    "interfaces": [
                        {"method": "GET", "route": "/api/orders/{id}"},
                        {"method": "GET", "route": "/api/orders/{id}"},
                    ]
                },
                response_time=base_rt,
            ),
            "scope_bad_method": plan(
                scope={"interfaces": [{"method": "get", "route": "/api/orders/{id}"}]},
                response_time=base_rt,
            ),
            "scope_wildcard": plan(
                scope={"interfaces": [{"method": "GET", "route": "/api/*"}]},
                response_time=base_rt,
            ),
        }
        for name, plan_data in cases.items():
            with self.subTest(name=name):
                root = make_root(
                    self.tmp / name,
                    [("GET", "/api/orders/{id}", "owner-a")],
                    [sample(elapsed="100")],
                    plans={"api-latency-plan.json": plan_data},
                )
                code, payload = run_gate(root)
                self.assertEqual(code, 1)
                self.assertIn("API-PLAN-001", rules(payload))
                self.assertIn("API-PENDING-001", rules(payload))
                self.assertEqual(
                    payload["interfaces"][0]["status"], "pending_verification"
                )

    def test_plan_invalid_json_is_error(self) -> None:
        root = make_root(
            self.tmp,
            [("GET", "/api/orders/{id}", "owner-a")],
            [sample()],
        )
        (root / "api-latency-plan.json").write_text("{not json", encoding="utf-8")
        code, payload = run_gate(root)
        self.assertEqual(code, 2)
        self.assertEqual(payload["status"], "error")

    def test_plan_path_is_directory_is_error(self) -> None:
        root = make_root(
            self.tmp,
            [("GET", "/api/orders/{id}", "owner-a")],
            [sample()],
        )
        (root / "api-latency-plan.json").mkdir()
        code, payload = run_gate(root)
        self.assertEqual(code, 2)
        self.assertEqual(payload["status"], "error")

    def test_plan_top_level_not_object_is_error(self) -> None:
        root = make_root(
            self.tmp,
            [("GET", "/api/orders/{id}", "owner-a")],
            [sample()],
            plans={"api-latency-plan.json": []},
        )
        code, payload = run_gate(root)
        self.assertEqual(code, 2)
        self.assertEqual(payload["status"], "error")


class ApprovalTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="api-latency-approval-test-"))

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_valid_approval_relaxes_time_only_for_exact_interface(self) -> None:
        root = make_root(
            self.tmp,
            [("GET", "/api/orders/{id}", "owner-a")],
            [sample(elapsed="4500")],
            approvals=approvals_doc([approval(max_ms="5000")]),
        )
        code, payload = run_gate(root)
        self.assertEqual(code, 0)
        self.assertEqual(payload["status"], "pass")
        ir = payload["interfaces"][0]
        self.assertEqual(ir["basis_type"], "approval")
        self.assertEqual(ir["threshold_ms"], "5000")
        self.assertEqual(ir["comparator"], "<=")
        self.assertEqual(ir["statistic"], "per_sample")
        self.assertEqual(payload["summary"]["exceptions"], 1)
        self.assertEqual(payload["summary"]["exceptions_used"], 1)
        self.assertEqual(payload["exceptions"][0]["approver"], "human-reviewer")

    def test_approval_new_limit_boundary(self) -> None:
        root = make_root(
            self.tmp,
            [("GET", "/api/orders/{id}", "owner-a")],
            [
                sample(elapsed="5000", sample_id="s1"),
                sample(elapsed="5000.001", sample_id="s2"),
            ],
            approvals=approvals_doc([approval(max_ms="5000")]),
        )
        code, payload = run_gate(root)
        self.assertEqual(code, 1)
        self.assertEqual(payload["interfaces"][0]["over_limit_count"], 1)
        self.assertEqual(payload["interfaces"][0]["failing_samples"][0]["sample_id"], "s2")

    def test_approval_without_max_ms_has_no_time_limit(self) -> None:
        root = make_root(
            self.tmp,
            [("GET", "/api/orders/{id}", "owner-a")],
            [sample(elapsed="99999")],
            approvals=approvals_doc([approval(max_ms=None)]),
        )
        code, payload = run_gate(root)
        self.assertEqual(code, 0)
        ir = payload["interfaces"][0]
        self.assertEqual(ir["basis_type"], "approval_no_limit")
        self.assertEqual(ir["time_status"], "exception_no_limit")
        self.assertIn("未设新上限", ir["actual_result"])

    def test_approval_cannot_relax_timeout_http_or_business(self) -> None:
        cases = {
            "timeout": sample(elapsed="10", http_status="", timed_out="true"),
            "http": sample(elapsed="10", http_status="500"),
            "business": sample(elapsed="10", business_ok="false"),
        }
        for name, row in cases.items():
            with self.subTest(name=name):
                root = make_root(
                    self.tmp / name,
                    [("GET", "/api/orders/{id}", "owner-a")],
                    [row],
                    approvals=approvals_doc([approval(max_ms="5000")]),
                )
                code, payload = run_gate(root)
                self.assertEqual(code, 1)
                self.assertEqual(payload["interfaces"][0]["status"], "fail")

    def test_approval_does_not_cover_other_method_or_route(self) -> None:
        root = make_root(
            self.tmp,
            [
                ("GET", "/api/orders/{id}", "owner-a"),
                ("POST", "/api/orders/{id}", "owner-a"),
                ("GET", "/api/orders", "owner-a"),
            ],
            [
                sample("GET", "/api/orders/{id}", "s1", "4500"),
                sample("POST", "/api/orders/{id}", "s2", "4500"),
                sample("GET", "/api/orders", "s3", "4500"),
            ],
            approvals=approvals_doc([approval(max_ms="5000")]),
        )
        code, payload = run_gate(root)
        self.assertEqual(code, 1)
        by_key = {(ir["method"], ir["route"]): ir for ir in payload["interfaces"]}
        self.assertEqual(by_key[("GET", "/api/orders/{id}")]["status"], "pass")
        self.assertEqual(by_key[("POST", "/api/orders/{id}")]["status"], "fail")
        self.assertEqual(by_key[("GET", "/api/orders")]["status"], "fail")
        self.assertEqual(payload["summary"]["exceptions_used"], 1)

    def test_approval_cannot_be_wildcard_or_query(self) -> None:
        cases = {
            "wildcard": approval(route="/api/*"),
            "query": approval(route="/api/orders/{id}?x=1"),
            "lowercase_method": approval(method="get"),
            "unknown_interface": approval(route="/api/unknown"),
        }
        for name, item in cases.items():
            with self.subTest(name=name):
                root = make_root(
                    self.tmp / name,
                    [("GET", "/api/orders/{id}", "owner-a")],
                    [sample(elapsed="100")],
                    approvals=approvals_doc([item]),
                )
                code, payload = run_gate(root)
                self.assertEqual(code, 1)
                self.assertIn("API-APPROVAL-001", rules(payload))
                self.assertEqual(payload["summary"]["invalid_exceptions"], 1)

    def test_approval_owner_self_approval_is_invalid(self) -> None:
        root = make_root(
            self.tmp,
            [("GET", "/api/orders/{id}", "owner-a")],
            [sample(elapsed="100")],
            approvals=approvals_doc([approval(approver="owner-a")]),
        )
        code, payload = run_gate(root)
        self.assertEqual(code, 1)
        self.assertIn("API-APPROVAL-001", rules(payload))
        self.assertIn("owner 自批", payload["invalid_exceptions"][0]["errors"][0])

    def test_approval_non_human_approver_is_invalid(self) -> None:
        for approver in ("worker", "agent", "bot", "self", "example", "TBD"):
            with self.subTest(approver=approver):
                root = make_root(
                    self.tmp / approver,
                    [("GET", "/api/orders/{id}", "owner-a")],
                    [sample(elapsed="100")],
                    approvals=approvals_doc([approval(approver=approver)]),
                )
                code, payload = run_gate(root)
                self.assertEqual(code, 1)
                self.assertIn("API-APPROVAL-001", rules(payload))

    def test_approval_placeholder_basis_is_invalid(self) -> None:
        for index, basis in enumerate(("", "TBD", "todo", "示例", "<reason>")):
            with self.subTest(basis=basis):
                root = make_root(
                    self.tmp / f"placeholder-{index}",
                    [("GET", "/api/orders/{id}", "owner-a")],
                    [sample(elapsed="100")],
                    approvals=approvals_doc([approval(basis=basis)]),
                )
                code, payload = run_gate(root)
                self.assertEqual(code, 1)
                self.assertIn("API-APPROVAL-001", rules(payload))

    def test_approval_time_bounds_are_enforced(self) -> None:
        cases = {
            "expired": approval(approved_at=iso(-10), expires_at=iso(-1)),
            "future_approved_at": approval(approved_at=iso(1), expires_at=iso(30)),
            "expires_before_approved": approval(approved_at=iso(-1), expires_at=iso(-2)),
            "missing_approved_at": approval(approved_at=""),
            "missing_expires_at": approval(expires_at=""),
            "no_timezone": approval(approved_at="2026-01-01T00:00:00"),
        }
        for name, item in cases.items():
            with self.subTest(name=name):
                root = make_root(
                    self.tmp / name,
                    [("GET", "/api/orders/{id}", "owner-a")],
                    [sample(elapsed="100")],
                    approvals=approvals_doc([item]),
                )
                code, payload = run_gate(root)
                self.assertEqual(code, 1)
                self.assertIn("API-APPROVAL-001", rules(payload))

    def test_approval_bad_max_ms_is_invalid(self) -> None:
        for max_ms in ("0", "-1", "fast", "NaN"):
            with self.subTest(max_ms=max_ms):
                root = make_root(
                    self.tmp / max_ms,
                    [("GET", "/api/orders/{id}", "owner-a")],
                    [sample(elapsed="100")],
                    approvals=approvals_doc([approval(max_ms=max_ms)]),
                )
                code, payload = run_gate(root)
                self.assertEqual(code, 1)
                self.assertIn("API-APPROVAL-001", rules(payload))

    def test_duplicate_approval_is_invalid(self) -> None:
        root = make_root(
            self.tmp,
            [("GET", "/api/orders/{id}", "owner-a")],
            [sample(elapsed="100")],
            approvals=approvals_doc([approval(), approval()]),
        )
        code, payload = run_gate(root)
        self.assertEqual(code, 1)
        self.assertIn("API-APPROVAL-001", rules(payload))
        self.assertEqual(payload["summary"]["invalid_exceptions"], 1)

    def test_unknown_approval_field_is_invalid(self) -> None:
        root = make_root(
            self.tmp,
            [("GET", "/api/orders/{id}", "owner-a")],
            [sample(elapsed="100")],
            approvals=approvals_doc([approval(extra_field="x")]),
        )
        code, payload = run_gate(root)
        self.assertEqual(code, 1)
        self.assertIn("API-APPROVAL-001", rules(payload))

    def test_invalid_approval_for_interface_blocks_even_fast_sample(self) -> None:
        root = make_root(
            self.tmp,
            [("GET", "/api/orders/{id}", "owner-a")],
            [sample(elapsed="100")],
            approvals=approvals_doc([approval(approver="owner-a")]),
        )
        code, payload = run_gate(root)
        self.assertEqual(code, 1)
        self.assertIn("API-APPROVAL-001", rules(payload))
        self.assertIn("API-PENDING-001", rules(payload))
        self.assertEqual(payload["interfaces"][0]["status"], "pending_verification")

    def test_invalid_approval_for_unknown_interface_fails_globally(self) -> None:
        root = make_root(
            self.tmp,
            [("GET", "/api/orders/{id}", "owner-a")],
            [sample(elapsed="100")],
            approvals=approvals_doc([approval(route="/api/unknown")]),
        )
        code, payload = run_gate(root)
        self.assertEqual(code, 1)
        self.assertIn("API-APPROVAL-001", rules(payload))
        self.assertEqual(payload["interfaces"][0]["status"], "pass")

    def test_approvals_top_level_unknown_field_is_error(self) -> None:
        root = make_root(
            self.tmp,
            [("GET", "/api/orders/{id}", "owner-a")],
            [sample(elapsed="100")],
            approvals={"schema_version": 1, "approvals": [], "default_max_ms": 5000},
        )
        code, payload = run_gate(root)
        self.assertEqual(code, 2)
        self.assertEqual(payload["status"], "error")

    def test_approvals_bad_schema_is_error(self) -> None:
        root = make_root(
            self.tmp,
            [("GET", "/api/orders/{id}", "owner-a")],
            [sample(elapsed="100")],
            approvals={"schema_version": 2, "approvals": []},
        )
        code, payload = run_gate(root)
        self.assertEqual(code, 2)
        self.assertEqual(payload["status"], "error")

    def test_approvals_not_list_is_error(self) -> None:
        root = make_root(
            self.tmp,
            [("GET", "/api/orders/{id}", "owner-a")],
            [sample(elapsed="100")],
            approvals={"schema_version": 1, "approvals": {}},
        )
        code, payload = run_gate(root)
        self.assertEqual(code, 2)
        self.assertEqual(payload["status"], "error")

    def test_approvals_path_is_directory_is_error(self) -> None:
        root = make_root(
            self.tmp,
            [("GET", "/api/orders/{id}", "owner-a")],
            [sample(elapsed="100")],
        )
        (root / "api-latency-approvals.json").mkdir()
        code, payload = run_gate(root)
        self.assertEqual(code, 2)
        self.assertEqual(payload["status"], "error")


class ReportTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="api-latency-report-test-"))

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_json_contract(self) -> None:
        root = make_root(
            self.tmp,
            [("GET", "/api/orders/{id}", "owner-a")],
            [sample(elapsed="4000")],
        )
        code, payload = run_gate(root)
        self.assertEqual(code, 1)
        for key in (
            "profile",
            "version",
            "status",
            "checked",
            "findings",
            "errors",
            "warnings",
            "summary",
            "interfaces",
            "exceptions",
            "invalid_exceptions",
            "plans",
            "actual_conclusion",
            "expected_conclusion",
        ):
            self.assertIn(key, payload)
        self.assertEqual(payload["profile"], "api_latency")
        self.assertEqual(payload["checked"], 1)
        for item in payload["findings"]:
            self.assertEqual(set(item.keys()), {"rule", "path", "line", "message"})
            self.assertIsInstance(item["line"], int)

    def test_markdown_report_contains_per_interface_evidence(self) -> None:
        root = make_root(
            self.tmp,
            [
                ("GET", "/api/orders/{id}", "owner-a"),
                ("POST", "/api/orders", "owner-b"),
            ],
            [sample("GET", "/api/orders/{id}", "s1", "4000")],
        )
        out = self.tmp / "report.md"
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = check.main(["--root", str(root), "--markdown", str(out)])
        self.assertEqual(code, 1)
        text = out.read_text(encoding="utf-8")
        self.assertIn("# 后端接口性能门禁报告", text)
        self.assertIn("结论：不通过", text)
        self.assertIn("GET /api/orders/{id}", text)
        self.assertIn("owner-a", text)
        self.assertIn("默认兜底 3s", text)
        self.assertIn("max=4000ms", text)
        self.assertIn("打回理由", text)
        self.assertIn("同场景复测要求", text)
        self.assertIn("漏测接口", text)
        self.assertIn("例外与授权", text)
        self.assertIn("适用性能方案", text)
        self.assertIn("待核实", text)
        self.assertIn("s1", text)
        self.assertIn("4000", text)
        self.assertIn("| POST | /api/orders | owner-b |", text)
        self.assertIn("无样本", text)

    def test_markdown_report_for_plan_and_approval(self) -> None:
        root = make_root(
            self.tmp,
            [
                ("GET", "/api/orders/{id}", "owner-a"),
                ("POST", "/api/orders", "owner-b"),
            ],
            [
                sample("GET", "/api/orders/{id}", "s1", "4500"),
                sample("POST", "/api/orders", "s2", "4500"),
            ],
            plans={
                "api-latency-plan.json": plan(
                    plan_id="plan-p95",
                    version="2.0",
                    source="docs/performance-testing.md#p95",
                    scope={"interfaces": [{"method": "GET", "route": "/api/orders/{id}"}]},
                    response_time={
                        "threshold_ms": "5000",
                        "comparator": "<=",
                        "statistic": "p95",
                    },
                )
            },
            approvals=approvals_doc(
                [approval(method="POST", route="/api/orders", max_ms="5000")]
            ),
        )
        out = self.tmp / "report.md"
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = check.main(["--root", str(root), "--markdown", str(out)])
        self.assertEqual(code, 0)
        text = out.read_text(encoding="utf-8")
        self.assertIn("结论：通过", text)
        self.assertIn("plan-p95@2.0", text)
        self.assertIn("docs/performance-testing.md#p95", text)
        self.assertIn("p95", text)
        self.assertIn("人类逐接口授权", text)
        self.assertIn("human-reviewer", text)
        self.assertIn("5000", text)

    def test_markdown_stdout_and_json_conflict(self) -> None:
        root = make_root(
            self.tmp,
            [("GET", "/api/orders/{id}", "owner-a")],
            [sample()],
        )
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = check.main(["--root", str(root), "--markdown", "-"])
        self.assertEqual(code, 0)
        self.assertIn("# 后端接口性能门禁报告", buffer.getvalue())

        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = check.main(["--root", str(root), "--markdown", "-", "--json"])
        self.assertEqual(code, 2)
        payload = json.loads(buffer.getvalue())
        self.assertEqual(payload["status"], "error")

    def test_markdown_error_and_not_applicable(self) -> None:
        empty = self.tmp / "empty"
        empty.mkdir()
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = check.main(["--root", str(empty)])
        self.assertEqual(code, 3)
        self.assertIn("不适用", buffer.getvalue())

        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = check.main(["--root", str(self.tmp / "missing")])
        self.assertEqual(code, 2)
        self.assertIn("错误", buffer.getvalue())

    def test_markdown_write_failure_is_error(self) -> None:
        root = make_root(
            self.tmp,
            [("GET", "/api/orders/{id}", "owner-a")],
            [sample()],
        )
        bad_out = self.tmp / "dir-as-file"
        bad_out.mkdir()
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = check.main(["--root", str(root), "--markdown", str(bad_out)])
        self.assertEqual(code, 2)
        self.assertIn("无法写入 Markdown 报告", buffer.getvalue())


if __name__ == "__main__":
    unittest.main()
