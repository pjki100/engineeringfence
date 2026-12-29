#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Regression tests for tools/fence_gate.py (stdlib unittest only).

Run: python -m unittest discover -s tests -v
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "tools" / "fence_gate.py"
HEAD = "0123456789abcdef0123456789abcdef01234567"
BASE = "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
LANE = "lane-a"
SLICE = "slice-1"
SUB = "verification/%s/%s" % (LANE, SLICE)


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def write_bytes(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def report_text(
    *,
    pass_value: str = "true",
    review_stage: str = "acceptance",
    owner: str = LANE,
    reviewer: str = "reviewer-lead",
    baseline: str = BASE,
    delivery: str = HEAD,
    s_conclusions=None,
    d_conclusions=None,
    s_evidence=None,
    d_evidence=None,
    contract_rows=None,
    deliverables=None,
    review_paths=None,
    defects=None,
    review_rounds=None,
    hc_ref: str = SUB + "/evidence/hc.log",
    feature_map_ref: str = "feature-map.tsv",
    eval_ref: str = "不适用",
    verify_ref: str = SUB + "/evidence/verify.log",
    ledger_ref: str = "lessons-ledger.tsv",
    gardener_ref: str = "reviewer-lead 已复核",
    counts=(0, 0, 0, 0),
    known_gaps: str = "无",
    needs_human: str = "无",
    conclusion: str = "材料自洽，提交人工审核",
    time_str: str = "2026-12-29T10:00:00+08:00",
    extra_s_rows=None,
    extra_d_rows=None,
) -> str:
    s_conclusions = s_conclusions or {}
    d_conclusions = d_conclusions or {}
    s_evidence = s_evidence or {}
    d_evidence = d_evidence or {}
    contract_rows = contract_rows or {}
    deliverables = deliverables or {}
    review_paths = review_paths or {}
    defects = defects or []
    review_rounds = review_rounds or []

    lines = []
    lines.append("# 交付质量门报告")
    lines.append("")
    lines.append("## 1. 基本信息")
    lines.append("")
    lines.append("| 字段 | 值 |")
    lines.append("| --- | --- |")
    lines.append("| lane / slice | `%s` / `%s` |" % (LANE, SLICE))
    lines.append("| owner | `%s` |" % owner)
    lines.append("| 基线 head | `%s` |" % baseline)
    lines.append("| 交付 head | `%s` |" % delivery)
    lines.append("| 分支 / worktree | `feat/lane-a` / `worktree-a` |")
    lines.append("| 构建指纹 | `build-20261229-abc123` |")
    lines.append("| 验收合同 | `%s/acceptance-contract.md` |" % SUB)
    lines.append("| 审核者 | `%s` |" % reviewer)
    lines.append("| 信任阶梯阶段 | `Stage 2` |")
    lines.append("| 时间 | `%s` |" % time_str)
    lines.append("")
    lines.append("## 2. 第一道闸：S0–S8 开工前快照")
    lines.append("")
    lines.append("| ID | 检查项 | 结论（通过 / 不通过） | 证据 / 说明 |")
    lines.append("| --- | --- | --- | --- |")
    s_items = [
        ("S0", "技能 / 文档真加载"), ("S1", "无伪澄清追问"), ("S2", "上下文已读"),
        ("S3", "产出形态已定"), ("S4", "依赖已识别"), ("S5", "成本已判断"),
        ("S6", "铁律冲突已查"), ("S7", "完成定义已定"), ("S8", "上下游已关联"),
    ]
    for sid, label in s_items:
        concl = s_conclusions.get(sid, "通过")
        ev = s_evidence.get(sid, "已核对 docs/03-three-gates.md 与 docs/01-constraint-layers.md；关键约束 %s 已记录" % sid)
        lines.append("| %s | %s | %s | %s |" % (sid, label, concl, ev))
    for row in (extra_s_rows or []):
        lines.append(row)
    lines.append("")
    lines.append("## 3. 第二道闸：D1–D15 交付前自检")
    lines.append("")
    lines.append("| ID | 检查项 | 结论（通过 / 不通过） | 证据 / 说明 |")
    lines.append("| --- | --- | --- | --- |")
    d_items = [
        ("D1", "责任转嫁"), ("D2", "半途交付"), ("D3", "最优步隐藏"),
        ("D4", "伪阻断提问"), ("D5", "尾巴豁免"), ("D6", "自主闭环"),
        ("D7", "活干到底"), ("D8", "确定性代码"), ("D9", "可靠验证"),
        ("D10", "沟通准确"), ("D11", "语言后门审计"), ("D12", "闸门加载时机"),
        ("D13", "可核验依据"), ("D14", "隐含口径显式化"), ("D15", "豁免边界"),
    ]
    for did, label in d_items:
        concl = d_conclusions.get(did, "通过")
        ev = d_evidence.get(did, "已核对报告与证据；%s 未命中，证据见 %s/evidence/result.json" % (did, SUB))
        lines.append("| %s | %s | %s | %s |" % (did, label, concl, ev))
    for row in (extra_d_rows or []):
        lines.append(row)
    lines.append("")
    lines.append("## 4. 验收合同对照")
    lines.append("")
    lines.append("| 指标 | 阈值 | 实际值 | 判定（通过 / 不通过 / BLOCKED / N/A） | 证据 |")
    lines.append("| --- | --- | --- | --- | --- |")
    default_contract_rows = [
        ("BLOCKER", "= 0", "0", "通过", SUB + "/evidence/result.json"),
        ("MAJOR", "人类验收 = 0；中间交接 ≤ 2（每条有 owner + 计划）", "0", "通过", SUB + "/evidence/result.json"),
        ("覆盖率", "100%", "100%", "通过", SUB + "/evidence/result.json"),
        ("构建 / 单测", "退出码 0", "退出码 0", "通过", SUB + "/evidence/run.log"),
        ("前端 / 客户端构建", "退出码 0", "退出码 0", "通过", SUB + "/evidence/run.log"),
        ("写集 / 事务 / 回读", "100%", "100%", "通过", SUB + "/evidence/result.json"),
        ("DELETE 白名单", "无越界", "无越界", "通过", SUB + "/evidence/result.json"),
        ("模拟标记", "100%", "100%", "通过", SUB + "/evidence/result.json"),
        ("UI 对比卡", "同状态 + 布局数据", "同状态 + 布局数据", "通过", SUB + "/evidence/result.json"),
        ("脱敏", "无敏感信息", "无敏感信息", "通过", SUB + "/evidence/result.json"),
        ("硬约束 HC-01～HC-14", "全绿", "全绿", "通过", SUB + "/evidence/hc.log"),
        ("feature map 覆盖", "100% 有 `feature_id`", "100%", "通过", "feature-map.tsv"),
        ("skill / CLI eval（如适用）", "10/10、无假阳性 / 假阴性", "不适用", "N/A", "不适用（无 skill/CLI 变更）"),
    ]
    for name, threshold, actual, verdict, evidence in default_contract_rows:
        if name in contract_rows:
            threshold, actual, verdict, evidence = contract_rows[name]
        lines.append("| %s | %s | %s | %s | %s |" % (name, threshold, actual, verdict, evidence))
    lines.append("")
    lines.append("## 5. 交付物清单（六类）")
    lines.append("")
    lines.append("| 类别 | 路径 | 状态（齐全 / 缺失） | 说明 |")
    lines.append("| --- | --- | --- | --- |")
    default_deliverables = {
        "RUN": (SUB + "/evidence/run.log", "齐全"),
        "RESULT": (SUB + "/evidence/result.json", "齐全"),
        "VISUAL": (SUB + "/shots/shot.png", "齐全"),
        "DOC": (SUB + "/QUALITY_GATE_REPORT.md", "齐全"),
        "MODEL": (SUB + "/evidence/result.json", "齐全"),
        "PACKAGE": (SUB + "/QUALITY_GATE_DECISION.json", "齐全"),
    }
    for cat in ("RUN", "RESULT", "VISUAL", "DOC", "MODEL", "PACKAGE"):
        p, st = deliverables.get(cat, default_deliverables[cat])
        lines.append("| %s | `%s` | %s | 已核对 |" % (cat, p, st))
    lines.append("")
    lines.append("## 6. 三路审查结果")
    lines.append("")
    lines.append("| 审查路 | 审查者 | 结果（通过 / 问题数） | 问题清单 |")
    lines.append("| --- | --- | --- | --- |")
    for rp in ("一致性（报告 vs 证据 vs head vs 决定）", "完整性（范围 / 动作 / 用例 / 交付物 / 分列）", "展示质量（卡片 / 布局数据 / 脱敏 / 可读性）"):
        reviewer, result, issues = review_paths.get(rp, ("reviewer-lead", "通过", "无"))
        lines.append("| %s | %s | %s | %s |" % (rp, reviewer, result, issues))
    lines.append("")
    lines.append("## 7. 问题清单与修复-复审")
    lines.append("")
    lines.append("| defect_id | 卡片 / 用例 | 规则 / 清单项 | 级别 | 是否必需 | 位置 / 复现条件 | 问题 | 期望 | 实际 | 所需证据 | 修复计划 | 负责人 | 状态 |")
    lines.append("| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |")
    if defects:
        for d in defects:
            if len(d) == 11:
                d = (d[0], d[1], d[2], d[3], "是", "AUTH-01 / 复现步骤见 evidence", d[4], d[5], d[6], d[7], d[8], d[9], d[10])
            lines.append("| " + " | ".join(d) + " |")
    else:
        lines.append("|  |  |  |  |  |  |  |  |  |  |  |  |  |")
    lines.append("")
    lines.append("### 修复-复审轮次")
    lines.append("")
    lines.append("| 轮次 | 时间 | 提交 head | 修复项 | 复审结论 | 审核者 |")
    lines.append("| --- | --- | --- | --- | --- | --- |")
    if review_rounds:
        for r in review_rounds:
            lines.append("| %s | %s | %s | %s | %s | %s |" % r)
    else:
        lines.append("|  |  |  |  |  |  |")
    lines.append("")
    lines.append("## 7.1 硬约束与固化")
    lines.append("")
    lines.append("| 项 | 结果 / 路径 |")
    lines.append("| --- | --- |")
    lines.append("| HC-01～HC-14 检查输出 | `%s` |" % hc_ref)
    lines.append("| feature map 更新 | `%s` |" % feature_map_ref)
    lines.append("| skill / CLI eval 记录 | `%s` |" % eval_ref)
    lines.append("| 纠正→固化落点（`lessons-ledger.tsv`） | `%s` |" % ledger_ref)
    lines.append("| 可复用 verify 步骤（正常 + 故意失败样例） | `%s` |" % verify_ref)
    lines.append("| 园丁复核 | `%s` |" % gardener_ref)
    lines.append("")
    lines.append("## 8. 门控结论")
    lines.append("")
    lines.append("| 字段 | 值 |")
    lines.append("| --- | --- |")
    lines.append("| pass | `%s` |" % pass_value)
    lines.append("| review_stage | `%s` |" % review_stage)
    lines.append("| blocker_count | %d |" % counts[0])
    lines.append("| major_count | %d |" % counts[1])
    lines.append("| minor_count | %d |" % counts[2])
    lines.append("| blocked_count | %d |" % counts[3])
    lines.append("| 证据路径 | `%s/evidence/` |" % SUB)
    lines.append("| 已知缺口 | %s |" % known_gaps)
    lines.append("| 需人工事项 | %s |" % needs_human)
    lines.append("| 结论说明 | %s |" % conclusion)
    lines.append("")
    return "\n".join(lines)


def contract_text(
    *,
    owner: str = LANE,
    reviewer: str = "reviewer-lead",
    baseline: str = BASE,
    created: str = "2026-12-29T09:00:00+08:00",
    auth_rows=None,
    out_of_scope=None,
    non_goals: str = "不修改其他 lane 与公共文件",
    boundaries: str = "不执行 DDL、非白名单 DELETE、不读取凭据",
    target_signal=None,
    applicability=None,
    hc_evidence=None,
    hc_threshold=None,
) -> str:
    lines = []
    lines.append("# 验收合同")
    lines.append("")
    lines.append("## 1. 基本信息")
    lines.append("")
    lines.append("| 字段 | 值 |")
    lines.append("| --- | --- |")
    lines.append("| 合同 ID | `AC-DEMO-lane-a-slice-1-01` |")
    lines.append("| 版本 | `1.0` |")
    lines.append("| lane / slice | `%s` / `%s` |" % (LANE, SLICE))
    lines.append("| owner | `%s` |" % owner)
    lines.append("| 基线 head | `%s` |" % baseline)
    lines.append("| 创建时间 | `%s` |" % created)
    lines.append("| 关联文档 | `docs/03-three-gates.md` |")
    lines.append("")
    lines.append("## 2. 范围")
    lines.append("")
    lines.append("### 2.1 In scope")
    lines.append("")
    lines.append("- 模块 / 页签 / 动作：AUTH 登录页")
    lines.append("- 用例 ID 清单：AUTH-01")
    lines.append("- 交付物路径：%s/" % SUB)
    lines.append("")
    lines.append("### 2.2 Out of scope")
    lines.append("")
    lines.append("| 排除项 | 依据（签认 / 未放行 / 未启用 / 其他） | 负责人 |")
    lines.append("| --- | --- | --- |")
    if out_of_scope:
        for row in out_of_scope:
            lines.append("| %s | %s | %s |" % row)
    else:
        lines.append("|  |  |  |")
    lines.append("")
    lines.append("### 2.3 非目标与必要边界")
    lines.append("")
    lines.append("- 非目标（明确不做）：%s" % non_goals)
    lines.append("- 必要边界（不得触碰 / 不得越权）：%s" % boundaries)
    lines.append("")
    if applicability is not None:
        lines.append("### 2.4 适用性与不适用项（仅显式声明时生效）")
        lines.append("")
        lines.append("- 项目类型：`%s`" % applicability["profile"])
        lines.append("- 适用范围：`%s`" % applicability["scope"])
        lines.append("")
        lines.append("| 不适用项 | 理由 |")
        lines.append("| --- | --- |")
        for item in applicability.get("na_items", []):
            lines.append("| %s | %s |" % (item["item"], item["reason"]))
        lines.append("")
    lines.append("## 3. 指标与阈值")
    lines.append("")
    lines.append("| 指标 | 阈值 | 当前值（交付时填） | 判定 |")
    lines.append("| --- | --- | --- | --- |")
    metrics = [
        ("BLOCKER 数", "`= 0`"),
        ("MAJOR 数", "人类验收 `= 0`；中间交接 `≤ 2`（每条有 owner + 计划，且合同 §8 有明确授权）"),
        ("范围内动作覆盖率", "`100%` 有结论（通过 / 缺陷 / 阻塞 / 签认排除）"),
        ("构建与单测", "项目测试命令退出码 0"),
        ("前端 / 客户端构建", "项目构建命令退出码 0"),
        ("写动作证据", "写集 / 事务 / 回读 / 审计 100% 有证据"),
        ("DELETE 白名单", "无非白名单 DELETE；白名单动作有事务 + 审计 + 回读"),
        ("模拟标记", "模拟点 100% 有 `simulated: true` + UI 标识 + SIM 卡 + 真实对接条件"),
        ("UI 对比卡", "同状态旧端 / 新端截图 + 实测布局数据；未取证有负责人"),
        ("脱敏", "无敏感数据 / 凭据 / 私有网络地址"),
        ("硬约束 HC-01～HC-14", hc_threshold or "全绿（见约束分层文档）"),
        ("feature map 覆盖", "范围内功能均有 `feature_id` 且关联证据 / 用例"),
        ("skill / CLI eval（如适用）", "全部 10/10、无假阳性 / 假阴性"),
    ]
    for m, t in metrics:
        lines.append("| %s | %s |  |  |" % (m, t))
    lines.append("")
    lines.append("### 3.1 目标与信号（S7：开工前一次写清）")
    lines.append("")
    lines.append("| 目标 | 信号源（命令 / 接口 / 回读 / 截图） | 阈值 | 频率 / 触发时机 |")
    lines.append("| --- | --- | --- | --- |")
    if target_signal is None:
        target_signal = ("AUTH-01 登录页行为正确", "`%s/evidence/result.json`" % SUB, "断言全部通过且回读一致", "每次交付前")
    lines.append("| %s | %s | %s | %s |" % target_signal)
    lines.append("")
    lines.append("## 4. 证据来源")
    lines.append("")
    lines.append("| 指标 | 证据来源（路径 / 命令 / 接口 / 回读 / 截图） | 采集者 |")
    lines.append("| --- | --- | --- |")
    for m, src in [
        ("构建 / 单测", SUB + "/evidence/run.log"),
        ("行为 / 写集 / 回读", SUB + "/evidence/result.json"),
        ("UI / 布局 / 截图", SUB + "/shots/shot.png"),
        ("模拟 / 需人工", "不适用"),
        ("硬约束 HC 检查", hc_evidence or (SUB + "/evidence/hc.log")),
        ("skill / CLI eval", "不适用"),
        ("门控报告 / JSON", SUB + "/QUALITY_GATE_REPORT.md"),
    ]:
        lines.append("| %s | `%s` | `lane-a` |" % (m, src))
    lines.append("")
    lines.append("## 5. 判定规则")
    lines.append("")
    lines.append("- 判定枚举：`通过` / `不通过` / `BLOCKED` / `N/A`（等价 `PASS` / `FAIL` / `BLOCKED` / `N/A`）；`NOT_RUN` / `SKIP` 不算通过；`EXCLUDED` 需签认。")
    lines.append("- 通过规则：任一 BLOCKER → `pass=false`；`acceptance` 下 MAJOR 必须为 0；`handoff` 下 MAJOR≤2 且每条有 owner + 修复计划、合同 §8 有明确授权。")
    lines.append("- 模拟不能算真实对接；机器校验通过不等于业务验收/合并批准。")
    lines.append("")
    lines.append("## 6. 交付物清单")
    lines.append("")
    lines.append("| 类别 | 路径 | 状态 |")
    lines.append("| --- | --- | --- |")
    for cat, p in [
        ("RUN", SUB + "/evidence/run.log"),
        ("RESULT", SUB + "/evidence/result.json"),
        ("VISUAL", SUB + "/shots/shot.png"),
        ("DOC", SUB + "/QUALITY_GATE_REPORT.md"),
        ("MODEL", SUB + "/evidence/result.json"),
        ("PACKAGE", SUB + "/QUALITY_GATE_DECISION.json"),
    ]:
        lines.append("| %s | `%s` |  |" % (cat, p))
    lines.append("")
    lines.append("## 7. 签认")
    lines.append("")
    lines.append("| 角色 | 姓名 / agent | 日期 | 备注 |")
    lines.append("| --- | --- | --- | --- |")
    lines.append("| 合同 owner | `%s` | 2026-12-29 |  |" % owner)
    lines.append("| 独立审核者 | `%s` | 2026-12-29 | 不得与合同 owner 相同 |" % reviewer)
    lines.append("| 人类验收人（如适用） | 待验收 |  |  |")
    lines.append("")
    lines.append("## 8. 交接例外授权（仅中间交接且 MAJOR > 0 时填写）")
    lines.append("")
    lines.append("| 字段 | 值 |")
    lines.append("| --- | --- |")
    auth = auth_rows or {
        "授权人": "不适用", "授权时间": "不适用", "MAJOR 上限": "不适用",
        "总体 owner": "不适用", "修复计划": "不适用", "到期时间": "不适用",
    }
    for k in ("授权人", "授权时间", "MAJOR 上限", "总体 owner", "修复计划", "到期时间"):
        lines.append("| %s | %s |" % (k, auth.get(k, "不适用")))
    lines.append("")
    return "\n".join(lines)


def handoff_text(
    *,
    owner: str = LANE,
    baseline: str = BASE,
    delivery: str = HEAD,
    review_stage: str = "acceptance",
    gate: str = "pass=true，BLOCKER=0，MAJOR=0，BLOCKED=0",
    changed_files=None,
    time: str = "2026-12-29T10:05:00+08:00",
) -> str:
    changed_files = changed_files or []
    lines = []
    lines.append("# Worker 交接")
    lines.append("")
    lines.append("## 1. 基本信息")
    lines.append("")
    lines.append("| 字段 | 值 |")
    lines.append("| --- | --- |")
    lines.append("| lane / slice | `%s` / `%s` |" % (LANE, SLICE))
    lines.append("| owner | `%s` |" % owner)
    lines.append("| 基线 head | `%s` |" % baseline)
    lines.append("| 交付 head | `%s` |" % delivery)
    lines.append("| 分支 / worktree | `feat/lane-a` / `worktree-a` |")
    lines.append("| 交接时间 | `%s` |" % time)
    lines.append("| 评审阶段 | `%s` |" % review_stage)
    lines.append("| 门控结论 | `%s` |" % gate)
    lines.append("")
    lines.append("## 2. 改动文件")
    lines.append("")
    lines.append("```text")
    for f in changed_files:
        lines.append(f)
    lines.append("```")
    lines.append("")
    lines.append("## 3. 验证证据")
    lines.append("")
    lines.append("| 类别 | 命令 / 接口 / 证据 | 结果 | 路径 |")
    lines.append("| --- | --- | --- | --- |")
    lines.append("| 构建 / 单测 | `python -m unittest` | 通过 | `%s/evidence/run.log` |" % SUB)
    lines.append("| 行为 / 写集 / 回读 | `result.json` | 通过 | `%s/evidence/result.json` |" % SUB)
    lines.append("")
    lines.append("## 4. 未完成项")
    lines.append("")
    lines.append("| 项 | 原因 | 是否 BLOCKED | 负责人 | 计划 / 下一步 |")
    lines.append("| --- | --- | --- | --- | --- |")
    lines.append("|  |  |  |  |  |")
    lines.append("")
    lines.append("## 5. 阻塞 / 需人工")
    lines.append("")
    lines.append("| 项 | 已尝试什么 | 缺什么 | 需要人做什么 | 负责人 |")
    lines.append("| --- | --- | --- | --- | --- |")
    lines.append("|  |  |  |  |  |")
    lines.append("")
    lines.append("## 6. 下游动作")
    lines.append("")
    lines.append("- [ ] 协调者集成")
    lines.append("- [ ] 独立验证")
    lines.append("- [ ] 负责人审核")
    lines.append("- [ ] 人类验收 / 签认")
    lines.append("")
    lines.append("## 7. 决策日志")
    lines.append("")
    lines.append("- 路径：`%s/decision-log.tsv`" % SUB)
    lines.append("- 关键决策摘要：采用合成夹具验证门控")
    lines.append("")
    lines.append("## 8. 纠正固化")
    lines.append("")
    lines.append("| lesson_id | 缺陷 / 纠正 | 固化落点（①–⑤） | 具体落点 | 状态 |")
    lines.append("| --- | --- | --- | --- | --- |")
    lines.append("|  |  |  |  |  |")
    lines.append("")
    return "\n".join(lines)


DEFAULT_CHANGED = [
    SUB + "/acceptance-contract.md",
    SUB + "/QUALITY_GATE_REPORT.md",
    SUB + "/QUALITY_GATE_DECISION.json",
    SUB + "/handoff.md",
    SUB + "/decision-log.tsv",
    SUB + "/evidence/run.log",
    SUB + "/evidence/result.json",
    SUB + "/evidence/hc.log",
    SUB + "/evidence/ledger-evidence.md",
    SUB + "/evidence/eval.md",
    SUB + "/evidence/verify.log",
    SUB + "/evidence/defect-evidence.md",
    SUB + "/shots/shot.png",
]


def decision_dict(**overrides) -> dict:
    d = {
        "pass": True,
        "gate_list": "D1-D15",
        "review_stage": "acceptance",
        "blocker_count": 0,
        "major_count": 0,
        "minor_count": 0,
        "blocked_count": 0,
        "evidence_paths": [
            SUB + "/evidence/",
            SUB + "/shots/",
            SUB + "/QUALITY_GATE_REPORT.md",
        ],
        "timestamp": "2026-12-29T10:00:00+08:00",
        "head": HEAD,
        "lane": LANE,
        "slice": SLICE,
        "contract": SUB + "/acceptance-contract.md",
        "reviewer": "reviewer-lead",
        "trust_stage": "Stage 2",
        "hard_constraints_green": True,
        "eval_paths": [],
        "notes": "",
    }
    d.update(overrides)
    return d


def make_fixture(root: Path, *, decision=None, report=None, contract=None, handoff=None,
                 ledger=None, ownership=None, changed_files=None, extra_files=None) -> None:
    sub = root / SUB
    write(sub / "evidence" / "run.log", "build ok\ntests ok\n")
    write(sub / "evidence" / "result.json", '{"ok": true, "rows": 1}\n')
    write(sub / "evidence" / "hc.log", "HC-01..HC-14 all green\n")
    write(sub / "evidence" / "ledger-evidence.md", "check fails on old error and passes after fix\n")
    write(sub / "evidence" / "eval.md", "eval 10/10\n")
    write(sub / "evidence" / "verify.log", "normal case: pass\ndeliberately failing case: fail (expected)\n")
    write(sub / "evidence" / "defect-evidence.md", "defect verified\n")
    write_bytes(sub / "shots" / "shot.png", b"\x89PNG\r\n\x1a\nsynthetic\n")
    write(root / "feature-map.tsv",
          "feature_id\tmodule\tfeature\tentry_or_route\treference_source\treference_evidence\tui_cases\tbehavior_cases\tstatus\towner\tnotes\n"
          "AUTH-F01\tAUTH\t登录页\t/login\tlegacy/login.srw:120-180\treference/auth/login.md\tVUI-01\tAUTH-01\tverified\tlane-a\t同状态截图与布局 JSON 齐全\n")
    write(root / "lessons-ledger.tsv", ledger or (
        "lesson_id\tdate\tsource\tdefect\troot_cause\tfix_layer\tlanding\towner\tstatus\tverified_by\tevidence\n"
        "L-001\t2026-12-28\t负责人审核\t旧端未取证却判一致\t缺少证据匹配硬约束\t② CI 硬约束 + ④ skills\tHC-14 检查 + 审核 skill eval 用例\tlane-a\tverified\treviewer-lead\t%s/evidence/ledger-evidence.md\n" % SUB
    ))
    write(root / "ownership.tsv", ownership or (
        "path_pattern\towner\tkind\tnotes\n"
        "verification/lane-a/**\tlane-a\tlane\tlane-a delivery\n"
    ))
    write(sub / "acceptance-contract.md", contract or contract_text())
    write(sub / "QUALITY_GATE_REPORT.md", report or report_text())
    write(sub / "QUALITY_GATE_DECISION.json", json.dumps(decision or decision_dict(), ensure_ascii=False, indent=2) + "\n")
    if changed_files is None:
        changed_files = sorted(
            p.relative_to(root).as_posix()
            for p in sub.rglob("*") if p.is_file()
        )
    write(sub / "handoff.md", handoff or handoff_text(changed_files=changed_files))
    write(sub / "decision-log.tsv",
          "ts\tphase\tdecision\twhy\tevidence\tresult\n"
          "2026-12-29T09:30:00+08:00\tS2\t采用合成夹具验证门控\t校验器需要可复跑正例\t%s/evidence/result.json\t已登记并回读\n" % SUB)
    for rel, content in (extra_files or {}).items():
        p = root / rel
        if isinstance(content, bytes):
            write_bytes(p, content)
        else:
            write(p, content)


def run_tool(root: Path, *extra_args: str, expected_head: str = HEAD):
    cmd = [sys.executable, str(TOOL), "--root", str(root), "--decision", SUB + "/QUALITY_GATE_DECISION.json", "--json"]
    if expected_head is not None:
        cmd += ["--expected-head", expected_head]
    cmd += list(extra_args)
    p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8")
    try:
        data = json.loads(p.stdout)
    except Exception:
        data = None
    return p.returncode, data, p.stdout, p.stderr


def git(root: Path, *args: str) -> str:
    p = subprocess.run(
        ["git", "-C", str(root)] + list(args),
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8",
    )
    if p.returncode != 0:
        raise RuntimeError("git %s failed: %s" % (" ".join(args), p.stderr))
    return p.stdout.strip()


def make_git_fixture(root: Path, *, extra_code_after_subject: bool = False,
                     changed_files=None, decision_head_override=None):
    ownership = (
        "path_pattern\towner\tkind\tnotes\n"
        "src/auth/**\tlane-a\tlane\tcode\n"
        "verification/lane-a/**\tlane-a\tlane\tgate artifacts\n"
    )
    write(root / "ownership.tsv", ownership)
    write(root / "lessons-ledger.tsv", (
        "lesson_id\tdate\tsource\tdefect\troot_cause\tfix_layer\tlanding\towner\tstatus\tverified_by\tevidence\n"
        "L-001\t2026-12-28\t负责人审核\t旧端未取证却判一致\t缺少证据匹配硬约束\t② CI 硬约束 + ④ skills\tHC-14 检查 + 审核 skill eval 用例\tlane-a\tverified\treviewer-lead\t%s/evidence/ledger-evidence.md\n" % SUB
    ))
    write(root / "feature-map.tsv",
          "feature_id\tmodule\tfeature\tentry_or_route\treference_source\treference_evidence\tui_cases\tbehavior_cases\tstatus\towner\tnotes\n"
          "AUTH-F01\tAUTH\t登录页\t/login\tlegacy/login.srw:120-180\treference/auth/login.md\tVUI-01\tAUTH-01\tverified\tlane-a\t同状态截图与布局 JSON 齐全\n")
    write(root / "README.md", "# demo\n")
    git(root, "init", "-q")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "baseline")
    baseline = git(root, "rev-parse", "HEAD")
    write(root / "src" / "auth" / "login.py", "def login():\n    return True\n")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "subject")
    subject = git(root, "rev-parse", "HEAD")
    now = datetime.now(timezone.utc).replace(microsecond=0)
    created = (now - timedelta(hours=1)).isoformat()
    decision_time = now.isoformat()
    handoff_time = (now + timedelta(minutes=1)).isoformat()
    cf = changed_files if changed_files is not None else ["src/auth/login.py"]
    make_fixture(
        root,
        decision=decision_dict(head=decision_head_override or subject, timestamp=decision_time),
        report=report_text(baseline=baseline, delivery=subject, time_str=decision_time),
        contract=contract_text(baseline=baseline, created=created),
        handoff=handoff_text(baseline=baseline, delivery=subject, time=handoff_time, changed_files=cf),
        ownership=ownership,
    )
    if extra_code_after_subject:
        write(root / "src" / "auth" / "other.py", "def other():\n    return 1\n")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "report")
    report_commit = git(root, "rev-parse", "HEAD")
    return baseline, subject, report_commit



