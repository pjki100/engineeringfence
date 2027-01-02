// EFE lifecycle stage detection + prompt routing (pure logic; no SDK import).
// Mirrors tools/efe_activate.py detection rules for parity; fail-open and read-only.
import * as fs from "node:fs";
import * as path from "node:path";

export const MARKER_RELPATH = "efe-output/efe-active.json";
export const MARKER_KIND = "efe-activation";
export const MARKER_SCHEMA_VERSION = 1;
export const MAX_MARKER_BYTES = 16 * 1024;
export const MAX_JSON_SMALL = 256 * 1024;
export const MAX_JSON_LARGE = 1024 * 1024;
export const MAX_SCAN_ENTRIES = 600;
export const MAX_SCAN_DEPTH = 4;
export const PROFILE_ORDER = [
  "backend", "pc", "miniapp", "performance",
  "api_latency", "delivery", "ui_compare", "flow_verify",
];
export const O_IDS = ["O01", "O02", "O03", "O04", "O05", "O06", "O07", "O08", "O09", "O10"];
export const ACTIVATION_SIGNALS = [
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
  "solution-approval.json"
];

export const STAGE_DEFS = {
  "inactive": {
    "order": 0,
    "label": "未激活（非 EFE 项目）",
    "next_action": "",
    "skills": [],
    "human_gate": false
  },
  "preflight_pending": {
    "order": 1,
    "label": "阶段 1/12：工具前置检查（preflight）待运行",
    "next_action": "运行 tools/efe_preflight.py --root . --out efe-output --json 生成 preflight.md/json；缺失工具记 BLOCKED_TOOL/降级，不是业务失败，继续可执行的离线步骤；如缺必需/按栈工具，加载 $efe-env-setup 先向用户说明并取得确认后安装复检，不静默安装。",
    "skills": [
      "$efe",
      "$efe-tools",
      "$efe-env-setup"
    ],
    "human_gate": false
  },
  "preflight_blocked": {
    "order": 2,
    "label": "阶段 1/12：工具前置检查缺失必需工具（BLOCKED_TOOL / 降级）",
    "next_action": "缺失必需/按栈需要工具见 efe-output/preflight.md；加载 $efe-env-setup 向用户说明缺失项/安装方式/影响范围并取得确认后安装并重新运行 preflight 复检，不静默安装或改全局环境；也可由人类决定替代或降级回退，继续可执行的离线步骤；不判 PASS/FAIL、不伪造通过。",
    "skills": [
      "$efe",
      "$efe-env-setup",
      "$efe-profiles"
    ],
    "human_gate": false
  },
  "solution_input_missing": {
    "order": 3,
    "label": "阶段 2/12：技术方案/需求输入缺失",
    "next_action": "请人类提供 technical-solution.md / solution/ 技术方案，或 requirements.md / business-flows.md / environment.md 让 $efe 起草 AI 草案；未通过 solution-review 且 human_approved=true 前不生成 worker-plan、不开始实现。",
    "skills": [
      "$efe",
      "$efe-delivery"
    ],
    "human_gate": true
  },
  "solution_draft_pending": {
    "order": 4,
    "label": "阶段 2/12：AI 技术方案草案与 solution-review 待生成",
    "next_action": "运行 tools/efe_solution_review.py --root . --out efe-output --json：只有需求时自动起草 technical-solution.draft.md（AI 草案，需人类审核）并输出 solution-review 结论；随后停在 human_approved 人工确认。",
    "skills": [
      "$efe",
      "$efe-delivery"
    ],
    "human_gate": false
  },
  "solution_review_pending": {
    "order": 5,
    "label": "阶段 2/12：技术方案审核（solution-review）待运行",
    "next_action": "运行 tools/efe_solution_review.py --root . --out efe-output --json 审核人类方案/草案；未通过门禁或未 human_approved=true 前不生成 worker-plan、不开始实现。",
    "skills": [
      "$efe",
      "$efe-delivery"
    ],
    "human_gate": false
  },
  "solution_review_failed": {
    "order": 6,
    "label": "阶段 2/12：技术方案门禁未通过（需修正）",
    "next_action": "按 solution-review findings/conflicts 补齐方案并消除冲突后重跑 tools/efe_solution_review.py；不重写人类方案、不跳过门禁、不开始实现。",
    "skills": [
      "$efe",
      "$efe-delivery"
    ],
    "human_gate": false
  },
  "awaiting_solution_approval": {
    "order": 7,
    "label": "阶段 2/12：等待人类确认技术方案（human_approved=true）",
    "next_action": "人类审核 technical-solution.md / efe-output/technical-solution.draft.md 与 solution-review.md；确认后写 efe-input.json 或 solution-approval.json 的 human_approved=true（建议含 approved_by 与 solution_sha256）或重跑 review 传 --human-approved，再重跑 review；确认前不生成 worker-plan、不开始实现。",
    "skills": [
      "$efe",
      "$efe-delivery"
    ],
    "human_gate": true
  },
  "worker_plan_pending": {
    "order": 8,
    "label": "阶段 3/12：worker-plan 待生成",
    "next_action": "运行 tools/efe_plan.py --root . --out efe-output --json 生成 worker-plan.md/json（lanes/所有权/波次/审批点）；默认不自动开线程/不消耗额度。",
    "skills": [
      "$efe",
      "$efe-swarm"
    ],
    "human_gate": false
  },
  "worker_plan_needs_input": {
    "order": 9,
    "label": "阶段 3/12：worker-plan 待补输入/待重新生成",
    "next_action": "按 worker-plan pending_inputs 补齐需求/业务流程/环境/方案审核/预检输入，重新运行 tools/efe_plan.py；状态 ready 前不派发、不开始实现。",
    "skills": [
      "$efe",
      "$efe-swarm"
    ],
    "human_gate": false
  },
  "swarm_dispatch_pending": {
    "order": 10,
    "label": "阶段 4/12：swarm 派发清单待生成（可选推荐）",
    "next_action": "运行 tools/efe_swarm.py --root . --out efe-output --harness auto --json 生成 swarm-dispatch.md/json 与 swarm-workers/<lane>.md；默认只产出清单/brief，不创建线程/不启动外部 agent；也可由人类确认后按 worker-plan 单 agent/人工串行开发（保留所有权与测试/审核分离）。",
    "skills": [
      "$efe-swarm",
      "$efe-playbooks"
    ],
    "human_gate": false
  },
  "swarm_blocked": {
    "order": 11,
    "label": "阶段 4/12：swarm 派发被阻塞（门禁/计划/结构不一致）",
    "next_action": "按 swarm-dispatch blockers 修复：确认 solution-review pass + human_approved=true、worker-plan ready、无过期/不一致；不生成 worker brief、不派发。",
    "skills": [
      "$efe-swarm",
      "$efe"
    ],
    "human_gate": false
  },
  "awaiting_swarm_approval": {
    "order": 12,
    "label": "阶段 4/12：等待人类确认 swarm 派发（human_approved/派发确认）",
    "next_action": "人类确认技术方案与派发范围（human_approved=true / 明确确认开始派发）后重跑 tools/efe_swarm.py；缺人工确认前不生成 worker brief、不创建 worker、不开始实现。",
    "skills": [
      "$efe-swarm",
      "$efe"
    ],
    "human_gate": true
  },
  "awaiting_dispatch_confirmation": {
    "order": 13,
    "label": "阶段 4/12：派发清单就绪，等待人类确认派发/创建 worker",
    "next_action": "swarm-dispatch 已 ready；创建 worker 线程/启动并行派发需人类明确确认（Capy 原生需 Captain 具备 crew/thread 权限；非 Capy 按 dispatch_batches 把单个 swarm-workers/<lane>.md 交给 fresh agent 或人工串行，如实标注）；单 agent 可直接按 worker-plan/所有权继续开发；不自动开线程、不消耗额度、不伪造 worker。",
    "skills": [
      "$efe-swarm",
      "$efe-playbooks"
    ],
    "human_gate": true
  },
  "parallel_development": {
    "order": 14,
    "label": "阶段 5/12：并行开发进行中（worker 报告回收）",
    "next_action": "按 dispatch_batches/run_order 继续或回收 workers/<lane>/report.md；核对必填字段、changed_files 是否在 owns+report_path、被测 head/命令退出码/证据路径；缺失/失败/未测/partial/BLOCKED_TOOL 不得当作完成；全部 worker 完成后交 integrator 汇合。",
    "skills": [
      "$efe-swarm",
      "$efe-playbooks"
    ],
    "human_gate": false
  },
  "parallel_convergence": {
    "order": 15,
    "label": "阶段 5/12：并行汇合/交叉回归待完成",
    "next_action": "integrator 汇合重建同一版本、按 dispatch 跑交叉回归与适用 profiles，汇总 worker 报告到 verification/integration/report.md 与 O01–O10 证据；不覆盖 worker 原始报告；失败/未测不得当作通过。",
    "skills": [
      "$efe-swarm",
      "$efe-testing",
      "$efe-delivery"
    ],
    "human_gate": false
  },
  "verification_setup": {
    "order": 16,
    "label": "阶段 6/12：项目验证 skill 与行为级 feature map 待建立",
    "next_action": "加载 $efe-verify 生成/维护项目本地 verify-<app>（Launch/Doctor/Drive/Evidence/Cleanup）与 features/ 行为级 feature map（四问），并端到端实跑一次；不改产品代码让验证变绿；清理不删证据。",
    "skills": [
      "$efe-verify",
      "$efe-playbooks"
    ],
    "human_gate": false
  },
  "verification_evidence_pending": {
    "order": 17,
    "label": "阶段 6/12：测试证据待补齐（UI/流程/API/性能）",
    "next_action": "按缺失项补齐真实证据：UI 同状态截图→ui-compare/manifest.json（$efe-testing/$efe-verify，视觉复审 $efe-review）；流程→flow-verification/plan.json+results.json（O04）；API-3S→api-inventory.csv+api-samples.csv（$efe-api-performance，方案优先/3s 兜底）；性能→performance/plan.json+result.json（$efe-testing，不靠均值/P95 掩盖）；缺测/模拟/BLOCKED_TOOL 不得判 PASS。",
    "skills": [
      "$efe-testing",
      "$efe-verify",
      "$efe-api-performance",
      "$efe-profiles",
      "$efe-review"
    ],
    "human_gate": false
  },
  "delivery_outputs_pending": {
    "order": 18,
    "label": "阶段 7/12：O01–O10 交付输出（delivery-outputs.json）待生成",
    "next_action": "加载 $efe-delivery 生成真实 delivery-outputs.json（O01–O10，真实证据、独立 reviewer、状态分列）；efe-output/delivery-outputs.draft.json 只是全 not_run 草稿，不是验收；审核/视觉复审见 $efe-review，O08 RSI 建议见 $efe-rsi，O10 上游回馈可用 $efe-feedback。",
    "skills": [
      "$efe-delivery",
      "$efe-testing",
      "$efe-review",
      "$efe-rsi"
    ],
    "human_gate": false
  },
  "delivery_outputs_incomplete": {
    "order": 19,
    "label": "阶段 7/12：O01–O10 交付输出未完成/未达验收状态",
    "next_action": "补齐未通过/未测/阻塞的 O 项与真实证据、独立 reviewer 审核（report_stage=acceptance、review_status=approved、O01–O10 pass/not_applicable）；O08 建议见 $efe-rsi，O10 用 feedback.json 回填 patch/PR 状态；不得把本地 patch 当已提 PR 或伪造 PASS。",
    "skills": [
      "$efe-delivery",
      "$efe-review",
      "$efe-rsi",
      "$efe-feedback"
    ],
    "human_gate": false
  },
  "upstream_feedback_pending": {
    "order": 20,
    "label": "阶段 8/12：O10 上游回馈包待生成",
    "next_action": "加载 $efe-feedback 或运行 tools/efe_feedback.py --root . --json 生成脱敏回馈包 efe-output/feedback/（默认停在待人工，不 push/不开 PR）；无通用改动时设 no_upstream_change=true+rationale；提交公开 PR 前必须人类确认授权。",
    "skills": [
      "$efe-feedback",
      "$efe-delivery"
    ],
    "human_gate": false
  },
  "awaiting_feedback_authorization": {
    "order": 21,
    "label": "阶段 8/12：等待人类复核并授权上游回馈提交",
    "next_action": "人类复核 efe-output/feedback/feedback.md、pr-body.md、patch.diff 的脱敏与通用性；确认授权后才可用 tools/efe_feedback.py --authorized-submit --human-confirmed 提交公开 PR（无权限走 fork）；不自动 push/开 PR/合并/改 main。",
    "skills": [
      "$efe-feedback",
      "$efe-delivery"
    ],
    "human_gate": true
  },
  "feedback_blocked": {
    "order": 22,
    "label": "阶段 8/12：上游回馈被阻塞（脱敏/提交条件不满足）",
    "next_action": "查看 efe-output/feedback/rejected.json 或 feedback.json 的阻塞原因：修正脱敏/越界/输入字段/patch/gh 登录或权限后重跑 tools/efe_feedback.py；保留本地 patch，不把待提交写成已提交。",
    "skills": [
      "$efe-feedback",
      "$efe-delivery"
    ],
    "human_gate": false
  },
  "quality_gate_pending": {
    "order": 23,
    "label": "阶段 9/12：交付质量门材料（QUALITY_GATE_REPORT/DECISION）待完成",
    "next_action": "加载 $efe-delivery 与 $efe-review 完成 D1–D15 自检、验收合同、三路审查、8 条清单 + 独立视觉复审，写 QUALITY_GATE_REPORT.md 与 QUALITY_GATE_DECISION.json（efe-output/*.draft.* 恒 pass=false 仅草稿），并运行 tools/fence_gate.py 与 tools/fence_profiles.py --require-acceptance；退出码 0 仅表示材料/必跑项通过，仍需人工审核。",
    "skills": [
      "$efe-delivery",
      "$efe-review"
    ],
    "human_gate": false
  },
  "quality_gate_failed": {
    "order": 24,
    "label": "阶段 9/12：质量门未通过（存在 BLOCKER/MAJOR 或材料不一致）",
    "next_action": "按 QUALITY_GATE_DECISION.json / fence_gate.py / fence_profiles.py 输出修复缺陷、补齐证据与材料一致性，再重跑门禁；未通过前不提交人类验收，不伪造 pass。",
    "skills": [
      "$efe-delivery",
      "$efe-review"
    ],
    "human_gate": false
  },
  "independent_review_pending": {
    "order": 25,
    "label": "阶段 10/12：独立审核与视觉复审待完成",
    "next_action": "由独立审核者（非实现者、优先不同模型/底座）加载 $efe-review 按 8 条清单 + 视觉复审从零审核最新 head 与证据，写 verification/review/review-report.md 与缺陷单；有缺陷打回修复复审，零缺陷才提交人类验收。",
    "skills": [
      "$efe-review",
      "$efe-delivery"
    ],
    "human_gate": false
  },
  "rsi_learning_loop_pending": {
    "order": 26,
    "label": "阶段 11/12：RSI 学习循环与纠正固化待完成",
    "next_action": "加载 $efe-rsi：把缺陷/纠正登记 lessons-ledger.tsv，按 reflect/ruminate/meditate/correct 选最高可强制层固化（架构→类型/静态/CI→行为测试→文档/规则），证明检查在旧错误上变红；不另起重复台账；不自动升权。",
    "skills": [
      "$efe-rsi",
      "$efe-feedback"
    ],
    "human_gate": false
  },
  "awaiting_human_acceptance": {
    "order": 27,
    "label": "阶段 12/12：材料已齐，等待人类验收/合并/发布审批",
    "next_action": "向人类提交报告、门控 JSON、O01–O10、证据索引、已知缺口与模拟/未测/待人工清单；合并、发布、生产写入、凭据/TLS、真实外部对接、信任升级必须人类审批；PR open ≠ merged，不自动合并/发布/写生产。",
    "skills": [
      "$efe-delivery",
      "$efe-review",
      "$efe-rsi"
    ],
    "human_gate": true
  }
};
export const STAGE_IDS = Object.keys(STAGE_DEFS);

