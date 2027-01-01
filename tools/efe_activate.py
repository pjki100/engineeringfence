#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""EFE activation marker, portable rule installer, and lifecycle stage detector.

Offline, standard library only. Writes only fixed project-local files:
  - efe-output/efe-active.json            (activation marker, no secrets)
  - .capy/rules/efe-guard.md              (Capy glob rule, alwaysApply)
  - .cursor/rules/efe-guard.mdc           (Cursor project rule, alwaysApply)
  - marked block in AGENTS.md / CLAUDE.md (preserves user content)

Idempotent: existing valid markers and unchanged rule blocks are not rewritten;
existing user files at managed paths are never overwritten (conflict exit 2).

Stage detection is read-only and fail-open: it inspects only fixed artifact
paths and extracts only enum/boolean/count fields from small JSON files; it
never executes target-project code, never calls the network, and never reads
environment variables or credentials.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

TOOL_NAME = "efe_activate"
TOOL_VERSION = "1.0.0"
TOOL_ROOT = Path(__file__).resolve().parent.parent

try:
    from .efe_layout import PROFILE_ORDER
except ImportError:
    from efe_layout import PROFILE_ORDER

MARKER_RELPATH = "efe-output/efe-active.json"
MARKER_KIND = "efe-activation"
MARKER_SCHEMA_VERSION = 1
MAX_MARKER_BYTES = 16 * 1024
MAX_JSON_SMALL = 256 * 1024
MAX_JSON_LARGE = 1024 * 1024
MAX_SCAN_ENTRIES = 600
MAX_SCAN_DEPTH = 4

GUARD_START = "<!-- efe-guard:start -->"
GUARD_END = "<!-- efe-guard:end -->"
IMPORT_MARKER = "<!-- efe-guard:import:AGENTS.md -->"
CAPY_RULE_REL = ".capy/rules/efe-guard.md"
CURSOR_RULE_REL = ".cursor/rules/efe-guard.mdc"
AGENTS_REL = "AGENTS.md"
CLAUDE_REL = "CLAUDE.md"

ARTIFACT_SIGNALS = (
    "efe-output",
    "efe-output/preflight.json",
    "efe-output/solution-review.json",
    "efe-output/worker-plan.json",
    "efe-output/swarm-dispatch.json",
    "efe-output/efe-summary.md",
    "efe-output/efe-results.json",
    "efe-output/delivery-outputs.draft.json",
    "efe-output/QUALITY_GATE_DECISION.draft.json",
    "fence-profiles.json",
    "efe-input.json",
    "solution-approval.json",
)

O_IDS = ("O01", "O02", "O03", "O04", "O05", "O06", "O07", "O08", "O09", "O10")

GUARD_BODY = """## EFE 工程围栏（已激活项目）

- 本项目已通过 `$efe` 激活 EFE（标记 `efe-output/efe-active.json`，产物在 `efe-output/`）。用户后续请求（如“继续做前端”“修一下这个 bug”“跑测试/验收/审查/提交 PR/重构”）无需再次输入 `$efe`。若 `efe-output/efe-active.json` 存在且 `active=false`，忽略本规则并停止自动接续（可删除本规则/标记块）。
- 先看真实状态再行动：读 `efe-output/efe-summary.md`、`efe-output/pending-human.md` 与当前阶段产物（存在则读，不存在不伪造）；若可用，运行 `python3 tools/efe_activate.py --root . --status --json` 查看阶段与下一步。不要每轮盲目重跑完整 `$efe` 流水线。
- 按生命周期节点自动接续（详见 `docs/11-auto-trigger-matrix.md`）：
  1. preflight：`efe-output/preflight.json` 缺失/blocked → 运行 preflight；缺失工具记 `BLOCKED_TOOL`/降级，不是业务失败，继续可执行的离线步骤；缺必需/按栈工具时加载 `$efe-env-setup`，先向用户说明将安装什么/包管理器/影响范围并取得确认后安装并重新运行 preflight 复检，不静默安装或改全局环境。
  2. 技术方案：`solution-review.json` 缺失/fail/pending_human → 审核人类方案或起草 AI 草案并跑 solution-review；**必须人类确认 `human_approved=true`** 后才生成 worker-plan、开始实现。
  3. worker-plan：门禁通过且已确认但 `worker-plan.json` 缺失/未 ready → 运行 `tools/efe_plan.py` 补齐。
  4. swarm 派发：`swarm-dispatch.json` 缺失 → 可运行 `tools/efe_swarm.py` 生成清单与 `swarm-workers/<lane>.md`；ready 后**创建 worker 线程/并行派发需人类明确确认**，非 Capy 用 brief + 通用 harness 或人工串行；不自动开线程。
  5. 开发与验证：按 `$efe-playbooks` 选 feature/bug-fix/investigation/refactor/perf 等；用 `$efe-verify` 建立项目验证 skill（verify-<app>）与行为级 feature map（四问）；不改产品代码让验证变绿。
  6. 测试证据：按 manifest 补齐 UI 同状态截图 `ui-compare/manifest.json`（O03，`$efe-testing` + `$efe-review` 视觉复审）、流程验证 `flow-verification/plan.json`+`results.json`（O04）、API-3S `api-inventory.csv`+`api-samples.csv`（`$efe-api-performance`，方案优先/3s 兜底）、性能 `performance/plan.json`+`result.json`；缺测/模拟/`BLOCKED_TOOL` 不得判 PASS。
  7. 交付 O01–O10：生成真实 `delivery-outputs.json`（证据、独立 reviewer、状态分列）；`efe-output/delivery-outputs.draft.json` 是全 `not_run` 草稿，不是验收。
  8. 质量门：加载 `$efe-delivery` 与 `$efe-review` 完成 D1–D15、三路审查、8 条清单 + 独立视觉复审，写 `QUALITY_GATE_REPORT.md` + `QUALITY_GATE_DECISION.json`（草稿恒 `pass=false`），运行 `tools/fence_gate.py` 与 `tools/fence_profiles.py --require-acceptance`；退出码 0 仅表示材料/必跑项通过。
  9. 独立审核：`verification/review/review-report.md` 由非实现者（优先不同模型/底座）加载 `$efe-review` 从零审核；零缺陷才提交人类验收。
  10. RSI 学习循环：加载 `$efe-rsi`，缺陷/纠正登记 `lessons-ledger.tsv`，reflect/correct 固化到最高可强制层（架构 → 类型/静态/CI → 行为测试 → 文档/规则），不另起台账、不自动升权。
  11. 上游回馈 O10：`tools/efe_feedback.py` / `$efe-feedback` 生成脱敏包，默认停在待人工；**提交公开 PR 前必须人类复核并授权**；无改动写 `no_upstream_change` + rationale；不自动 push/开 PR/合并/改 main。
  12. 人类验收：汇总（`$efe-delivery`/`$efe-review`/`$efe-rsi`）后，合并、发布、生产写入、凭据/TLS、真实外部对接、信任升级必须人类审批；PR open ≠ merged。
- 自动可做（可逆、离线）：读取/核对产物、运行离线 preflight/review/plan/swarm 生成、静态检查、修可逆静态问题、写草稿与证据、更新台账/规则、生成脱敏回馈包（不提交）。
- 必须停下等人类：`human_approved=true` 方案确认、创建 worker/并行派发、凭据/TLS/真实外部系统/不可逆动作、合并/发布/生产写入、上游公开 PR 提交授权、信任阶段升级。不得为自动触发绕过审批、伪造 PASS/证据或执行结果；不自动合并、不自动发布、不自动写生产。
- 非 EFE 项目、一次性闲聊不适用本规则；把 `efe-output/efe-active.json` 的 `active` 设为 `false` 可停用 Capy hooks/`--status` 自动接续并忽略本规则（非 Capy 可同时删除受管规则/标记块）。本规则是软指引，门禁仍由脚本退出码、CI 与人工审批执行。
"""

