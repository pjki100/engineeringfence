---
name: efe-env-setup
description: "EFE 环境补齐：读取 efe-output/preflight.md/json，列出缺失/不可用/待人工确认的工具及必要性、影响与推荐安装方式；安装或修改系统/项目环境前必须向用户说明将安装什么、用什么包管理器/版本管理器、影响范围并取得用户确认（用户已明确授权“帮我装好”可视为同意；没有确认不得静默安装或改全局环境）。覆盖 Windows/macOS/Linux 的 Node/nvm/corepack/pnpm/yarn、Python/uv/pip、Java/Maven、Docker、浏览器等；优先官方/受信任包管理器与用户级/项目级安装，避免未经批准的 sudo/admin/curl|sh/未知脚本，不打印凭据，不执行目标项目未知脚本；安装后重新运行 tools/efe_preflight.py 与相关 profile 验证版本/状态并记录证据，失败/拒绝/受限时保留 BLOCKED_TOOL/降级说明并继续可执行离线步骤，不伪造 PASS。用户说“环境补齐/缺失工具/缺工具/帮我装环境/安装依赖/配置 Node/Python/Java/Docker/浏览器”时使用。项目已激活 EFE 时后续无需再次 $efe；用户说“环境补齐/装工具/补依赖/工具缺失”时使用。"
---

# EFE · 环境补齐（`$efe-env-setup`）

> **已激活项目自动接续**：项目存在 `efe-output/efe-active.json` 或 EFE 产物时，用户后续请求无需再次输入 `$efe`；按 [docs/11-auto-trigger-matrix.md](../../docs/11-auto-trigger-matrix.md) 与当前 `efe-output/` 阶段直接接续本技能，保留门禁/证据/人工审批。

仓库：https://github.com/pjki100/engineeringfence 。依据：`tools/efe_preflight.py`、`docs/11-auto-trigger-matrix.md`、`docs/05-agent-invocation.md`、`docs/03-three-gates.md`。本技能只补齐**前置工具环境**，不改变任何门禁/退出码/人工审批边界。

## 适用场景

- `efe-output/preflight.md/json` 显示缺失/不可用/待人工确认的必需或按栈需要工具（`status=blocked` 或 `missing_required` 非空），需要向用户解释并补齐环境。
- 用户明确要求“环境补齐/缺工具/帮我装环境/安装依赖/配置 Node、Python、Java、Docker 或浏览器”。
- 不适用：未经用户确认静默安装或修改全局环境；盲目安装可选工具；执行目标项目未知脚本；用安装工具替代门禁、证据与人工审批。

## 输入与输出

- **输入**：`efe-output/preflight.md` 与 `efe-output/preflight.json`（不存在时先运行 `python3 tools/efe_preflight.py --root . --out efe-output --json`，preflight 本身离线只读、不安装）。
- **读取字段**：`summary.status`、`summary.missing_required`、`summary.next_actions`、`tools[].id/name/necessity/necessity_label/required_now/status/status_code/version/impact_if_missing/suggestion/notes`；区分 `unavailable` / `not_detected` / `manual_confirm` / `platform_limited`。
- **输出**：
  1. **补齐计划表**：缺失/不可用/待人工确认工具、必要性（必需/按栈需要/可选/平台确认）、当前状态、为什么需要、缺失影响、推荐安装方式、包管理器/版本管理器、安装范围（用户级/项目级/系统级）、验证命令。
  2. **用户确认记录**：确认人/时间/批准安装的工具与范围/是否包含系统级或管理员操作；可写入 `decision-log.tsv`、报告或待人工清单。
  3. **安装证据**：执行过的命令、版本管理器/包管理器、退出码、安装前后版本与路径（脱敏，不含凭据）、网络下载摘要。
  4. **复检结果**：重新运行 `tools/efe_preflight.py` 的 `preflight.md/json` 前后对比、相关 profile 验证输出；未补齐项保留 `BLOCKED_TOOL`/降级说明与负责人。
  5. **剩余边界**：被拒绝/失败/受限项、未验证范围、需要用户或管理员做什么；不伪造 PASS。

## 必须先取得用户确认（硬门禁）

在安装或修改任何系统/项目环境前，必须向用户明确说明并取得确认：