export const MAX_SESSION_CONTEXT = 1200;
export const MAX_PROMPT_CONTEXT = 1100;
export const MAX_COMPACT_CONTEXT = 600;
const MAX_SCENARIOS = 2;
const MAX_ROUTE_SKILLS = 4;

function normalizeRel(value) {
  if (typeof value !== "string") return null;
  const s = value.trim().replace(/\\/g, "/");
  if (!s || s.startsWith("/") || /^[A-Za-z]:/.test(s) || s.startsWith("//")) return null;
  if (s.includes("\0") || s.includes("\n") || s.includes("\r")) return null;
  const parts = s.split("/").filter((p) => p !== "" && p !== ".");
  if (parts.length === 0 || parts.includes("..")) return null;
  return parts.join("/");
}

function lstatKind(root, rel) {
  const relNorm = normalizeRel(rel);
  if (!relNorm) return "invalid";
  const parts = relNorm.split("/");
  let current = root;
  for (let i = 0; i < parts.length; i++) {
    current = path.join(current, parts[i]);
    let st;
    try {
      st = fs.lstatSync(current);
    } catch {
      return "missing";
    }
    if (st.isSymbolicLink()) return "symlink";
    const isLast = i === parts.length - 1;
    if (isLast) {
      if (st.isFile()) return "file";
      if (st.isDirectory()) return "dir";
      return "other";
    }
    if (!st.isDirectory()) return "missing";
  }
  return "missing";
}