STAGE_DEFS: Dict[str, Dict[str, Any]] = {
    "inactive": {
        "order": 0,
        "label": "未激活（非 EFE 项目）",
        "next_action": "",
        "skills": [],
        "human_gate": False,
    },
    "preflight_pending": {
        "order": 1,
        "label": "阶段 1/12：工具前置检查（preflight）待运行",
        "next_action": "运行 tools/efe_preflight.py --root . --out efe-output --json 生成 preflight.md/json；缺失工具记 BLOCKED_TOOL/降级，不是业务失败，继续可执行的离线步骤；如缺必需/按栈工具，加载 $efe-env-setup 先向用户说明并取得确认后安装复检，不静默安装。",
        "skills": ["$efe", "$efe-tools", "$efe-env-setup"],
        "human_gate": False,
    },
    "preflight_blocked": {
        "order": 2,
        "label": "阶段 1/12：工具前置检查缺失必需工具（BLOCKED_TOOL / 降级）",
        "next_action": "缺失必需/按栈需要工具见 efe-output/preflight.md；加载 $efe-env-setup 向用户说明缺失项/安装方式/影响范围并取得确认后安装并重新运行 preflight 复检，不静默安装或改全局环境；也可由人类决定替代或降级回退，继续可执行的离线步骤；不判 PASS/FAIL、不伪造通过。",
        "skills": ["$efe", "$efe-env-setup", "$efe-profiles"],
        "human_gate": False,
    },
    "solution_input_missing": {
        "order": 3,
        "label": "阶段 2/12：技术方案/需求输入缺失",
        "next_action": "请人类提供 technical-solution.md / solution/ 技术方案，或 requirements.md / business-flows.md / environment.md 让 $efe 起草 AI 草案；未通过 solution-review 且 human_approved=true 前不生成 worker-plan、不开始实现。",
        "skills": ["$efe", "$efe-delivery"],
        "human_gate": True,
    },
    "solution_draft_pending": {
        "order": 4,
        "label": "阶段 2/12：AI 技术方案草案与 solution-review 待生成",
        "next_action": "运行 tools/efe_solution_review.py --root . --out efe-output --json：只有需求时自动起草 technical-solution.draft.md（AI 草案，需人类审核）并输出 solution-review 结论；随后停在 human_approved 人工确认。",
        "skills": ["$efe", "$efe-delivery"],
        "human_gate": False,
    },
    "solution_review_pending": {
        "order": 5,
        "label": "阶段 2/12：技术方案审核（solution-review）待运行",
        "next_action": "运行 tools/efe_solution_review.py --root . --out efe-output --json 审核人类方案/草案；未通过门禁或未 human_approved=true 前不生成 worker-plan、不开始实现。",
        "skills": ["$efe", "$efe-delivery"],
        "human_gate": False,
    },
    "solution_review_failed": {
        "order": 6,
        "label": "阶段 2/12：技术方案门禁未通过（需修正）",
        "next_action": "按 solution-review findings/conflicts 补齐方案并消除冲突后重跑 tools/efe_solution_review.py；不重写人类方案、不跳过门禁、不开始实现。",
        "skills": ["$efe", "$efe-delivery"],
        "human_gate": False,
    },
    "awaiting_solution_approval": {
        "order": 7,
        "label": "阶段 2/12：等待人类确认技术方案（human_approved=true）",
        "next_action": "人类审核 technical-solution.md / efe-output/technical-solution.draft.md 与 solution-review.md；确认后写 efe-input.json 或 solution-approval.json 的 human_approved=true（建议含 approved_by 与 solution_sha256）或重跑 review 传 --human-approved，再重跑 review；确认前不生成 worker-plan、不开始实现。",
        "skills": ["$efe", "$efe-delivery"],
        "human_gate": True,
    },
    "worker_plan_pending": {
        "order": 8,
        "label": "阶段 3/12：worker-plan 待生成",
        "next_action": "运行 tools/efe_plan.py --root . --out efe-output --json 生成 worker-plan.md/json（lanes/所有权/波次/审批点）；默认不自动开线程/不消耗额度。",
        "skills": ["$efe", "$efe-swarm"],
        "human_gate": False,
    },
    "worker_plan_needs_input": {
        "order": 9,
        "label": "阶段 3/12：worker-plan 待补输入/待重新生成",
        "next_action": "按 worker-plan pending_inputs 补齐需求/业务流程/环境/方案审核/预检输入，重新运行 tools/efe_plan.py；状态 ready 前不派发、不开始实现。",
        "skills": ["$efe", "$efe-swarm"],
        "human_gate": False,
    },
    "swarm_dispatch_pending": {
        "order": 10,
        "label": "阶段 4/12：swarm 派发清单待生成（可选推荐）",
        "next_action": "运行 tools/efe_swarm.py --root . --out efe-output --harness auto --json 生成 swarm-dispatch.md/json 与 swarm-workers/<lane>.md；默认只产出清单/brief，不创建线程/不启动外部 agent；也可由人类确认后按 worker-plan 单 agent/人工串行开发（保留所有权与测试/审核分离）。",
        "skills": ["$efe-swarm", "$efe-playbooks"],
        "human_gate": False,
    },
    "swarm_blocked": {
        "order": 11,
        "label": "阶段 4/12：swarm 派发被阻塞（门禁/计划/结构不一致）",
        "next_action": "按 swarm-dispatch blockers 修复：确认 solution-review pass + human_approved=true、worker-plan ready、无过期/不一致；不生成 worker brief、不派发。",
        "skills": ["$efe-swarm", "$efe"],
        "human_gate": False,
    },
    "awaiting_swarm_approval": {
        "order": 12,
        "label": "阶段 4/12：等待人类确认 swarm 派发（human_approved/派发确认）",
        "next_action": "人类确认技术方案与派发范围（human_approved=true / 明确确认开始派发）后重跑 tools/efe_swarm.py；缺人工确认前不生成 worker brief、不创建 worker、不开始实现。",
        "skills": ["$efe-swarm", "$efe"],
        "human_gate": True,
    },
    "awaiting_dispatch_confirmation": {
        "order": 13,
        "label": "阶段 4/12：派发清单就绪，等待人类确认派发/创建 worker",
        "next_action": "swarm-dispatch 已 ready；创建 worker 线程/启动并行派发需人类明确确认（Capy 原生需 Captain 具备 crew/thread 权限；非 Capy 按 dispatch_batches 把单个 swarm-workers/<lane>.md 交给 fresh agent 或人工串行，如实标注）；单 agent 可直接按 worker-plan/所有权继续开发；不自动开线程、不消耗额度、不伪造 worker。",
        "skills": ["$efe-swarm", "$efe-playbooks"],
        "human_gate": True,
    },
    "parallel_development": {
        "order": 14,
        "label": "阶段 5/12：并行开发进行中（worker 报告回收）",
        "next_action": "按 dispatch_batches/run_order 继续或回收 workers/<lane>/report.md；核对必填字段、changed_files 是否在 owns+report_path、被测 head/命令退出码/证据路径；缺失/失败/未测/partial/BLOCKED_TOOL 不得当作完成；全部 worker 完成后交 integrator 汇合。",
        "skills": ["$efe-swarm", "$efe-playbooks"],
        "human_gate": False,
    },
    "parallel_convergence": {
        "order": 15,
        "label": "阶段 5/12：并行汇合/交叉回归待完成",
        "next_action": "integrator 汇合重建同一版本、按 dispatch 跑交叉回归与适用 profiles，汇总 worker 报告到 verification/integration/report.md 与 O01–O10 证据；不覆盖 worker 原始报告；失败/未测不得当作通过。",
        "skills": ["$efe-swarm", "$efe-testing", "$efe-delivery"],
        "human_gate": False,
    },
    "verification_setup": {
        "order": 16,
        "label": "阶段 6/12：项目验证 skill 与行为级 feature map 待建立",
        "next_action": "加载 $efe-verify 生成/维护项目本地 verify-<app>（Launch/Doctor/Drive/Evidence/Cleanup）与 features/ 行为级 feature map（四问），并端到端实跑一次；不改产品代码让验证变绿；清理不删证据。",
        "skills": ["$efe-verify", "$efe-playbooks"],
        "human_gate": False,
    },
    "verification_evidence_pending": {
        "order": 17,
        "label": "阶段 6/12：测试证据待补齐（UI/流程/API/性能）",
        "next_action": "按缺失项补齐真实证据：UI 同状态截图→ui-compare/manifest.json（$efe-testing/$efe-verify，视觉复审 $efe-review）；流程→flow-verification/plan.json+results.json（O04）；API-3S→api-inventory.csv+api-samples.csv（$efe-api-performance，方案优先/3s 兜底）；性能→performance/plan.json+result.json（$efe-testing，不靠均值/P95 掩盖）；缺测/模拟/BLOCKED_TOOL 不得判 PASS。",
        "skills": ["$efe-testing", "$efe-verify", "$efe-api-performance", "$efe-profiles", "$efe-review"],
        "human_gate": False,
    },
    "delivery_outputs_pending": {
        "order": 18,
        "label": "阶段 7/12：O01–O10 交付输出（delivery-outputs.json）待生成",
        "next_action": "加载 $efe-delivery 生成真实 delivery-outputs.json（O01–O10，真实证据、独立 reviewer、状态分列）；efe-output/delivery-outputs.draft.json 只是全 not_run 草稿，不是验收；审核/视觉复审见 $efe-review，O08 RSI 建议见 $efe-rsi，O10 上游回馈可用 $efe-feedback。",
        "skills": ["$efe-delivery", "$efe-testing", "$efe-review", "$efe-rsi"],
        "human_gate": False,
    },
    "delivery_outputs_incomplete": {
        "order": 19,
        "label": "阶段 7/12：O01–O10 交付输出未完成/未达验收状态",
        "next_action": "补齐未通过/未测/阻塞的 O 项与真实证据、独立 reviewer 审核（report_stage=acceptance、review_status=approved、O01–O10 pass/not_applicable）；O08 建议见 $efe-rsi，O10 用 feedback.json 回填 patch/PR 状态；不得把本地 patch 当已提 PR 或伪造 PASS。",
        "skills": ["$efe-delivery", "$efe-review", "$efe-rsi", "$efe-feedback"],
        "human_gate": False,
    },
    "upstream_feedback_pending": {
        "order": 20,
        "label": "阶段 8/12：O10 上游回馈包待生成",
        "next_action": "加载 $efe-feedback 或运行 tools/efe_feedback.py --root . --json 生成脱敏回馈包 efe-output/feedback/（默认停在待人工，不 push/不开 PR）；无通用改动时设 no_upstream_change=true+rationale；提交公开 PR 前必须人类确认授权。",
        "skills": ["$efe-feedback", "$efe-delivery"],
        "human_gate": False,
    },
    "awaiting_feedback_authorization": {
        "order": 21,
        "label": "阶段 8/12：等待人类复核并授权上游回馈提交",
        "next_action": "人类复核 efe-output/feedback/feedback.md、pr-body.md、patch.diff 的脱敏与通用性；确认授权后才可用 tools/efe_feedback.py --authorized-submit --human-confirmed 提交公开 PR（无权限走 fork）；不自动 push/开 PR/合并/改 main。",
        "skills": ["$efe-feedback", "$efe-delivery"],
        "human_gate": True,
    },
    "feedback_blocked": {
        "order": 22,
        "label": "阶段 8/12：上游回馈被阻塞（脱敏/提交条件不满足）",
        "next_action": "查看 efe-output/feedback/rejected.json 或 feedback.json 的阻塞原因：修正脱敏/越界/输入字段/patch/gh 登录或权限后重跑 tools/efe_feedback.py；保留本地 patch，不把待提交写成已提交。",
        "skills": ["$efe-feedback", "$efe-delivery"],
        "human_gate": False,
    },
    "quality_gate_pending": {
        "order": 23,
        "label": "阶段 9/12：交付质量门材料（QUALITY_GATE_REPORT/DECISION）待完成",
        "next_action": "加载 $efe-delivery 与 $efe-review 完成 D1–D15 自检、验收合同、三路审查、8 条清单 + 独立视觉复审，写 QUALITY_GATE_REPORT.md 与 QUALITY_GATE_DECISION.json（efe-output/*.draft.* 恒 pass=false 仅草稿），并运行 tools/fence_gate.py 与 tools/fence_profiles.py --require-acceptance；退出码 0 仅表示材料/必跑项通过，仍需人工审核。",
        "skills": ["$efe-delivery", "$efe-review"],
        "human_gate": False,
    },
    "quality_gate_failed": {
        "order": 24,
        "label": "阶段 9/12：质量门未通过（存在 BLOCKER/MAJOR 或材料不一致）",
        "next_action": "按 QUALITY_GATE_DECISION.json / fence_gate.py / fence_profiles.py 输出修复缺陷、补齐证据与材料一致性，再重跑门禁；未通过前不提交人类验收，不伪造 pass。",
        "skills": ["$efe-delivery", "$efe-review"],
        "human_gate": False,
    },
    "independent_review_pending": {
        "order": 25,
        "label": "阶段 10/12：独立审核与视觉复审待完成",
        "next_action": "由独立审核者（非实现者、优先不同模型/底座）加载 $efe-review 按 8 条清单 + 视觉复审从零审核最新 head 与证据，写 verification/review/review-report.md 与缺陷单；有缺陷打回修复复审，零缺陷才提交人类验收。",
        "skills": ["$efe-review", "$efe-delivery"],
        "human_gate": False,
    },
    "rsi_learning_loop_pending": {
        "order": 26,
        "label": "阶段 11/12：RSI 学习循环与纠正固化待完成",
        "next_action": "加载 $efe-rsi：把缺陷/纠正登记 lessons-ledger.tsv，按 reflect/ruminate/meditate/correct 选最高可强制层固化（架构→类型/静态/CI→行为测试→文档/规则），证明检查在旧错误上变红；不另起重复台账；不自动升权。",
        "skills": ["$efe-rsi", "$efe-feedback"],
        "human_gate": False,
    },
    "awaiting_human_acceptance": {
        "order": 27,
        "label": "阶段 12/12：材料已齐，等待人类验收/合并/发布审批",
        "next_action": "向人类提交报告、门控 JSON、O01–O10、证据索引、已知缺口与模拟/未测/待人工清单；合并、发布、生产写入、凭据/TLS、真实外部对接、信任升级必须人类审批；PR open ≠ merged，不自动合并/发布/写生产。",
        "skills": ["$efe-delivery", "$efe-review", "$efe-rsi"],
        "human_gate": True,
    },
}