- **将安装什么**：工具名、目标版本（按项目 `engines`/构建文件/规范）、来源（官方/受信任包管理器/版本管理器）、是否含浏览器或二进制下载。
- **用什么包管理器/版本管理器**：例如 `winget`/`scoop`/`nvm`/`fnm`/`volta`/`corepack`、`brew`、`apt`/`dnf`、`uv`/`pip`/`venv`、`sdkman`/`mise`、`Docker Desktop` 等；说明为何选它以及替代方案。
- **影响范围**：用户级还是项目级（优先），是否会改 `PATH`/shell profile/环境变量/全局包目录/系统服务/注册表/锁文件；是否需要管理员或 `sudo`；如何回滚/卸载。
- **不会做什么**：不安装未批准的可选工具；不执行目标项目未知脚本；不打印或记录凭据；不改生产/合并发布；不绕过门禁。
- **确认规则**：用户明确回复同意（例如“确认安装/帮我装好/装吧”）才可执行；用户已明确授权“帮我装好”可视为对已说明工具与范围的同意，但若范围升级到系统级/管理员权限或新增工具，需再次确认。没有确认不得静默安装、不得擅自修改全局环境、不得自动联网下载。
- **拒绝/未回复**：停止安装路径，保留 `BLOCKED_TOOL`/降级说明，继续可执行的离线静态检查与文档步骤，并写清需要用户决定什么。

## 平台与安全约束

- 支持 Windows / macOS / Linux 常见环境；优先官方或受信任包管理器与版本管理器，优先**用户级/项目级**安装（如 nvm/fnm/volta、`uv` 用户级、项目 `.venv`、项目 `node_modules`、`corepack`、`sdkman`、`mise`），系统级/全局安装需用户明确批准。
- **禁止未经批准**的 `sudo`/管理员提权、`curl ... | sh`/`wget ... | sh`、未知来源脚本/二进制、修改系统 PATH/注册表/全局配置、关闭安全策略、修改用户全局安装目录；必须使用时先说明风险并取得明确批准，优先官方替代方案。
- 不打印凭据：不打印、不记录、不回显凭据/token/私钥/环境变量值；不把 `.npmrc`/`.pypirc`/代理凭据内容贴进日志或报告。
- 不执行目标项目未知脚本（包括未审查的 `postinstall`/构建脚本）；只运行经用户授权的官方包管理器命令、版本检查与 EFE 可信脚本；项目内安装依赖前先确认锁文件与包管理器一致。
- 不新增 EFE 工具仓外部依赖、不修改本插件仓库；不改变 `fence_gate.py`/`fence_profiles.py`/`efe_preflight.py` 的门禁语义、退出码与人工审批边界。
- 不盲目安装可选工具：只按 preflight 的 `required_now=true`、必需/按栈需要或用户明确要求行动；可选/平台限制工具缺失属正常情况，记录替代方案即可。

## 常见工具补齐参考（按 preflight 实际缺失项选择）

| 类别 | 工具 / 版本管理器 | 推荐方式（需用户确认后） | 验证 / 注意事项 |
| --- | --- | --- | --- |
| Node / 前端 | Node.js、nvm / nvm-windows / fnm / volta、corepack、pnpm、yarn | 按项目 `engines` 与锁文件选版本；优先 nvm/fnm/volta 用户级；`corepack enable pnpm`/`yarn` 可能改 shim，先说明影响；项目依赖用锁文件对应包管理器安装 | `node --version`、`npm/pnpm/yarn --version`；不擅自切换锁文件对应包管理器；Windows 注意管理员权限与 PowerShell 执行策略，macOS/Linux 注意 shell profile 修改范围 |
| Python | Python 3.10+、`uv`、`pip`、`venv` | 优先系统/官方安装器或 `uv` 用户级；项目用 `.venv` 或 `pip --user`，避免污染系统 Python；`uv` 安装脚本如用 `curl|sh` 需先说明并取得明确批准，优先包管理器或官方安装器 | `python3 --version`、`uv --version`、`pip --version`；不打印 pip 配置中的凭据；不执行目标项目未知脚本 |
| Java / 构建 | JDK（Temurin/Adoptium/发行版）、Maven、Gradle | 按项目要求版本安装 JDK；用户级 `JAVA_HOME` 或版本管理器（sdkman/mise）；优先项目自带 `mvnw`/`gradlew`；Maven 本地仓库缓存只读复用 | `java -version`、`mvn -version`、`gradle --version`；改 `JAVA_HOME`/PATH 前说明范围；系统包管理器安装需 sudo/管理员批准 |
| Docker | Docker Desktop / Docker Engine / compose | Windows/macOS 用官方 Docker Desktop（管理员安装需批准）；Linux 用发行版官方仓库/包管理器（sudo 需批准）；说明 daemon 启动、用户组变更与资源影响 | `docker --version`、`docker compose version`；daemon 未运行/无权限记 `BLOCKED_TOOL` 并写清需人工处理；不自动拉取大型镜像或改生产配置 |
| 浏览器 | Chrome / Chromium / Edge、Playwright 浏览器 | 优先系统已有或官方安装器/发行版包（winget/brew/apt 等需批准）；Playwright 浏览器下载仅在项目/授权环境、确认磁盘与网络后执行，不全局安装 | 检查可执行路径与版本；`ui_compare`/`flow_verify` 只消费证据，不启动浏览器；下载失败/受限保留 `BLOCKED_TOOL`，可回退 Edge/computer use/Ego/Orca |
| 其他（可选/平台） | gh、k6、JMeter、Ego Lite、Orca CLI、mp-headless-runtime、微信开发者工具 CLI | 仅在必需/按栈需要或用户要求时安装；可选工具缺失记录未运行与替代方案；微信开发者工具需 GUI/登录/服务端口，通常标待人工确认 | 只检测路径/版本；不假设平台内置能力；工具失败记 `BLOCKED_TOOL` 不判 PASS/FAIL |