function existsFile(root, rel) {
  return lstatKind(root, rel) === "file";
}

function existsDir(root, rel) {
  return lstatKind(root, rel) === "dir";
}

function readJson(root, rel, maxBytes) {
  if (lstatKind(root, rel) !== "file") return null;
  try {
    const full = path.join(root, normalizeRel(rel));
    const st = fs.lstatSync(full);
    if (st.size > maxBytes) return null;
    let text = fs.readFileSync(full, "utf8");
    if (text.charCodeAt(0) === 0xfeff) text = text.slice(1);
    return JSON.parse(text);
  } catch {
    return null;
  }
}

function isPlainObject(value) {
  return value !== null && typeof value === "object" && !Array.isArray(value);
}

function markerStatus(root) {
  const kind = lstatKind(root, MARKER_RELPATH);
  if (kind === "missing") return { status: "missing", active: false };
  if (kind === "symlink") return { status: "symlink", active: false };
  if (kind !== "file") return { status: "invalid", active: false };
  const data = readJson(root, MARKER_RELPATH, MAX_MARKER_BYTES);
  if (!isPlainObject(data)) return { status: "invalid", active: false };
  if (
    data.kind === MARKER_KIND &&
    data.schema_version === MARKER_SCHEMA_VERSION &&
    typeof data.active === "boolean"
  ) {
    return { status: data.active === true ? "active" : "disabled", active: data.active === true };
  }
  return { status: "foreign", active: false };
}

export function detectActivation(repoDir) {
  try {
    if (typeof repoDir !== "string" || !repoDir.trim()) {
      return { active: false, source: "error", signals: [], marker_status: "missing" };
    }
    const root = path.resolve(repoDir);
    const marker = markerStatus(root);
    const signals = [];
    for (const rel of ACTIVATION_SIGNALS) {
      const kind = lstatKind(root, rel);
      if (rel === "efe-output") {
        if (kind === "dir") signals.push(rel);
      } else if (kind === "file") {
        signals.push(rel);
      }
    }
    if (marker.status === "disabled") {
      return { active: false, source: "disabled", signals, marker_status: marker.status };
    }
    if (marker.status === "active") {
      return {
        active: true,
        source: "marker",
        signals: [MARKER_RELPATH].concat(signals),
        marker_status: marker.status,
      };
    }
    if (signals.length > 0) {
      return { active: true, source: "artifacts", signals, marker_status: marker.status };
    }
    return { active: false, source: "none", signals: [], marker_status: marker.status };
  } catch {
    return { active: false, source: "error", signals: [], marker_status: "missing" };
  }
}