STAGE_IDS = tuple(STAGE_DEFS.keys())


class ActivationError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def _is_within(child: Path, parent: Path) -> bool:
    try:
        child.resolve(strict=False).relative_to(parent.resolve(strict=False))
        return True
    except ValueError:
        return False


def is_tool_repo_root(root: Path) -> bool:
    root_r = root.resolve(strict=False)
    tool_r = TOOL_ROOT.resolve(strict=False)
    return root_r == tool_r or _is_within(root_r, tool_r) or _is_within(tool_r, root_r)


def validate_root(value: Any, *, allow_tool_root: bool = False) -> Path:
    if not isinstance(value, (str, Path)) or not str(value).strip():
        raise ActivationError("E_ROOT", "--root 必须是非空目录路径")
    root = Path(value).resolve(strict=False)
    if not root.is_dir():
        raise ActivationError("E_ROOT", "--root 不是目录")
    if not allow_tool_root and is_tool_repo_root(root):
        raise ActivationError("E_ROOT", "目标项目与 EFE 工具仓必须分离，拒绝写入工具仓")
    return root


def normalize_rel(value: str, label: str = "路径") -> str:
    if not isinstance(value, str):
        raise ActivationError("E_PATH", "%s 必须是字符串" % label)
    s = value.strip().replace("\\", "/")
    if not s or s.startswith("/") or re.match(r"^[A-Za-z]:", s) or s.startswith("//"):
        raise ActivationError("E_PATH", "%s 必须是 --root 内的相对路径" % label)
    if "\x00" in s or "\n" in s or "\r" in s:
        raise ActivationError("E_PATH", "%s 含非法字符" % label)
    parts = [p for p in s.split("/") if p not in ("", ".")]
    if not parts or ".." in parts:
        raise ActivationError("E_PATH", "%s 不允许 .. 或空路径" % label)
    return "/".join(parts)


def _lstat(path: Path) -> Optional[os.stat_result]:
    try:
        return os.lstat(str(path))
    except OSError:
        return None


def _is_symlink_stat(st: Optional[os.stat_result]) -> bool:
    return st is not None and (st.st_mode & 0o170000) == 0o120000


def lstat_kind(root: Path, rel: str) -> str:
    try:
        rel_norm = normalize_rel(rel)
    except ActivationError:
        return "invalid"
    parts = rel_norm.split("/")
    current = root
    for index, part in enumerate(parts):
        current = current / part
        st = _lstat(current)
        if st is None:
            return "missing"
        if _is_symlink_stat(st):
            return "symlink"
        is_last = index == len(parts) - 1
        if is_last:
            if (st.st_mode & 0o170000) == 0o100000:
                return "file"
            if (st.st_mode & 0o040000) == 0o040000:
                return "dir"
            return "other"
        if (st.st_mode & 0o040000) != 0o040000:
            return "missing"
    return "missing"


def exists_file(root: Path, rel: str) -> bool:
    return lstat_kind(root, rel) == "file"


def exists_dir(root: Path, rel: str) -> bool:
    return lstat_kind(root, rel) == "dir"


def safe_target(root: Path, rel: str) -> Path:
    rel_norm = normalize_rel(rel)
    parts = rel_norm.split("/")
    current = root
    for index, part in enumerate(parts):
        current = current / part
        st = _lstat(current)
        if st is None:
            continue
        if _is_symlink_stat(st):
            raise ActivationError("E_PATH", "拒绝写入符号链接路径: %s" % rel_norm)
        if index < len(parts) - 1 and (st.st_mode & 0o040000) != 0o040000:
            raise ActivationError("E_PATH", "路径中间项不是目录: %s" % rel_norm)
        if index == len(parts) - 1 and (st.st_mode & 0o040000) == 0o040000:
            raise ActivationError("E_PATH", "目标是目录，拒绝写入: %s" % rel_norm)
    resolved = (root / rel_norm).resolve(strict=False)
    if not _is_within(resolved, root):
        raise ActivationError("E_PATH", "路径越出 --root: %s" % rel_norm)
    return root / rel_norm


