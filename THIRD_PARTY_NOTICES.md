# Third-Party Notices（第三方来源与许可归属）

本仓库（Engineering Fence / EFE）的 `skills/efe*`、`docs/`、`templates/` 与测试为原创或基于公开实践改编，根 `LICENSE` 为 MIT（版权归 Yang Chen）。以下列出本版整合外部技能包时学习、改编的来源、版权与许可边界。**外部仓库未整体复制进本仓库**；未执行外部未知脚本，未引入外部二进制为强制依赖。

> 说明：`skills/workbuddy/` 是另一组第三方收录技能（版权归原作者，不在本仓库 MIT 范围），见 [`skills/workbuddy/README.md`](./skills/workbuddy/README.md)，不在下表范围内。

## 1. 来源与改编边界

| 来源 | 仓库 / 路径 | 许可与版权 | 本仓库学习/改编的内容 | 落地文件（示例） |
| --- | --- | --- | --- | --- |
| **pstack** | <https://github.com/cursor/plugins/tree/main/pstack>（独立镜像 <https://github.com/backnotprop/pstack>） | MIT，Copyright (c) 2026 Lauren Tan（`pstack/LICENSE`；`cursor/plugins` 顶层无 LICENSE，仅引用 `pstack/` 子目录） | 场景 playbooks（feature / bug-fix / investigation / refactor / perf / visual parity / multi-phase-plan / opening-a-pr / shipping / overnight / figure-it-out / session pickup / pause safely / authoring-a-skill）、`create-verification-skill` / `maintain-verification-skill` 的验证 skill 与 feature map 做法、`how` 的批判结构、`blast-radius` 的安全事实证明、`interrogate` 的对抗审查规则、`correct` / `no-comments` / `reflect` 的固化与学习理念、`principle-*` 工程原则；**全部改写为中文并结合 EFE 门禁/红线，不照搬原文或平台专属工具/模型 slug** | `skills/efe-playbooks/`、`skills/efe-verify/`、`skills/efe-how/`、`skills/efe-adversarial/`、`skills/efe-review/`、`skills/efe-rsi/references/learning-loop.md`、`docs/10-engineering-principles.md` |
| **how** | <https://github.com/poteto/how> | MIT，Copyright (c) 2026 Lauren Tan | 代码解释与批判的双模式（简单单代理 / 复杂 2–4 并行探索角度；先解释后多 critic；critic rubric 六镜头；lead 四类裁决）；改写为中文并适配 Capy 子代理/线程与 EFE 只读流程 | `skills/efe-how/SKILL.md`、`skills/efe-how/references/critique-rubric.md`、`skills/efe-how/references/prompts.md` |
| **brainmaxxing** | <https://github.com/poteto/brainmaxxing> | MIT，Copyright (c) 2026 Lauren Tan | 持久记忆与学习循环（reflect / ruminate / meditate）、高信号/高频/高影响质量门槛、路由到结构强制、16 条工程原则与索引思路；融入 EFE `lessons-ledger.tsv` / RSI / 信任曲线 / O08 / O10，**不另起一套台账** | `skills/efe-rsi/references/learning-loop.md`、`docs/04-self-loop.md`、`docs/10-engineering-principles.md` |
| **noodle** | <https://github.com/poteto/noodle> | MIT，Copyright (c) 2026 Lauren Tan | 多 agent 编排与角色分工（lead/teammate/review 分离、one plan at a time、失败时间盒、跨提供方审查）、plan/execute/quality/refine/review/adversarial-review/testing/debugging 流程纪律、skill authoring 原则、UI/交互质量（frontend-design / interaction-design / make-interfaces-feel-better）的实用检查；改写为中文并映射 EFE 门禁，不引入 Noodle 运行时或自动合并 | `skills/efe-playbooks/`、`skills/efe-swarm/SKILL.md`、`skills/efe-review/references/ui-quality-checklist.md`、`docs/10-engineering-principles.md` |
| **bombadil** | <https://github.com/antithesishq/bombadil> | MIT，Copyright (c) 2024 Antithesis（`LICENCE`） | Web/终端 UI 属性测试与随机探索模型（extract state → check properties → choose action → wait → repeat）、属性/动作生成器/复现/收缩/trace 调查流程；`hegel` 属性测试与 `hegel-review` 审查清单（MIT，同仓库 `.agents/skills/`）；作为**可选能力**引用，不随附二进制、不设强制依赖 | `skills/efe-adversarial/SKILL.md`、`skills/efe-adversarial/references/bombadil-optional.md`、`skills/efe-adversarial/references/pbt-review-checklist.md` |
| **verification-skill-example** | <https://github.com/poteto/verification-skill-example> | **无 LICENSE 文件**（仓库 README 自称 private reference / heavily fictionalized example） | 只学习**结构与做法**：项目本地验证 skill（launch/doctor/drive/prove/cleanup）+ 按功能分文件的行为级 feature map（四问：存在什么 / 用户如何到达 / 如何驱动 / 哪里容易骗人）、sweep 顺序、proof bar、随代码维护；**未复制其任何原文、示例应用名/虚构内容、路径或脚本**，模板与技能正文均为独立中文改写 | `skills/efe-verify/SKILL.md`、`templates/verify-skill.md`、`templates/verify-feature.md`、`templates/verify-features-index.md` |

## 2. MIT License 文本

以下 MIT 许可文本适用于上表中标记为 MIT 的来源（各自版权行见上表）：

```text
MIT License

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

## 3. 核查记录

- 核查日期：2026-12-31；只读克隆到本地临时目录（`~/.capy/work/efe-ext/`）阅读，未提交进本仓库。
- 已核对许可文件：`brainmaxxing/LICENSE`、`how/LICENSE`、`noodle/LICENSE`、`cursor-plugins/pstack/LICENSE`、`bombadil/LICENCE` 均为 MIT；`verification-skill-example` 无 LICENSE 文件（因此未复制原文）；`cursor-plugins` 顶层无 LICENSE，仅使用 `pstack/` 子目录内容。
- 本仓库未分发 Bombadil / Hegel / Noodle 的源码或二进制；文中命令与工具名仅作可选集成参考，使用前以项目实际安装版本与许可为准。