function safeRelFromManifest(value) {
  if (typeof value !== "string" || !value.trim()) return null;
  return normalizeRel(value);
}

function readManifest(root) {
  const result = {
    path: "",
    exists: false,
    valid: false,
    profiles: [],
    profile_roots: {},
    decision: "",
  };
  for (const rel of ["fence-profiles.json", "efe-output/fence-profiles.json"]) {
    const kind = lstatKind(root, rel);
    if (kind === "missing") continue;
    result.path = rel;
    result.exists = true;
    if (kind !== "file") return result;
    const data = readJson(root, rel, MAX_JSON_SMALL);
    if (!isPlainObject(data)) return result;
    const profiles = [];
    if (Array.isArray(data.profiles)) {
      for (const item of data.profiles) {
        if (typeof item === "string" && PROFILE_ORDER.includes(item) && !profiles.includes(item)) {
          profiles.push(item);
        }
      }
    }
    const roots = {};
    if (isPlainObject(data.profile_roots)) {
      for (const key of Object.keys(data.profile_roots)) {
        if (!PROFILE_ORDER.includes(key)) continue;
        const relValue = safeRelFromManifest(data.profile_roots[key]);
        if (relValue) roots[key] = relValue;
      }
    }
    result.valid = true;
    result.profiles = profiles;
    result.profile_roots = roots;
    result.decision = safeRelFromManifest(data.decision) || "";
    return result;
  }
  return result;
}

function profileRoot(manifest, profile) {
  const value = manifest.profile_roots ? manifest.profile_roots[profile] : undefined;
  return typeof value === "string" && value ? value : ".";
}

function joinRel(base, rel) {
  if (!base || base === ".") return rel;
  return base + "/" + rel;
}

export function computeMissingEvidence(root, manifest) {
  const profiles = manifest.profiles || [];
  const missing = [];
  for (const profile of PROFILE_ORDER) {
    if (!profiles.includes(profile)) continue;
    const base = profileRoot(manifest, profile);
    if (profile === "ui_compare") {
      const rel = joinRel(base, "ui-compare/manifest.json");
      if (!existsFile(root, rel)) missing.push("ui_compare: " + rel);
    } else if (profile === "flow_verify") {
      const plan = joinRel(base, "flow-verification/plan.json");
      const results = joinRel(base, "flow-verification/results.json");
      const combined = joinRel(base, "flow-verification/flow-evidence.json");
      if (!((existsFile(root, plan) && existsFile(root, results)) || existsFile(root, combined))) {
        missing.push("flow_verify: " + plan + " + " + results + " 或 " + combined);
      }
    } else if (profile === "performance") {
      const plan = joinRel(base, "performance/plan.json");
      const result = joinRel(base, "performance/result.json");
      if (!(existsFile(root, plan) && existsFile(root, result))) {
        missing.push("performance: " + plan + " + " + result);
      }
    } else if (profile === "api_latency") {
      const inventory = joinRel(base, "api-inventory.csv");
      const samples = joinRel(base, "api-samples.csv");
      if (!(existsFile(root, inventory) && existsFile(root, samples))) {
        missing.push("api_latency: " + inventory + " + " + samples);
      }
    }
  }
  return missing;
}

function hasVerifySkill(root) {
  for (const base of [".agents/skills", ".claude/skills", ".cursor/skills", "skills"]) {
    if (!existsDir(root, base)) continue;
    let entries;
    try {
      entries = fs.readdirSync(path.join(root, base)).sort().slice(0, 200);
    } catch {
      continue;
    }
    for (const name of entries) {
      if (!name.startsWith("verify-")) continue;
      const dirRel = base + "/" + name;
      if (!existsDir(root, dirRel)) continue;
      if (existsFile(root, dirRel + "/SKILL.md")) return true;
    }
  }
  return false;
}

function hasFeatureMap(root) {
  if (existsFile(root, "features/README.md") || existsFile(root, "feature-map.tsv")) return true;
  if (!existsDir(root, "features")) return false;
  let entries;
  try {
    entries = fs.readdirSync(path.join(root, "features")).sort().slice(0, 200);
  } catch {
    return false;
  }
  for (const name of entries) {
    if (!name.toLowerCase().endsWith(".md")) continue;
    if (existsFile(root, "features/" + name)) return true;
  }
  return false;
}

function boundedFind(root, baseRel, filename) {
  if (!existsDir(root, baseRel)) return null;
  const found = [];
  let visited = 0;
  const walk = (current, relDir, depth) => {
    if (depth > MAX_SCAN_DEPTH || visited >= MAX_SCAN_ENTRIES) return;
    let entries;
    try {
      entries = fs.readdirSync(current).sort();
    } catch {
      return;
    }
    for (const name of entries) {
      if (visited >= MAX_SCAN_ENTRIES) return;
      visited += 1;
      const full = path.join(current, name);
      let st;
      try {
        st = fs.lstatSync(full);
      } catch {
        continue;
      }
      if (st.isSymbolicLink()) continue;
      const relChild = relDir ? relDir + "/" + name : name;
      if (st.isFile()) {
        if (name === filename) found.push([depth, relChild]);
      } else if (st.isDirectory() && depth < MAX_SCAN_DEPTH) {
        walk(full, relChild, depth + 1);
      }
    }
  };
  walk(path.join(root, baseRel), baseRel, 1);
  if (found.length === 0) return null;
  found.sort((a, b) => (a[0] - b[0]) || (a[1] < b[1] ? -1 : a[1] > b[1] ? 1 : 0));
  return found[0][1];
}

function hasReviewReport(root) {
  return (
    existsFile(root, "verification/review/review-report.md") ||
    existsFile(root, "reports/review-report.md") ||
    existsFile(root, "verification/review/review.md")
  );
}

function lessonsLedgerExists(root) {
  return existsFile(root, "lessons-ledger.tsv") || existsFile(root, "verification/lessons-ledger.tsv");
}

function readQualityGate(root, manifest) {
  let decisionRel = safeRelFromManifest(manifest.decision) || "";
  if (decisionRel && !existsFile(root, decisionRel)) decisionRel = "";
  if (!decisionRel && existsFile(root, "QUALITY_GATE_DECISION.json")) decisionRel = "QUALITY_GATE_DECISION.json";
  if (!decisionRel) decisionRel = boundedFind(root, "verification", "QUALITY_GATE_DECISION.json") || "";
  let reportRel = "";
  if (decisionRel) {
    const sibling = decisionRel.includes("/")
      ? decisionRel.slice(0, decisionRel.lastIndexOf("/")) + "/QUALITY_GATE_REPORT.md"
      : "QUALITY_GATE_REPORT.md";
    if (existsFile(root, sibling)) reportRel = sibling;
  }
  if (!reportRel && existsFile(root, "QUALITY_GATE_REPORT.md")) reportRel = "QUALITY_GATE_REPORT.md";
  if (!reportRel) reportRel = boundedFind(root, "verification", "QUALITY_GATE_REPORT.md") || "";
  const result = {
    decision_path: decisionRel,
    decision_exists: Boolean(decisionRel),
    decision_valid: false,
    pass: false,
    blockers: 0,
    majors: 0,
    report_path: reportRel,
    report_exists: Boolean(reportRel),
  };
  if (decisionRel) {
    const data = readJson(root, decisionRel, MAX_JSON_SMALL);
    if (isPlainObject(data)) {
      result.decision_valid = true;
      result.pass = data.pass === true;
      if (Number.isInteger(data.blocker_count) && data.blocker_count >= 0) result.blockers = data.blocker_count;
      if (Number.isInteger(data.major_count) && data.major_count >= 0) result.majors = data.major_count;
    }
  }
  return result;
}