def read_json_limited(root: Path, rel: str, max_bytes: int) -> Tuple[Optional[Any], str]:
    """Return (parsed JSON or None, status) reading only a regular file inside root."""
    kind = lstat_kind(root, rel)
    if kind == "missing":
        return None, "missing"
    if kind == "symlink":
        return None, "symlink"
    if kind != "file":
        return None, "invalid"
    path = root / rel
    st = _lstat(path)
    if st is None:
        return None, "missing"
    if st.st_size > max_bytes:
        return None, "too_large"
    try:
        raw = path.read_bytes()
    except OSError:
        return None, "unreadable"
    try:
        return json.loads(raw.decode("utf-8-sig")), "ok"
    except (UnicodeDecodeError, ValueError):
        return None, "invalid_json"


def _json_dict(root: Path, rel: str, max_bytes: int = MAX_JSON_SMALL) -> Tuple[Optional[Dict[str, Any]], str]:
    data, status = read_json_limited(root, rel, max_bytes)
    if isinstance(data, dict):
        return data, status
    if status == "ok":
        return None, "not_object"
    return None, status


def _atomic_write(root: Path, rel: str, text: str) -> None:
    target = safe_target(root, rel)
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(prefix=".efe-tmp-", dir=str(target.parent))
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(text.encode("utf-8"))
        os.replace(temp_name, str(target))
    except Exception:
        try:
            os.unlink(temp_name)
        except OSError:
            pass
        raise


def build_marker(now: Optional[str] = None) -> Dict[str, Any]:
    return {
        "schema_version": MARKER_SCHEMA_VERSION,
        "kind": MARKER_KIND,
        "active": True,
        "tool": "efe",
        "tool_version": TOOL_VERSION,
        "activated_at": now or datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "notes": "EFE active project marker; contains no credentials or business data. Set active=false to opt out of auto-continuation.",
    }


def _marker_status(root: Path) -> Dict[str, Any]:
    kind = lstat_kind(root, MARKER_RELPATH)
    if kind == "missing":
        return {"status": "missing", "active": False}
    if kind == "symlink":
        return {"status": "symlink", "active": False}
    if kind != "file":
        return {"status": "invalid", "active": False}
    data, read_status = _json_dict(root, MARKER_RELPATH, MAX_MARKER_BYTES)
    if data is None:
        if read_status == "too_large":
            return {"status": "invalid", "active": False}
        return {"status": "invalid", "active": False}
    if data.get("kind") == MARKER_KIND and data.get("schema_version") == MARKER_SCHEMA_VERSION and isinstance(data.get("active"), bool):
        return {"status": "active" if data.get("active") is True else "disabled", "active": data.get("active") is True}
    return {"status": "foreign", "active": False}


def detect_activation(root: Path) -> Dict[str, Any]:
    root = Path(root).resolve(strict=False)
    marker = _marker_status(root)
    signals: List[str] = []
    for rel in ARTIFACT_SIGNALS:
        kind = lstat_kind(root, rel)
        if rel == "efe-output":
            if kind == "dir":
                signals.append(rel)
        elif kind == "file":
            signals.append(rel)
    if marker["status"] == "disabled":
        return {
            "active": False,
            "source": "disabled",
            "signals": signals,
            "marker_status": marker["status"],
        }
    if marker["status"] == "active":
        return {
            "active": True,
            "source": "marker",
            "signals": [MARKER_RELPATH] + signals,
            "marker_status": marker["status"],
        }
    if signals:
        return {
            "active": True,
            "source": "artifacts",
            "signals": signals,
            "marker_status": marker["status"],
        }
    return {
        "active": False,
        "source": "none",
        "signals": [],
        "marker_status": marker["status"],
    }


def ensure_activation(root: Path, *, install_rules: bool = True, targets: Optional[List[str]] = None,
                      allow_tool_root: bool = False) -> Dict[str, Any]:
    """Create the activation marker if missing; never overwrite existing content."""
    result: Dict[str, Any] = {
        "status": "error",
        "marker_path": MARKER_RELPATH,
        "marker_status": "",
        "marker_written": False,
        "rules": None,
        "conflicts": [],
        "warnings": [],
    }
    try:
        root = validate_root(root, allow_tool_root=allow_tool_root)
    except ActivationError as exc:
        result["status"] = "skipped" if allow_tool_root and exc.code == "E_ROOT" and not Path(str(root)).is_dir() else "error"
        result["warnings"].append(exc.message)
        return result
    if allow_tool_root and is_tool_repo_root(root):
        result["status"] = "skipped"
        result["warnings"].append("目标为 EFE 工具仓，跳过激活标记与规则写入")
        return result

    marker_state = _marker_status(root)
    if marker_state["status"] == "active":
        result["status"] = "unchanged"
        result["marker_status"] = "active"
    elif marker_state["status"] == "disabled":
        result["status"] = "disabled"
        result["marker_status"] = "disabled"
        result["warnings"].append("激活标记 active=false（用户已停用自动接续），保持不变；不写入常驻规则；如需完全停用非 Capy 规则请删除受管规则/标记块")
        return result
    elif marker_state["status"] == "missing":
        try:
            _atomic_write(root, MARKER_RELPATH, json.dumps(build_marker(), ensure_ascii=False, indent=2) + "\n")
            result["status"] = "created"
            result["marker_status"] = "active"
            result["marker_written"] = True
        except (ActivationError, OSError) as exc:
            result["status"] = "conflict"
            result["marker_status"] = marker_state["status"]
            result["conflicts"].append("无法写入激活标记: %s" % (exc.message if isinstance(exc, ActivationError) else type(exc).__name__))
            return result
    else:
        result["status"] = "conflict"
        result["marker_status"] = marker_state["status"]
        result["conflicts"].append("efe-output/efe-active.json 已存在但不是有效 EFE 标记（%s），拒绝覆盖" % marker_state["status"])
        return result

    if install_rules:
        rules = install_rules_files(root, targets=targets)
        result["rules"] = rules
        if rules.get("status") == "conflict":
            result["conflicts"].extend(rules.get("conflicts") or [])
            if result["status"] in ("created", "unchanged"):
                result["status"] = "rules_conflict"
        elif rules.get("status") == "error":
            result["warnings"].extend(rules.get("warnings") or [])
    return result


def _rule_frontmatter(target: str) -> str:
    if target == "cursor":
        return (
            "---\n"
            "description: EFE active project continuation guard (Engineering Fence)\n"
            "globs:\n"
            "  - \"**/*\"\n"
            "alwaysApply: true\n"
            "---\n"
        )
    return (
        "---\n"
        "description: EFE active project continuation guard (Engineering Fence)\n"
        "alwaysApply: true\n"
        "---\n"
    )


def _managed_rule_content(target: str) -> str:
    return _rule_frontmatter(target) + "\n" + GUARD_START + "\n" + GUARD_BODY + GUARD_END + "\n"


def _block_content(newline: str = "\n") -> str:
    return GUARD_START + newline + GUARD_BODY.replace("\n", newline) + GUARD_END


def _replace_managed_span(text: str, body: str, rel: str) -> Tuple[str, str]:
    """Replace content between GUARD_START/GUARD_END; return (new_text, status)."""
    start = text.find(GUARD_START)
    end = text.find(GUARD_END)
    if start < 0 and end < 0:
        return text, "no_markers"
    if start < 0 or end < 0 or end < start:
        raise ActivationError("E_CONFLICT", "%s 只有不完整的 efe-guard 标记，拒绝覆盖" % rel)
    newline = "\r\n" if "\r\n" in text else "\n"
    replacement = GUARD_START + newline + body.replace("\n", newline) + GUARD_END
    updated = text[:start] + replacement + text[end + len(GUARD_END):]
    if updated == text:
        return text, "unchanged"
    return updated, "updated"


