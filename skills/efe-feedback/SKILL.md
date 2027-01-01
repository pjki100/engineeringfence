---
name: efe-feedback
description: "EFE RSI 上游回馈：把接入项目发现的通用围栏改进脱敏整理为 feedback.md、feedback.json、可选 patch 摘要与待人工清单，自动拒绝私有路径、内部代号、真实项目/客户/人员数据、凭据与原始业务数据；默认只留本地 patch 并停在待人工，只有人类确认并授权时才通过已登录 gh 向 pjki100/engineeringfence 发公开 PR（无权限走 fork）。用户要把项目问题回馈上游、生成 O10 脱敏补丁/PR 包、判断无改动可回馈或检查脱敏边界时使用。项目已激活 EFE 时后续无需再次 $efe；用户说“上游回馈/提公开 PR/O10/脱敏 patch/没有可回馈改动”时使用。"
---

# EFE · RSI 上游回馈（`$efe-feedback`）

> **已激活项目自动接续**：项目存在 `efe-output/efe-active.json` 或 EFE 产物时，用户后续请求无需再次输入 `$efe`；按 [docs/11-auto-trigger-matrix.md](../../docs/11-auto-trigger-matrix.md) 与当前 `efe-output/` 阶段直接接续本技能，保留门禁/证据/人工审批。

仓库：https://github.com/pjki100/engineeringfence 。规则：`docs/09-delivery-outputs.md` §4、`profiles/delivery/README.md` §3.1、`skills/efe-rsi/SKILL.md`。

## 适用场景

- 接入项目从缺陷/纠正/CI 失败/审核发现中提炼出**通用**围栏改进（规则、模板、检查器、技能、回归用例），要脱敏回馈上游 `pjki100/engineeringfence`。
- 需要生成 O10 脱敏回馈包、本地 patch、待人工清单，或判断“无改动可回馈”。
- 不适用：把项目私有实现、私有报告、原始业务数据或内部代号带进公开仓；代替人类确认/授权/合并；伪造 patch 或 PR。
- **与学习循环衔接**：`$efe-rsi` 的 reflect / correct 把重复纠正固化为通用规则/模板/检查器（`lessons-ledger.tsv` 落 ①/② 或有验证证据）；其中可复用的通用改进再脱敏为 `feedback-input.json` / 台账条目走本 skill（O10）。`$efe-review` 负责审核/验收执行，本 skill 只负责 O10 脱敏回馈，不执行代码/视觉审核。私有项目细节、会话原文与原始证据绝不进入公开包；无通用改动输出 `no_upstream_change`。

## 输入约定

在项目根提供以下任一输入（默认自动发现；也可用 `--input` / `--ledger` 指定项目根内相对路径）：

1. **`feedback-input.json`**（推荐，模板见 `templates/feedback-input.json`）：
   - 必填（无改动时除外）：`discovery`（脱敏缺陷）、`root_cause`（根因）、`minimal_repro`（最小复现，文本或项目内相对文件路径）、`regression_case`（回归用例，文本或项目内相对文件路径）、`rule_change`（通用规则/模板/检查器改动）、`verification`（或 `retest`，验证结果）。
   - 可选：`change_files`（通用公开仓相对路径数组）、`patch_path`（项目根内相对路径，git diff/format-patch）、`patch_summary`、`absorption`、`version`、`sanitization_notes`、`branch`、`lesson_id`/`lessons`（仅通用 `L-xxx` 形式）。
   - 无改动：`no_upstream_change: true` + 非空 `rationale`；不得同时提供 `patch_path`/`change_files`/`rule_change`/`patch_summary`。
2. **`lessons-ledger.tsv`**（项目内台账）：至少含 `lesson_id`、`defect`、`root_cause`、`fix_layer`、`landing`、`status`；可选 `minimal_repro`、`regression_case`、`rule_change`、`verification`、`patch_path`、`patch_summary`、`absorption`、`version`、`sanitization_notes`、`branch`。默认选最后一条 `status` 为 `verified`/`landed`/`in-progress` 且有 `fix_layer`/`landing` 的记录；`--lesson-id L-001` 可指定。没有可通用化改动时输出 `no_upstream_change` + rationale。`owner`/`verified_by` 不进入公开包，且不得含真实人员姓名（用角色占位或脱敏）。

> 私有项目实现、私有报告、原始业务数据、真实项目/客户/人员信息、内部代号、私有路径与凭据不要放入上述输入；工具会拒绝，但人工复核仍是最后一道关。

## 一键命令（离线优先）

```bash
# 1) 生成脱敏回馈包并停在待人工（默认；不调用 gh、不 push、不开 PR、不合并、不改 main）
python3 tools/efe_feedback.py --root <项目根> --json

# 2) 只演练授权提交（不调用 gh、不 push、不开 PR）
python3 tools/efe_feedback.py --root <项目根> --authorized-submit --human-confirmed --dry-run --json

# 3) 人类确认脱敏并授权后，才可调用已登录 gh 向 pjki100/engineeringfence 发公开 PR
python3 tools/efe_feedback.py --root <项目根> --authorized-submit --human-confirmed --json
```

可选：`--out efe-output/feedback`（默认）、`--input`、`--ledger`、`--lesson-id`、`--repo pjki100/engineeringfence`、`--base main`、`--upstream-checkout <clean-clone>`（提交时复用干净检出；工具不会覆盖有未提交改动的检出）。

## 输出物（默认 `efe-output/feedback/`）