## 标准工作流

1. **读取 preflight**：读 `efe-output/preflight.md/json`；若不存在，先运行 `python3 tools/efe_preflight.py --root . --out efe-output --json`（只读离线，不安装）。
2. **列出缺口**：提取 `missing_required`、必需/按栈需要的 `unavailable`/`not_detected` 与 `manual_confirm`/`platform_limited`；写清必要性、影响、推荐安装方式与替代/降级方案；可选工具单列，不默认安装。
3. **生成补齐计划并询问用户**：按上文“必须先取得用户确认”逐项说明将安装什么、包管理器/版本管理器、版本、用户级/项目级/系统级影响范围、网络/磁盘/权限需求与回滚；请求明确确认；记录确认结果。未确认/拒绝 → 保留 `BLOCKED_TOOL`/降级说明，继续离线步骤并结束安装路径。
4. **执行已批准安装**：只执行用户确认范围内的官方/受信任包管理器命令；优先用户级/项目级；需要 sudo/管理员/全局修改时再次确认；捕获命令、退出码、版本与脱敏输出；不打印凭据、不执行目标项目未知脚本、不安装未批准工具。
5. **复检与验证**：重新运行 `python3 tools/efe_preflight.py --root <项目根> --out efe-output --json`，对比前后状态/版本；如项目配置了 `fence-profiles.json`，运行相关 profile 或 `python3 tools/fence_profiles.py --root . --manifest fence-profiles.json --json`（正式验收才加 `--require-acceptance`）；验证工具版本与状态，记录证据路径。
6. **收尾与失败处理**：更新补齐记录/`pending-human.md`（若存在）与决策日志；补齐项标可用并附证据；失败/拒绝/受限项保留 `BLOCKED_TOOL`/降级说明、原始错误摘要、已尝试步骤、替代方案与负责人；继续可执行的离线静态检查/文档步骤；**不伪造 PASS、不把工具缺失当业务失败、不把未复检写成已补齐**。

## 命令参考（仅在用户确认后执行安装类命令）

```bash
# 只读：生成/刷新 preflight 表（不安装、不联网）
python3 tools/efe_preflight.py --root <项目根> --out efe-output --json

# 复检：查看项目 profile 状态（不执行目标项目脚本）
python3 tools/fence_profiles.py --root <项目根> --manifest fence-profiles.json --json
```

- 安装命令按平台/包管理器选择（示例占位，实际执行前必须逐项获得用户确认）：`winget`/`scoop`/`brew`/`apt`/`dnf`、`nvm`/`fnm`/`volta`、`corepack`、`uv`/`venv`、`sdkman`/`mise`、Docker 官方安装方式；不要直接复制未确认的命令或脚本。
- 复检时保留 `preflight.md/json` 前后差异；若复检仍 blocked，继续按 `next_actions` 给出下一步或人工处理项。

## 反例（禁止）

- 未向用户说明并取得确认就静默安装、自动 `winget/brew/apt install`、执行 `curl|sh`、`sudo`/管理员提权或修改全局 PATH/注册表/全局包。
- 把用户一句“帮我装好”扩大为任意工具、任意系统级修改或额外下载；范围变化不重新确认。
- 打印/记录凭据、token、私钥、`.npmrc`/`.pypirc` 内容；执行目标项目未知脚本或未审查的 `postinstall`。
- 盲目安装可选工具（k6/JMeter/Ego/Orca/Playwright 浏览器等）或把平台能力当命令行工具；不必要地改全局环境。
- 安装失败/用户拒绝/权限受限仍声称环境已补齐或伪造 PASS；把 `BLOCKED_TOOL` 当业务失败；未重新运行 preflight/相关 profile 就写完成；删除或弱化既有门禁与退出码。

## 必须运行脚本与人工审批

- 必须运行：安装前/后的 `tools/efe_preflight.py`；相关 profile 复检（如配置）；证据写入报告/决策日志/待人工清单。
- 人类审批：任何安装或环境修改前的明确确认；系统级/管理员/sudo/全局配置修改需再次确认；凭据/TLS、真实外部系统、合并/发布、生产写入仍按 EFE 红线由人类审批。
- 本 skill 是流程指引，不能自动强制门禁；门禁由脚本退出码、CI 与人工审批执行。细则见 `docs/11-auto-trigger-matrix.md`、`docs/05-agent-invocation.md`、`docs/03-three-gates.md`、`skills/efe-tools/SKILL.md`、`skills/efe-profiles/SKILL.md`。