def fill_real_templates(root: Path) -> None:
    """Copy the real templates and fill them with a valid synthetic submission."""
    sub = root / SUB
    write(sub / "evidence" / "run.log", "build ok\ntests ok\n")
    write(sub / "evidence" / "result.json", '{"ok": true, "rows": 1}\n')
    write(sub / "evidence" / "hc.log", "HC-01..HC-14 all green\n")
    write(sub / "evidence" / "ledger-evidence.md", "check fails on old error and passes after fix\n")
    write(sub / "evidence" / "eval.md", "eval 10/10\n")
    write(sub / "evidence" / "verify.log", "normal case: pass\ndeliberately failing case: fail (expected)\n")
    write(sub / "evidence" / "defect-evidence.md", "defect verified\n")
    write_bytes(sub / "shots" / "shot.png", b"\x89PNG\r\n\x1a\nsynthetic\n")
    write(root / "ownership.tsv", (
        "path_pattern\towner\tkind\tnotes\n"
        "verification/lane-a/**\tlane-a\tlane\tlane-a delivery\n"
    ))
    write(root / "lessons-ledger.tsv", (
        "lesson_id\tdate\tsource\tdefect\troot_cause\tfix_layer\tlanding\towner\tstatus\tverified_by\tevidence\n"
        "L-001\t2026-12-28\t负责人审核\t旧端未取证却判一致\t缺少证据匹配硬约束\t② CI 硬约束 + ④ skills\tHC-14 检查 + 审核 skill eval 用例\tlane-a\tverified\treviewer-lead\t%s/evidence/ledger-evidence.md\n" % SUB
    ))
    write(root / "feature-map.tsv",
          "feature_id\tmodule\tfeature\tentry_or_route\treference_source\treference_evidence\tui_cases\tbehavior_cases\tstatus\towner\tnotes\n"
          "AUTH-F01\tAUTH\t登录页\t/login\tlegacy/login.srw:120-180\treference/auth/login.md\tVUI-01\tAUTH-01\tverified\tlane-a\t同状态截图与布局 JSON 齐全\n")
    write(sub / "decision-log.tsv",
          "ts\tphase\tdecision\twhy\tevidence\tresult\n"
          "2026-12-29T09:30:00+08:00\tS2\t采用合成夹具验证门控\t校验器需要可复跑正例\t%s/evidence/result.json\t已登记并回读\n" % SUB)

    d = json.loads((ROOT / "templates" / "quality-gate-decision.json").read_text(encoding="utf-8"))
    d.update({
        "pass": True, "review_stage": "acceptance",
        "evidence_paths": [SUB + "/evidence/", SUB + "/shots/", SUB + "/QUALITY_GATE_REPORT.md"],
        "timestamp": "2026-12-29T10:00:00+08:00", "head": HEAD,
        "lane": LANE, "slice": SLICE,
        "contract": SUB + "/acceptance-contract.md",
        "reviewer": "reviewer-lead", "trust_stage": "Stage 2",
        "hard_constraints_green": True, "eval_paths": [], "notes": "",
    })
    write(sub / "QUALITY_GATE_DECISION.json", json.dumps(d, ensure_ascii=False, indent=2) + "\n")

    metric_map = {
        "BLOCKER": ("0", "通过", SUB + "/evidence/result.json"),
        "MAJOR": ("0", "通过", SUB + "/evidence/result.json"),
        "覆盖率": ("100%", "通过", SUB + "/evidence/result.json"),
        "构建 / 单测": ("退出码 0", "通过", SUB + "/evidence/run.log"),
        "前端 / 客户端构建": ("退出码 0", "通过", SUB + "/evidence/run.log"),
        "写集 / 事务 / 回读": ("100%", "通过", SUB + "/evidence/result.json"),
        "DELETE 白名单": ("无越界", "通过", SUB + "/evidence/result.json"),
        "模拟标记": ("100%", "通过", SUB + "/evidence/result.json"),
        "UI 对比卡": ("同状态 + 布局数据", "通过", SUB + "/evidence/result.json"),
        "脱敏": ("无敏感信息", "通过", SUB + "/evidence/result.json"),
        "硬约束 HC-01～HC-14": ("全绿", "通过", SUB + "/evidence/hc.log"),
        "feature map 覆盖": ("100%", "通过", "feature-map.tsv"),
        "skill / CLI eval（如适用）": ("不适用", "N/A", "不适用（无 skill/CLI 变更）"),
    }
    deliverable_map = {
        "RUN": SUB + "/evidence/run.log", "RESULT": SUB + "/evidence/result.json",
        "VISUAL": SUB + "/shots/shot.png", "DOC": SUB + "/QUALITY_GATE_REPORT.md",
        "MODEL": SUB + "/evidence/result.json", "PACKAGE": SUB + "/QUALITY_GATE_DECISION.json",
    }
    kv_map = {
        "HC-01～HC-14 检查输出": SUB + "/evidence/hc.log",
        "feature map 更新": "feature-map.tsv",
        "skill / CLI eval 记录": "不适用",
        "纠正→固化落点（`lessons-ledger.tsv`）": "lessons-ledger.tsv",
        "可复用 verify 步骤（正常 + 故意失败样例）": SUB + "/evidence/verify.log",
        "园丁复核": "reviewer-lead 已复核",
        "pass": "true", "review_stage": "acceptance",
        "blocker_count": "0", "major_count": "0", "minor_count": "0", "blocked_count": "0",
        "证据路径": SUB + "/evidence/", "已知缺口": "无", "需人工事项": "无",
        "结论说明": "材料自洽，提交人工审核",
    }
    report_lines = []
    for line in (ROOT / "templates" / "quality-gate-report.md").read_text(encoding="utf-8").splitlines():
        if line.startswith("|"):
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            first = cells[0] if cells else ""
            if first in ["S%d" % i for i in range(9)] and len(cells) == 4:
                cells[2] = "通过"
                cells[3] = "已核对 docs/03-three-gates.md 与 docs/01-constraint-layers.md；关键约束已记录"
                line = "| " + " | ".join(cells) + " |"
            elif first in ["D%d" % i for i in range(1, 16)] and len(cells) == 4:
                cells[2] = "通过"
                cells[3] = "已核对报告与证据；未命中，证据见 %s/evidence/result.json" % SUB
                line = "| " + " | ".join(cells) + " |"
            elif first in metric_map and len(cells) == 5:
                a, v, e = metric_map[first]
                cells[2], cells[3], cells[4] = a, v, e
                line = "| " + " | ".join(cells) + " |"
            elif first in deliverable_map and len(cells) == 4:
                cells[1], cells[2] = deliverable_map[first], "齐全"
                line = "| " + " | ".join(cells) + " |"
            elif any(k in first for k in ("一致性", "完整性", "展示质量")) and len(cells) == 4:
                cells[1], cells[2], cells[3] = "reviewer-lead", "通过", "无"
                line = "| " + " | ".join(cells) + " |"
            elif len(cells) == 2 and first in kv_map:
                cells[1] = kv_map[first]
                line = "| " + " | ".join(cells) + " |"
        if line.startswith("| lane / slice |"):
            line = "| lane / slice | `%s` / `%s` |" % (LANE, SLICE)
        elif line.startswith("| owner |"):
            line = "| owner | `%s` |" % LANE
        elif line.startswith("| 基线 head |"):
            line = "| 基线 head | `%s` |" % BASE
        elif line.startswith("| 交付 head |"):
            line = "| 交付 head | `%s` |" % HEAD
        elif line.startswith("| 分支 / worktree |"):
            line = "| 分支 / worktree | `feat/lane-a` / `worktree-a` |"
        elif line.startswith("| 构建指纹 |"):
            line = "| 构建指纹 | `build-20261229-abc123` |"
        elif line.startswith("| 验收合同 |"):
            line = "| 验收合同 | `%s/acceptance-contract.md` |" % SUB
        elif line.startswith("| 审核者 |"):
            line = "| 审核者 | `reviewer-lead` |"
        elif line.startswith("| 信任阶梯阶段 |"):
            line = "| 信任阶梯阶段 | `Stage 2` |"
        elif line.startswith("| 时间 |"):
            line = "| 时间 | `2026-12-29T10:00:00+08:00` |"
        report_lines.append(line)
    write(sub / "QUALITY_GATE_REPORT.md", "\n".join(report_lines) + "\n")

    contract_lines = []
    in_target = False
    for line in (ROOT / "templates" / "acceptance-contract.md").read_text(encoding="utf-8").splitlines():
        if line.startswith("| 目标 | 信号源"):
            in_target = True
        if line.startswith("| 合同 ID |"):
            line = "| 合同 ID | `AC-DEMO-lane-a-slice-1-01` |"
        elif line.startswith("| lane / slice |"):
            line = "| lane / slice | `%s` / `%s` |" % (LANE, SLICE)
        elif line.startswith("| owner |"):
            line = "| owner | `%s` |" % LANE
        elif line.startswith("| 基线 head |"):
            line = "| 基线 head | `%s` |" % BASE
        elif line.startswith("| 创建时间 |"):
            line = "| 创建时间 | `2026-12-29T09:00:00+08:00` |"
        elif line.startswith("| 关联文档 |"):
            line = "| 关联文档 | `docs/03-three-gates.md` |"
        elif line.startswith("- 模块 / 页签 / 动作："):
            line = "- 模块 / 页签 / 动作：AUTH 登录页"
        elif line.startswith("- 用例 ID 清单："):
            line = "- 用例 ID 清单：AUTH-01"
        elif line.startswith("- 交付物路径："):
            line = "- 交付物路径：%s/" % SUB
        elif line.startswith("- 非目标（明确不做）："):
            line = "- 非目标（明确不做）：不修改其他 lane 与公共文件"
        elif line.startswith("- 必要边界（不得触碰 / 不得越权）："):
            line = "- 必要边界（不得触碰 / 不得越权）：不执行 DDL、非白名单 DELETE、不读取凭据"
        elif in_target and line.startswith("|  |  |  |  |"):
            line = "| AUTH-01 登录页行为正确 | `%s/evidence/result.json` | 断言全部通过且回读一致 | 每次交付前 |" % SUB
            in_target = False
        elif line.startswith("| 构建 / 单测 |"):
            line = "| 构建 / 单测 | `%s/evidence/run.log` | `lane-a` |" % SUB
        elif line.startswith("| 行为 / 写集 / 回读 |"):
            line = "| 行为 / 写集 / 回读 | `%s/evidence/result.json` | `lane-a` |" % SUB
        elif line.startswith("| UI / 布局 / 截图 |"):
            line = "| UI / 布局 / 截图 | `%s/shots/shot.png` | `lane-a` |" % SUB
        elif line.startswith("| 模拟 / 需人工 |"):
            line = "| 模拟 / 需人工 | `不适用` | `lane-a` |"
        elif line.startswith("| 硬约束 HC 检查 |"):
            line = "| 硬约束 HC 检查 | `%s/evidence/hc.log` | `lane-a` |" % SUB
        elif line.startswith("| skill / CLI eval |"):
            line = "| skill / CLI eval | `不适用` | `lane-a` |"
        elif line.startswith("| 门控报告 / JSON |"):
            line = "| 门控报告 / JSON | `%s/QUALITY_GATE_REPORT.md` | `lane-a` |" % SUB
        elif line.startswith("| RUN |"):
            line = "| RUN | `%s/evidence/run.log` |  |" % SUB
        elif line.startswith("| RESULT |"):
            line = "| RESULT | `%s/evidence/result.json` |  |" % SUB
        elif line.startswith("| VISUAL |"):
            line = "| VISUAL | `%s/shots/shot.png` |  |" % SUB
        elif line.startswith("| DOC |"):
            line = "| DOC | `%s/QUALITY_GATE_REPORT.md` |  |" % SUB
        elif line.startswith("| MODEL |"):
            line = "| MODEL | `%s/evidence/result.json` |  |" % SUB
        elif line.startswith("| PACKAGE |"):
            line = "| PACKAGE | `%s/QUALITY_GATE_DECISION.json` |  |" % SUB
        elif line.startswith("| 合同 owner |"):
            line = "| 合同 owner | `%s` | 2026-12-29 |  |" % LANE
        elif line.startswith("| 独立审核者 |"):
            line = "| 独立审核者 | `reviewer-lead` | 2026-12-29 | 不得与合同 owner 相同 |"
        elif line.startswith("| 人类验收人（如适用） |"):
            line = "| 人类验收人（如适用） | 待验收 |  |  |"
        contract_lines.append(line)
    write(sub / "acceptance-contract.md", "\n".join(contract_lines) + "\n")

    handoff_lines = []
    in_code = False
    for line in (ROOT / "templates" / "worker-handoff.md").read_text(encoding="utf-8").splitlines():
        if line.strip().startswith("```"):
            handoff_lines.append(line)
            in_code = not in_code
            if in_code:
                for f in DEFAULT_CHANGED:
                    handoff_lines.append(f)
            continue
        if in_code:
            continue
        if line.startswith("| lane / slice |"):
            line = "| lane / slice | `%s` / `%s` |" % (LANE, SLICE)
        elif line.startswith("| owner |"):
            line = "| owner | `%s` |" % LANE
        elif line.startswith("| 基线 head |"):
            line = "| 基线 head | `%s` |" % BASE
        elif line.startswith("| 交付 head |"):
            line = "| 交付 head | `%s` |" % HEAD
        elif line.startswith("| 分支 / worktree |"):
            line = "| 分支 / worktree | `feat/lane-a` / `worktree-a` |"
        elif line.startswith("| 交接时间 |"):
            line = "| 交接时间 | `2026-12-29T10:05:00+08:00` |"
        elif line.startswith("| 评审阶段 |"):
            line = "| 评审阶段 | `acceptance` |"
        elif line.startswith("| 门控结论 |"):
            line = "| 门控结论 | `pass=true，BLOCKER=0，MAJOR=0，BLOCKED=0` |"
        elif line.startswith("- 路径："):
            line = "- 路径：`%s/decision-log.tsv`" % SUB
        handoff_lines.append(line)
    write(sub / "handoff.md", "\n".join(handoff_lines) + "\n")


class FenceGateTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_valid_acceptance(self):
        make_fixture(self.root)
        code, data, out, err = run_tool(self.root)
        self.assertEqual(code, 0, out + err)
        self.assertTrue(data["ok"])
        self.assertEqual(data["business_acceptance"], "not_determined")
        self.assertEqual(data["gate_pass"], True)
        self.assertEqual(data["review_stage"], "acceptance")

    def test_honest_pass_false_exits_3(self):
        make_fixture(self.root, decision=decision_dict(**{"pass": False, "blocker_count": 1}),
                     report=report_text(pass_value="false", counts=(1, 0, 0, 0),
                                        contract_rows={"BLOCKER": ("= 0", "1", "不通过", SUB + "/evidence/result.json")},
                                        defects=[("D-001", "AUTH-01", "8", "BLOCKER", "旧端未取证却判一致", "补采或改未取证", "已判一致", "旧端截图", "补采旧端截图", "lane-a", "open")]),
                     handoff=handoff_text(gate="pass=false，BLOCKER=1，MAJOR=0，BLOCKED=0", changed_files=DEFAULT_CHANGED))
        code, data, out, err = run_tool(self.root)
        self.assertEqual(code, 3, out + err)
        self.assertFalse(data["ok"])
        self.assertEqual(data["gate_pass"], False)

    def test_hand_filled_pass_with_blocker_rejected(self):
        make_fixture(self.root, decision=decision_dict(**{"pass": True, "blocker_count": 1}),
                     report=report_text(pass_value="true", counts=(1, 0, 0, 0),
                                        defects=[("D-001", "AUTH-01", "8", "BLOCKER", "旧端未取证却判一致", "补采或改未取证", "已判一致", "旧端截图", "补采旧端截图", "lane-a", "open")]))
        code, data, out, err = run_tool(self.root)
        self.assertEqual(code, 1, out + err)
        codes = {e["code"] for e in data["errors"]}
        self.assertIn("E_BLOCKER", codes)

    def test_blank_template_rejected(self):
        make_fixture(self.root)
        # copy the real templates as a blank submission
        shutil.copy(ROOT / "templates" / "quality-gate-decision.json", self.root / SUB / "QUALITY_GATE_DECISION.json")
        shutil.copy(ROOT / "templates" / "quality-gate-report.md", self.root / SUB / "QUALITY_GATE_REPORT.md")
        shutil.copy(ROOT / "templates" / "acceptance-contract.md", self.root / SUB / "acceptance-contract.md")
        shutil.copy(ROOT / "templates" / "worker-handoff.md", self.root / SUB / "handoff.md")
        code, data, out, err = run_tool(self.root)
        self.assertEqual(code, 1, out + err)
        codes = {e["code"] for e in data["errors"]}
        self.assertTrue(codes & {"E_PLACEHOLDER", "E_BLANK", "E_SCHEMA", "E_GATE_LIST", "E_PASS_MISMATCH"}, codes)

    def test_missing_evidence_rejected(self):
        make_fixture(self.root, decision=decision_dict(evidence_paths=[SUB + "/evidence/missing.log"]))
        code, data, out, err = run_tool(self.root)
        self.assertEqual(code, 1, out + err)
        self.assertIn("E_EVIDENCE_MISSING", {e["code"] for e in data["errors"]})

    def test_placeholder_evidence_rejected(self):
        make_fixture(self.root, decision=decision_dict(evidence_paths=[SUB + "/evidence/<file>.log"]))
        code, data, out, err = run_tool(self.root)
        self.assertEqual(code, 1, out + err)
        self.assertIn("E_EVIDENCE_PLACEHOLDER", {e["code"] for e in data["errors"]})

    def test_empty_evidence_rejected(self):
        make_fixture(self.root, decision=decision_dict(evidence_paths=[SUB + "/evidence/empty.log"]),
                     extra_files={SUB + "/evidence/empty.log": ""})
        code, data, out, err = run_tool(self.root)
        self.assertEqual(code, 1, out + err)
        self.assertIn("E_EVIDENCE_EMPTY", {e["code"] for e in data["errors"]})

    def test_template_or_example_as_evidence_rejected(self):
        make_fixture(self.root, decision=decision_dict(evidence_paths=["templates/quality-gate-report.md"]))
        code, data, out, err = run_tool(self.root)
        self.assertEqual(code, 1, out + err)
        self.assertIn("E_EVIDENCE_TEMPLATE", {e["code"] for e in data["errors"]})

    def test_stale_head_rejected(self):
        make_fixture(self.root, decision=decision_dict(head=BASE))
        code, data, out, err = run_tool(self.root)
        self.assertEqual(code, 1, out + err)
        self.assertIn("E_HEAD_MISMATCH", {e["code"] for e in data["errors"]})

    def test_path_traversal_is_input_error(self):
        make_fixture(self.root, decision=decision_dict(evidence_paths=["../outside.txt"]))
        code, data, out, err = run_tool(self.root)
        self.assertEqual(code, 2, out + err)
        self.assertEqual(data["errors"][0]["code"], "E_PATH_ESCAPE")

    def test_absolute_path_is_input_error(self):
        make_fixture(self.root, decision=decision_dict(evidence_paths=["/etc/passwd"]))
        code, data, out, err = run_tool(self.root)
        self.assertEqual(code, 2, out + err)
        self.assertEqual(data["errors"][0]["code"], "E_PATH_ESCAPE")

    def test_ambiguous_yes_no_conclusion_rejected(self):
        make_fixture(self.root, report=report_text(s_conclusions={"S0": "是"}, d_conclusions={"D1": "否"}))
        code, data, out, err = run_tool(self.root)
        self.assertEqual(code, 1, out + err)
        self.assertIn("E_CONCLUSION_INVALID", {e["code"] for e in data["errors"]})

    def test_d_row_fail_with_pass_true_rejected(self):
        make_fixture(self.root, report=report_text(d_conclusions={"D9": "不通过"}))
        code, data, out, err = run_tool(self.root)
        self.assertEqual(code, 1, out + err)
        self.assertIn("E_CONCLUSION_FAIL", {e["code"] for e in data["errors"]})

    def test_d16_or_g_row_rejected(self):
        make_fixture(self.root, report=report_text(extra_d_rows=["| D16 | 新增项 | 通过 | 已核对 |"]))
        code, data, out, err = run_tool(self.root)
        self.assertEqual(code, 1, out + err)
        self.assertIn("E_GATE_ROWS", {e["code"] for e in data["errors"]})

    def test_gate_list_must_be_d1_d15(self):
        make_fixture(self.root, decision=decision_dict(gate_list="D1-D16"))
        code, data, out, err = run_tool(self.root)
        self.assertEqual(code, 1, out + err)
        self.assertIn("E_GATE_LIST", {e["code"] for e in data["errors"]})

    def test_reviewer_equals_owner_rejected(self):
        make_fixture(self.root, report=report_text(reviewer=LANE))
        code, data, out, err = run_tool(self.root)
        self.assertEqual(code, 1, out + err)
        self.assertIn("E_REVIEWER_INDEPENDENCE", {e["code"] for e in data["errors"]})

    def test_hard_constraints_green_false_rejected(self):
        make_fixture(self.root, decision=decision_dict(hard_constraints_green=False))
        code, data, out, err = run_tool(self.root)
        self.assertEqual(code, 1, out + err)
        self.assertIn("E_HARD_CONSTRAINTS", {e["code"] for e in data["errors"]})

    def test_acceptance_major_gt_zero_rejected(self):
        make_fixture(self.root, decision=decision_dict(major_count=1),
                     report=report_text(counts=(0, 1, 0, 0),
                                        defects=[("D-001", "AUTH-01", "3", "MAJOR", "布局偏差", "对齐或签认", "未对齐", "布局 JSON", "按旧端对齐", "lane-a", "open")]))
        code, data, out, err = run_tool(self.root)
        self.assertEqual(code, 1, out + err)
        self.assertIn("E_MAJOR_THRESHOLD", {e["code"] for e in data["errors"]})

    def test_handoff_major_without_auth_rejected(self):
        make_fixture(self.root, decision=decision_dict(review_stage="handoff", major_count=1),
                     report=report_text(review_stage="handoff", counts=(0, 1, 0, 0),
                                        defects=[("D-001", "AUTH-01", "3", "MAJOR", "布局偏差", "对齐或签认", "未对齐", "布局 JSON", "按旧端对齐", "lane-a", "open")]),
                     handoff=handoff_text(review_stage="handoff", gate="pass=true，BLOCKER=0，MAJOR=1，BLOCKED=0", changed_files=DEFAULT_CHANGED))
        code, data, out, err = run_tool(self.root)
        self.assertEqual(code, 1, out + err)
        self.assertIn("E_HANDOFF_AUTH", {e["code"] for e in data["errors"]})

    def test_handoff_major_with_auth_valid(self):
        auth = {
            "授权人": "captain-lead",
            "授权时间": "2026-12-29T09:40:00+08:00",
            "MAJOR 上限": "≤ 2",
            "总体 owner": "lane-a",
            "修复计划": "2026-12-30 前按旧端对齐并补布局 JSON",
            "到期时间": "2026-12-30",
        }
        make_fixture(self.root, decision=decision_dict(review_stage="handoff", major_count=1),
                     report=report_text(review_stage="handoff", counts=(0, 1, 0, 0),
                                        contract_rows={"MAJOR": ("人类验收 = 0；中间交接 ≤ 2（每条有 owner + 计划）", "1", "通过", SUB + "/evidence/result.json")},
                                        defects=[("D-001", "AUTH-01", "3", "MAJOR", "布局偏差", "对齐或签认", "未对齐", "布局 JSON", "按旧端对齐", "lane-a", "open")]),
                     contract=contract_text(auth_rows=auth),
                     handoff=handoff_text(review_stage="handoff", gate="pass=true，BLOCKER=0，MAJOR=1，BLOCKED=0", changed_files=DEFAULT_CHANGED))
        code, data, out, err = run_tool(self.root)
        self.assertEqual(code, 0, out + err)
        self.assertEqual(data["review_stage"], "handoff")

    def test_handoff_major_gt_2_rejected(self):
        auth = {
            "授权人": "captain-lead", "授权时间": "2026-12-29T09:40:00+08:00",
            "MAJOR 上限": "≤ 2", "总体 owner": "lane-a",
            "修复计划": "按计划修复", "到期时间": "2026-12-30",
        }
        defects = [
            ("D-001", "AUTH-01", "3", "MAJOR", "布局偏差1", "对齐", "未对齐", "布局 JSON", "修复1", "lane-a", "open"),
            ("D-002", "AUTH-02", "3", "MAJOR", "布局偏差2", "对齐", "未对齐", "布局 JSON", "修复2", "lane-a", "open"),
            ("D-003", "AUTH-03", "3", "MAJOR", "布局偏差3", "对齐", "未对齐", "布局 JSON", "修复3", "lane-a", "open"),
        ]
        make_fixture(self.root, decision=decision_dict(review_stage="handoff", major_count=3),
                     report=report_text(review_stage="handoff", counts=(0, 3, 0, 0), defects=defects),
                     contract=contract_text(auth_rows=auth),
                     handoff=handoff_text(review_stage="handoff", gate="pass=true，BLOCKER=0，MAJOR=3，BLOCKED=0", changed_files=DEFAULT_CHANGED))
        code, data, out, err = run_tool(self.root)
        self.assertEqual(code, 1, out + err)
        self.assertIn("E_MAJOR_THRESHOLD", {e["code"] for e in data["errors"]})

    def test_ownership_unclaimed_rejected(self):
        make_fixture(self.root, ownership="path_pattern\towner\tkind\tnotes\ndocs/**\tCOORD\tpublic\tdocs\n")
        code, data, out, err = run_tool(self.root)
        self.assertEqual(code, 1, out + err)
        self.assertIn("E_OWNERSHIP_UNCLAIMED", {e["code"] for e in data["errors"]})

    def test_ownership_conflict_rejected(self):
        make_fixture(self.root, ownership=(
            "path_pattern\towner\tkind\tnotes\n"
            "verification/lane-a/**\tlane-a\tlane\tlane-a\n"
            "verification/**\tother-lane\tlane\tother\n"
        ))
        code, data, out, err = run_tool(self.root)
        self.assertEqual(code, 1, out + err)
        self.assertIn("E_OWNERSHIP_CONFLICT", {e["code"] for e in data["errors"]})

    def test_ownership_public_file_out_of_lane_rejected(self):
        make_fixture(self.root, ownership=(
            "path_pattern\towner\tkind\tnotes\n"
            "verification/lane-a/**\tCOORD\tpublic\tpublic verification\n"
        ))
        code, data, out, err = run_tool(self.root)
        self.assertEqual(code, 1, out + err)
        self.assertIn("E_OWNERSHIP_OUT_OF_LANE", {e["code"] for e in data["errors"]})

    def test_ledger_verified_without_hard_layer_rejected(self):
        ledger = (
            "lesson_id\tdate\tsource\tdefect\troot_cause\tfix_layer\tlanding\towner\tstatus\tverified_by\tevidence\n"
            "L-001\t2026-12-28\t负责人审核\t旧端未取证却判一致\t缺少证据匹配硬约束\t④ skills\t审核 skill eval 用例\tlane-a\tverified\treviewer-lead\t%s/evidence/ledger-evidence.md\n" % SUB
        )
        make_fixture(self.root, ledger=ledger)
        code, data, out, err = run_tool(self.root)
        self.assertEqual(code, 1, out + err)
        self.assertIn("E_LEDGER_LAYER", {e["code"] for e in data["errors"]})

    def test_ledger_verified_without_verifier_rejected(self):
        ledger = (
            "lesson_id\tdate\tsource\tdefect\troot_cause\tfix_layer\tlanding\towner\tstatus\tverified_by\tevidence\n"
            "L-001\t2026-12-28\t负责人审核\t旧端未取证却判一致\t缺少证据匹配硬约束\t② CI 硬约束\tHC-14 检查\tlane-a\tverified\t\t%s/evidence/ledger-evidence.md\n" % SUB
        )
        make_fixture(self.root, ledger=ledger)
        code, data, out, err = run_tool(self.root)
        self.assertEqual(code, 1, out + err)
        self.assertIn("E_LEDGER_UNVERIFIED", {e["code"] for e in data["errors"]})

    def test_ledger_recurrence_without_hard_layer_rejected(self):
        ledger = (
            "lesson_id\tdate\tsource\tdefect\troot_cause\tfix_layer\tlanding\towner\tstatus\tverified_by\tevidence\n"
            "L-001\t2026-12-28\t负责人审核\t缺陷一\t缺少检查\t③ rules\t规则一\tlane-a\topen\t\t\n"
            "L-002\t2026-12-28\t负责人审核\t缺陷二\t缺少检查\t④ skills\tskill 一\tlane-a\topen\t\t\n"
        )
        make_fixture(self.root, ledger=ledger)
        code, data, out, err = run_tool(self.root)
        self.assertEqual(code, 1, out + err)
        self.assertIn("E_LEDGER_RECURRENCE", {e["code"] for e in data["errors"]})

    def test_stage3_requires_eval_paths(self):
        make_fixture(self.root, decision=decision_dict(trust_stage="Stage 3", eval_paths=[]))
        code, data, out, err = run_tool(self.root)
        self.assertEqual(code, 1, out + err)
        self.assertIn("E_STAGE", {e["code"] for e in data["errors"]})

    def test_stage3_with_eval_path_valid(self):
        make_fixture(self.root, decision=decision_dict(trust_stage="Stage 3", eval_paths=[SUB + "/evidence/eval.md"]))
        # report trust stage must match decision
        make_fixture(self.root, decision=decision_dict(trust_stage="Stage 3", eval_paths=[SUB + "/evidence/eval.md"]),
                     report=report_text().replace("`Stage 2`", "`Stage 3`"))
        code, data, out, err = run_tool(self.root)
        self.assertEqual(code, 0, out + err)

    def test_missing_decision_file_is_input_error(self):
        make_fixture(self.root)
        (self.root / SUB / "QUALITY_GATE_DECISION.json").unlink()
        code, data, out, err = run_tool(self.root)
        self.assertEqual(code, 2, out + err)
        self.assertEqual(data["errors"][0]["code"], "E_INPUT")

    def test_invalid_json_is_input_error(self):
        make_fixture(self.root)
        write(self.root / SUB / "QUALITY_GATE_DECISION.json", "{not json")
        code, data, out, err = run_tool(self.root)
        self.assertEqual(code, 2, out + err)
        self.assertEqual(data["errors"][0]["code"], "E_INPUT")

    def test_no_git_and_no_expected_head_is_input_error(self):
        make_fixture(self.root)
        code, data, out, err = run_tool(self.root, expected_head=None)
        self.assertEqual(code, 2, out + err)
        self.assertEqual(data["errors"][0]["code"], "E_INPUT")

    def test_input_commands_not_executed(self):
        make_fixture(self.root, decision=decision_dict(notes="$(touch pwned) ; echo hi"))
        code, data, out, err = run_tool(self.root)
        self.assertEqual(code, 0, out + err)
        self.assertFalse((self.root / "pwned").exists())


    def test_threshold_1100_percent_rejected(self):
        make_fixture(self.root, report=report_text(contract_rows={
            "覆盖率": ("100%", "1100%", "通过", SUB + "/evidence/result.json"),
        }))
        code, data, out, err = run_tool(self.root)
        self.assertEqual(code, 1, out + err)
        self.assertIn("E_THRESHOLD", {e["code"] for e in data["errors"]})

    def test_threshold_100_percent_with_negative_word_rejected(self):
        make_fixture(self.root, report=report_text(contract_rows={
            "覆盖率": ("100%", "未达 100%", "通过", SUB + "/evidence/result.json"),
        }))
        code, data, out, err = run_tool(self.root)
        self.assertEqual(code, 1, out + err)
        self.assertIn("E_THRESHOLD", {e["code"] for e in data["errors"]})

    def test_threshold_9_of_10_rejected(self):
        make_fixture(self.root, report=report_text(contract_rows={
            "skill / CLI eval（如适用）": ("10/10、无假阳性 / 假阴性", "9/10", "通过", SUB + "/evidence/eval.md"),
        }))
        code, data, out, err = run_tool(self.root)
        self.assertEqual(code, 1, out + err)
        self.assertIn("E_THRESHOLD", {e["code"] for e in data["errors"]})

    def test_threshold_100_point_0_valid(self):
        make_fixture(self.root, report=report_text(contract_rows={
            "覆盖率": ("100%", "100.0%", "通过", SUB + "/evidence/result.json"),
        }))
        code, data, out, err = run_tool(self.root)
        self.assertEqual(code, 0, out + err)

    def test_required_metric_na_rejected(self):
        make_fixture(self.root, report=report_text(contract_rows={
            "覆盖率": ("100%", "不适用", "N/A", "不适用（无覆盖率）"),
        }))
        code, data, out, err = run_tool(self.root)
        self.assertEqual(code, 1, out + err)
        self.assertIn("E_CONTRACT_ROW", {e["code"] for e in data["errors"]})

    def test_required_blocked_rejected(self):
        make_fixture(self.root, decision=decision_dict(blocked_count=1),
                     report=report_text(counts=(0, 0, 0, 1), needs_human="需要人工处理 AUTH-02",
                                        defects=[("D-001", "AUTH-02", "7", "BLOCKED", "是", "AUTH-02 / 复现步骤见 evidence", "外部接口未提供", "提供接口", "无法验证", "接口文档", "等待外部接口", "lane-a", "open")]),
                     handoff=handoff_text(gate="pass=true，BLOCKER=0，MAJOR=0，BLOCKED=1", changed_files=DEFAULT_CHANGED))
        code, data, out, err = run_tool(self.root)
        self.assertEqual(code, 1, out + err)
        self.assertIn("E_REQUIRED_BLOCKED", {e["code"] for e in data["errors"]})

    def test_non_required_blocked_with_out_of_scope_valid(self):
        make_fixture(self.root, decision=decision_dict(blocked_count=1),
                     report=report_text(counts=(0, 0, 0, 1), needs_human="AUTH-02 未放行，需人工确认",
                                        defects=[("D-001", "AUTH-02", "7", "BLOCKED", "否", "AUTH-02 / 复现步骤见 evidence", "外部接口未提供", "提供接口", "无法验证", "接口文档", "等待外部接口", "lane-a", "open")]),
                     contract=contract_text(out_of_scope=[("AUTH-02", "未放行", "lane-a")]),
                     handoff=handoff_text(gate="pass=true，BLOCKER=0，MAJOR=0，BLOCKED=1", changed_files=DEFAULT_CHANGED))
        code, data, out, err = run_tool(self.root)
        self.assertEqual(code, 0, out + err)

    def test_non_required_blocked_without_out_of_scope_rejected(self):
        make_fixture(self.root, decision=decision_dict(blocked_count=1),
                     report=report_text(counts=(0, 0, 0, 1), needs_human="AUTH-02 未放行，需人工确认",
                                        defects=[("D-001", "AUTH-02", "7", "BLOCKED", "否", "AUTH-02 / 复现步骤见 evidence", "外部接口未提供", "提供接口", "无法验证", "接口文档", "等待外部接口", "lane-a", "open")]),
                     handoff=handoff_text(gate="pass=true，BLOCKER=0，MAJOR=0，BLOCKED=1", changed_files=DEFAULT_CHANGED))
        code, data, out, err = run_tool(self.root)
        self.assertEqual(code, 1, out + err)
        self.assertIn("E_REQUIRED_BLOCKED", {e["code"] for e in data["errors"]})

    def test_verify_step_na_rejected(self):
        make_fixture(self.root, report=report_text(verify_ref="不适用"))
        code, data, out, err = run_tool(self.root)
        self.assertEqual(code, 1, out + err)
        self.assertIn("E_CONTRACT_ROW", {e["code"] for e in data["errors"]})

    def test_verify_step_missing_rejected(self):
        make_fixture(self.root, report=report_text(verify_ref=""))
        code, data, out, err = run_tool(self.root)
        self.assertEqual(code, 1, out + err)
        self.assertIn("E_BLANK", {e["code"] for e in data["errors"]})

    def test_contract_non_goals_required(self):
        make_fixture(self.root, contract=contract_text(non_goals=""))
        code, data, out, err = run_tool(self.root)
        self.assertEqual(code, 1, out + err)
        self.assertIn("E_CONTRACT_ROW", {e["code"] for e in data["errors"]})

    def test_contract_boundaries_required(self):
        make_fixture(self.root, contract=contract_text(boundaries=""))
        code, data, out, err = run_tool(self.root)
        self.assertEqual(code, 1, out + err)
        self.assertIn("E_CONTRACT_ROW", {e["code"] for e in data["errors"]})

    def test_contract_target_signal_required(self):
        make_fixture(self.root, contract=contract_text(target_signal=("", "", "", "")))
        code, data, out, err = run_tool(self.root)
        self.assertEqual(code, 1, out + err)
        self.assertIn("E_CONTRACT_ROW", {e["code"] for e in data["errors"]})

    def test_git_repo_complete_positive(self):
        baseline, subject, report_commit = make_git_fixture(self.root)
        code, data, out, err = run_tool(self.root, expected_head=None)
        self.assertEqual(code, 0, out + err)
        self.assertTrue(data["checked"]["git_checks"])
        self.assertEqual(data["checked"]["head_source"], "decision.head (git)")
        self.assertEqual(data["checked"]["expected_head"], subject)

    def test_git_repo_code_change_after_subject_rejected(self):
        make_git_fixture(self.root, extra_code_after_subject=True)
        code, data, out, err = run_tool(self.root, expected_head=None)
        self.assertEqual(code, 1, out + err)
        self.assertIn("E_STALE", {e["code"] for e in data["errors"]})

    def test_git_repo_circular_head_rejected(self):
        baseline, subject, report_commit = make_git_fixture(self.root)
        dpath = self.root / SUB / "QUALITY_GATE_DECISION.json"
        d = json.loads(dpath.read_text(encoding="utf-8"))
        d["head"] = report_commit
        dpath.write_text(json.dumps(d, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
        code, data, out, err = run_tool(self.root, expected_head=None)
        self.assertEqual(code, 1, out + err)
        self.assertIn("E_HEAD_CIRCULAR", {e["code"] for e in data["errors"]})

    def test_git_repo_changed_files_mismatch_rejected(self):
        make_git_fixture(self.root, changed_files=["src/auth/wrong.py"])
        code, data, out, err = run_tool(self.root, expected_head=None)
        self.assertEqual(code, 1, out + err)
        self.assertIn("E_CHANGED_FILES_MISMATCH", {e["code"] for e in data["errors"]})


    def _no_db_applicability(self):
        return {
            "profile": "no_database_frontend",
            "scope": "纯 PC 前端，无数据库、无写集、无 DELETE、无模拟对接",
            "na_items": [
                {"item": "写集 / 事务 / 回读", "reason": "无数据库写入"},
                {"item": "DELETE 白名单", "reason": "无数据库删除"},
                {"item": "模拟标记", "reason": "无第三方模拟对接"},
                {"item": "硬约束 HC-01～HC-14", "reason": "通用前端项目未定义 HC-01～HC-14 约束集"},
            ],
        }

    def _no_db_report(self, *, contract_rows=None, hc_ref="不适用（通用前端未定义 HC-01～HC-14，见合同 §2.4）"):
        rows = {
            "写集 / 事务 / 回读": ("100%", "不适用", "N/A", "不适用（无数据库写入，见合同 §2.4）"),
            "DELETE 白名单": ("无越界", "不适用", "N/A", "不适用（无数据库删除，见合同 §2.4）"),
            "模拟标记": ("100%", "不适用", "N/A", "不适用（无第三方模拟对接，见合同 §2.4）"),
            "硬约束 HC-01～HC-14": ("全绿", "不适用", "N/A", "不适用（通用前端未定义 HC-01～HC-14，见合同 §2.4）"),
        }
        if contract_rows:
            rows.update(contract_rows)
        return report_text(contract_rows=rows, hc_ref=hc_ref)

    def test_no_database_frontend_first_use_acceptance(self):
        app = self._no_db_applicability()
        make_fixture(
            self.root,
            decision=decision_dict(applicability=app, hard_constraints_green=False),
            contract=contract_text(
                applicability=app,
                hc_evidence="不适用（见合同 §2.4）",
                hc_threshold="不适用（见合同 §2.4）",
            ),
            report=self._no_db_report(),
        )
        code, data, out, err = run_tool(self.root)
        self.assertEqual(code, 0, out + err)
        self.assertTrue(data["ok"])
        self.assertEqual(data["business_acceptance"], "not_determined")

    def test_no_database_frontend_requires_explicit_applicability(self):
        make_fixture(self.root, report=self._no_db_report())
        code, data, out, err = run_tool(self.root)
        self.assertEqual(code, 1, out + err)
        self.assertIn("E_CONTRACT_ROW", {e["code"] for e in data["errors"]})

    def test_no_database_frontend_contract_mismatch_rejected(self):
        app = self._no_db_applicability()
        make_fixture(
            self.root,
            decision=decision_dict(applicability=app, hard_constraints_green=False),
            report=self._no_db_report(),
        )
        code, data, out, err = run_tool(self.root)
        self.assertEqual(code, 1, out + err)
        self.assertIn("E_APPLICABILITY", {e["code"] for e in data["errors"]})

    def test_no_database_frontend_disallowed_na_rejected(self):
        app = self._no_db_applicability()
        app["na_items"].append({"item": "脱敏", "reason": "纯前端不涉及脱敏"})
        make_fixture(
            self.root,
            decision=decision_dict(applicability=app, hard_constraints_green=False),
            contract=contract_text(
                applicability=app,
                hc_evidence="不适用（见合同 §2.4）",
                hc_threshold="不适用（见合同 §2.4）",
            ),
            report=self._no_db_report(),
        )
        code, data, out, err = run_tool(self.root)
        self.assertEqual(code, 1, out + err)
        self.assertIn("E_APPLICABILITY", {e["code"] for e in data["errors"]})

    def test_no_database_frontend_scope_requires_no_db(self):
        app = self._no_db_applicability()
        app["scope"] = "纯 PC 前端"
        make_fixture(
            self.root,
            decision=decision_dict(applicability=app, hard_constraints_green=False),
            contract=contract_text(
                applicability=app,
                hc_evidence="不适用（见合同 §2.4）",
                hc_threshold="不适用（见合同 §2.4）",
            ),
            report=self._no_db_report(),
        )
        code, data, out, err = run_tool(self.root)
        self.assertEqual(code, 1, out + err)
        self.assertIn("E_APPLICABILITY", {e["code"] for e in data["errors"]})

    def test_no_database_frontend_na_evidence_requires_reason(self):
        app = self._no_db_applicability()
        make_fixture(
            self.root,
            decision=decision_dict(applicability=app, hard_constraints_green=False),
            contract=contract_text(
                applicability=app,
                hc_evidence="不适用（见合同 §2.4）",
                hc_threshold="不适用（见合同 §2.4）",
            ),
            report=self._no_db_report(contract_rows={
                "写集 / 事务 / 回读": ("100%", "不适用", "N/A", "不适用"),
            }),
        )
        code, data, out, err = run_tool(self.root)
        self.assertEqual(code, 1, out + err)
        self.assertIn("E_CONTRACT_ROW", {e["code"] for e in data["errors"]})

    def test_no_database_frontend_hc_report_requires_reason(self):
        app = self._no_db_applicability()
        make_fixture(
            self.root,
            decision=decision_dict(applicability=app, hard_constraints_green=False),
            contract=contract_text(
                applicability=app,
                hc_evidence="不适用（见合同 §2.4）",
                hc_threshold="不适用（见合同 §2.4）",
            ),
            report=self._no_db_report(hc_ref="不适用"),
        )
        code, data, out, err = run_tool(self.root)
        self.assertEqual(code, 1, out + err)
        self.assertIn("E_CONTRACT_ROW", {e["code"] for e in data["errors"]})

    def test_generic_profile_allows_hc_na(self):
        app = {
            "profile": "generic",
            "scope": "通用模块，未定义 HC-01～HC-14 约束集",
            "na_items": [
                {"item": "硬约束 HC-01～HC-14", "reason": "通用模块未定义 HC-01～HC-14 约束集"},
            ],
        }
        make_fixture(
            self.root,
            decision=decision_dict(applicability=app, hard_constraints_green=False),
            contract=contract_text(
                applicability=app,
                hc_evidence="不适用（见合同 §2.4）",
                hc_threshold="不适用（见合同 §2.4）",
            ),
            report=report_text(
                contract_rows={
                    "硬约束 HC-01～HC-14": ("全绿", "不适用", "N/A", "不适用（通用模块未定义 HC-01～HC-14，见合同 §2.4）"),
                },
                hc_ref="不适用（通用模块未定义 HC-01～HC-14，见合同 §2.4）",
            ),
        )
        code, data, out, err = run_tool(self.root)
        self.assertEqual(code, 0, out + err)

    def test_strict_profile_rejects_na_items(self):
        app = {
            "profile": "strict",
            "scope": "全项目严格模式（默认）",
            "na_items": [
                {"item": "硬约束 HC-01～HC-14", "reason": "未定义 HC"},
            ],
        }
        make_fixture(
            self.root,
            decision=decision_dict(applicability=app, hard_constraints_green=False),
            contract=contract_text(
                applicability=app,
                hc_evidence="不适用（见合同 §2.4）",
                hc_threshold="不适用（见合同 §2.4）",
            ),
            report=report_text(
                contract_rows={
                    "硬约束 HC-01～HC-14": ("全绿", "不适用", "N/A", "不适用（未定义 HC，见合同 §2.4）"),
                },
                hc_ref="不适用（未定义 HC，见合同 §2.4）",
            ),
        )
        code, data, out, err = run_tool(self.root)
        self.assertEqual(code, 1, out + err)
        self.assertIn("E_APPLICABILITY", {e["code"] for e in data["errors"]})

    def test_applicability_reason_mismatch_rejected(self):
        app = self._no_db_applicability()
        contract_app = self._no_db_applicability()
        contract_app["na_items"][0]["reason"] = "理由与 decision 不一致"
        make_fixture(
            self.root,
            decision=decision_dict(applicability=app, hard_constraints_green=False),
            contract=contract_text(
                applicability=contract_app,
                hc_evidence="不适用（见合同 §2.4）",
                hc_threshold="不适用（见合同 §2.4）",
            ),
            report=self._no_db_report(),
        )
        code, data, out, err = run_tool(self.root)
        self.assertEqual(code, 1, out + err)
        self.assertIn("E_APPLICABILITY", {e["code"] for e in data["errors"]})

    def test_real_templates_interoperable(self):
        fill_real_templates(self.root)
        code, data, out, err = run_tool(self.root)
        self.assertEqual(code, 0, out + err)
        self.assertTrue(data["ok"])
        self.assertEqual(data["business_acceptance"], "not_determined")


if __name__ == "__main__":
    unittest.main()