function readDelivery(root, manifest) {
  const base = profileRoot(manifest, "delivery");
  const candidates = [joinRel(base, "delivery-outputs.json")];
  if (!candidates.includes("delivery-outputs.json")) candidates.push("delivery-outputs.json");
  let rel = "";
  for (const candidate of candidates) {
    if (existsFile(root, candidate)) {
      rel = candidate;
      break;
    }
  }
  const result = {
    path: rel,
    exists: Boolean(rel),
    valid: false,
    report_stage: "",
    review_status: "",
    statuses: {},
    o10_status: "",
    o10_merge_status: "",
    o10_no_upstream_change: false,
    complete: false,
  };
  if (!rel) return result;
  const data = readJson(root, rel, MAX_JSON_LARGE);
  if (!isPlainObject(data)) return result;
  result.valid = true;
  result.report_stage = typeof data.report_stage === "string" ? data.report_stage : "";
  result.review_status = typeof data.review_status === "string" ? data.review_status : "";
  const statuses = {};
  let o10Patch = {};
  if (Array.isArray(data.outputs)) {
    for (const item of data.outputs.slice(0, 20)) {
      if (!isPlainObject(item)) continue;
      if (typeof item.id === "string" && typeof item.status === "string") {
        statuses[item.id] = item.status;
        if (item.id === "O10" && isPlainObject(item.details) && isPlainObject(item.details.patch)) {
          o10Patch = item.details.patch;
        }
      }
    }
  }
  result.statuses = statuses;
  result.o10_status = statuses.O10 || "";
  result.o10_merge_status = typeof o10Patch.merge_status === "string" ? o10Patch.merge_status : "";
  result.o10_no_upstream_change = o10Patch.no_upstream_change === true;
  result.complete =
    result.report_stage === "acceptance" &&
    result.review_status === "approved" &&
    O_IDS.every((oid) => oid in statuses) &&
    O_IDS.every((oid) => statuses[oid] === "pass" || statuses[oid] === "not_applicable");
  return result;
}

function readFeedback(root) {
  const result = {
    rejected: existsFile(root, "efe-output/feedback/rejected.json"),
    feedback: existsFile(root, "efe-output/feedback/feedback.json"),
    status: "",
    pr_submitted: false,
    merge_status: "",
    no_upstream_change: false,
  };
  if (result.feedback) {
    const data = readJson(root, "efe-output/feedback/feedback.json", MAX_JSON_SMALL);
    if (isPlainObject(data)) {
      result.status = typeof data.status === "string" ? data.status : "";
      result.no_upstream_change = data.no_upstream_change === true;
      if (isPlainObject(data.submission)) {
        result.pr_submitted = data.submission.pr_submitted === true;
        result.merge_status = typeof data.submission.merge_status === "string" ? data.submission.merge_status : "";
      }
    }
  }
  return result;
}

function inspectWorkerReports(root, swarm) {
  let present = 0;
  let total = 0;
  if (isPlainObject(swarm) && Array.isArray(swarm.workers)) {
    for (const worker of swarm.workers) {
      if (!isPlainObject(worker)) continue;
      const relNorm = normalizeRel(worker.report_path);
      if (!relNorm) continue;
      total += 1;
      if (existsFile(root, relNorm)) present += 1;
    }
  }
  if (total === 0 && existsDir(root, "workers")) {
    let entries;
    try {
      entries = fs.readdirSync(path.join(root, "workers")).sort().slice(0, 200);
    } catch {
      entries = [];
    }
    for (const name of entries) {
      const dirRel = "workers/" + name;
      if (!existsDir(root, dirRel)) continue;
      total += 1;
      if (existsFile(root, dirRel + "/report.md")) present += 1;
    }
  }
  return { present, total, all_present: total > 0 && present >= total };
}

