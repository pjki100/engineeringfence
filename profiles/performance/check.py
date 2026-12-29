#!/usr/bin/env python3
"""Offline performance budget and test-protocol gate.

This checker never generates load, never connects to a network or database,
and never executes anything found in the scanned files. It only reads a small
set of JSON/CSV/Markdown artifacts under --root and recomputes metrics from raw
samples.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

PROFILE = "performance"
EXIT_PASS = 0
EXIT_FAIL = 1
EXIT_ERROR = 2
EXIT_NOT_APPLICABLE = 3

PLACEHOLDER_RE = re.compile(
    r"^(?:tbd|todo|n/?a|none|null|待定|未知|未填|占位|示例|example|placeholder|<.*>|\$\{.*\})$",
    re.IGNORECASE,
)

SUPPORTED_METRICS: dict[str, set[str]] = {
    "latency_ms": {"p50", "p75", "p95", "p99"},
    "error_rate": {"rate"},
    "dropped_ratio": {"rate"},
    "throughput_rps": {"rate"},
    "loadgen_cpu_percent": {"value", "max"},
    "loadgen_memory_percent": {"value", "max"},
    "app_cpu_percent": {"value", "max"},
    "app_memory_percent": {"value", "max"},
    "db_cpu_percent": {"value", "max"},
    "db_memory_percent": {"value", "max"},
    "slow_sql_count": {"count", "max"},
    "lcp_ms": {"p75"},
    "inp_ms": {"p75"},
    "cls": {"p75"},
    "ttfb_ms": {"p75"},
    "miniapp_launch_ms": {"p75"},
    "setdata_calls_per_sec": {"max"},
    "setdata_kb": {"max"},
    "wxml_nodes": {"max"},
    "completed_iterations": {"count"},
    "failed_iterations": {"count"},
    "sample_count": {"count"},
    "scheduled_iterations": {"count"},
    "dropped_iterations": {"count"},
}

EXPECTED_UNITS: dict[str, str] = {
    "latency_ms": "ms",
    "error_rate": "ratio",
    "dropped_ratio": "ratio",
    "throughput_rps": "rps",
    "loadgen_cpu_percent": "percent",
    "loadgen_memory_percent": "percent",
    "app_cpu_percent": "percent",
    "app_memory_percent": "percent",
    "db_cpu_percent": "percent",
    "db_memory_percent": "percent",
    "slow_sql_count": "count",
    "lcp_ms": "ms",
    "inp_ms": "ms",
    "cls": "score",
    "ttfb_ms": "ms",
    "miniapp_launch_ms": "ms",
    "setdata_calls_per_sec": "count",
    "setdata_kb": "kb",
    "wxml_nodes": "count",
    "completed_iterations": "count",
    "failed_iterations": "count",
    "sample_count": "count",
    "scheduled_iterations": "count",
    "dropped_iterations": "count",
}

OPS = {"<=", "<", ">=", ">", "=="}
ALLOWED_CONCLUSIONS = {
    "baseline_established",
    "pass",
    "fail",
    "invalid",
    "insufficient_evidence",
}
ALLOWED_SOURCES = {"sla", "baseline", "team"}
ALLOWED_PERCENTILE_METHODS = {"nearest_rank", "linear"}
REQUIRED_RAW_COLUMNS = {
    "iteration_id",
    "scenario",
    "start_ms",
    "end_ms",
    "latency_ms",
    "status",
    "success",
}


class GateError(Exception):
    """Input or parse error that should exit with code 2."""


@dataclass
class Finding:
    rule: str
    path: str
    line: int
    message: str

    def as_dict(self) -> dict[str, Any]:
        return {
            "rule": self.rule,
            "path": self.path,
            "line": int(self.line),
            "message": self.message,
        }


def is_placeholder(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return True
        if PLACEHOLDER_RE.match(text):
            return True
        if text.startswith("<") and text.endswith(">"):
            return True
        if text.startswith("${") and text.endswith("}"):
            return True
    return False


def is_number(value: Any) -> bool:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(float(value))
    )


def parse_bool(value: Any) -> bool | None:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if value == 1:
            return True
        if value == 0:
            return False
        return None
    if isinstance(value, str):
        text = value.strip().lower()
        if text in {"true", "1", "yes", "y", "t"}:
            return True
        if text in {"false", "0", "no", "n", "f"}:
            return False
    return None


def percentile(values: list[float], p: float, method: str) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    n = len(ordered)
    if method == "nearest_rank":
        rank = max(1, math.ceil((p / 100.0) * n))
        return float(ordered[min(n - 1, rank - 1)])
    if method == "linear":
        h = (n - 1) * (p / 100.0)
        lo = math.floor(h)
        hi = math.ceil(h)
        if lo == hi:
            return float(ordered[lo])
        return float(ordered[lo] + (h - lo) * (ordered[hi] - ordered[lo]))
    raise ValueError(f"unsupported percentile method: {method}")


def close_enough(actual: float, reported: float, rel: float, abs_tol: float) -> bool:
    return abs(actual - reported) <= max(abs_tol, rel * max(abs(actual), abs(reported)))


class Gate:
    def __init__(self, root: Path) -> None:
        self.root = root.resolve()
        self.findings: list[Finding] = []
        self.checked = 0
        self.perf_dir: Path | None = None
        self.perf_rel = "."
        self.budget: dict[str, Any] | None = None
        self.budgets: dict[str, dict[str, Any]] = {}
        self.plan: dict[str, Any] | None = None
        self.result: dict[str, Any] | None = None
        self.thresholds: list[dict[str, Any]] = []
        self.metrics: dict[str, Any] = {}
        self.scenario_metrics: dict[str, dict[str, Any]] = {}
        self.expected_conclusion: str | None = None
        self.actual_conclusion: str | None = None
        self.protocol_invalid = False
        self.insufficient = False
        self.threshold_failed = False
        self.raw_header: list[str] = []
        self.raw_rows: list[dict[str, Any]] = []
        self.measured_rows: list[dict[str, Any]] = []
        self.run_metrics: list[dict[str, Any]] = []
        self.baseline_metrics: dict[str, Any] | None = None
        self.manual_checks = [
            "确认成功断言覆盖真实业务写集/回读，而不只是 HTTP 200。",
            "确认测试数据体量、分布和脱敏方式与生产代表性一致。",
            "确认压测机与被测机资源隔离，且压测机监控数据来自真实采集。",
            "确认阈值来源（SLA/基线/团队预算）已由业务或技术负责人确认。",
        ]

    # ---------- paths and IO ----------

    def rel(self, path: Path) -> str:
        try:
            return path.resolve().relative_to(self.root).as_posix()
        except ValueError:
            return path.name

    def perf_path(self, name: str) -> Path:
        assert self.perf_dir is not None
        return self.perf_dir / name

    def perf_rel_path(self, name: str) -> str:
        if self.perf_rel == ".":
            return name
        return f"{self.perf_rel}/{name}"

    def safe_path(self, rel_value: Any, base: Path) -> Path | None:
        if not isinstance(rel_value, str) or not rel_value.strip():
            return None
        text = rel_value.strip()
        if "\x00" in text or "\n" in text or "\r" in text:
            return None
        if re.match(r"^[A-Za-z]:", text) or text.startswith("\\\\") or text.startswith("//"):
            return None
        candidate = Path(text)
        if candidate.is_absolute():
            return None
        if any(part == ".." for part in candidate.parts):
            return None
        target = (base / candidate).resolve()
        try:
            target.relative_to(self.root)
        except ValueError:
            return None
        if target.is_symlink():
            return None
        return target

    def resolve_artifact(self, rel_value: Any, base: Path | None = None) -> Path | None:
        base = base or self.perf_dir
        assert base is not None
        target = self.safe_path(rel_value, base)
        if target is not None and target.exists():
            return target
        # Allow paths written relative to the repository root as a convenience.
        target = self.safe_path(rel_value, self.root)
        if target is not None and target.exists():
            return target
        return None

    def load_json(self, path: Path, rel: str) -> Any:
        try:
            with path.open("r", encoding="utf-8-sig") as handle:
                return json.load(handle)
        except json.JSONDecodeError as exc:
            raise GateError(f"{rel}: invalid JSON at line {exc.lineno}: {exc.msg}") from exc
        except (OSError, UnicodeDecodeError) as exc:
            raise GateError(f"{rel}: cannot read file: {exc}") from exc

    def add(self, rule: str, path: str, message: str, line: int = 0) -> None:
        self.findings.append(Finding(rule, path, line, message))

    def check(self, rule: str, ok: bool, path: str, message: str, line: int = 0) -> bool:
        self.checked += 1
        if not ok:
            self.add(rule, path, message, line)
        return ok

    # ---------- discovery ----------

    def discover(self) -> bool:
        perf = self.root / "performance"
        if perf.is_dir():
            self.perf_dir = perf
            self.perf_rel = "performance"
        elif any((self.root / name).exists() for name in ("plan.json", "result.json", "budget.json")):
            self.perf_dir = self.root
            self.perf_rel = "."
        else:
            return False
        assert self.perf_dir is not None
        recognized = any(
            (self.perf_dir / name).exists()
            for name in (
                "plan.json",
                "result.json",
                "budget.json",
                "raw",
                "baseline.json",
                "retest.json",
                "report.md",
            )
        )
        return recognized

    # ---------- budget ----------

    def validate_budget(self) -> None:
        path = self.perf_path("budget.json")
        rel = self.perf_rel_path("budget.json")
        if not path.is_file():
            self.add("PERF-BUDGET-01", rel, "缺少 performance/budget.json；请先声明可度量的性能预算。")
            self.insufficient = True
            return
        data = self.load_json(path, rel)
        if not isinstance(data, dict):
            self.add("PERF-BUDGET-01", rel, "budget.json 顶层必须是对象。")
            self.insufficient = True
            return
        self.budget = data
        budgets = data.get("budgets")
        if not self.check(
            "PERF-BUDGET-01",
            isinstance(budgets, list) and len(budgets) > 0,
            rel,
            "budgets 必须是非空数组。",
        ):
            self.insufficient = True
            return
        seen: set[str] = set()
        for index, item in enumerate(budgets):
            item_path = f"{rel}#budgets[{index}]"
            if not isinstance(item, dict):
                self.check("PERF-BUDGET-02", False, item_path, "预算项必须是对象。")
                self.insufficient = True
                continue
            budget_id = item.get("id")
            ok_id = isinstance(budget_id, str) and not is_placeholder(budget_id)
            self.check("PERF-BUDGET-02", ok_id, item_path, "预算项缺少非占位 id。")
            if ok_id:
                if isinstance(budget_id, str) and budget_id in seen:
                    self.check("PERF-BUDGET-02", False, item_path, f"预算 id 重复：{budget_id}。")
                seen.add(budget_id)
            metric = item.get("metric")
            stat = item.get("stat")
            ok_metric = isinstance(metric, str) and metric in SUPPORTED_METRICS
            self.check("PERF-BUDGET-02", ok_metric, item_path, f"不支持的预算 metric：{metric!r}。")
            if ok_metric:
                self.check(
                    "PERF-BUDGET-02",
                    isinstance(stat, str) and stat in SUPPORTED_METRICS[metric],
                    item_path,
                    f"metric={metric} 不支持 stat={stat!r}。",
                )
            target = item.get("target")
            ok_target = is_number(target)
            self.check("PERF-BUDGET-02", ok_target, item_path, "预算 target 必须是有限数值，不能是占位符。")
            if ok_target:
                value = float(target)
                if isinstance(metric, str) and metric in {"error_rate", "dropped_ratio"}:
                    ok_range = 0.0 <= value <= 1.0
                elif isinstance(metric, str) and metric in {"loadgen_cpu_percent", "loadgen_memory_percent"}:
                    ok_range = 0.0 <= value <= 100.0
                elif isinstance(metric, str) and metric in {"latency_ms", "throughput_rps"}:
                    ok_range = value > 0.0
                else:
                    ok_range = value >= 0.0
                self.check(
                    "PERF-BUDGET-02",
                    ok_range,
                    item_path,
                    f"预算 target={target!r} 超出 metric={metric} 的合理范围。",
                )
            unit = item.get("unit")
            expected_unit = EXPECTED_UNITS.get(metric) if isinstance(metric, str) else None
            self.check(
                "PERF-BUDGET-02",
                expected_unit is not None and unit == expected_unit,
                item_path,
                f"预算 unit 应为 {expected_unit!r}，实际为 {unit!r}。",
            )
            source = item.get("source")
            self.check(
                "PERF-BUDGET-02",
                isinstance(source, str) and source in ALLOWED_SOURCES,
                item_path,
                "预算 source 必须是 sla、baseline 或 team。",
            )
            owner = item.get("owner")
            self.check(
                "PERF-BUDGET-02",
                isinstance(owner, str) and not is_placeholder(owner),
                item_path,
                "预算必须写明 owner（负责人/团队）。",
            )
            measurement = item.get("measurement")
            self.check(
                "PERF-BUDGET-02",
                isinstance(measurement, str) and not is_placeholder(measurement),
                item_path,
                "预算必须写明 measurement（如何测量/证据路径）。",
            )
            if isinstance(source, str) and source in {"sla", "baseline"}:
                evidence = item.get("evidence")
                evidence_path = self.resolve_artifact(evidence) if isinstance(evidence, str) else None
                self.check(
                    "PERF-BUDGET-03",
                    evidence_path is not None and evidence_path.is_file() and evidence_path.stat().st_size > 0,
                    item_path,
                    "source=sla/baseline 的预算必须提供存在且非空的 evidence 文件。",
                )
            elif source == "team":
                note = item.get("note")
                self.check(
                    "PERF-BUDGET-03",
                    isinstance(note, str) and not is_placeholder(note),
                    item_path,
                    "source=team 的预算必须在 note 中说明这是团队可配置阈值，不是行业标准。",
                )
            if isinstance(budget_id, str) and not is_placeholder(budget_id):
                self.budgets[budget_id] = item

    # ---------- plan ----------

    def validate_plan(self) -> bool:
        path = self.perf_path("plan.json")
        rel = self.perf_rel_path("plan.json")
        if not path.is_file():
            self.add("PERF-PLAN-01", rel, "缺少 performance/plan.json；无法核对测试协议。")
            self.protocol_invalid = True
            return False
        data = self.load_json(path, rel)
        if not isinstance(data, dict):
            self.add("PERF-PLAN-01", rel, "plan.json 顶层必须是对象。")
            self.protocol_invalid = True
            return False
        self.plan = data
        self.check(
            "PERF-PLAN-03",
            isinstance(data.get("plan_id"), str) and not is_placeholder(data.get("plan_id")),
            rel,
            "plan_id 必须是非占位字符串。",
        )
        mode = data.get("mode")
        self.check(
            "PERF-PLAN-03",
            isinstance(mode, str) and mode in {"baseline", "acceptance"},
            rel,
            "mode 必须是 baseline 或 acceptance。",
        )
        if not (isinstance(mode, str) and mode in {"baseline", "acceptance"}):
            self.protocol_invalid = True
        test_type = data.get("test_type")
        ok_test_type = isinstance(test_type, str) and test_type in {"smoke", "load", "stress", "peak", "soak", "spike", "breakpoint"}
        self.check(
            "PERF-PLAN-11",
            ok_test_type,
            f"{rel}#test_type",
            "test_type 必须是 smoke/load/stress/peak/soak/spike/breakpoint。",
        )
        if not ok_test_type:
            self.protocol_invalid = True

        target = data.get("target")
        if not isinstance(target, dict):
            self.check("PERF-PLAN-07", False, rel, "target 必须是对象。")
            self.protocol_invalid = True
            target = {}
        for key in ("name", "subject_sha", "environment_id", "environment_fingerprint", "data_fingerprint"):
            value = target.get(key)
            self.check(
                "PERF-PLAN-07",
                isinstance(value, str) and not is_placeholder(value),
                f"{rel}#target.{key}",
                f"target.{key} 必须是非占位字符串。",
            )

        workload = data.get("workload")
        if not isinstance(workload, dict):
            self.check("PERF-PLAN-04", False, rel, "workload 必须是对象。")
            self.protocol_invalid = True
            workload = {}
        model = workload.get("model")
        self.check(
            "PERF-PLAN-04",
            isinstance(model, str) and model in {"open", "closed"},
            f"{rel}#workload.model",
            "workload.model 必须是 open 或 closed。",
        )
        if not (isinstance(model, str) and model in {"open", "closed"}):
            self.protocol_invalid = True
        self.check(
            "PERF-PLAN-04",
            isinstance(workload.get("scenario"), str) and not is_placeholder(workload.get("scenario")),
            f"{rel}#workload.scenario",
            "workload.scenario 必须是非占位字符串。",
        )
        duration = workload.get("duration_seconds")
        ok_duration = is_number(duration) and float(duration) > 0
        self.check(
            "PERF-PLAN-08",
            ok_duration,
            f"{rel}#workload.duration_seconds",
            "duration_seconds 必须是大于 0 的数值。",
        )
        if not ok_duration:
            self.protocol_invalid = True
        warmup = workload.get("warmup_seconds", 0)
        ok_warmup = is_number(warmup) and float(warmup) >= 0
        self.check(
            "PERF-PLAN-08",
            ok_warmup,
            f"{rel}#workload.warmup_seconds",
            "warmup_seconds 必须是大于等于 0 的数值。",
        )
        if not ok_warmup:
            self.protocol_invalid = True
        if model == "open":
            rate = workload.get("arrival_rate_rps")
            scheduled = workload.get("scheduled_iterations")
            self.check(
                "PERF-PLAN-04",
                is_number(rate) and float(rate) > 0,
                f"{rel}#workload.arrival_rate_rps",
                "open 模型必须声明大于 0 的 arrival_rate_rps。",
            )
            self.check(
                "PERF-PLAN-04",
                is_number(scheduled) and float(scheduled) > 0,
                f"{rel}#workload.scheduled_iterations",
                "open 模型必须声明大于 0 的 scheduled_iterations。",
            )
        elif model == "closed":
            vus = workload.get("vus")
            self.check(
                "PERF-PLAN-04",
                is_number(vus) and float(vus) > 0,
                f"{rel}#workload.vus",
                "closed 模型必须声明大于 0 的 vus。",
            )
        for key in ("ramp_up_seconds", "ramp_down_seconds", "think_time_ms"):
            if key in workload:
                self.check(
                    "PERF-PLAN-08",
                    is_number(workload.get(key)) and float(workload.get(key)) >= 0,
                    f"{rel}#workload.{key}",
                    f"{key} 必须是大于等于 0 的数值。",
                )
        latency_scope = workload.get("latency_scope", "all")
        ok_scope = isinstance(latency_scope, str) and latency_scope in {"all", "success_only"}
        self.check(
            "PERF-PLAN-08",
            ok_scope,
            f"{rel}#workload.latency_scope",
            "latency_scope 必须是 all 或 success_only。",
        )
        if not ok_scope:
            self.protocol_invalid = True
        cache_state = workload.get("cache_state")
        ok_cache = isinstance(cache_state, str) and cache_state in {"cold", "warm", "mixed"}
        self.check(
            "PERF-PLAN-08",
            ok_cache,
            f"{rel}#workload.cache_state",
            "workload.cache_state 必须是 cold/warm/mixed，显式声明冷热状态。",
        )
        if not ok_cache:
            self.protocol_invalid = True

        data_cfg = data.get("data")
        if not isinstance(data_cfg, dict):
            self.check("PERF-PLAN-06", False, rel, "data 必须是对象。")
            self.protocol_invalid = True
            data_cfg = {}
        for key in ("volume", "distribution"):
            value = data_cfg.get(key)
            self.check(
                "PERF-PLAN-06",
                isinstance(value, str) and not is_placeholder(value),
                f"{rel}#data.{key}",
                f"data.{key} 必须是非占位字符串。",
            )
        self.check(
            "PERF-PLAN-06",
            data_cfg.get("sanitized") is True,
            f"{rel}#data.sanitized",
            "data.sanitized 必须为 true；性能测试只能使用合成或脱敏数据。",
        )

        assertions = data.get("success_assertions")
        ok_assertions = (
            isinstance(assertions, list)
            and len(assertions) > 0
            and all(isinstance(item, str) and not is_placeholder(item) for item in assertions)
        )
        self.check(
            "PERF-PLAN-06",
            ok_assertions,
            f"{rel}#success_assertions",
            "success_assertions 必须是非空、非占位的业务成功断言列表。",
        )

        guardrails = data.get("guardrails")
        if not isinstance(guardrails, dict):
            self.check("PERF-PLAN-05", False, rel, "guardrails 必须是对象。")
            self.protocol_invalid = True
            guardrails = {}
        for key in (
            "min_samples",
            "max_error_rate",
            "max_dropped_ratio",
            "max_loadgen_cpu_percent",
            "max_loadgen_memory_percent",
        ):
            value = guardrails.get(key)
            self.check(
                "PERF-PLAN-05",
                is_number(value),
                f"{rel}#guardrails.{key}",
                f"guardrails.{key} 必须是数值。",
            )
        if is_number(guardrails.get("min_samples")):
            self.check(
                "PERF-PLAN-05",
                float(guardrails["min_samples"]) >= 1,
                f"{rel}#guardrails.min_samples",
                "guardrails.min_samples 必须 >= 1。",
            )
        for key in ("max_error_rate", "max_dropped_ratio"):
            if is_number(guardrails.get(key)):
                self.check(
                    "PERF-PLAN-05",
                    0.0 <= float(guardrails[key]) <= 1.0,
                    f"{rel}#guardrails.{key}",
                    f"guardrails.{key} 必须在 0..1 之间。",
                )
        for key in ("max_loadgen_cpu_percent", "max_loadgen_memory_percent"):
            if is_number(guardrails.get(key)):
                self.check(
                    "PERF-PLAN-05",
                    0.0 <= float(guardrails[key]) <= 100.0,
                    f"{rel}#guardrails.{key}",
                    f"guardrails.{key} 必须在 0..100 之间。",
                )
        self.check(
            "PERF-PLAN-05",
            isinstance(guardrails.get("require_loadgen_not_saturated"), bool),
            f"{rel}#guardrails.require_loadgen_not_saturated",
            "guardrails.require_loadgen_not_saturated 必须是布尔值。",
        )

        isolation = data.get("isolation")
        if not isinstance(isolation, dict):
            self.check("PERF-PLAN-12", False, rel, "isolation 必须是对象。")
            self.protocol_invalid = True
            isolation = {}
        self.check(
            "PERF-PLAN-12",
            isolation.get("dedicated_environment") is True,
            f"{rel}#isolation.dedicated_environment",
            "性能测试必须使用隔离环境（dedicated_environment=true）。",
        )
        self.check(
            "PERF-PLAN-12",
            isolation.get("production") is False,
            f"{rel}#isolation.production",
            "性能测试不得直接对生产施压（production=false）。",
        )
        for key in ("cleanup", "data_reset"):
            value = isolation.get(key)
            self.check(
                "PERF-PLAN-12",
                isinstance(value, str) and not is_placeholder(value),
                f"{rel}#isolation.{key}",
                f"isolation.{key} 必须写明测试后清理/数据还原方式。",
            )
        if not (
            isolation.get("dedicated_environment") is True
            and isolation.get("production") is False
            and all(isinstance(isolation.get(key), str) and not is_placeholder(isolation.get(key)) for key in ("cleanup", "data_reset"))
        ):
            self.protocol_invalid = True

        stop_conditions = data.get("stop_conditions")
        if not isinstance(stop_conditions, dict):
            self.check("PERF-PLAN-12", False, rel, "stop_conditions 必须是对象。")
            self.protocol_invalid = True
            stop_conditions = {}
        for key in ("max_error_rate", "max_p99_ms", "max_loadgen_cpu_percent", "max_loadgen_memory_percent", "max_dropped_ratio"):
            value = stop_conditions.get(key)
            self.check(
                "PERF-PLAN-12",
                is_number(value),
                f"{rel}#stop_conditions.{key}",
                f"stop_conditions.{key} 必须是数值。",
            )
        for key in ("max_error_rate", "max_dropped_ratio"):
            if is_number(stop_conditions.get(key)):
                self.check(
                    "PERF-PLAN-12",
                    0.0 <= float(stop_conditions[key]) <= 1.0,
                    f"{rel}#stop_conditions.{key}",
                    f"stop_conditions.{key} 必须在 0..1 之间。",
                )
        for key in ("max_loadgen_cpu_percent", "max_loadgen_memory_percent"):
            if is_number(stop_conditions.get(key)):
                self.check(
                    "PERF-PLAN-12",
                    0.0 <= float(stop_conditions[key]) <= 100.0,
                    f"{rel}#stop_conditions.{key}",
                    f"stop_conditions.{key} 必须在 0..100 之间。",
                )
        if is_number(stop_conditions.get("max_p99_ms")):
            self.check(
                "PERF-PLAN-12",
                float(stop_conditions["max_p99_ms"]) > 0,
                f"{rel}#stop_conditions.max_p99_ms",
                "stop_conditions.max_p99_ms 必须大于 0。",
            )
        self.check(
            "PERF-PLAN-12",
            stop_conditions.get("on_breach") in {"abort", "record"},
            f"{rel}#stop_conditions.on_breach",
            "stop_conditions.on_breach 必须是 abort 或 record。",
        )
        if not (
            all(is_number(stop_conditions.get(key)) for key in ("max_error_rate", "max_p99_ms", "max_loadgen_cpu_percent", "max_loadgen_memory_percent", "max_dropped_ratio"))
            and stop_conditions.get("on_breach") in {"abort", "record"}
        ):
            self.protocol_invalid = True

        observability = data.get("observability")
        if not isinstance(observability, dict):
            self.check("PERF-PLAN-12", False, rel, "observability 必须是对象。")
            self.protocol_invalid = True
            observability = {}
        self.check(
            "PERF-PLAN-12",
            is_number(observability.get("slow_sql_threshold_ms")) and float(observability["slow_sql_threshold_ms"]) > 0,
            f"{rel}#observability.slow_sql_threshold_ms",
            "observability.slow_sql_threshold_ms 必须是大于 0 的数值（团队可配置，不是通用标准）。",
        )
        self.check(
            "PERF-PLAN-12",
            observability.get("collect_system_metrics") is True,
            f"{rel}#observability.collect_system_metrics",
            "observability.collect_system_metrics 必须为 true；需采集应用/数据库 CPU、内存与慢 SQL 计数。",
        )
        self.check(
            "PERF-PLAN-12",
            isinstance(observability.get("metrics_source"), str) and not is_placeholder(observability.get("metrics_source")),
            f"{rel}#observability.metrics_source",
            "observability.metrics_source 必须写明监控/指标来源。",
        )
        if not (
            is_number(observability.get("slow_sql_threshold_ms"))
            and float(observability["slow_sql_threshold_ms"]) > 0
            and observability.get("collect_system_metrics") is True
            and isinstance(observability.get("metrics_source"), str)
            and not is_placeholder(observability.get("metrics_source"))
        ):
            self.protocol_invalid = True

        thresholds = data.get("thresholds")
        if not isinstance(thresholds, list):
            self.check("PERF-THRESH-01", False, rel, "thresholds 必须是数组。")
            self.protocol_invalid = True
            thresholds = []
        if mode == "acceptance" and len(thresholds) == 0:
            self.check(
                "PERF-THRESH-01",
                False,
                rel,
                "acceptance 模式至少需要一条可判定的阈值；没有 SLA/基线时请先用 baseline 模式建基线。",
            )
            self.protocol_invalid = True

        baseline_cfg = data.get("baseline")
        if not isinstance(baseline_cfg, dict):
            self.check("PERF-PLAN-10", False, rel, "baseline 必须是对象。")
            self.protocol_invalid = True
            baseline_cfg = {}
        self.check(
            "PERF-PLAN-10",
            isinstance(baseline_cfg.get("required"), bool),
            f"{rel}#baseline.required",
            "baseline.required 必须是布尔值。",
        )
        if baseline_cfg.get("required") is True:
            self.check(
                "PERF-PLAN-10",
                isinstance(baseline_cfg.get("path", "baseline.json"), str)
                and not is_placeholder(baseline_cfg.get("path", "baseline.json")),
                f"{rel}#baseline.path",
                "baseline.required=true 时 baseline.path 必须是非占位路径。",
            )

        retest_cfg = data.get("retest")
        if not isinstance(retest_cfg, dict):
            self.check("PERF-PLAN-10", False, rel, "retest 必须是对象。")
            self.protocol_invalid = True
            retest_cfg = {}
        of_run_id = retest_cfg.get("of_run_id")
        if of_run_id is not None:
            self.check(
                "PERF-PLAN-10",
                isinstance(of_run_id, str) and not is_placeholder(of_run_id),
                f"{rel}#retest.of_run_id",
                "retest.of_run_id 必须是非占位字符串或 null。",
            )
            self.check(
                "PERF-PLAN-10",
                isinstance(retest_cfg.get("reason"), str) and not is_placeholder(retest_cfg.get("reason")),
                f"{rel}#retest.reason",
                "声明复测时必须写明 retest.reason。",
            )

        report_cfg = data.get("report")
        if not isinstance(report_cfg, dict):
            self.check("PERF-PLAN-10", False, rel, "report 必须是对象。")
            self.protocol_invalid = True
            report_cfg = {}
        self.check(
            "PERF-PLAN-10",
            isinstance(report_cfg.get("required"), bool),
            f"{rel}#report.required",
            "report.required 必须是布尔值。",
        )
        if report_cfg.get("required") is True:
            self.check(
                "PERF-PLAN-10",
                isinstance(report_cfg.get("path", "report.md"), str)
                and not is_placeholder(report_cfg.get("path", "report.md")),
                f"{rel}#report.path",
                "report.required=true 时 report.path 必须是非占位路径。",
            )

        self.validate_thresholds(thresholds)
        return True

    def validate_thresholds(self, thresholds: list[Any]) -> None:
        rel = self.perf_rel_path("plan.json")
        seen: set[str] = set()
        for index, item in enumerate(thresholds):
            item_path = f"{rel}#thresholds[{index}]"
            if not isinstance(item, dict):
                self.check("PERF-THRESH-02", False, item_path, "阈值项必须是对象。")
                self.protocol_invalid = True
                continue
            threshold_id = item.get("id")
            ok_id = isinstance(threshold_id, str) and not is_placeholder(threshold_id)
            self.check("PERF-THRESH-02", ok_id, item_path, "阈值缺少非占位 id。")
            if ok_id:
                if isinstance(threshold_id, str) and threshold_id in seen:
                    self.check("PERF-THRESH-02", False, item_path, f"阈值 id 重复：{threshold_id}。")
                seen.add(threshold_id)
            budget_id = item.get("budget_id")
            ok_budget = isinstance(budget_id, str) and budget_id in self.budgets
            self.check(
                "PERF-BUDGET-04",
                ok_budget,
                item_path,
                f"阈值必须引用 budget.json 中存在的 budget_id，实际为 {budget_id!r}。",
            )
            metric = item.get("metric")
            stat = item.get("stat")
            ok_metric = isinstance(metric, str) and metric in SUPPORTED_METRICS
            self.check("PERF-THRESH-02", ok_metric, item_path, f"不支持的阈值 metric：{metric!r}。")
            if ok_metric:
                self.check(
                    "PERF-THRESH-02",
                    isinstance(stat, str) and stat in SUPPORTED_METRICS[metric],
                    item_path,
                    f"metric={metric} 不支持 stat={stat!r}。",
                )
            op = item.get("op")
            self.check("PERF-THRESH-02", isinstance(op, str) and op in OPS, item_path, f"不支持的比较符 op={op!r}。")
            value = item.get("value")
            self.check(
                "PERF-THRESH-02",
                is_number(value),
                item_path,
                "阈值 value 必须是有限数值，不能是 TBD/占位符。",
            )
            comparison = item.get("comparison", "absolute")
            ok_comparison = isinstance(comparison, str) and comparison in {"absolute", "relative_to_baseline"}
            self.check(
                "PERF-THRESH-02",
                ok_comparison,
                item_path,
                "comparison 必须是 absolute 或 relative_to_baseline。",
            )
            if not ok_comparison:
                self.protocol_invalid = True
            unit = item.get("unit")
            if comparison == "relative_to_baseline":
                self.check(
                    "PERF-THRESH-02",
                    unit == "multiplier",
                    item_path,
                    "relative_to_baseline 阈值的 unit 必须是 multiplier。",
                )
                self.check(
                    "PERF-THRESH-02",
                    is_number(value) and float(value) > 0,
                    item_path,
                    "relative_to_baseline 阈值 value 必须是大于 0 的倍率。",
                )
                self.check(
                    "PERF-THRESH-02",
                    isinstance(op, str) and op in {"<=", "<", ">=", ">"},
                    item_path,
                    "relative_to_baseline 阈值 op 只能是 <=、<、>=、>。",
                )
                self.check(
                    "PERF-THRESH-02",
                    isinstance(metric, str) and metric in {"latency_ms", "error_rate", "throughput_rps"},
                    item_path,
                    "relative_to_baseline 仅支持 latency_ms/error_rate/throughput_rps。",
                )
            else:
                expected_unit = EXPECTED_UNITS.get(metric) if isinstance(metric, str) else None
                self.check(
                    "PERF-THRESH-02",
                    expected_unit is not None and unit == expected_unit,
                    item_path,
                    f"阈值 unit 应为 {expected_unit!r}，实际为 {unit!r}。",
                )
            source = item.get("source")
            self.check(
                "PERF-THRESH-02",
                isinstance(source, str) and source in ALLOWED_SOURCES,
                item_path,
                "阈值 source 必须是 sla、baseline 或 team。",
            )
            if isinstance(source, str) and source in {"sla", "baseline"}:
                evidence = item.get("evidence")
                evidence_path = self.resolve_artifact(evidence) if isinstance(evidence, str) else None
                self.check(
                    "PERF-THRESH-02",
                    evidence_path is not None and evidence_path.is_file() and evidence_path.stat().st_size > 0,
                    item_path,
                    "source=sla/baseline 的阈值必须提供存在且非空的 evidence 文件。",
                )
            elif source == "team":
                note = item.get("note")
                self.check(
                    "PERF-THRESH-02",
                    isinstance(note, str) and not is_placeholder(note),
                    item_path,
                    "source=team 的阈值必须在 note 中说明这是团队可配置阈值，不是行业标准。",
                )
            if ok_budget and ok_metric:
                budget = self.budgets[budget_id]
                if comparison == "relative_to_baseline":
                    self.check(
                        "PERF-BUDGET-04",
                        budget.get("metric") == metric and budget.get("stat") == stat,
                        item_path,
                        "相对回退阈值与所引用预算的 metric/stat 必须一致；绝对上限仍由预算约束。",
                    )
                elif is_number(value):
                    self.check(
                        "PERF-BUDGET-04",
                        budget.get("metric") == metric
                        and budget.get("stat") == stat
                        and budget.get("unit") == unit,
                        item_path,
                        "阈值与所引用预算的 metric/stat/unit 必须一致。",
                    )
                    if is_number(budget.get("target")) and isinstance(op, str) and op in OPS:
                        bval = float(budget["target"])
                        tval = float(value)
                        if op in {"<=", "<"}:
                            ok_stricter = tval <= bval
                        elif op in {">=", ">"}:
                            ok_stricter = tval >= bval
                        else:
                            ok_stricter = tval == bval
                        self.check(
                            "PERF-BUDGET-04",
                            ok_stricter,
                            item_path,
                            f"阈值 {op} {tval} 比预算目标 {bval} 更宽松；阈值必须不松于预算。",
                        )
            if isinstance(item, dict):
                self.thresholds.append(item)

    # ---------- raw samples ----------

    def load_raw_file(self, rel_value: Any, base: Path | None = None) -> tuple[list[dict[str, Any]], list[str]]:
        base = base or self.perf_dir
        assert base is not None
        path = self.resolve_artifact(rel_value, base)
        rel = self.rel(path) if path is not None else str(rel_value)
        if path is None or not path.is_file():
            self.add("PERF-RAW-01", rel, f"原始样本文件不存在或路径不安全：{rel_value!r}。")
            self.insufficient = True
            return [], []
        try:
            with path.open("r", encoding="utf-8-sig", newline="") as handle:
                reader = csv.DictReader(handle)
                if reader.fieldnames is None:
                    raise GateError(f"{rel}: CSV 缺少表头。")
                header = [(name or "").strip() for name in reader.fieldnames]
                missing = sorted(REQUIRED_RAW_COLUMNS - set(header))
                if missing:
                    self.add(
                        "PERF-RAW-01",
                        rel,
                        f"原始样本缺少必需列：{', '.join(missing)}。",
                    )
                    self.protocol_invalid = True
                    return [], header
                rows: list[dict[str, Any]] = []
                for line_no, row in enumerate(reader, start=2):
                    if row is None:
                        continue
                    if all((value is None or str(value).strip() == "") for value in row.values()):
                        continue
                    parsed = self.parse_raw_row(row, rel, line_no)
                    if parsed is not None:
                        rows.append(parsed)
                return rows, header
        except GateError:
            raise
        except (OSError, UnicodeDecodeError) as exc:
            raise GateError(f"{rel}: 无法读取原始样本：{exc}") from exc
        except csv.Error as exc:
            raise GateError(f"{rel}: CSV 解析失败：{exc}") from exc

    def parse_raw_row(self, row: dict[str, Any], rel: str, line_no: int) -> dict[str, Any] | None:
        iteration_id = (row.get("iteration_id") or "").strip()
        scenario = (row.get("scenario") or "").strip()
        status = (row.get("status") or "").strip()
        ok_text = bool(iteration_id) and bool(scenario) and bool(status)
        self.check(
            "PERF-RAW-02",
            ok_text,
            rel,
            "iteration_id/scenario/status 不能为空。",
            line_no,
        )
        try:
            start_ms = float((row.get("start_ms") or "").strip())
            end_ms = float((row.get("end_ms") or "").strip())
            latency_ms = float((row.get("latency_ms") or "").strip())
        except ValueError:
            self.check("PERF-RAW-02", False, rel, "start_ms/end_ms/latency_ms 必须是数值。", line_no)
            self.protocol_invalid = True
            return None
        ok_time = (
            math.isfinite(start_ms)
            and math.isfinite(end_ms)
            and math.isfinite(latency_ms)
            and end_ms >= start_ms
            and latency_ms >= 0
        )
        self.check(
            "PERF-RAW-03",
            ok_time,
            rel,
            "时间戳/延迟不合法：要求 end_ms >= start_ms 且 latency_ms >= 0。",
            line_no,
        )
        if not ok_time:
            self.protocol_invalid = True
            return None
        elapsed = end_ms - start_ms
        tolerance = max(1.0, 0.01 * elapsed)
        ok_consistency = latency_ms <= elapsed + tolerance
        self.check(
            "PERF-RAW-03",
            ok_consistency,
            rel,
            f"latency_ms={latency_ms} 大于 start/end 跨度 {elapsed}（容差 {tolerance:.2f}ms）。",
            line_no,
        )
        if not ok_consistency:
            self.protocol_invalid = True
        success = parse_bool(row.get("success"))
        self.check(
            "PERF-RAW-02",
            success is not None,
            rel,
            "success 必须是 true/false/1/0/yes/no。",
            line_no,
        )
        if success is None:
            self.protocol_invalid = True
            return None
        warmup = False
        if "warmup" in row:
            parsed_warmup = parse_bool(row.get("warmup"))
            self.check(
                "PERF-RAW-02",
                parsed_warmup is not None,
                rel,
                "warmup 必须是 true/false/1/0/yes/no。",
                line_no,
            )
            if parsed_warmup is None:
                self.protocol_invalid = True
                return None
            warmup = parsed_warmup
        if not ok_text:
            self.protocol_invalid = True
            return None
        return {
            "iteration_id": iteration_id,
            "scenario": scenario,
            "start_ms": start_ms,
            "end_ms": end_ms,
            "latency_ms": latency_ms,
            "status": status,
            "success": success,
            "warmup": warmup,
            "line": line_no,
        }

    def compute_metrics(self, rows: list[dict[str, Any]], method: str) -> dict[str, Any]:
        measured = [row for row in rows if not row.get("warmup")]
        completed = len(measured)
        failed = sum(1 for row in measured if not row["success"])
        error_rate = (failed / completed) if completed else None
        duration = None
        if self.plan and isinstance(self.plan.get("workload"), dict):
            value = self.plan["workload"].get("duration_seconds")
            if is_number(value) and float(value) > 0:
                duration = float(value)
        throughput = (completed / duration) if duration else None
        latency_scope = "all"
        if self.plan and isinstance(self.plan.get("workload"), dict):
            latency_scope = self.plan["workload"].get("latency_scope", "all")
        latency_values = [
            row["latency_ms"]
            for row in measured
            if latency_scope == "all" or row["success"]
        ]
        latencies = {
            "p50": percentile(latency_values, 50, method),
            "p75": percentile(latency_values, 75, method),
            "p95": percentile(latency_values, 95, method),
            "p99": percentile(latency_values, 99, method),
        }
        return {
            "completed_iterations": completed,
            "failed_iterations": failed,
            "error_rate": error_rate,
            "throughput_rps": throughput,
            "latency_ms": latencies,
            "latency_scope": latency_scope,
            "measured_rows": measured,
        }

    def scenario_metrics(self, scenario: str, method: str) -> dict[str, Any]:
        rows = [row for row in self.raw_rows if row["scenario"] == scenario]
        return self.compute_metrics(rows, method)

    # ---------- result ----------

    def validate_result(self) -> bool:
        path = self.perf_path("result.json")
        rel = self.perf_rel_path("result.json")
        if not path.is_file():
            self.add("PERF-RESULT-01", rel, "缺少 performance/result.json；无法核对结果与原始样本。")
            self.insufficient = True
            return False
        data = self.load_json(path, rel)
        if not isinstance(data, dict):
            self.add("PERF-RESULT-01", rel, "result.json 顶层必须是对象。")
            self.insufficient = True
            return False
        self.result = data
        for key in (
            "run_id",
            "plan_id",
            "subject_sha",
            "environment_id",
            "environment_fingerprint",
            "data_fingerprint",
            "started_at",
            "duration_seconds",
            "percentile_method",
            "completed_iterations",
            "failed_iterations",
            "error_rate",
            "throughput_rps",
            "latency_ms",
            "load_generator",
            "system_metrics",
            "conclusion",
        ):
            self.check(
                "PERF-RESULT-02",
                key in data and not is_placeholder(data.get(key)),
                f"{rel}#{key}",
                f"result.{key} 缺失或为占位值。",
            )
        self.check(
            "PERF-RESULT-02",
            is_number(data.get("duration_seconds")) and float(data["duration_seconds"]) > 0,
            f"{rel}#duration_seconds",
            "result.duration_seconds 必须是大于 0 的数值。",
        )
        if self.plan:
            plan_id = self.plan.get("plan_id")
            self.check(
                "PERF-RESULT-02",
                data.get("plan_id") == plan_id,
                f"{rel}#plan_id",
                f"result.plan_id={data.get('plan_id')!r} 与 plan.plan_id={plan_id!r} 不一致。",
            )
            target = self.plan.get("target") if isinstance(self.plan.get("target"), dict) else {}
            for key in ("subject_sha", "environment_id", "environment_fingerprint", "data_fingerprint"):
                ok_match = data.get(key) == target.get(key)
                self.check(
                    "PERF-RESULT-02",
                    ok_match,
                    f"{rel}#{key}",
                    f"result.{key} 与 plan.target.{key} 不一致。",
                )
                if not ok_match:
                    if key == "subject_sha":
                        self.protocol_invalid = True
                    else:
                        self.insufficient = True
            workload = self.plan.get("workload") if isinstance(self.plan.get("workload"), dict) else {}
            plan_duration = workload.get("duration_seconds")
            if is_number(plan_duration) and is_number(data.get("duration_seconds")):
                self.check(
                    "PERF-RESULT-03",
                    close_enough(float(data["duration_seconds"]), float(plan_duration), 0.01, 0.01),
                    f"{rel}#duration_seconds",
                    "result.duration_seconds 与 plan.workload.duration_seconds 不一致。",
                )
            plan_scope = workload.get("latency_scope", "all")
            if "latency_scope" in data:
                self.check(
                    "PERF-RESULT-03",
                    data.get("latency_scope") == plan_scope,
                    f"{rel}#latency_scope",
                    "result.latency_scope 与 plan.workload.latency_scope 不一致。",
                )
        method = data.get("percentile_method")
        self.check(
            "PERF-STAT-01",
            isinstance(method, str) and method in ALLOWED_PERCENTILE_METHODS,
            f"{rel}#percentile_method",
            "percentile_method 必须是 nearest_rank 或 linear。",
        )
        if not (isinstance(method, str) and method in ALLOWED_PERCENTILE_METHODS):
            self.protocol_invalid = True
        conclusion = data.get("conclusion")
        self.actual_conclusion = conclusion if isinstance(conclusion, str) else None
        self.check(
            "PERF-CONCL-01",
            isinstance(conclusion, str) and conclusion in ALLOWED_CONCLUSIONS,
            f"{rel}#conclusion",
            f"conclusion 必须是 {sorted(ALLOWED_CONCLUSIONS)} 之一。",
        )
        if not (isinstance(conclusion, str) and conclusion in ALLOWED_CONCLUSIONS):
            self.protocol_invalid = True
        loadgen = data.get("load_generator")
        if not isinstance(loadgen, dict):
            self.check("PERF-LOADGEN-01", False, f"{rel}#load_generator", "load_generator 必须是对象。")
            self.protocol_invalid = True
        else:
            for key in ("tool", "version"):
                value = loadgen.get(key)
                self.check(
                    "PERF-LOADGEN-01",
                    isinstance(value, str) and not is_placeholder(value),
                    f"{rel}#load_generator.{key}",
                    f"load_generator.{key} 必须是非占位字符串。",
                )
            for key in ("cpu_percent", "memory_percent"):
                value = loadgen.get(key)
                self.check(
                    "PERF-LOADGEN-01",
                    is_number(value) and 0.0 <= float(value) <= 100.0,
                    f"{rel}#load_generator.{key}",
                    f"load_generator.{key} 必须是 0..100 的数值。",
                )
            self.check(
                "PERF-LOADGEN-01",
                isinstance(loadgen.get("saturated"), bool),
                f"{rel}#load_generator.saturated",
                "load_generator.saturated 必须是布尔值。",
            )
        system_metrics = data.get("system_metrics")
        if not isinstance(system_metrics, dict):
            self.check(
                "PERF-RESULT-05",
                False,
                f"{rel}#system_metrics",
                "system_metrics 必须是对象，至少包含 app_cpu_percent/app_memory_percent/db_cpu_percent/db_memory_percent/slow_sql_count。",
            )
            self.insufficient = True
        else:
            for key in ("app_cpu_percent", "app_memory_percent", "db_cpu_percent", "db_memory_percent"):
                value = system_metrics.get(key)
                self.check(
                    "PERF-RESULT-05",
                    is_number(value) and 0.0 <= float(value) <= 100.0,
                    f"{rel}#system_metrics.{key}",
                    f"system_metrics.{key} 必须是 0..100 的数值。",
                )
            slow_sql = system_metrics.get("slow_sql_count")
            self.check(
                "PERF-RESULT-05",
                is_number(slow_sql) and float(slow_sql) >= 0,
                f"{rel}#system_metrics.slow_sql_count",
                "system_metrics.slow_sql_count 必须是大于等于 0 的数值。",
            )
            if not (
                all(is_number(system_metrics.get(key)) and 0.0 <= float(system_metrics[key]) <= 100.0 for key in ("app_cpu_percent", "app_memory_percent", "db_cpu_percent", "db_memory_percent"))
                and is_number(slow_sql)
                and float(slow_sql) >= 0
            ):
                self.protocol_invalid = True
        frontend_metrics = data.get("frontend_metrics")
        if frontend_metrics is not None:
            if not isinstance(frontend_metrics, dict):
                self.check(
                    "PERF-RESULT-05",
                    False,
                    f"{rel}#frontend_metrics",
                    "frontend_metrics 必须是对象（可选）。",
                )
                self.protocol_invalid = True
            else:
                for key in ("lcp_ms", "inp_ms", "cls", "ttfb_ms", "miniapp_launch_ms", "setdata_calls_per_sec", "setdata_kb", "wxml_nodes"):
                    if key in frontend_metrics:
                        value = frontend_metrics.get(key)
                        self.check(
                            "PERF-RESULT-05",
                            is_number(value) and float(value) >= 0,
                            f"{rel}#frontend_metrics.{key}",
                            f"frontend_metrics.{key} 必须是大于等于 0 的数值。",
                        )
                        if not (is_number(value) and float(value) >= 0):
                            self.protocol_invalid = True
        return True

    def load_raw(self) -> bool:
        assert self.result is not None
        method = self.result.get("percentile_method")
        if not (isinstance(method, str) and method in ALLOWED_PERCENTILE_METHODS):
            method = "nearest_rank"
        runs = self.result.get("runs")
        if isinstance(runs, list) and len(runs) > 0:
            combined: list[dict[str, Any]] = []
            for index, run in enumerate(runs):
                if not isinstance(run, dict):
                    self.check("PERF-RAW-01", False, f"result.json#runs[{index}]", "runs 项必须是对象。")
                    self.protocol_invalid = True
                    continue
                raw_path = run.get("raw_path")
                rows, header = self.load_raw_file(raw_path)
                if not rows:
                    continue
                if not self.raw_header:
                    self.raw_header = header
                combined.extend(rows)
                run_metrics = self.compute_metrics(rows, method)
                self.run_metrics.append({"run": run, "metrics": run_metrics})
                reported = run.get("latency_ms")
                if isinstance(reported, dict):
                    for stat in ("p50", "p95", "p99"):
                        actual = run_metrics["latency_ms"].get(stat)
                        value = reported.get(stat)
                        if actual is not None and is_number(value):
                            self.check(
                                "PERF-STAT-01",
                                close_enough(actual, float(value), 0.005, 1.0),
                                f"result.json#runs[{index}].latency_ms.{stat}",
                                f"run {stat} 报告值 {value} 与原始样本重算值 {actual:.3f} 不一致。",
                            )
            self.raw_rows = combined
        else:
            raw_path = self.result.get("raw_path")
            if raw_path is None and self.plan and isinstance(self.plan.get("workload"), dict):
                raw_path = self.plan.get("raw_path")
            if raw_path is None:
                raw_path = "raw/samples.csv"
            rows, header = self.load_raw_file(raw_path)
            self.raw_rows = rows
            self.raw_header = header
        if not self.raw_rows:
            self.add("PERF-RAW-02", self.perf_rel_path("raw"), "没有可用的原始样本行。")
            self.insufficient = True
            return False
        self.measured_rows = [row for row in self.raw_rows if not row.get("warmup")]
        if not self.measured_rows:
            self.add("PERF-RAW-02", self.perf_rel_path("raw"), "剔除预热后没有测量样本。")
            self.insufficient = True
            return False
        self.metrics = self.compute_metrics(self.raw_rows, method)
        scenarios = sorted({row["scenario"] for row in self.measured_rows})
        self.scenario_metrics = {name: self.scenario_metrics_for(name, method) for name in scenarios}
        return True

    def scenario_metrics_for(self, scenario: str, method: str) -> dict[str, Any]:
        rows = [row for row in self.raw_rows if row["scenario"] == scenario]
        return self.compute_metrics(rows, method)

    def validate_warmup(self) -> None:
        if not self.plan or not isinstance(self.plan.get("workload"), dict):
            return
        warmup = self.plan["workload"].get("warmup_seconds", 0)
        if not is_number(warmup) or float(warmup) <= 0:
            return
        rel = self.perf_rel_path("result.json")
        has_warmup_column = "warmup" in self.raw_header
        warmup_excluded = self.result.get("warmup_excluded") if self.result else None
        if warmup_excluded is False or (not has_warmup_column and warmup_excluded is not True):
            self.check(
                "PERF-RAW-04",
                False,
                rel,
                "plan 声明了 warmup_seconds>0，但原始样本没有 warmup 列或 result.warmup_excluded 不为 true；无法证明预热已剔除。",
            )
            self.protocol_invalid = True
        else:
            self.check("PERF-RAW-04", True, rel, "预热剔除口径已声明。")

    def validate_metrics(self) -> None:
        if not self.result or not self.metrics:
            return
        rel = self.perf_rel_path("result.json")
        metrics = self.metrics
        for key in ("completed_iterations", "failed_iterations"):
            reported = self.result.get(key)
            actual = metrics.get(key)
            self.check(
                "PERF-RESULT-04",
                is_number(reported) and int(reported) == int(actual),
                f"{rel}#{key}",
                f"{key} 报告值 {reported!r} 与原始样本重算值 {actual} 不一致。",
            )
        for key, rel_tol, abs_tol in (
            ("error_rate", 0.01, 0.001),
            ("throughput_rps", 0.01, 0.01),
        ):
            reported = self.result.get(key)
            actual = metrics.get(key)
            ok = (
                is_number(reported)
                and actual is not None
                and close_enough(float(actual), float(reported), rel_tol, abs_tol)
            )
            self.check(
                "PERF-RESULT-04",
                ok,
                f"{rel}#{key}",
                f"{key} 报告值 {reported!r} 与原始样本重算值 {actual!r} 不一致。",
            )
        reported_latency = self.result.get("latency_ms")
        if not isinstance(reported_latency, dict):
            self.check("PERF-STAT-01", False, f"{rel}#latency_ms", "latency_ms 必须是包含 p50/p95/p99 的对象。")
            self.protocol_invalid = True
        else:
            for stat in ("p50", "p95", "p99"):
                reported = reported_latency.get(stat)
                actual = metrics["latency_ms"].get(stat)
                ok = (
                    is_number(reported)
                    and actual is not None
                    and close_enough(float(actual), float(reported), 0.005, 1.0)
                )
                self.check(
                    "PERF-STAT-01",
                    ok,
                    f"{rel}#latency_ms.{stat}",
                    f"{stat} 报告值 {reported!r} 与原始样本重算值 {actual!r} 不一致。",
                )
        if isinstance(self.result.get("aggregation"), str) and self.result.get("aggregation") in {"mean_of_percentiles", "average_of_percentiles", "mean"}:
            self.check(
                "PERF-STAT-03",
                False,
                f"{rel}#aggregation",
                "禁止对分位数取平均；必须合并原始样本后重新计算分位数。",
            )
            self.protocol_invalid = True
        if self.run_metrics and isinstance(reported_latency, dict):
            run_p95 = []
            for item in self.run_metrics:
                value = item["run"].get("latency_ms", {}).get("p95") if isinstance(item["run"].get("latency_ms"), dict) else None
                if is_number(value):
                    run_p95.append(float(value))
            combined_p95 = metrics["latency_ms"].get("p95")
            reported_p95 = reported_latency.get("p95")
            if len(run_p95) >= 2 and combined_p95 is not None and is_number(reported_p95):
                mean_p95 = sum(run_p95) / len(run_p95)
                if close_enough(float(reported_p95), mean_p95, 0.005, 1.0) and not close_enough(
                    float(reported_p95), float(combined_p95), 0.005, 1.0
                ):
                    self.check(
                        "PERF-STAT-02",
                        False,
                        f"{rel}#latency_ms.p95",
                        f"报告 p95={reported_p95} 等于各 run p95 的算术平均 {mean_p95:.3f}，但合并原始样本重算为 {combined_p95:.3f}；禁止平均分位数。",
                    )
                    self.protocol_invalid = True
        if len(self.scenario_metrics) >= 2 and isinstance(reported_latency, dict):
            scenario_p95 = []
            for item in self.scenario_metrics.values():
                value = item.get("latency_ms", {}).get("p95") if isinstance(item.get("latency_ms"), dict) else None
                if is_number(value):
                    scenario_p95.append(float(value))
            combined_p95 = metrics["latency_ms"].get("p95")
            reported_p95 = reported_latency.get("p95")
            if len(scenario_p95) >= 2 and combined_p95 is not None and is_number(reported_p95):
                mean_p95 = sum(scenario_p95) / len(scenario_p95)
                if close_enough(float(reported_p95), mean_p95, 0.005, 1.0) and not close_enough(
                    float(reported_p95), float(combined_p95), 0.005, 1.0
                ):
                    self.check(
                        "PERF-STAT-02",
                        False,
                        f"{rel}#latency_ms.p95",
                        f"报告 p95={reported_p95} 等于各 scenario p95 的算术平均 {mean_p95:.3f}，但合并原始样本重算为 {combined_p95:.3f}；禁止平均分位数。",
                    )
                    self.protocol_invalid = True

    # ---------- guardrails and thresholds ----------

    def validate_guardrails(self) -> None:
        if not self.plan or not self.result or not self.metrics:
            return
        rel = self.perf_rel_path("result.json")
        plan_rel = self.perf_rel_path("plan.json")
        guardrails = self.plan.get("guardrails") if isinstance(self.plan.get("guardrails"), dict) else {}
        workload = self.plan.get("workload") if isinstance(self.plan.get("workload"), dict) else {}
        model = workload.get("model")
        completed = self.metrics.get("completed_iterations")
        error_rate = self.metrics.get("error_rate")
        min_samples = guardrails.get("min_samples")
        if is_number(min_samples) and is_number(completed):
            self.check(
                "PERF-GUARD-02",
                int(completed) >= int(min_samples),
                f"{rel}#completed_iterations",
                f"有效样本数 {completed} 小于 guardrails.min_samples={int(min_samples)}；样本不足，不能下结论。",
            )
            if int(completed) < int(min_samples):
                self.protocol_invalid = True
        max_error = guardrails.get("max_error_rate")
        if is_number(max_error) and error_rate is not None:
            ok = float(error_rate) <= float(max_error)
            self.check(
                "PERF-GUARD-01",
                ok,
                f"{rel}#error_rate",
                f"错误率 {error_rate:.4f} 超过 guardrails.max_error_rate={max_error}。",
            )
            if not ok:
                self.threshold_failed = True

        loadgen = self.result.get("load_generator") if isinstance(self.result.get("load_generator"), dict) else {}
        cpu = loadgen.get("cpu_percent")
        mem = loadgen.get("memory_percent")
        max_cpu = guardrails.get("max_loadgen_cpu_percent")
        max_mem = guardrails.get("max_loadgen_memory_percent")
        if is_number(max_cpu) and is_number(cpu):
            ok = float(cpu) <= float(max_cpu)
            self.check(
                "PERF-LOADGEN-03",
                ok,
                f"{rel}#load_generator.cpu_percent",
                f"压测机 CPU {cpu}% 超过 guardrails.max_loadgen_cpu_percent={max_cpu}%；结果可能受压测端瓶颈影响。",
            )
            if not ok:
                self.protocol_invalid = True
        if is_number(max_mem) and is_number(mem):
            ok = float(mem) <= float(max_mem)
            self.check(
                "PERF-LOADGEN-03",
                ok,
                f"{rel}#load_generator.memory_percent",
                f"压测机内存 {mem}% 超过 guardrails.max_loadgen_memory_percent={max_mem}%；结果可能受压测端瓶颈影响。",
            )
            if not ok:
                self.protocol_invalid = True
        if guardrails.get("require_loadgen_not_saturated") is True:
            ok = loadgen.get("saturated") is False
            self.check(
                "PERF-LOADGEN-02",
                ok,
                f"{rel}#load_generator.saturated",
                "压测机已饱和（saturated=true）；本次结果不能用于判定被测系统性能。",
            )
            if not ok:
                self.protocol_invalid = True

        dropped = self.result.get("dropped_iterations")
        scheduled = self.result.get("scheduled_iterations")
        max_dropped = guardrails.get("max_dropped_ratio")
        if model == "open":
            ok_dropped = is_number(dropped) and float(dropped) >= 0
            self.check(
                "PERF-OPEN-01",
                ok_dropped,
                f"{rel}#dropped_iterations",
                "open 模型必须报告非负 dropped_iterations。",
            )
            ok_scheduled = is_number(scheduled) and float(scheduled) > 0
            self.check(
                "PERF-OPEN-01",
                ok_scheduled,
                f"{rel}#scheduled_iterations",
                "open 模型必须报告大于 0 的 scheduled_iterations。",
            )
            if not ok_dropped or not ok_scheduled:
                self.protocol_invalid = True
            if ok_dropped and ok_scheduled and is_number(completed):
                expected_total = float(completed) + float(dropped)
                self.check(
                    "PERF-OPEN-04",
                    close_enough(float(scheduled), expected_total, 0.0, 0.5),
                    f"{rel}#scheduled_iterations",
                    f"scheduled_iterations={scheduled} 应等于 completed_iterations({completed}) + dropped_iterations({dropped})。",
                )
                if not close_enough(float(scheduled), expected_total, 0.0, 0.5):
                    self.protocol_invalid = True
                dropped_ratio = float(dropped) / float(scheduled)
                self.metrics["dropped_ratio"] = dropped_ratio
                if is_number(max_dropped):
                    ok_ratio = dropped_ratio <= float(max_dropped)
                    self.check(
                        "PERF-OPEN-02",
                        ok_ratio,
                        f"{rel}#dropped_iterations",
                        f"丢弃迭代比例 {dropped_ratio:.4f} 超过 guardrails.max_dropped_ratio={max_dropped}；开放模型未按目标到达率施压。",
                    )
                    if not ok_ratio:
                        self.protocol_invalid = True
                rate = workload.get("arrival_rate_rps")
                duration = workload.get("duration_seconds")
                ramp_up = workload.get("ramp_up_seconds", 0)
                ramp_down = workload.get("ramp_down_seconds", 0)
                if (
                    is_number(rate)
                    and is_number(duration)
                    and is_number(ramp_up)
                    and is_number(ramp_down)
                    and float(ramp_up) == 0
                    and float(ramp_down) == 0
                ):
                    expected_scheduled = float(rate) * float(duration)
                    self.check(
                        "PERF-OPEN-05",
                        close_enough(float(scheduled), expected_scheduled, 0.10, 1.0),
                        f"{rel}#scheduled_iterations",
                        f"无 ramp 的 open 模型 scheduled_iterations={scheduled} 与 arrival_rate_rps*duration={expected_scheduled:.1f} 不一致。",
                    )
                    if not close_enough(float(scheduled), expected_scheduled, 0.10, 1.0):
                        self.protocol_invalid = True
        elif model == "closed":
            if is_number(dropped) and float(dropped) > 0:
                self.check(
                    "PERF-OPEN-03",
                    False,
                    f"{rel}#dropped_iterations",
                    "closed 模型不应报告 dropped_iterations>0；请改用 interrupted_iterations 并说明原因。",
                )
                self.protocol_invalid = True
            else:
                self.check("PERF-OPEN-03", True, f"{rel}#dropped_iterations", "closed 模型未报告 dropped_iterations>0。")
                self.metrics["dropped_ratio"] = 0.0

    def metric_value_from(self, source: dict[str, Any], metric: str, stat: str) -> float | None:
        if metric == "latency_ms":
            latencies = source.get("latency_ms") if isinstance(source.get("latency_ms"), dict) else {}
            value = latencies.get(stat)
            return float(value) if is_number(value) else None
        if metric == "error_rate":
            value = source.get("error_rate")
            return float(value) if is_number(value) else None
        if metric == "throughput_rps":
            value = source.get("throughput_rps")
            return float(value) if is_number(value) else None
        if metric == "completed_iterations":
            value = source.get("completed_iterations")
            return float(value) if is_number(value) else None
        if metric == "failed_iterations":
            value = source.get("failed_iterations")
            return float(value) if is_number(value) else None
        if metric == "sample_count":
            value = source.get("completed_iterations")
            return float(value) if is_number(value) else None
        if metric == "dropped_ratio":
            value = source.get("dropped_ratio")
            return float(value) if is_number(value) else None
        return None

    def metric_value(self, metric: str, stat: str, scenario: str | None = None) -> float | None:
        if not self.result:
            return None
        source = self.metrics
        if scenario:
            source = self.scenario_metrics.get(scenario, {})
        value = self.metric_value_from(source, metric, stat)
        if value is not None:
            return value
        if metric == "dropped_ratio":
            value = self.metrics.get("dropped_ratio")
            return float(value) if is_number(value) else None
        if metric == "scheduled_iterations":
            value = self.result.get("scheduled_iterations")
            return float(value) if is_number(value) else None
        if metric == "dropped_iterations":
            value = self.result.get("dropped_iterations")
            return float(value) if is_number(value) else None
        if isinstance(metric, str) and metric in {"loadgen_cpu_percent", "loadgen_memory_percent"}:
            loadgen = self.result.get("load_generator") if isinstance(self.result.get("load_generator"), dict) else {}
            key = "cpu_percent" if metric == "loadgen_cpu_percent" else "memory_percent"
            value = loadgen.get(key)
            return float(value) if is_number(value) else None
        if isinstance(metric, str) and metric in {"app_cpu_percent", "app_memory_percent", "db_cpu_percent", "db_memory_percent", "slow_sql_count"}:
            system_metrics = self.result.get("system_metrics") if isinstance(self.result.get("system_metrics"), dict) else {}
            value = system_metrics.get(metric)
            return float(value) if is_number(value) else None
        if isinstance(metric, str) and metric in {"lcp_ms", "inp_ms", "cls", "ttfb_ms", "miniapp_launch_ms", "setdata_calls_per_sec", "setdata_kb", "wxml_nodes"}:
            frontend_metrics = self.result.get("frontend_metrics") if isinstance(self.result.get("frontend_metrics"), dict) else {}
            value = frontend_metrics.get(metric)
            return float(value) if is_number(value) else None
        return None

    def compare(self, actual: float, op: str, expected: float) -> bool:
        if op == "<=":
            return actual <= expected
        if op == "<":
            return actual < expected
        if op == ">=":
            return actual >= expected
        if op == ">":
            return actual > expected
        if op == "==":
            return close_enough(actual, expected, 0.0, 1e-9)
        return False

    def validate_thresholds_against_metrics(self) -> None:
        if not self.result or not self.metrics:
            return
        rel = self.perf_rel_path("result.json")
        computed: dict[str, dict[str, Any]] = {}
        skipped_ids: set[str] = set()
        for index, threshold in enumerate(self.thresholds):
            threshold_id = threshold.get("id")
            metric = threshold.get("metric")
            stat = threshold.get("stat")
            op = threshold.get("op")
            expected = threshold.get("value")
            scenario = threshold.get("scenario")
            comparison = threshold.get("comparison", "absolute")
            if not isinstance(metric, str) or not isinstance(stat, str) or not isinstance(op, str) or op not in OPS or not is_number(expected):
                continue
            actual = self.metric_value(metric, stat, scenario if isinstance(scenario, str) else None)
            if actual is None:
                self.check(
                    "PERF-THRESH-04",
                    False,
                    f"{rel}#thresholds[{index}]",
                    f"无法计算阈值 {threshold_id} 所需指标 {metric}.{stat}。",
                )
                self.protocol_invalid = True
                continue
            if comparison == "relative_to_baseline":
                baseline_value = None
                if self.baseline_metrics is not None:
                    baseline_value = self.metric_value_from(self.baseline_metrics, metric, stat)
                if baseline_value is None:
                    self.check(
                        "PERF-THRESH-05",
                        False,
                        f"{rel}#thresholds[{index}]",
                        f"相对回退阈值 {threshold_id} 需要可重算的基线指标 {metric}.{stat}；当前基线缺失或不含该指标。",
                    )
                    self.insufficient = True
                    skipped_ids.add(str(threshold_id))
                    continue
                limit = baseline_value * float(expected)
                relative_passed = self.compare(actual, op, limit)
                budget = self.budgets.get(str(threshold.get("budget_id")))
                budget_target = budget.get("target") if isinstance(budget, dict) else None
                absolute_passed = True
                if is_number(budget_target):
                    absolute_op = ">=" if metric == "throughput_rps" else "<="
                    absolute_passed = self.compare(actual, absolute_op, float(budget_target))
                passed = relative_passed and absolute_passed
                computed[str(threshold_id)] = {
                    "id": threshold_id,
                    "metric": metric,
                    "stat": stat,
                    "op": op,
                    "value": float(expected),
                    "actual": actual,
                    "baseline_value": baseline_value,
                    "limit": limit,
                    "absolute_limit": float(budget_target) if is_number(budget_target) else None,
                    "passed": passed,
                }
                self.check(
                    "PERF-THRESH-04",
                    relative_passed,
                    f"{rel}#thresholds[{index}]",
                    f"相对回退阈值 {threshold_id} 未通过：{metric}.{stat}={actual:.4f}，基线={baseline_value:.4f}，要求 {op} {limit:.4f}（倍率 {expected}）。",
                )
                if is_number(budget_target):
                    self.check(
                        "PERF-THRESH-04",
                        absolute_passed,
                        f"{rel}#thresholds[{index}]",
                        f"绝对预算上限未通过：{metric}.{stat}={actual:.4f}，预算目标 {budget_target}。",
                    )
                if not passed:
                    self.threshold_failed = True
                continue
            passed = self.compare(actual, op, float(expected))
            computed[str(threshold_id)] = {
                "id": threshold_id,
                "metric": metric,
                "stat": stat,
                "op": op,
                "value": float(expected),
                "actual": actual,
                "passed": passed,
            }
            self.check(
                "PERF-THRESH-04",
                passed,
                f"{rel}#thresholds[{index}]",
                f"阈值 {threshold_id} 未通过：{metric}.{stat}={actual:.4f}，要求 {op} {expected}。",
            )
            if not passed:
                self.threshold_failed = True
        reported_results = self.result.get("threshold_results")
        if isinstance(reported_results, list):
            reported_by_id = {
                str(item.get("id")): item for item in reported_results if isinstance(item, dict) and item.get("id") is not None
            }
            for threshold_id, actual_result in computed.items():
                if threshold_id in skipped_ids:
                    continue
                reported = reported_by_id.get(threshold_id)
                ok = isinstance(reported, dict)
                if ok:
                    ok = (
                        reported.get("passed") is actual_result["passed"]
                        and is_number(reported.get("actual"))
                        and close_enough(
                            float(reported["actual"]),
                            float(actual_result["actual"]),
                            0.005,
                            0.01,
                        )
                    )
                    if ok and "limit" in actual_result and "limit" in reported:
                        ok = is_number(reported.get("limit")) and close_enough(
                            float(reported["limit"]),
                            float(actual_result["limit"]),
                            0.005,
                            0.01,
                        )
                self.check(
                    "PERF-THRESH-03",
                    ok,
                    f"{rel}#threshold_results",
                    f"threshold_results 中 {threshold_id} 与重算结果不一致或缺失。",
                )
                if not ok:
                    self.protocol_invalid = True
            extra_ids = sorted(set(reported_by_id) - set(computed) - skipped_ids)
            if extra_ids:
                self.check(
                    "PERF-THRESH-03",
                    False,
                    f"{rel}#threshold_results",
                    f"threshold_results 包含未在 plan.thresholds 中定义的 id：{', '.join(extra_ids)}。",
                )
                self.protocol_invalid = True

    # ---------- baseline, retest, report ----------

    def validate_baseline(self) -> None:
        if not self.plan or not self.result:
            return
        mode = self.plan.get("mode")
        if mode != "acceptance":
            return
        plan_rel = self.perf_rel_path("plan.json")
        baseline_cfg = self.plan.get("baseline") if isinstance(self.plan.get("baseline"), dict) else {}
        required = baseline_cfg.get("required", True)
        if required is False:
            sla_thresholds = [
                item
                for item in self.thresholds
                if item.get("source") == "sla" and isinstance(item.get("evidence"), str)
            ]
            self.check(
                "PERF-BASE-01",
                len(sla_thresholds) > 0,
                plan_rel,
                "acceptance 模式若 baseline.required=false，必须至少有一条 source=sla 且带 evidence 的阈值。",
            )
            if not sla_thresholds:
                self.insufficient = True
            return
        baseline_rel = baseline_cfg.get("path", "baseline.json")
        path = self.resolve_artifact(baseline_rel)
        rel = self.rel(path) if path is not None else str(baseline_rel)
        if path is None or not path.is_file():
            self.check(
                "PERF-BASE-01",
                False,
                rel,
                "acceptance 模式缺少基线文件；没有实测基线或 SLA 时不能判定验收通过，请先执行 baseline 模式。",
            )
            self.insufficient = True
            return
        data = self.load_json(path, rel)
        if not isinstance(data, dict):
            self.check("PERF-BASE-01", False, rel, "baseline.json 顶层必须是对象。")
            self.insufficient = True
            return
        for key in (
            "baseline_id",
            "subject_sha",
            "environment_id",
            "environment_fingerprint",
            "data_fingerprint",
            "captured_at",
            "raw_path",
            "sample_count",
            "percentile_method",
            "latency_ms",
            "error_rate",
            "throughput_rps",
        ):
            self.check(
                "PERF-BASE-01",
                key in data and not is_placeholder(data.get(key)),
                f"{rel}#{key}",
                f"baseline.{key} 缺失或为占位值。",
            )
        target = self.plan.get("target") if isinstance(self.plan.get("target"), dict) else {}
        for key in ("environment_id", "environment_fingerprint", "data_fingerprint"):
            self.check(
                "PERF-BASE-02",
                data.get(key) == target.get(key),
                f"{rel}#{key}",
                f"baseline.{key} 与当前 plan.target.{key} 不一致；环境/数据不可比，不能作为基线。",
            )
            if data.get(key) != target.get(key):
                self.insufficient = True
        guardrails = self.plan.get("guardrails") if isinstance(self.plan.get("guardrails"), dict) else {}
        min_samples = guardrails.get("min_samples")
        self.check(
            "PERF-BASE-01",
            is_number(data.get("sample_count")),
            f"{rel}#sample_count",
            "baseline.sample_count 必须是数值。",
        )
        if is_number(min_samples) and is_number(data.get("sample_count")):
            self.check(
                "PERF-BASE-04",
                int(data["sample_count"]) >= int(min_samples),
                f"{rel}#sample_count",
                f"基线样本数 {data['sample_count']} 小于 guardrails.min_samples={int(min_samples)}。",
            )
            if int(data["sample_count"]) < int(min_samples):
                self.insufficient = True
        method = data.get("percentile_method")
        self.check(
            "PERF-BASE-03",
            isinstance(method, str) and method in ALLOWED_PERCENTILE_METHODS,
            f"{rel}#percentile_method",
            "baseline.percentile_method 必须是 nearest_rank 或 linear。",
        )
        if not (isinstance(method, str) and method in ALLOWED_PERCENTILE_METHODS):
            self.insufficient = True
            method = "nearest_rank"
        raw_path = data.get("raw_path")
        rows, header = self.load_raw_file(raw_path, base=path.parent)
        if not rows:
            self.check("PERF-BASE-03", False, rel, "基线原始样本缺失或为空；基线不可复算。")
            self.insufficient = True
            return
        baseline_metrics = self.compute_metrics(rows, method)
        self.baseline_metrics = baseline_metrics
        reported_latency = data.get("latency_ms") if isinstance(data.get("latency_ms"), dict) else {}
        for stat in ("p50", "p95", "p99"):
            actual = baseline_metrics["latency_ms"].get(stat)
            reported = reported_latency.get(stat)
            ok = is_number(reported) and actual is not None and close_enough(float(actual), float(reported), 0.005, 1.0)
            self.check(
                "PERF-BASE-03",
                ok,
                f"{rel}#latency_ms.{stat}",
                f"基线 {stat} 报告值 {reported!r} 与基线原始样本重算值 {actual!r} 不一致。",
            )
            if not ok:
                self.insufficient = True
        for key, rel_tol, abs_tol in (("error_rate", 0.01, 0.001), ("throughput_rps", 0.01, 0.01)):
            actual = baseline_metrics.get(key)
            reported = data.get(key)
            ok = is_number(reported) and actual is not None and close_enough(float(actual), float(reported), rel_tol, abs_tol)
            self.check(
                "PERF-BASE-03",
                ok,
                f"{rel}#{key}",
                f"基线 {key} 报告值 {reported!r} 与基线原始样本重算值 {actual!r} 不一致。",
            )
            if not ok:
                self.insufficient = True

    def validate_retest(self) -> None:
        if not self.plan or not self.result:
            return
        retest_cfg = self.plan.get("retest") if isinstance(self.plan.get("retest"), dict) else {}
        of_run_id = retest_cfg.get("of_run_id")
        path = self.perf_path("retest.json")
        rel = self.perf_rel_path("retest.json")
        if of_run_id:
            if not path.is_file():
                self.check(
                    "PERF-RETEST-01",
                    False,
                    rel,
                    f"plan 声明复测 of_run_id={of_run_id!r}，但缺少 retest.json。",
                )
                self.insufficient = True
                return
        if not path.is_file():
            return
        data = self.load_json(path, rel)
        if not isinstance(data, dict):
            self.check("PERF-RETEST-01", False, rel, "retest.json 顶层必须是对象。")
            self.insufficient = True
            return
        if of_run_id:
            self.check(
                "PERF-RETEST-01",
                data.get("retest_of") == of_run_id,
                f"{rel}#retest_of",
                f"retest.retest_of={data.get('retest_of')!r} 与 plan.retest.of_run_id={of_run_id!r} 不一致。",
            )
        for key in ("retest_of", "reason", "change"):
            value = data.get(key)
            self.check(
                "PERF-RETEST-03",
                isinstance(value, str) and not is_placeholder(value),
                f"{rel}#{key}",
                f"retest.{key} 必须是非占位字符串。",
            )
        self.check(
            "PERF-RETEST-02",
            data.get("same_environment") is True,
            f"{rel}#same_environment",
            "复测必须声明 same_environment=true。",
        )
        target = self.plan.get("target") if isinstance(self.plan.get("target"), dict) else {}
        self.check(
            "PERF-RETEST-02",
            data.get("environment_fingerprint") == target.get("environment_fingerprint"),
            f"{rel}#environment_fingerprint",
            "复测环境指纹与当前 plan.target.environment_fingerprint 不一致。",
        )
        result_path = data.get("result_path")
        resolved = self.resolve_artifact(result_path) if isinstance(result_path, str) else None
        self.check(
            "PERF-RETEST-04",
            resolved is not None and resolved.is_file(),
            f"{rel}#result_path",
            "retest.result_path 必须指向存在的结果文件。",
        )
        if not (
            data.get("same_environment") is True
            and data.get("environment_fingerprint") == target.get("environment_fingerprint")
            and resolved is not None
            and resolved.is_file()
        ):
            self.insufficient = True

    def validate_report(self) -> None:
        if not self.plan:
            return
        report_cfg = self.plan.get("report") if isinstance(self.plan.get("report"), dict) else {}
        if report_cfg.get("required") is not True:
            return
        report_rel = report_cfg.get("path", "report.md")
        path = self.resolve_artifact(report_rel)
        rel = self.rel(path) if path is not None else str(report_rel)
        if path is None or not path.is_file():
            self.check("PERF-REPORT-01", False, rel, "缺少性能测试报告 report.md。")
            self.insufficient = True
            return
        try:
            text = path.read_text(encoding="utf-8-sig")
        except (OSError, UnicodeDecodeError) as exc:
            raise GateError(f"{rel}: 无法读取报告：{exc}") from exc
        self.check(
            "PERF-REPORT-01",
            bool(text.strip()),
            rel,
            "性能测试报告为空。",
        )
        has_conclusion = ("结论" in text) or ("Conclusion" in text) or ("conclusion" in text)
        has_limits = ("限制" in text) or ("Limitations" in text) or ("limitations" in text)
        self.check(
            "PERF-REPORT-02",
            has_conclusion and has_limits,
            rel,
            "报告必须包含“结论”和“限制”（或 Conclusion/Limitations）章节。",
        )
        if not text.strip() or not (has_conclusion and has_limits):
            self.insufficient = True

    # ---------- conclusion ----------

    def compute_expected_conclusion(self) -> str:
        if self.protocol_invalid:
            return "invalid"
        if self.insufficient:
            return "insufficient_evidence"
        if self.threshold_failed:
            return "fail"
        if self.plan and self.plan.get("mode") == "baseline":
            return "baseline_established"
        return "pass"

    def validate_conclusion(self) -> None:
        if not self.result:
            return
        expected = self.compute_expected_conclusion()
        self.expected_conclusion = expected
        actual = self.actual_conclusion
        rel = self.perf_rel_path("result.json")
        if actual != expected:
            rule = "PERF-CONCL-03" if actual == "pass" and expected != "pass" else "PERF-CONCL-02"
            self.check(
                rule,
                False,
                f"{rel}#conclusion",
                f"结论不一致：result.conclusion={actual!r}，按协议与重算结果应为 {expected!r}。",
            )
        else:
            self.check("PERF-CONCL-02", True, f"{rel}#conclusion", "结论与协议/重算结果一致。")
        if self.plan and self.plan.get("mode") == "baseline" and actual == "pass":
            self.check(
                "PERF-CONCL-03",
                False,
                f"{rel}#conclusion",
                "baseline 模式只能产出 baseline_established，不能宣称验收通过（pass）。",
            )
        if self.plan and self.plan.get("mode") == "acceptance" and actual == "baseline_established":
            self.check(
                "PERF-CONCL-03",
                False,
                f"{rel}#conclusion",
                "acceptance 模式不能只产出 baseline_established；必须按阈值判定 pass/fail。",
            )

    # ---------- run ----------

    def run(self) -> tuple[int, dict[str, Any]]:
        if not self.discover():
            return EXIT_NOT_APPLICABLE, {
                "profile": PROFILE,
                "status": "not_applicable",
                "checked": 0,
                "findings": [],
                "reason": "未发现 performance/ 目录或可识别的性能预算/测试产物。",
            }
        self.validate_budget()
        plan_ok = self.validate_plan()
        result_ok = self.validate_result()
        if plan_ok and result_ok:
            raw_ok = self.load_raw()
            if raw_ok:
                self.validate_warmup()
                self.validate_metrics()
                self.validate_guardrails()
                self.validate_baseline()
                self.validate_thresholds_against_metrics()
                self.validate_retest()
                self.validate_report()
                self.validate_conclusion()
            else:
                self.validate_report()
                self.validate_conclusion()
        else:
            self.validate_report()
            self.validate_conclusion()
        status = "pass" if not self.findings else "fail"
        exit_code = EXIT_PASS if status == "pass" else EXIT_FAIL
        payload = {
            "profile": PROFILE,
            "status": status,
            "checked": self.checked,
            "findings": [finding.as_dict() for finding in self.findings],
            "expected_conclusion": self.expected_conclusion,
            "actual_conclusion": self.actual_conclusion,
            "metrics": {
                "completed_iterations": self.metrics.get("completed_iterations"),
                "failed_iterations": self.metrics.get("failed_iterations"),
                "error_rate": self.metrics.get("error_rate"),
                "throughput_rps": self.metrics.get("throughput_rps"),
                "latency_ms": self.metrics.get("latency_ms"),
                "dropped_ratio": self.metrics.get("dropped_ratio"),
            },
            "manual_checks": self.manual_checks,
        }
        return exit_code, payload


def format_human(payload: dict[str, Any]) -> str:
    lines = [
        f"profile: {payload.get('profile')}",
        f"status: {payload.get('status')}",
        f"checked: {payload.get('checked')}",
    ]
    if payload.get("reason"):
        lines.append(f"reason: {payload['reason']}")
    if payload.get("expected_conclusion") or payload.get("actual_conclusion"):
        lines.append(
            f"conclusion: actual={payload.get('actual_conclusion')!r} expected={payload.get('expected_conclusion')!r}"
        )
    findings = payload.get("findings") or []
    if findings:
        lines.append("findings:")
        for item in findings:
            location = item.get("path", "")
            if item.get("line"):
                location = f"{location}:{item['line']}"
            lines.append(f"  - [{item.get('rule')}] {location}: {item.get('message')}")
    else:
        lines.append("findings: none")
    manual = payload.get("manual_checks") or []
    if manual:
        lines.append("manual checks (not machine-verified):")
        for item in manual:
            lines.append(f"  - {item}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass
    parser = argparse.ArgumentParser(
        description="Offline performance budget and test-protocol gate (profile=performance)."
    )
    parser.add_argument("--root", required=True, help="Project root (or a performance directory containing plan.json).")
    parser.add_argument("--json", action="store_true", help="Print only a JSON object to stdout.")
    args = parser.parse_args(argv)
    root = Path(args.root)
    if not root.exists() or not root.is_dir():
        payload = {
            "profile": PROFILE,
            "status": "error",
            "checked": 0,
            "findings": [
                {
                    "rule": "PERF-ERROR",
                    "path": str(args.root),
                    "line": 0,
                    "message": "--root 不存在或不是目录。",
                }
            ],
        }
        if args.json:
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            print(format_human(payload))
        return EXIT_ERROR
    gate = Gate(root)
    try:
        exit_code, payload = gate.run()
    except GateError as exc:
        payload = {
            "profile": PROFILE,
            "status": "error",
            "checked": gate.checked,
            "findings": [
                {
                    "rule": "PERF-ERROR",
                    "path": gate.perf_rel,
                    "line": 0,
                    "message": str(exc),
                }
            ],
        }
        exit_code = EXIT_ERROR
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(format_human(payload))
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