def _plan_marked_file(root: Path, rel: str, create_content: str, append_block: bool = True) -> Dict[str, Any]:
    kind = lstat_kind(root, rel)
    if kind == "symlink":
        raise ActivationError("E_CONFLICT", "%s 是符号链接，拒绝写入" % rel)
    if kind == "missing":
        return {"rel": rel, "action": "create", "content": create_content, "status": "planned"}
    if kind != "file":
        raise ActivationError("E_CONFLICT", "%s 不是普通文件，拒绝覆盖" % rel)
    try:
        text = (root / rel).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise ActivationError("E_CONFLICT", "%s 无法读取为 UTF-8 文本，拒绝覆盖" % rel) from exc
    start = text.find(GUARD_START)
    end = text.find(GUARD_END)
    if start >= 0 or end >= 0:
        updated, status = _replace_managed_span(text, GUARD_BODY, rel)
        return {"rel": rel, "action": status, "content": updated, "status": "planned"}
    if not append_block:
        raise ActivationError("E_CONFLICT", "%s 已存在但无 efe-guard 标记，拒绝覆盖" % rel)
    newline = "\r\n" if "\r\n" in text else "\n"
    block = _block_content(newline)
    prefix = text
    if prefix and not prefix.endswith(("\n", "\r")):
        prefix += newline
    if prefix and not prefix.endswith(newline * 2):
        prefix += newline
    updated = prefix + block + newline
    return {"rel": rel, "action": "append", "content": updated, "status": "planned"}


def _plan_import_claude(root: Path) -> Dict[str, Any]:
    rel = CLAUDE_REL
    kind = lstat_kind(root, rel)
    if kind == "symlink":
        raise ActivationError("E_CONFLICT", "%s 是符号链接，拒绝写入" % rel)
    if kind == "missing":
        content = "# CLAUDE.md\n\n" + IMPORT_MARKER + "\n@AGENTS.md\n"
        return {"rel": rel, "action": "create", "content": content, "status": "planned"}
    if kind != "file":
        raise ActivationError("E_CONFLICT", "%s 不是普通文件，拒绝覆盖" % rel)
    try:
        text = (root / rel).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise ActivationError("E_CONFLICT", "%s 无法读取为 UTF-8 文本，拒绝覆盖" % rel) from exc
    if IMPORT_MARKER in text:
        return {"rel": rel, "action": "unchanged", "content": text, "status": "planned"}
    if GUARD_START in text or GUARD_END in text:
        updated, status = _replace_managed_span(text, GUARD_BODY, rel)
        return {"rel": rel, "action": status, "content": updated, "status": "planned"}
    newline = "\r\n" if "\r\n" in text else "\n"
    block = _block_content(newline)
    prefix = text
    if prefix and not prefix.endswith(("\n", "\r")):
        prefix += newline
    if prefix and not prefix.endswith(newline * 2):
        prefix += newline
    updated = prefix + block + newline
    return {"rel": rel, "action": "append", "content": updated, "status": "planned"}


def _expand_targets(targets: Optional[List[str]]) -> List[str]:
    if not targets:
        return ["capy", "cursor", "agents", "claude"]
    expanded: List[str] = []
    for item in targets:
        token = item.strip().lower()
        if not token:
            continue
        if token == "all":
            for name in ("capy", "cursor", "agents", "claude"):
                if name not in expanded:
                    expanded.append(name)
        elif token in ("capy", "cursor", "agents", "claude"):
            if token not in expanded:
                expanded.append(token)
        else:
            raise ActivationError("E_TARGETS", "未知 target: %s（可用 all/capy/cursor/agents/claude）" % item)
    if not expanded:
        raise ActivationError("E_TARGETS", "--targets 不能为空")
    return expanded


def install_rules_files(root: Path, *, targets: Optional[List[str]] = None) -> Dict[str, Any]:
    """Plan all rule writes; write only when no conflict (idempotent, preserves user content)."""
    result: Dict[str, Any] = {"status": "ok", "files": [], "conflicts": [], "warnings": [], "targets": []}
    try:
        root = validate_root(root)
        target_list = _expand_targets(targets)
        result["targets"] = target_list
        agents_kind = lstat_kind(root, AGENTS_REL)
        claude_kind = lstat_kind(root, CLAUDE_REL)
        agents_text = ""
        if agents_kind == "file":
            try:
                agents_text = (root / AGENTS_REL).read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError):
                agents_text = ""
        claude_text = ""
        if claude_kind == "file":
            try:
                claude_text = (root / CLAUDE_REL).read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError):
                claude_text = ""
        agents_has_block = GUARD_START in agents_text and GUARD_END in agents_text
        claude_has_import = IMPORT_MARKER in claude_text

        plans: List[Dict[str, Any]] = []
        skipped: List[str] = []
        want_agents = "agents" in target_list
        want_claude = "claude" in target_list
        explicit_agents = targets is not None and any(t.strip().lower() == "agents" for t in targets)
        explicit_claude = targets is not None and any(t.strip().lower() == "claude" for t in targets)

        if "capy" in target_list:
            plans.append(_plan_marked_file(root, CAPY_RULE_REL, _managed_rule_content("capy"), append_block=False))
        if "cursor" in target_list:
            plans.append(_plan_marked_file(root, CURSOR_RULE_REL, _managed_rule_content("cursor"), append_block=False))

        if want_agents:
            if not explicit_agents and agents_kind == "missing" and claude_kind == "file":
                skipped.append("AGENTS.md（已有 CLAUDE.md 时默认不新建 AGENTS.md，避免遮蔽 Capy 对 CLAUDE.md 的读取）")
            else:
                plans.append(_plan_marked_file(root, AGENTS_REL, _block_content() + "\n"))

        agents_will_have_block = agents_has_block or any(p["rel"] == AGENTS_REL and p["action"] != "unchanged" for p in plans)
        if want_claude:
            if claude_kind == "missing":
                if agents_will_have_block or agents_kind == "file" and agents_has_block:
                    plans.append(_plan_import_claude(root))
                else:
                    plans.append(_plan_marked_file(root, CLAUDE_REL, _block_content() + "\n"))
            elif claude_has_import:
                if agents_will_have_block:
                    plans.append({"rel": CLAUDE_REL, "action": "unchanged", "content": claude_text, "status": "planned"})
                else:
                    raise ActivationError("E_CONFLICT", "CLAUDE.md 含 efe-guard 导入标记，但 AGENTS.md 未包含 EFE 规则块；请显式安装 agents target 或手动修复")
            else:
                plans.append(_plan_marked_file(root, CLAUDE_REL, _block_content() + "\n"))

        # Resolve duplicates by rel (e.g. claude plan when both branches) - keep last deterministic
        dedup: Dict[str, Dict[str, Any]] = {}
        for plan in plans:
            dedup[plan["rel"]] = plan
        plans = [dedup[k] for k in sorted(dedup.keys())]

        files_report: List[Dict[str, Any]] = []
        for plan in plans:
            rel = plan["rel"]
            kind = lstat_kind(root, rel)
            if plan["action"] in ("unchanged", "no_markers"):
                status = "unchanged"
                files_report.append({"path": rel, "status": status})
                continue
            if plan["action"] == "create" and kind != "missing":
                raise ActivationError("E_CONFLICT", "%s 已存在，拒绝覆盖" % rel)
            if kind == "symlink":
                raise ActivationError("E_CONFLICT", "%s 是符号链接，拒绝写入" % rel)
            files_report.append({"path": rel, "status": "updated" if kind == "file" else "created", "action": plan["action"]})

        for plan in plans:
            rel = plan["rel"]
            kind = lstat_kind(root, rel)
            if plan["action"] == "unchanged":
                continue
            if kind == "file":
                current = (root / rel).read_text(encoding="utf-8")
                if current == plan["content"]:
                    continue
            _atomic_write(root, rel, plan["content"])
        result["files"] = files_report
        result["skipped"] = skipped
        if skipped:
            result["warnings"].extend(skipped)
        return result
    except ActivationError as exc:
        if exc.code == "E_TARGETS":
            result["status"] = "error"
            result["warnings"].append(exc.message)
        else:
            result["status"] = "conflict"
            result["conflicts"].append(exc.message)
        return result
    except OSError as exc:
        result["status"] = "error"
        result["warnings"].append("规则写入失败: %s" % type(exc).__name__)
        return result


def _safe_rel_from_manifest(value: Any) -> Optional[str]:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        return normalize_rel(value)
    except ActivationError:
        return None


def read_manifest(root: Path) -> Dict[str, Any]:
    result: Dict[str, Any] = {
        "path": "",
        "exists": False,
        "valid": False,
        "profiles": [],
        "profile_roots": {},
        "decision": "",
    }
    for rel in ("fence-profiles.json", "efe-output/fence-profiles.json"):
        kind = lstat_kind(root, rel)
        if kind == "missing":
            continue
        result["path"] = rel
        result["exists"] = True
        if kind != "file":
            return result
        data, status = _json_dict(root, rel, MAX_JSON_SMALL)
        if data is None:
            return result
        profiles_raw = data.get("profiles")
        profiles = []
        if isinstance(profiles_raw, list):
            for item in profiles_raw:
                if isinstance(item, str) and item in PROFILE_ORDER and item not in profiles:
                    profiles.append(item)
        roots_raw = data.get("profile_roots")
        roots: Dict[str, str] = {}
        if isinstance(roots_raw, dict):
            for key, value in roots_raw.items():
                if isinstance(key, str) and key in PROFILE_ORDER:
                    rel_value = _safe_rel_from_manifest(value)
                    if rel_value:
                        roots[key] = rel_value
        decision = _safe_rel_from_manifest(data.get("decision")) or ""
        result.update({"valid": True, "profiles": profiles, "profile_roots": roots, "decision": decision})
        return result
    return result


