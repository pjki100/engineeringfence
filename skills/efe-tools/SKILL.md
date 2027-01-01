---
name: efe-tools
description: "EFE 工具与执行层：桌面/浏览器取证与自动化协作的围栏约束——computer use（桌面截图/点击/键盘）、Ego Lite（浏览器自动化/截图/断言/视口）、Orca CLI（浏览器/桌面）、OpenSkyDrive（开源语音+屏幕控制，macOS 实验性）、automation/incoming webhook、飞书/应用内人机通道、模型路由，以及可选属性/对抗工具（Bombadil、Hegel 等，不设强制依赖）与 Capy 只读子代理/线程路由。工具失败记 BLOCKED_TOOL 不判 PASS/FAIL，保留原始错误与恢复尝试，截图脱敏，同页依赖动作串行，自动化不得绕过门闸自动合并。用户要选用取证工具、接入自动化/通知、处理工具失败或做环境补齐时使用。项目已激活 EFE 时后续无需再次 $efe；用户说“截图/浏览器自动化/桌面取证/飞书通知/工具失败 BLOCKED_TOOL/缺失工具/环境补齐”时使用。"
---

# EFE · 工具与执行层

> **已激活项目自动接续**：项目存在 `efe-output/efe-active.json` 或 EFE 产物时，用户后续请求无需再次输入 `$efe`；按 [docs/11-auto-trigger-matrix.md](../../docs/11-auto-trigger-matrix.md) 与当前 `efe-output/` 阶段直接接续本技能，保留门禁/证据/人工审批。

仓库：https://github.com/pjki100/engineeringfence 。依据：`docs/05-agent-invocation.md`、`docs/03-three-gates.md` §4.5。工具只是执行手段，**不改变红线与门闸**；具体平台能力以你使用的平台文档与实际验证为准，不虚构能力，也不假设每个团队都已具备这些工具。

## 适用场景

- 需要真实界面取证、截图对比、回归（桌面或浏览器），或接入定时/事件自动化、人机通知通道。
- 需要选择模型路由，或处理工具超时/失败/权限问题。
- 不适用：用工具结果替代 `tools/fence_gate.py` / `tools/fence_profiles.py`、人工审核与人类审批；工具不可用时应如实记 `BLOCKED_TOOL` 并回退/上报，而不是编造结果。

## 工具与围栏要求

| 工具 / 机制 | 用途 | 围栏要求 |
| --- | --- | --- |
| computer use | 桌面截图 / 点击 / 键盘 | 操作前确认窗口与状态；截图脱敏；失败保留原始错误；同桌面实例串行 |
| Ego Lite | 浏览器自动化、截图、断言、视口 / resize 实测 | 同一页面依赖动作串行；`fill()` 成功不等于覆盖键盘事件链；工具失败记 `BLOCKED_TOOL`；Ego 仅作浏览器工具 |
| Orca CLI | 浏览器 / 桌面操作 | 与 Ego 一样保留原始错误与恢复尝试；失败记 `BLOCKED_TOOL` |
| OpenSkyDrive | 开源语音 + 屏幕控制（macOS，实验性） | **实验性工具，不作为唯一取证路径**；失败时回退到其他工具；未验证能力如实标注 |
| automation + incoming webhook | 定时巡检、外部事件唤醒、机制评审提醒 | 自动化产出写入台账/报告；**不得绕过门闸自动合并**；外部唤醒内容先核实再执行 |
| 飞书 / 应用内消息 | 决策、进度、验收清单、异常上报 | 只传脱敏摘要；不传凭据、敏感数据、私有网络地址；人类决策留痕（decision-log / handoff / 报告） |
| 模型路由 | 按场景选模型（实现 / 研究 / 视觉 / 非 Web 入口） | 只决定由谁执行，不改变红线与门闸；换模型不豁免审核与证据；注意入口限制与数据边界 |

## 硬约束

- **工具可用性前置检查**：调用 `$efe` 先运行 `tools/efe_preflight.py`，输出 `efe-output/preflight.md/json` 表格（必需/按栈需要/可选/平台限制）；缺失必需或按栈需要工具时提醒安装或回退，并记 `BLOCKED_TOOL`/降级说明，不把工具缺失当业务失败、不伪造可用或 PASS。
- **缺工具先确认再补齐**：preflight 缺失必需/按栈需要工具时加载 `$efe-env-setup`：读取 `preflight.md/json` 列出缺失/不可用/待人工确认工具、必要性与影响，向用户说明将安装什么、用什么包管理器/版本管理器、影响范围并取得确认后再安装，安装后重新运行 `tools/efe_preflight.py` 与相关 profile 验证版本/状态并记录证据；**未确认不得静默安装或改全局环境**，失败/拒绝/受限保留 `BLOCKED_TOOL`/降级说明并继续离线步骤，不伪造 PASS。
- **工具失败与业务失败分开**：`ERROR / TIMEOUT / BLOCKED_TOOL` 映射为 BLOCKED，**不判 PASS / FAIL，也不折算通过**；有明确断言不符才是 FAIL。
- **保留原始错误与恢复尝试**：记录原始错误信息、已尝试的恢复步骤、最终状态与负责人；不把工具超时当 PASS / FAIL。
- **截图与证据脱敏**：只存脱敏摘要 / 哈希 / 安全引用；不写敏感个人信息、业务标识明文、凭据、私有网络地址；截图可打开且路径有效。
- **串行约束**：同一桌面实例 / 桌面锁串行；同一页面依赖动作串行；同一核心记录单写端；同一文件单 owner；集成期间不并行重启服务或跑写用例。
- **computer use 前置确认**：操作前确认目标窗口、当前状态与输入焦点，避免误操作其他窗口或共享桌面；关键动作前后留证据。
- **自动化边界**：automation / incoming webhook 可以触发巡检、提醒、报告与脱敏回馈，但**不得绕过门闸自动合并、自动发布或自动放权**；合并/发布仍需人类审批。
- **人机通道**：升级到人类按 `docs/03-three-gates.md` §4.5 条件执行，写清已尝试 / 缺什么 / 需要人做什么；人类未回复前不推进依赖该决策的不可逆步骤；人类意见与决定必须留痕，不虚构。
- **模型路由**：部分模型只能在特定入口使用，不支持的推理档位会失败而非降级；免费/无零数据保留（No ZDR）模型不得输入凭据、敏感个人数据、客户敏感数据或私有网络地址；敏感数据改用付费 ZDR、BYOK 或脱敏摘要；视觉复审使用不同模型/底座，避免自我复核。