export function detectStage(repoDir) {
  const activation = detectActivation(repoDir);
  const base = {
    active: activation.active,
    activation,
    stage: "inactive",
    stage_label: STAGE_DEFS.inactive.label,
    stage_order: STAGE_DEFS.inactive.order,
    next_action: "",
    skills: [],
    human_gate: false,
    notes: [],
    missing_evidence: [],
    profiles: [],
    preflight_status: "",
    manifest_path: "",
    delivery_path: "",
    quality_gate_decision: "",
    quality_gate_report: "",
    review_report: false,
    lessons_ledger: false,
  };
  if (!activation.active) return base;
  try {
    const root = path.resolve(repoDir);
    const notes = [];
    const preflightExists = existsFile(root, "efe-output/preflight.json");
    let preflightStatus = "";
    if (preflightExists) {
      const data = readJson(root, "efe-output/preflight.json", MAX_JSON_SMALL);
      preflightStatus = isPlainObject(data) && typeof data.status === "string" ? data.status : "invalid";
    }
    base.preflight_status = preflightStatus;
    if (preflightStatus === "blocked") {
      notes.push("preflight=blocked：缺失必需/按栈需要工具，记 BLOCKED_TOOL/降级，不把工具缺失当业务失败，不伪造 PASS。");
    } else if (preflightStatus === "degraded") {
      notes.push("preflight=degraded：部分可选/平台工具缺失，按需安装或替代，继续离线步骤。");
    } else if (preflightStatus === "invalid") {
      notes.push("preflight.json 无法解析，请重跑 tools/efe_preflight.py。");
    } else if (!preflightExists) {
      notes.push("未见 efe-output/preflight.json。");
    }

    const finish = (stageId, opts = {}) => {
      const meta = STAGE_DEFS[stageId];
      const res = Object.assign({}, base, {
        stage: stageId,
        stage_label: meta.label,
        stage_order: meta.order,
        next_action: meta.next_action,
        skills: meta.skills.slice(),
        human_gate: opts.human_gate === undefined ? Boolean(meta.human_gate) : Boolean(opts.human_gate),
        notes: notes.concat(opts.extra_notes || []),
        missing_evidence: opts.missing || [],
      });
      return res;
    };

    const solExists = existsFile(root, "efe-output/solution-review.json");
    const sol = solExists ? readJson(root, "efe-output/solution-review.json", MAX_JSON_SMALL) : null;
    if (!solExists) {
      if (!preflightExists) return finish("preflight_pending");
      if (preflightStatus === "blocked") return finish("preflight_blocked");
      const hasSolution =
        existsFile(root, "technical-solution.md") ||
        existsFile(root, "technical-solution.txt") ||
        existsDir(root, "solution");
      const hasDraft =
        existsFile(root, "efe-output/technical-solution.draft.md") ||
        existsFile(root, "technical-solution.draft.md");
      const hasReq = [
        "requirements.md", "requirements.txt", "business-flows.md", "business_flows.md",
        "environment.md", "environment.txt", "efe-input.json",
      ].some((rel) => existsFile(root, rel));
      if (hasSolution || hasDraft) return finish("solution_review_pending");
      if (hasReq) return finish("solution_draft_pending");
      return finish("solution_input_missing");
    }
    if (!isPlainObject(sol)) {
      return finish("solution_review_pending", { extra_notes: ["solution-review.json 无法解析，请重跑 tools/efe_solution_review.py。"] });
    }
    const gate = typeof sol.gate_status === "string" ? sol.gate_status : "";
    const approved = sol.human_approved === true;
    const canProceed = sol.can_proceed_to_plan === true;
    const stale = sol.approval_stale === true;
    if (stale && !approved) {
      return finish("awaiting_solution_approval", { extra_notes: ["审批已过期（solution_sha256 与当前方案不一致），需重新确认 human_approved=true。"] });
    }
    if (gate === "fail") return finish("solution_review_failed");
    if (gate === "missing") return finish("solution_input_missing");
    if (gate === "pending_human" || (gate === "pass" && !approved)) return finish("awaiting_solution_approval");
    if (!(gate === "pass" && approved && canProceed)) {
      if (gate !== "pass") return finish("solution_review_failed");
      return finish("awaiting_solution_approval");
    }

    const planExists = existsFile(root, "efe-output/worker-plan.json");
    if (!planExists) return finish("worker_plan_pending");
    const plan = readJson(root, "efe-output/worker-plan.json", MAX_JSON_SMALL);
    const planStatus = isPlainObject(plan) && typeof plan.status === "string" ? plan.status : "";
    const planGateOk = isPlainObject(plan) && plan.solution_gate_satisfied === true;
    if (planStatus !== "ready" || !planGateOk) return finish("worker_plan_needs_input");

    const manifest = readManifest(root);
    base.profiles = (manifest.profiles || []).slice();
    base.manifest_path = manifest.path || "";
    if (manifest.exists && !manifest.valid) notes.push("fence-profiles.json 无法解析，请校验 manifest。");

    const swarmExists = existsFile(root, "efe-output/swarm-dispatch.json");
    const swarm = swarmExists ? readJson(root, "efe-output/swarm-dispatch.json", MAX_JSON_LARGE) : null;
    const swarmStatus = isPlainObject(swarm) && typeof swarm.status === "string" ? swarm.status : "";
    const reports = inspectWorkerReports(root, isPlainObject(swarm) ? swarm : null);
    const verifySkill = hasVerifySkill(root);
    const featureMap = hasFeatureMap(root);
    const integrationReport = existsFile(root, "verification/integration/report.md");
    const reviewReport = hasReviewReport(root);
    const devStarted = reports.present > 0 || integrationReport || reviewReport || verifySkill || featureMap;

    if (!swarmExists && !devStarted) return finish("swarm_dispatch_pending");
    if (swarmExists) {
      if (!isPlainObject(swarm)) return finish("swarm_blocked", { extra_notes: ["swarm-dispatch.json 无法解析，请重跑 tools/efe_swarm.py。"] });
      if (swarmStatus === "pending_human") return finish("awaiting_swarm_approval");
      if (swarmStatus !== "ready") return finish("swarm_blocked");
      if (!devStarted) return finish("awaiting_dispatch_confirmation");
      if (reports.total > 0 && !reports.all_present) return finish("parallel_development");
      if (!integrationReport) return finish("parallel_convergence");
    }

    const delivery = readDelivery(root, manifest);
    base.delivery_path = delivery.path || "";
    const deliveryComplete = Boolean(delivery.complete);
    if (!deliveryComplete) {
      if (!(verifySkill && featureMap)) {
        const missingSetup = [];
        if (!verifySkill) missingSetup.push("项目验证 skill（verify-<app>/SKILL.md）");
        if (!featureMap) missingSetup.push("行为级 feature map（features/ 或 feature-map.tsv）");
        return finish("verification_setup", { missing: missingSetup });
      }
      const missingEvidence = computeMissingEvidence(root, manifest);
      if (missingEvidence.length > 0) return finish("verification_evidence_pending", { missing: missingEvidence });
      if (!delivery.exists) return finish("delivery_outputs_pending");
      if (!delivery.valid) return finish("delivery_outputs_incomplete", { extra_notes: ["delivery-outputs.json 无法解析，请按 O01–O10 模板修复。"] });
      const statuses = delivery.statuses || {};
      const otherIncomplete = O_IDS.filter((oid) => oid !== "O10" && statuses[oid] !== "pass" && statuses[oid] !== "not_applicable");
      const o10Status = delivery.o10_status || "";
      if (otherIncomplete.length === 0 && o10Status !== "pass" && o10Status !== "not_applicable") {
        const fb = readFeedback(root);
        if (fb.rejected) return finish("feedback_blocked", { extra_notes: ["efe-output/feedback/rejected.json 存在：脱敏/越界/字段校验未通过，未生成可提交内容。"] });
        if (fb.feedback && (fb.status === "sanitized_pending_human" || fb.status === "dry_run")) return finish("awaiting_feedback_authorization");
        if (fb.feedback && fb.status === "submission_blocked") return finish("feedback_blocked");
        if (fb.feedback && fb.status === "pr_opened") {
          return finish("delivery_outputs_incomplete", { extra_notes: ["上游 PR 已提交但 O10 未回填/未通过：用 feedback.json 的 o10_patch 回填 delivery-outputs.json 再重跑 delivery profile；PR open ≠ merged，合并/发布仍需人类审批。"] });
        }
        if (fb.feedback && fb.status === "no_upstream_change") {
          return finish("delivery_outputs_incomplete", { extra_notes: ["已声明 no_upstream_change，但 delivery-outputs.json 的 O10 仍非 pass/not_applicable：按 O10 模板更新并重跑 delivery profile。"] });
        }
        return finish("upstream_feedback_pending");
      }
      return finish("delivery_outputs_incomplete");
    }

    const qg = readQualityGate(root, manifest);
    base.quality_gate_decision = qg.decision_path || "";
    base.quality_gate_report = qg.report_path || "";
    if (!qg.decision_exists) return finish("quality_gate_pending");
    if (!qg.decision_valid) return finish("quality_gate_pending", { extra_notes: ["QUALITY_GATE_DECISION.json 无法解析，请重新生成并重跑门禁。"] });
    if (qg.pass !== true || qg.blockers > 0 || qg.majors > 0) return finish("quality_gate_failed");
    if (!qg.report_exists) return finish("quality_gate_pending", { extra_notes: ["缺少 QUALITY_GATE_REPORT.md：需完成 D1–D15 自检、三路审查与 8 条清单/视觉复审。"] });
    base.review_report = reviewReport;
    if (!reviewReport) return finish("independent_review_pending");
    base.lessons_ledger = lessonsLedgerExists(root);
    if (!base.lessons_ledger) return finish("rsi_learning_loop_pending");
    const extra = [];
    if (!(verifySkill && featureMap)) extra.push("提示：未见项目验证 skill/feature map（如项目需要可按 $efe-verify 补齐）。");
    if (delivery.o10_status === "pass" && delivery.o10_merge_status === "open") extra.push("O10 PR 已开（open ≠ merged）；合并/发布仍需人类审批。");
    return finish("awaiting_human_acceptance", { extra_notes: extra });
  } catch {
    return Object.assign({}, base, {
      active: false,
      stage: "inactive",
      stage_label: STAGE_DEFS.inactive.label,
      stage_order: STAGE_DEFS.inactive.order,
      next_action: "",
      skills: [],
      human_gate: false,
      notes: [],
      missing_evidence: [],
    });
  }
}