def _profile_root(manifest: Dict[str, Any], profile: str) -> str:
    roots = manifest.get("profile_roots") or {}
    value = roots.get(profile)
    return value if isinstance(value, str) and value else "."


def _join_rel(base: str, rel: str) -> str:
    if base in ("", "."):
        return rel
    return base + "/" + rel


def compute_missing_evidence(root: Path, manifest: Dict[str, Any]) -> List[str]:
    profiles = manifest.get("profiles") or []
    missing: List[str] = []
    for profile in PROFILE_ORDER:
        if profile not in profiles:
            continue
        base = _profile_root(manifest, profile)
        if profile == "ui_compare":
            rel = _join_rel(base, "ui-compare/manifest.json")
            if not exists_file(root, rel):
                missing.append("ui_compare: %s" % rel)
        elif profile == "flow_verify":
            plan = _join_rel(base, "flow-verification/plan.json")
            results = _join_rel(base, "flow-verification/results.json")
            combined = _join_rel(base, "flow-verification/flow-evidence.json")
            if not ((exists_file(root, plan) and exists_file(root, results)) or exists_file(root, combined)):
                missing.append("flow_verify: %s + %s 或 %s" % (plan, results, combined))
        elif profile == "performance":
            plan = _join_rel(base, "performance/plan.json")
            result = _join_rel(base, "performance/result.json")
            if not (exists_file(root, plan) and exists_file(root, result)):
                missing.append("performance: %s + %s" % (plan, result))
        elif profile == "api_latency":
            inventory = _join_rel(base, "api-inventory.csv")
            samples = _join_rel(base, "api-samples.csv")
            if not (exists_file(root, inventory) and exists_file(root, samples)):
                missing.append("api_latency: %s + %s" % (inventory, samples))
    return missing


def has_verify_skill(root: Path) -> bool:
    for base in (".agents/skills", ".claude/skills", ".cursor/skills", "skills"):
        if not exists_dir(root, base):
            continue
        base_path = root / base
        try:
            entries = sorted(base_path.iterdir(), key=lambda p: p.name)[:200]
        except OSError:
            continue
        for entry in entries:
            if not entry.name.startswith("verify-"):
                continue
            st = _lstat(entry)
            if st is None or _is_symlink_stat(st) or (st.st_mode & 0o040000) != 0o040000:
                continue
            if exists_file(root, base + "/" + entry.name + "/SKILL.md"):
                return True
    return False


def has_feature_map(root: Path) -> bool:
    if exists_file(root, "features/README.md") or exists_file(root, "feature-map.tsv"):
        return True
    if exists_dir(root, "features"):
        try:
            entries = sorted((root / "features").iterdir(), key=lambda p: p.name)[:200]
        except OSError:
            return False
        for entry in entries:
            st = _lstat(entry)
            if st is None or _is_symlink_stat(st) or (st.st_mode & 0o170000) != 0o100000:
                continue
            if entry.suffix.lower() == ".md":
                return True
    return False


def _bounded_find(root: Path, base_rel: str, filename: str) -> Optional[str]:
    if not exists_dir(root, base_rel):
        return None
    found: List[Tuple[int, str]] = []
    visited = 0

    def walk(current: Path, rel_dir: str, depth: int) -> None:
        nonlocal visited
        if depth > MAX_SCAN_DEPTH or visited >= MAX_SCAN_ENTRIES:
            return
        try:
            entries = sorted(current.iterdir(), key=lambda p: p.name)
        except OSError:
            return
        for entry in entries:
            if visited >= MAX_SCAN_ENTRIES:
                return
            visited += 1
            st = _lstat(entry)
            if st is None or _is_symlink_stat(st):
                continue
            rel_child = (rel_dir + "/" + entry.name) if rel_dir else entry.name
            if (st.st_mode & 0o170000) == 0o100000:
                if entry.name == filename:
                    found.append((depth, rel_child))
            elif (st.st_mode & 0o040000) == 0o040000 and depth < MAX_SCAN_DEPTH:
                walk(entry, rel_child, depth + 1)

    walk(root / base_rel, base_rel, 1)
    if not found:
        return None
    found.sort()
    return found[0][1]


def has_review_report(root: Path) -> bool:
    return any(exists_file(root, rel) for rel in (
        "verification/review/review-report.md",
        "reports/review-report.md",
        "verification/review/review.md",
    ))


def lessons_ledger_exists(root: Path) -> bool:
    return exists_file(root, "lessons-ledger.tsv") or exists_file(root, "verification/lessons-ledger.tsv")


def read_quality_gate(root: Path, manifest: Dict[str, Any]) -> Dict[str, Any]:
    decision_rel = ""
    decision_rel = _safe_rel_from_manifest(manifest.get("decision")) or ""
    if decision_rel and not exists_file(root, decision_rel):
        decision_rel = ""
    if not decision_rel and exists_file(root, "QUALITY_GATE_DECISION.json"):
        decision_rel = "QUALITY_GATE_DECISION.json"
    if not decision_rel:
        decision_rel = _bounded_find(root, "verification", "QUALITY_GATE_DECISION.json") or ""
    report_rel = ""
    if decision_rel:
        sibling = decision_rel.rsplit("/", 1)[0] + "/QUALITY_GATE_REPORT.md" if "/" in decision_rel else "QUALITY_GATE_REPORT.md"
        if exists_file(root, sibling):
            report_rel = sibling
    if not report_rel and exists_file(root, "QUALITY_GATE_REPORT.md"):
        report_rel = "QUALITY_GATE_REPORT.md"
    if not report_rel:
        report_rel = _bounded_find(root, "verification", "QUALITY_GATE_REPORT.md") or ""
    result: Dict[str, Any] = {
        "decision_path": decision_rel,
        "decision_exists": bool(decision_rel),
        "decision_valid": False,
        "pass": False,
        "blockers": 0,
        "majors": 0,
        "report_path": report_rel,
        "report_exists": bool(report_rel),
    }
    if decision_rel:
        data, status = _json_dict(root, decision_rel, MAX_JSON_SMALL)
        if data is not None:
            result["decision_valid"] = True
            result["pass"] = data.get("pass") is True
            for key, out_key in (("blocker_count", "blockers"), ("major_count", "majors")):
                value = data.get(key)
                if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
                    result[out_key] = value
    return result


def read_delivery(root: Path, manifest: Dict[str, Any]) -> Dict[str, Any]:
    base = _profile_root(manifest, "delivery")
    candidates = [_join_rel(base, "delivery-outputs.json")]
    if "delivery-outputs.json" not in candidates:
        candidates.append("delivery-outputs.json")
    rel = ""
    for candidate in candidates:
        if exists_file(root, candidate):
            rel = candidate
            break
    result: Dict[str, Any] = {
        "path": rel,
        "exists": bool(rel),
        "valid": False,
        "report_stage": "",
        "review_status": "",
        "statuses": {},
        "o10_status": "",
        "o10_merge_status": "",
        "o10_no_upstream_change": False,
        "complete": False,
    }
    if not rel:
        return result
    data, status = _json_dict(root, rel, MAX_JSON_LARGE)
    if data is None:
        return result
    result["valid"] = True
    result["report_stage"] = data.get("report_stage") if isinstance(data.get("report_stage"), str) else ""
    result["review_status"] = data.get("review_status") if isinstance(data.get("review_status"), str) else ""
    outputs = data.get("outputs")
    statuses: Dict[str, str] = {}
    o10_patch: Dict[str, Any] = {}
    if isinstance(outputs, list):
        for item in outputs[:20]:
            if not isinstance(item, dict):
                continue
            oid = item.get("id")
            st = item.get("status")
            if isinstance(oid, str) and isinstance(st, str):
                statuses[oid] = st
                if oid == "O10" and isinstance(item.get("details"), dict):
                    patch = item["details"].get("patch")
                    if isinstance(patch, dict):
                        o10_patch = patch
    result["statuses"] = statuses
    result["o10_status"] = statuses.get("O10", "")
    result["o10_merge_status"] = o10_patch.get("merge_status") if isinstance(o10_patch.get("merge_status"), str) else ""
    result["o10_no_upstream_change"] = o10_patch.get("no_upstream_change") is True
    result["complete"] = (
        result["report_stage"] == "acceptance"
        and result["review_status"] == "approved"
        and all(oid in statuses for oid in O_IDS)
        and all(statuses.get(oid) in ("pass", "not_applicable") for oid in O_IDS)
    )
    return result