## 可选工具与子代理路由（不设强制依赖）

| 能力 | 用法 | 围栏要求 |
| --- | --- | --- |
| Bombadil（可选） | Web/终端 UI 属性测试与随机探索（extract state → check properties → choose action → wait → repeat）；复现/收缩/trace 调查 | 项目本地可执行或 devDependency 优先；不全局安装、不随插件分发二进制；运行有界（seed/次数/时间）；失败 trace 保留；缺失记 `BLOCKED_TOOL`/未运行，不判 PASS/FAIL；不替代 `flow_verify`/`ui_compare`/人工验收；用法见 `$efe-adversarial` |
| Hegel / PBT 库（可选） | 属性测试（accept/reject、roundtrip、不变量）；优先项目已有测试栈（proptest/quickcheck/fast-check/jqwik 等） | 不弱化/删除失败属性；不加 tolerance hack；独立对抗审查由不看测试的 fresh agent/线程执行；审查清单见 `$efe-adversarial/references/pbt-review-checklist.md` |
| Capy 子代理 / 只读线程 | 代码理解与批判的多角度只读探索（`$efe-how`）、验证 skill 维护的源码波（`$efe-verify`）、独立对抗审查（`$efe-adversarial`） | 只读 brief 自包含；优先 `subagent.create` + `machine: "shared"` 或只读线程；无权限/不支持时串行并如实标注；大输出解析放子代理，主线程留摘要；不伪造并行结果 |
| 模型路由 | 探索/解释/批判/视觉复审按场景选模型或不同底座 | 只决定由谁执行，不改变红线与门禁；不写死模型 slug；视觉复审与对抗审查避免同一模型自审；免费/No ZDR 模型不输入敏感数据（见 §模型路由） |

- **可选工具不是必需项**：preflight/项目计划中可把 Bombadil/Hegel 标为可选；缺失时记录未运行原因与替代方案（手写属性/边界枚举/现有 E2E），不把工具缺失当业务失败，也不伪造通过。
- 不执行外部未知脚本；外部工具使用前核对项目实际安装版本、帮助与许可，不假设新版选项存在。

## 证据与升级模板

```text
工具运行记录：
- 工具/版本/入口：<computer use | Ego Lite | Orca CLI | OpenSkyDrive | automation | ...>
- 目标与状态：<页面/窗口/URL/状态；computer use 前置窗口确认>
- 命令/动作：<脱敏后的动作或脚本路径>
- 结果：PASS | FAIL（断言不符）| BLOCKED_TOOL（ERROR/TIMEOUT）
- 原始错误与恢复尝试：<原始错误摘要；已尝试步骤；回退工具>
- 证据：<脱敏截图/日志/布局 JSON 路径与哈希>
- 需要人做什么：<无 / 具体事项与 owner>
```

- 工具失败或能力未验证时：记 `BLOCKED_TOOL` + 已尝试 + 缺什么 + 需要人做什么，不编造结果、不冒充已通过。
- 自动化的输出必须落到台账/报告（如 `lessons-ledger.tsv`、`QUALITY_GATE_REPORT.md`），并遵守 `ownership.tsv` 与门闸检查。

## 必须运行脚本与人工审批

- 工具结果不能替代 `tools/fence_gate.py`、`tools/fence_profiles.py`、profile 检查、CI 与独立审核；门禁仍由脚本退出码与人工审批执行。
- 必须人工审批：凭据/TLS、真实账号、范围/基线变更、真实外部对接/设备、临床/财务/发布签认、不可逆动作、合并/发布、信任升级。
- 本 skill 只是流程指引，**不能自动强制门禁**；细则见 `docs/05-agent-invocation.md`、`docs/03-three-gates.md`、`skills/efe-how/SKILL.md`、`skills/efe-verify/SKILL.md`、`skills/efe-adversarial/SKILL.md`、`skills/efe-env-setup/SKILL.md` 与 `THIRD_PARTY_NOTICES.md`。