// ---------------------------------------------------------------------------
// Prompt routing (natural-language triggers; no user text is echoed back).
// ---------------------------------------------------------------------------
const EXPLICIT_EFE_RE = /\$efe(-[a-z0-9-]+)?\b|(^|[\s，。；：、])\/efe(-[a-z0-9-]+)?\b/i;
const EXPLICIT_SKILL_RE = /(^|\s)\$[a-z][a-z0-9-]*\b/i;
const EXPLICIT_SLASH_SKILL_RE = /^\s*\/[a-z][a-z0-9-]*(?:\s|$)/i;
const TRIVIAL_CHAT_RE = /^(你好|您好|嗨|hi|hello|hey|谢谢|感谢|thanks|thank you|ok|okay|好的|好|嗯|收到|明白|在吗|在不在|ping)[\s!！。.,，?？~～]*$/i;
const CONTINUE_RE = /继续|接着|下一步|往下做|继续做|接续|pickup/i;

const ROUTE_SCENARIOS = [
  {
    id: "investigation",
    label: "排查/定位",
    pattern: /排查|定位|调查|为什么|怎么会|分析原因|根因|investigate|\bdebug\b/i,
    skills: ["$efe-playbooks", "$efe-how"],
  },
  {
    id: "bug-fix",
    label: "bug 修复",
    pattern: /修.{0,6}bug|\bbug\b|修复|故障|报错|出错|异常|崩溃|不生效|失败|hotfix|\bfix\b/i,
    skills: ["$efe-playbooks", "$efe-verify"],
  },
  {
    id: "refactor",
    label: "重构",
    pattern: /重构|refactor|拆分|整理代码|优化结构|等价性/i,
    skills: ["$efe-playbooks", "$efe-adversarial"],
  },
  {
    id: "performance",
    label: "接口/性能",
    pattern: /性能|延迟|3\s*秒|\b3s\b|API-3S|api_latency|压测|吞吐|\bp9[59]\b|预算/i,
    skills: ["$efe-api-performance", "$efe-testing", "$efe-profiles"],
  },
  {
    id: "testing",
    label: "测试/验证",
    pattern: /测试|单测|回归|跑测试|\btest\b|e2e|验收测试|属性测试|随机测试|对抗测试|流程验证|UI\s*对比|ui_compare|flow_verify/i,
    skills: ["$efe-testing", "$efe-verify", "$efe-adversarial"],
  },
  {
    id: "miniapp",
    label: "小程序",
    pattern: /小程序|uni-app|uniapp|mp-weixin|微信开发者/i,
    skills: ["$efe-profiles", "$efe-miniapp-parallel", "$efe-verify"],
  },
  {
    id: "frontend",
    label: "前端/PC",
    pattern: /前端|页面|界面|组件|样式|Vue|\bPC\b|响应式|视觉/i,
    exclude: /小程序|uni-app|uniapp|mp-weixin|微信/,
    skills: ["$efe-playbooks", "$efe-profiles", "$efe-pc-parallel"],
  },
  {
    id: "backend",
    label: "后端/接口",
    pattern: /后端|接口|\bAPI\b|Java|Spring|RuoYi|若依|数据库|\bSQL\b|Mapper|MyBatis|服务端/i,
    skills: ["$efe-profiles", "$efe-api-performance", "$efe-playbooks"],
  },
  {
    id: "review",
    label: "审核/验收",
    pattern: /审查|审核|代码审查|\breview\b|复审|8\s*条清单|视觉复审|可用性|风险评估/i,
    skills: ["$efe-review", "$efe-delivery"],
  },
  {
    id: "rsi",
    label: "RSI/学习循环",
    pattern: /\brsi\b|复盘|学习循环|纠正固化|信任曲线|lessons-ledger|人类优化建议/i,
    skills: ["$efe-rsi", "$efe-feedback"],
  },
  {
    id: "delivery",
    label: "交付/验收",
    pattern: /验收|交付|质量门|门禁|O0[1-9]|O01[–-]O10|D1.?D15|delivery|上线前/i,
    skills: ["$efe-delivery", "$efe-testing", "$efe-review"],
  },
  {
    id: "pr",
    label: "提交 PR / 跟进",
    pattern: /提交\s*PR|提\s*PR|开\s*PR|\bPR\b|pull request|\bcommit\b|提交代码|合并|shipping|babysit/i,
    skills: ["$efe-playbooks", "$efe-delivery"],
  },
  {
    id: "swarm",
    label: "并行/派发",
    pattern: /swarm|分工|派发|并行|worker|多\s*agent|调度|worktree/i,
    skills: ["$efe-swarm", "$efe-playbooks"],
  },
  {
    id: "verify",
    label: "验证 skill / feature map",
    pattern: /验证\s*skill|verify-|feature\s*map|功能地图|四问/i,
    skills: ["$efe-verify"],
  },
  {
    id: "how",
    label: "代码理解/架构",
    pattern: /怎么实现|怎么工作|架构|影响面|blast\s*radius|调用链|代码理解|怎么设计/i,
    skills: ["$efe-how"],
  },
  {
    id: "plan",
    label: "方案/计划",
    pattern: /技术方案|需求|方案评审|solution-review|multi-phase|多阶段计划|计划/i,
    skills: ["$efe-delivery", "$efe-playbooks"],
  },
  {
    id: "feedback",
    label: "上游回馈",
    pattern: /回馈|上游|\bfeedback\b|O10|开源\s*PR|\bpatch\b/i,
    skills: ["$efe-feedback"],
  },
  {
    id: "tools",
    label: "工具/执行层",
    pattern: /浏览器|截图|computer use|Ego|Orca|OpenSkyDrive|飞书|automation|webhook/i,
    skills: ["$efe-tools", "$efe-verify"],
  },
  {
    id: "env-setup",
    label: "环境补齐",
    pattern: /环境补齐|补齐环境|缺失工具|缺.{0,4}工具|preflight|工具前置检查|帮我装好|装好环境|安装.{0,8}(依赖|工具|环境|node|python|java|maven|docker|浏览器)/i,
    skills: ["$efe-env-setup", "$efe-tools"],
  },
  {
    id: "profiles",
    label: "profiles/静态检查",
    pattern: /profile|fence-profiles|规范检查|静态检查|\blint\b|类型检查|typecheck/i,
    skills: ["$efe-profiles", "$efe-testing"],
  },
];