def read_feedback(root: Path) -> Dict[str, Any]:
    result: Dict[str, Any] = {
        "rejected": exists_file(root, "efe-output/feedback/rejected.json"),
        "feedback": exists_file(root, "efe-output/feedback/feedback.json"),
        "status": "",
        "pr_submitted": False,
        "merge_status": "",
        "no_upstream_change": False,
    }
    if result["feedback"]:
        data, _ = _json_dict(root, "efe-output/feedback/feedback.json", MAX_JSON_SMALL)
        if isinstance(data, dict):
            result["status"] = data.get("status") if isinstance(data.get("status"), str) else ""
            result["no_upstream_change"] = data.get("no_upstream_change") is True
            submission = data.get("submission")
            if isinstance(submission, dict):
                result["pr_submitted"] = submission.get("pr_submitted") is True
                result["merge_status"] = submission.get("merge_status") if isinstance(submission.get("merge_status"), str) else ""
    return result


def inspect_worker_reports(root: Path, swarm: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    present = 0
    total = 0
    report_paths: List[str] = []
    if isinstance(swarm, dict) and isinstance(swarm.get("workers"), list):
        for worker in swarm["workers"]:
            if not isinstance(worker, dict):
                continue
            rel = worker.get("report_path")
            if isinstance(rel, str):
                try:
                    rel_norm = normalize_rel(rel)
                except ActivationError:
                    continue
                total += 1
                report_paths.append(rel_norm)
                if exists_file(root, rel_norm):
                    present += 1
    if total == 0 and exists_dir(root, "workers"):
        try:
            entries = sorted((root / "workers").iterdir(), key=lambda p: p.name)[:200]
        except OSError:
            entries = []
        for entry in entries:
            st = _lstat(entry)
            if st is None or _is_symlink_stat(st) or (st.st_mode & 0o040000) != 0o040000:
                continue
            rel = "workers/" + entry.name + "/report.md"
            total += 1
            if exists_file(root, rel):
                present += 1
    return {
        "present": present,
        "total": total,
        "all_present": total > 0 and present >= total,
    }


def detect_stage(root: Path) -> Dict[str, Any]:
    root = Path(root).resolve(strict=False)
    activation = detect_activation(root)
    base: Dict[str, Any] = {
        "active": activation["active"],
        "activation": activation,
        "stage": "inactive",
        "stage_label": STAGE_DEFS["inactive"]["label"],
        "stage_order": STAGE_DEFS["inactive"]["order"],
        "next_action": "",
        "skills": [],
        "human_gate": False,
        "notes": [],
        "missing_evidence": [],
        "profiles": [],
        "preflight_status": "",
        "manifest_path": "",
        "delivery_path": "",
        "quality_gate_decision": "",
        "quality_gate_report": "",
        "review_report": False,
        "lessons_ledger": False,
    }
    if not activation["active"]:
        return base

    notes: List[str] = []
    preflight_exists = exists_file(root, "efe-output/preflight.json")
    preflight_status = ""
    if preflight_exists:
        data, _ = _json_dict(root, "efe-output/preflight.json", MAX_JSON_SMALL)
        if isinstance(data, dict) and isinstance(data.get("status"), str):
            preflight_status = data["status"]
        else:
            preflight_status = "invalid"
    base["preflight_status"] = preflight_status
    if preflight_status == "blocked":
        notes.append("preflight=blocked：缺失必需/按栈需要工具，记 BLOCKED_TOOL/降级，不把工具缺失当业务失败，不伪造 PASS。")
    elif preflight_status == "degraded":
        notes.append("preflight=degraded：部分可选/平台工具缺失，按需安装或替代，继续离线步骤。")
    elif preflight_status == "invalid":
        notes.append("preflight.json 无法解析，请重跑 tools/efe_preflight.py。")
    elif not preflight_exists:
        notes.append("未见 efe-output/preflight.json。")

    def finish(stage_id: str, *, extra_notes: Optional[List[str]] = None,
               missing: Optional[List[str]] = None, human_gate: Optional[bool] = None) -> Dict[str, Any]:
        meta = STAGE_DEFS[stage_id]
        res = dict(base)
        res["stage"] = stage_id
        res["stage_label"] = meta["label"]
        res["stage_order"] = meta["order"]
        res["next_action"] = meta["next_action"]
        res["skills"] = list(meta["skills"])
        res["human_gate"] = bool(meta["human_gate"]) if human_gate is None else bool(human_gate)
        res["notes"] = notes + (extra_notes or [])
        res["missing_evidence"] = missing or []
        return res

    sol_exists = exists_file(root, "efe-output/solution-review.json")
    sol: Optional[Dict[str, Any]] = None
    if sol_exists:
        sol, _ = _json_dict(root, "efe-output/solution-review.json", MAX_JSON_SMALL)
    if not sol_exists:
        if not preflight_exists:
            return finish("preflight_pending")
        if preflight_status == "blocked":
            return finish("preflight_blocked")
        has_solution = (
            exists_file(root, "technical-solution.md")
            or exists_file(root, "technical-solution.txt")
            or exists_dir(root, "solution")
        )
        has_draft = exists_file(root, "efe-output/technical-solution.draft.md") or exists_file(root, "technical-solution.draft.md")
        has_req = any(exists_file(root, rel) for rel in (
            "requirements.md", "requirements.txt", "business-flows.md", "business_flows.md",
            "environment.md", "environment.txt", "efe-input.json",
        ))
        if has_solution or has_draft:
            return finish("solution_review_pending")
        if has_req:
            return finish("solution_draft_pending")
        return finish("solution_input_missing")
    if not isinstance(sol, dict):
        return finish("solution_review_pending", extra_notes=["solution-review.json 无法解析，请重跑 tools/efe_solution_review.py。"])
    gate = sol.get("gate_status") if isinstance(sol.get("gate_status"), str) else ""
    approved = sol.get("human_approved") is True
    can_proceed = sol.get("can_proceed_to_plan") is True
    stale = sol.get("approval_stale") is True
    if stale and not approved:
        return finish("awaiting_solution_approval", extra_notes=["审批已过期（solution_sha256 与当前方案不一致），需重新确认 human_approved=true。"])
    if gate == "fail":
        return finish("solution_review_failed")
    if gate == "missing":
        return finish("solution_input_missing")
    if gate == "pending_human" or (gate == "pass" and not approved):
        return finish("awaiting_solution_approval")
    if not (gate == "pass" and approved and can_proceed):
        if gate != "pass":
            return finish("solution_review_failed")
        return finish("awaiting_solution_approval")

    plan_exists = exists_file(root, "efe-output/worker-plan.json")
    if not plan_exists:
        return finish("worker_plan_pending")
    plan, _ = _json_dict(root, "efe-output/worker-plan.json", MAX_JSON_SMALL)
    plan_status = plan.get("status") if isinstance(plan, dict) and isinstance(plan.get("status"), str) else ""
    plan_gate_ok = isinstance(plan, dict) and plan.get("solution_gate_satisfied") is True
    if plan_status != "ready" or not plan_gate_ok:
        return finish("worker_plan_needs_input")

    manifest = read_manifest(root)
    base["profiles"] = list(manifest.get("profiles") or [])
    base["manifest_path"] = manifest.get("path", "")
    if manifest.get("exists") and not manifest.get("valid"):
        notes.append("fence-profiles.json 无法解析，请校验 manifest。")

    swarm_exists = exists_file(root, "efe-output/swarm-dispatch.json")
    swarm: Optional[Dict[str, Any]] = None
    if swarm_exists:
        swarm, _ = _json_dict(root, "efe-output/swarm-dispatch.json", MAX_JSON_LARGE)
    swarm_status = swarm.get("status") if isinstance(swarm, dict) and isinstance(swarm.get("status"), str) else ""
    reports = inspect_worker_reports(root, swarm if isinstance(swarm, dict) else None)
    verify_skill = has_verify_skill(root)
    feature_map = has_feature_map(root)
    integration_report = exists_file(root, "verification/integration/report.md")
    review_report = has_review_report(root)
    dev_started = reports["present"] > 0 or integration_report or review_report or verify_skill or feature_map

    if not swarm_exists and not dev_started:
        return finish("swarm_dispatch_pending")
    if swarm_exists:
        if not isinstance(swarm, dict):
            return finish("swarm_blocked", extra_notes=["swarm-dispatch.json 无法解析，请重跑 tools/efe_swarm.py。"])
        if swarm_status == "pending_human":
            return finish("awaiting_swarm_approval")
        if swarm_status != "ready":
            return finish("swarm_blocked")
        if not dev_started:
            return finish("awaiting_dispatch_confirmation")
        if reports["total"] > 0 and not reports["all_present"]:
            return finish("parallel_development")
        if not integration_report:
            return finish("parallel_convergence")

    delivery = read_delivery(root, manifest)
    base["delivery_path"] = delivery.get("path", "")
    delivery_complete = bool(delivery.get("complete"))
    if not delivery_complete:
        if not (verify_skill and feature_map):
            missing_setup: List[str] = []
            if not verify_skill:
                missing_setup.append("项目验证 skill（verify-<app>/SKILL.md）")
            if not feature_map:
                missing_setup.append("行为级 feature map（features/ 或 feature-map.tsv）")
            return finish("verification_setup", missing=missing_setup)
        missing_evidence = compute_missing_evidence(root, manifest)
        if missing_evidence:
            return finish("verification_evidence_pending", missing=missing_evidence)
        if not delivery.get("exists"):
            return finish("delivery_outputs_pending")
        if not delivery.get("valid"):
            return finish("delivery_outputs_incomplete", extra_notes=["delivery-outputs.json 无法解析，请按 O01–O10 模板修复。"])
        statuses = delivery.get("statuses") or {}
        other_incomplete = [oid for oid in O_IDS if oid != "O10" and statuses.get(oid) not in ("pass", "not_applicable")]
        o10_status = delivery.get("o10_status", "")
        if not other_incomplete and o10_status not in ("pass", "not_applicable"):
            fb = read_feedback(root)
            if fb["rejected"]:
                return finish("feedback_blocked", extra_notes=["efe-output/feedback/rejected.json 存在：脱敏/越界/字段校验未通过，未生成可提交内容。"])
            if fb["feedback"] and fb["status"] in ("sanitized_pending_human", "dry_run"):
                return finish("awaiting_feedback_authorization")
            if fb["feedback"] and fb["status"] == "submission_blocked":
                return finish("feedback_blocked")
            if fb["feedback"] and fb["status"] == "pr_opened":
                return finish("delivery_outputs_incomplete", extra_notes=["上游 PR 已提交但 O10 未回填/未通过：用 feedback.json 的 o10_patch 回填 delivery-outputs.json 再重跑 delivery profile；PR open ≠ merged，合并/发布仍需人类审批。"])
            if fb["feedback"] and fb["status"] == "no_upstream_change":
                return finish("delivery_outputs_incomplete", extra_notes=["已声明 no_upstream_change，但 delivery-outputs.json 的 O10 仍非 pass/not_applicable：按 O10 模板更新并重跑 delivery profile。"])
            return finish("upstream_feedback_pending")
        return finish("delivery_outputs_incomplete")

    qg = read_quality_gate(root, manifest)
    base["quality_gate_decision"] = qg.get("decision_path", "")
    base["quality_gate_report"] = qg.get("report_path", "")
    if not qg.get("decision_exists"):
        return finish("quality_gate_pending")
    if not qg.get("decision_valid"):
        return finish("quality_gate_pending", extra_notes=["QUALITY_GATE_DECISION.json 无法解析，请重新生成并重跑门禁。"])
    if qg.get("pass") is not True or qg.get("blockers", 0) > 0 or qg.get("majors", 0) > 0:
        return finish("quality_gate_failed")
    if not qg.get("report_exists"):
        return finish("quality_gate_pending", extra_notes=["缺少 QUALITY_GATE_REPORT.md：需完成 D1–D15 自检、三路审查与 8 条清单/视觉复审。"])
    base["review_report"] = review_report
    if not review_report:
        return finish("independent_review_pending")
    base["lessons_ledger"] = lessons_ledger_exists(root)
    if not base["lessons_ledger"]:
        return finish("rsi_learning_loop_pending")
    extra: List[str] = []
    if not (verify_skill and feature_map):
        extra.append("提示：未见项目验证 skill/feature map（如项目需要可按 $efe-verify 补齐）。")
    if delivery.get("o10_status") == "pass" and delivery.get("o10_merge_status") == "open":
        extra.append("O10 PR 已开（open ≠ merged）；合并/发布仍需人类审批。")
    return finish("awaiting_human_acceptance", extra_notes=extra)


def stage_status_payload(root: Path) -> Dict[str, Any]:
    activation = detect_activation(root)
    stage = detect_stage(root)
    marker = _marker_status(root)
    return {
        "activation": activation,
        "stage": stage,
        "marker": {
            "path": MARKER_RELPATH,
            "status": marker["status"],
        },
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="efe_activate.py",
        description="EFE activation marker, portable rules installer (Capy/Cursor/AGENTS.md/CLAUDE.md) and lifecycle stage detector. Offline, idempotent, never overwrites user content.",
    )
    parser.add_argument("--root", default=".", help="target project root (default: .); must be separate from tool root")
    parser.add_argument("--status", action="store_true", help="read-only: report activation, current lifecycle stage and next action")
    parser.add_argument("--install-rules", action="store_true", help="install portable guard rules (default when not --status/--no-rules)")
    parser.add_argument("--no-rules", action="store_true", help="write only the activation marker; skip portable rule installation")
    parser.add_argument("--targets", default=None, help="comma-separated rule targets: all|capy,cursor,agents,claude (implies --install-rules)")
    parser.add_argument("--json", action="store_true", help="print machine-readable JSON")
    parser.add_argument("--version", action="version", version="%s %s" % (TOOL_NAME, TOOL_VERSION))
    return parser


def run(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    try:
        root = validate_root(args.root)
        targets: Optional[List[str]] = None
        if args.targets:
            targets = [t for t in args.targets.split(",") if t.strip()]
            _expand_targets(targets)
        if args.status:
            payload = stage_status_payload(root)
            payload.update({"schema_version": 1, "tool": TOOL_NAME, "version": TOOL_VERSION, "action": "status"})
            if args.json:
                print(json.dumps(payload, ensure_ascii=False, indent=2))
            else:
                st = payload["stage"]
                print("EFE 激活：%s（来源：%s）" % ("是" if payload["activation"]["active"] else "否", payload["activation"]["source"]))
                print("当前阶段：%s" % st["stage_label"])
                if st.get("next_action"):
                    print("下一步：%s" % st["next_action"])
                if st.get("skills"):
                    print("建议技能：%s" % ", ".join(st["skills"]))
                if st.get("human_gate"):
                    print("人工门禁：是（需人类确认/审批，不得绕过）")
                if st.get("missing_evidence"):
                    print("缺失证据：%s" % "；".join(st["missing_evidence"]))
                for note in st.get("notes") or []:
                    print("提醒：%s" % note)
            return 0
        install_rules = not args.no_rules
        if args.install_rules or args.targets:
            install_rules = True
        result = ensure_activation(root, install_rules=install_rules, targets=targets)
        payload = {
            "schema_version": 1,
            "tool": TOOL_NAME,
            "version": TOOL_VERSION,
            "action": "activate",
            "root": str(root),
            "activation": result,
            "status": result.get("status"),
            "marker_path": MARKER_RELPATH,
            "rules": result.get("rules"),
            "conflicts": result.get("conflicts") or [],
            "warnings": result.get("warnings") or [],
        }
        if result.get("status") in ("conflict", "rules_conflict", "error"):
            if args.json:
                print(json.dumps(payload, ensure_ascii=False, indent=2))
            else:
                for item in payload["conflicts"]:
                    print("[ERROR] %s" % item, file=sys.stderr)
                for item in payload["warnings"]:
                    print("[WARN] %s" % item, file=sys.stderr)
            return 2
        if args.json:
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            print("EFE 激活：%s；标记：%s（%s）" % (result.get("status"), MARKER_RELPATH, result.get("marker_status")))
            rules = result.get("rules")
            if isinstance(rules, dict) and rules.get("files"):
                for item in rules["files"]:
                    print("- %s：%s" % (item.get("path"), item.get("status")))
            for item in payload["warnings"]:
                print("[提醒] %s" % item)
            print("后续请求无需再次输入 $efe；可用 `python3 tools/efe_activate.py --root . --status --json` 查看当前阶段与下一步。")
        return 0
    except ActivationError as exc:
        if args.json:
            print(json.dumps({"schema_version": 1, "tool": TOOL_NAME, "version": TOOL_VERSION, "error": {"code": exc.code, "message": exc.message}}, ensure_ascii=False, indent=2))
        else:
            print("[ERROR] %s: %s" % (exc.code, exc.message), file=sys.stderr)
        return 2
    except OSError as exc:
        if args.json:
            print(json.dumps({"schema_version": 1, "tool": TOOL_NAME, "version": TOOL_VERSION, "error": {"code": "E_IO", "message": str(exc)}}, ensure_ascii=False, indent=2))
        else:
            print("[ERROR] %s" % exc, file=sys.stderr)
        return 2


def main() -> None:
    sys.exit(run())


if __name__ == "__main__":
    main()
