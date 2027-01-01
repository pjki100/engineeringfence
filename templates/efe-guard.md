# EFE 工程围栏常驻规则模板（已激活项目）

> 由 `tools/efe_activate.py --install-rules` 幂等写入 `.capy/rules/efe-guard.md`、`.cursor/rules/efe-guard.mdc`、`AGENTS.md` / `CLAUDE.md` 的标记块；也可手工复制到任意 harness 的常驻规则文件。标记块之间内容由工具维护更新，不覆盖标记外用户内容。完整矩阵与说明见 `docs/11-auto-trigger-matrix.md`。

<!-- efe-guard:start -->
## EFE 工程围栏（已激活项目）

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
<!-- efe-guard:end -->