export function routePrompt(text) {
  const raw = typeof text === "string" ? text : "";
  const normalized = raw.trim();
  const empty = { skip: true, reason: "empty", scenarios: [], skills: [], continue_hint: false };
  if (!normalized) return empty;
  if (EXPLICIT_EFE_RE.test(normalized)) return { skip: true, reason: "explicit_efe", scenarios: [], skills: [], continue_hint: false };
  if (EXPLICIT_SKILL_RE.test(normalized) || EXPLICIT_SLASH_SKILL_RE.test(normalized)) return { skip: true, reason: "explicit_skill", scenarios: [], skills: [], continue_hint: false };
  if (TRIVIAL_CHAT_RE.test(normalized)) return { skip: true, reason: "trivial_chat", scenarios: [], skills: [], continue_hint: false };
  const continueHint = CONTINUE_RE.test(normalized);
  const scenarios = [];
  for (const def of ROUTE_SCENARIOS) {
    if (def.exclude && def.exclude.test(normalized)) continue;
    if (def.pattern.test(normalized)) {
      scenarios.push({ id: def.id, label: def.label, skills: def.skills.slice() });
      if (scenarios.length >= MAX_SCENARIOS) break;
    }
  }
  if (scenarios.length === 0 && continueHint) {
    scenarios.push({ id: "session_pickup", label: "接续上次进度（session pickup）", skills: ["$efe-playbooks"] });
  }
  const skills = [];
  for (const sc of scenarios) {
    for (const sk of sc.skills) {
      if (!skills.includes(sk)) skills.push(sk);
      if (skills.length >= MAX_ROUTE_SKILLS) break;
    }
    if (skills.length >= MAX_ROUTE_SKILLS) break;
  }
  return { skip: false, reason: "", scenarios, skills, continue_hint: continueHint };
}

function truncateText(text, maxLen) {
  const value = typeof text === "string" ? text : "";
  if (value.length <= maxLen) return value;
  return value.slice(0, Math.max(0, maxLen - 1)) + "…";
}

function stageSummaryLines(stage, nextActionLimit) {
  const lines = [];
  lines.push("当前阶段：" + stage.stage_label);
  if (stage.next_action) lines.push("下一步：" + truncateText(stage.next_action, nextActionLimit));
  if (stage.skills && stage.skills.length > 0) lines.push("阶段建议技能：" + stage.skills.join(", "));
  if (stage.human_gate) lines.push("【人工门禁】当前阶段含必须由人类确认/审批的门禁，不得绕过或代签。");
  for (const note of (stage.notes || []).slice(0, 2)) lines.push("提醒：" + truncateText(note, 160));
  return lines;
}

export function buildSessionContext(repoDir) {
  try {
    const stage = detectStage(repoDir);
    if (!stage.active) return null;
    const lines = [
      "[EFE 自动接续] 项目已激活 EFE；后续请求无需再次输入 $efe，按真实产物状态接续，不盲目重跑完整 $efe 流水线。",
    ];
    lines.push(...stageSummaryLines(stage, 320));
    lines.push("边界：保留门禁/证据/人工审批；不伪造 PASS；不自动合并/发布/写生产。");
    return truncateText(lines.join("\n"), MAX_SESSION_CONTEXT);
  } catch {
    return null;
  }
}

export function buildPromptContext(repoDir, text) {
  try {
    const stage = detectStage(repoDir);
    if (!stage.active) return null;
    const route = routePrompt(text);
    if (route.skip) return null;
    if (route.scenarios.length === 0 && !route.continue_hint) return null;
    const scenarioLabels = route.scenarios.map((s) => s.label);
    let routeLine = "本轮请求匹配：" + scenarioLabels.join(" + ");
    if (route.continue_hint && !route.scenarios.some((s) => s.id === "session_pickup")) {
      routeLine = "本轮请求：接续上次进度 + " + scenarioLabels.join(" + ");
    }
    const lines = [
      "[EFE 自动接续] 项目已激活 EFE；无需再次输入 $efe。",
      routeLine + " → 优先加载 " + (route.skills.length ? route.skills.join(", ") : stage.skills.join(", ")),
    ];
    lines.push("当前阶段：" + stage.stage_label);
    if (stage.human_gate) lines.push("【人工门禁】" + truncateText(stage.next_action, 220));
    else if (stage.next_action) lines.push("下一步：" + truncateText(stage.next_action, 240));
    if (stage.missing_evidence && stage.missing_evidence.length > 0) {
      lines.push("缺失证据：" + truncateText(stage.missing_evidence.join("；"), 220));
    }
    for (const note of (stage.notes || []).slice(0, 2)) lines.push("提醒：" + truncateText(note, 140));
    lines.push("边界：保留门禁/证据/人工审批；不伪造 PASS；不自动合并/发布/写生产。");
    return truncateText(lines.join("\n"), MAX_PROMPT_CONTEXT);
  } catch {
    return null;
  }
}

export function buildCompactContext(repoDir) {
  try {
    const stage = detectStage(repoDir);
    if (!stage.active) return null;
    const lines = [
      "[EFE 自动接续·压缩保留] 项目已激活 EFE；后续请求无需再次输入 $efe。",
      "当前阶段：" + stage.stage_label,
    ];
    if (stage.next_action) lines.push("下一步：" + truncateText(stage.next_action, 260));
    if (stage.human_gate) lines.push("【人工门禁】需人类确认/审批，不得绕过。");
    lines.push("边界：保留门禁/证据/人工审批；不伪造 PASS；不自动合并/发布/写生产。");
    return truncateText(lines.join("\n"), MAX_COMPACT_CONTEXT);
  } catch {
    return null;
  }
}