- `feedback.md`：脱敏回馈包（发现、根因、最小复现、回归用例、通用改动、验证、脱敏检查、吸收、提交状态与待人工）。
- `feedback.json`：机器可读包，含 `status`、`sanitization`、`submission`、`o10_patch`（可直接填入 O10 `details.patch`）、`o10_ready`、`pending_human`。
- `minimal-repro.md`、`regression-case.md`：脱敏后的最小复现与回归用例（O10 证据路径）。
- `patch-summary.md`：可选 patch 摘要与改动文件/统计。
- `patch.diff`：仅当输入提供合法、脱敏且路径越界检查通过的通用 patch 时生成。
- `pr-body.md`：仅含通用脱敏内容的公开 PR 描述草稿。
- `pending-human.md`：待人工清单（复核脱敏、确认授权、合并审批等）。
- 被拒绝/阻塞时：只写 `rejected.json`（含规则与字段，不回显敏感原值），清理旧的可提交输出，**不生成** `feedback.md`/`feedback.json`/`patch.diff`/`pr-body.md`。

## 脱敏与越界检查（必须全部通过）

自动拒绝并停在待人工/拒绝态，不生成可提交内容：

- **私有路径**：Windows 盘符/UNC/用户目录/Unix 私有根目录、`~/`、`../` 路径穿越、文件 URI、内部系统路径；`change_files` 与 patch 触及路径必须属于通用公开仓允许路径（`tools/`、`profiles/`、`skills/`、`templates/`、`docs/`、`tests/`、`examples/`、`.github/` 或根清单文件），拒绝 `skills/workbuddy/` 等第三方目录。
- **内部代号/编号**：非通用前缀的「大写字母-数字」内部编号、Capy 线程/用户标识、`内部代号/项目代号/codename` 标注；通用公开编号（如 `L-001`、`HC-03`、`AD-01`、`SIM-01`、`UTF-8`）允许。
- **真实项目/客户/人员数据**：非 `example.*` 邮箱、手机号、身份证件号、真实姓名/客户/患者/联系人标注、条码/病历号/住院号/订单号等。
- **凭据**：GitHub/Slack/云密钥前缀、私钥块、JWT、带口令 URL、Bearer/Basic 凭据、口令/令牌/密钥赋值。
- **原始业务数据**：长数字业务标识、多行 CSV/TSV/表格型原始数据、超限输入。
- **私有网络**：内网 IP（10/8、172.16/12、192.168/16、169.254/16）与内部主机名。
- **Patch 边界**：必须含 `diff --git`，拒绝二进制 patch、越界路径、私有路径、凭据/原始数据；patch 必须能干净应用到上游 base。

**无法确认脱敏时停在待人工**：即使自动扫描通过，包也默认是 `sanitized_pending_human`，不是已提交；提交前必须人工复核并显式确认。

## 无改动可回馈（`no_upstream_change`）

确实没有可通用化的围栏改进时，输出 `status=no_upstream_change` + `rationale`（`feedback.md`/`feedback.json`），**不生成 patch、不调用 gh、不伪造 PR**；退出码 `3`。O10 可据此标 `not_applicable`（`no_upstream_change=true` + `rationale` + 证据）。

## 授权提交与边界

- **默认不自动提交**：不 push、不开 PR、不合并、不改 main。只有人类复核 `feedback.md`/`pr-body.md`/`patch.diff` 并显式传入 `--authorized-submit --human-confirmed` 时，才调用已登录 `gh` 向 `pjki100/engineeringfence` 发公开 PR。
- **无主仓写权限**：自动走 fork（`<login>/engineeringfence`）并在 PR 中记录 `upstream_access=fork`、`fork_repo`；fork/推送/PR 失败时保留本地 patch 并标待提交（`pr_submitted=false`、`merge_status=not_submitted`），不得写成已提交。
- **PR 内容**：只含通用脱敏内容；提交前再次校验 patch 路径与脱敏规则；提交记录 `base`/`head`/`pr_url`/`merge_status`（`open` 即已提未合并，绝不写 `merged` 除非人类后续回填）。
- **不合并/不改 main**：工具不调用 `gh pr merge`，不向 `main`/`master`/base 推送，不 force push。
- **O10 对齐**：`feedback.json` 的 `o10_patch` 遵循 `profiles/delivery/check.py` 的 O10 字段；`not_submitted` 时 `pr_url=""`、`pr_submitted=false`、`pr_url_backfill="pending"`、`local_patch_is_not_pr=true`，O10 不能为 `pass`；PR 已提可记 `merge_status=open`（未合并）；`report_stage=acceptance` 需已提交 PR。

## 退出码

| 退出码 | 含义 |
| --- | --- |
| `0` | 生成脱敏回馈包（待人工）/ dry-run 计划 / 公开 PR 已创建（open，未合并） |
| `1` | 拒绝/阻塞：脱敏或越界检查失败、缺输入/字段、提交未完成（不留下可提交内容或保留本地 patch 标待提交） |
| `2` | 用法/IO/JSON 错误、输出目录越界、分支名非法 |
| `3` | `no_upstream_change`（无改动可回馈；不伪造 patch/PR） |

## 必须运行脚本与人工审批

- 运行：`python3 tools/efe_feedback.py --root <项目根> --json`；提交前先 `--dry-run` 复核，再由人类确认授权。
- 人工审批：脱敏复核、公开提交授权、合并/发布、版本吸收；工具自动完成 ≠ 人类确认/授权/合并批准。
- 本 skill 是流程指引，不能自动强制门禁；门禁由脚本退出码、CI 与人工审批执行。细则见 `docs/09-delivery-outputs.md`、`profiles/delivery/README.md`。
