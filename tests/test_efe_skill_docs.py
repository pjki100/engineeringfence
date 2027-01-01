#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Consistency tests for EFE skill docs, templates, plugin metadata and third-party notices."""
from __future__ import annotations

import json
import re
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SKILLS_DIR = REPO_ROOT / "skills"
DOCS_DIR = REPO_ROOT / "docs"
TEMPLATES_DIR = REPO_ROOT / "templates"


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def efe_skill_dirs():
    return sorted(p for p in SKILLS_DIR.iterdir() if p.is_dir() and re.fullmatch(r"efe(-[a-z0-9-]+)?", p.name))


def markdown_files():
    files = [REPO_ROOT / "README.md", REPO_ROOT / "THIRD_PARTY_NOTICES.md"]
    files.extend(sorted(DOCS_DIR.glob("*.md")))
    for d in efe_skill_dirs():
        files.extend(sorted(d.rglob("*.md")))
    files.extend(sorted(TEMPLATES_DIR.glob("verify-*.md")))
    return [f for f in files if f.is_file()]


class TestPluginManifest(unittest.TestCase):
    def test_manifest(self):
        data = json.loads(read(REPO_ROOT / "plugin.json"))
        self.assertEqual(data["name"], "efe")
        parts = [int(x) for x in data["version"].split(".")]
        self.assertGreaterEqual(tuple(parts), (1, 7, 0))
        desc = data["description"]
        for needle in (
            "$efe-verify", "$efe-how", "$efe-adversarial", "$efe-playbooks",
            "reflect", "THIRD_PARTY_NOTICES.md", "verification-skill-example",
            "never auto-merges", "feature map", "Bombadil", "learning loop",
            "v1.7.0", "$efe-review", "$efe-rsi", "$efe-env-setup",
            "no auto privilege escalation", "explicit user confirmation",
            "never silently installs or changes global environments",
            "17 efe* skills", "without fabricating PASS",
        ):
            self.assertIn(needle, desc)
        keywords = set(data["keywords"])
        for kw in (
            "verification-skill", "feature-map", "code-understanding",
            "architecture-critique", "blast-radius", "adversarial-testing",
            "property-based-testing", "playbooks", "learning-loop", "ui-quality",
            "review-gate", "rsi", "env-setup", "environment-setup", "tool-install",
            "human-confirmation", "trust-curve",
        ):
            self.assertIn(kw, keywords)
        self.assertEqual(data["license"], "MIT")


class TestSkillFrontmatter(unittest.TestCase):
    def test_skill_frontmatter_and_registration(self):
        readme = read(REPO_ROOT / "README.md")
        entry = read(SKILLS_DIR / "efe" / "SKILL.md")
        dirs = efe_skill_dirs()
        names = [d.name for d in dirs]
        for required in (
            "efe", "efe-verify", "efe-how", "efe-adversarial", "efe-playbooks",
            "efe-testing", "efe-delivery", "efe-review", "efe-rsi", "efe-env-setup",
            "efe-swarm", "efe-tools", "efe-profiles", "efe-feedback",
            "efe-api-performance", "efe-pc-parallel", "efe-miniapp-parallel",
        ):
            self.assertIn(required, names)
        self.assertEqual(len(dirs), 17)
        for d in dirs:
            skill = d / "SKILL.md"
            self.assertTrue(skill.is_file(), skill)
            text = read(skill)
            self.assertTrue(text.startswith("---\n"), skill)
            end = text.find("\n---\n", 4)
            self.assertGreater(end, 0, skill)
            front = text[4:end]
            m_name = re.search(r"^name:\s*(.+)$", front, re.M)
            m_desc = re.search(r"^description:\s*(.+)$", front, re.M)
            self.assertIsNotNone(m_name, skill)
            self.assertIsNotNone(m_desc, skill)
            name = m_name.group(1).strip().strip('"').strip("'")
            desc = m_desc.group(1).strip()
            self.assertEqual(name, d.name, skill)
            self.assertGreaterEqual(len(desc), 40, skill)
            self.assertNotIn("TODO", text, skill)
            body = text[end + 5:]
            self.assertGreater(len(body.strip()), 500, skill)
            self.assertIn(d.name, readme, d.name)
            if d.name != "efe":
                self.assertIn(d.name, entry, d.name)


class TestNewSkillContracts(unittest.TestCase):
    def test_verify_skill(self):
        text = read(SKILLS_DIR / "efe-verify" / "SKILL.md")
        for needle in (
            "Launch", "Doctor", "Drive", "Evidence", "Cleanup", "Helpers",
            "存在什么", "用户如何到达", "如何驱动", "哪里容易骗人",
            "flow_verify", "ui_compare", "O03", "O04", "O05",
            "clean", "changed", "blocked", "BLOCKED_TOOL", "不伪造 PASS",
            "templates/verify-skill.md", "templates/verify-feature.md",
            "templates/verify-features-index.md", "feature-map.tsv",
            "verified-unreachable", "不改产品代码",
        ):
            self.assertIn(needle, text)

    def test_how_skill(self):
        text = read(SKILLS_DIR / "efe-how" / "SKILL.md")
        for needle in (
            "简单", "复杂", "2–4", "只读", "Act on", "Consider", "Noted", "Dismissed",
            "critique-rubric.md", "blast-radius", "unproven", "file:line",
            "subagent.create", "不得伪造", "不替代", "不直接改代码",
        ):
            self.assertIn(needle, text)
        rubric = read(SKILLS_DIR / "efe-how" / "references" / "critique-rubric.md")
        for lens in ("抽象契合", "数据模型", "边界纪律", "演进准备", "复杂度与价值", "一致性"):
            self.assertIn(lens, rubric)

    def test_adversarial_skill(self):
        text = read(SKILLS_DIR / "efe-adversarial" / "SKILL.md")
        for needle in (
            "不变量", "属性", "随机", "组合", "复现", "收缩", "Bombadil", "Hegel",
            "可选", "BLOCKED_TOOL", "Architect", "Skeptic", "Minimalist",
            "tolerance hack", "pbt-review-checklist.md", "bombadil-optional.md",
            "fresh agent", "accept", "reject", "不替代",
        ):
            self.assertIn(needle, text)
        checklist = read(SKILLS_DIR / "efe-adversarial" / "references" / "pbt-review-checklist.md")
        for needle in ("收窄的生成器", "缺少方向", "宽容度 hack", "弱化 oracle", "静默分诊残留"):
            self.assertIn(needle, checklist)

    def test_playbooks_skill(self):
        text = read(SKILLS_DIR / "efe-playbooks" / "SKILL.md")
        for needle in (
            "feature", "bug-fix", "investigation", "refactor", "perf",
            "visual parity", "multi-phase-plan", "opening-a-PR", "shipping",
            "overnight", "figure-it-out", "no-comments", "authoring-a-skill",
            "不自动合并", "不自动发布", "不夜间自动部署", "人工审批",
            "fence_gate.py", "fence_profiles.py", "human_approved", "pr_create",
            "INCONCLUSIVE", "VERIFIED", "NOT VERIFIED", "decision-log.tsv",
        ):
            self.assertIn(needle, text)
        self.assertNotIn("gh pr merge", text)
        detail = read(SKILLS_DIR / "efe-playbooks" / "references" / "playbooks.md")
        for needle in ("Feature", "Bug fix", "Investigation", "Refactoring", "Perf issue", "Visual parity", "Overnight", "No-comments"):
            self.assertIn(needle, detail)

    def test_review_skill_contract_and_separation(self):
        text = read(SKILLS_DIR / "efe-review" / "SKILL.md")
        for needle in (
            "8 条清单", "独立视觉复审", "UI 对照", "布局实测", "流程验证审核",
            "功能可用性评估", "风险评估", "缺陷单", "裁决", "UI / 交互质量检查",
            "references/ui-quality-checklist.md", "no-comments", "注释与约束审计",
            "独立审核者", "不替代", "不承担 RSI", "$efe-rsi", "$efe-feedback",
            "$efe-delivery", "fence_gate.py", "fence_profiles.py", "人工审批",
        ):
            self.assertIn(needle, text, needle)
        for forbidden in (
            "reflect", "ruminate", "meditate", "correct（", "lessons-ledger.tsv",
            "信任曲线", "Stage 0–5", "references/learning-loop.md",
        ):
            self.assertNotIn(forbidden, text, forbidden)
        ui = read(SKILLS_DIR / "efe-review" / "references" / "ui-quality-checklist.md")
        for needle in (
            "同心圆角", "tabular-nums", "40×40", "prefers-reduced-motion",
            "transition: all", "will-change", "text-wrap: balance", "空态", "错误态",
            "小程序", "不替代",
        ):
            self.assertIn(needle, ui)

    def test_rsi_skill_contract_and_separation(self):
        text = read(SKILLS_DIR / "efe-rsi" / "SKILL.md")
        for needle in (
            "reflect", "ruminate", "meditate", "correct", "lessons-ledger.tsv",
            "唯一缺陷台账", "①", "②", "references/learning-loop.md", "高信号",
            "规则表", "工程原则", "不另起", "信任曲线", "Stage 0–5", "不自动升权",
            "auto_privilege_change=false", "O08", "O09", "人类优化建议",
            "$efe-feedback", "$efe-delivery", "$efe-review", "分工", "不承担",
            "人工审批", "不伪造", "不自动合并",
        ):
            self.assertIn(needle, text, needle)
        for forbidden in (
            "8 条清单", "视觉复审", "ui-quality-checklist.md", "no-comments",
            "注释与约束审计", "UI 质量清单",
        ):
            self.assertNotIn(forbidden, text, forbidden)
        loop = read(SKILLS_DIR / "efe-rsi" / "references" / "learning-loop.md")
        for needle in ("reflect", "ruminate", "meditate", "correct", "高信号", "lessons-ledger.tsv", "不另起一套", "规则表"):
            self.assertIn(needle, loop)

    def test_env_setup_skill_contract(self):
        text = read(SKILLS_DIR / "efe-env-setup" / "SKILL.md")
        for needle in (
            "efe-output/preflight.md", "preflight.json", "缺失", "不可用", "待人工确认",
            "必要性", "影响", "推荐安装", "将安装什么", "包管理器", "版本管理器",
            "影响范围", "用户确认", "帮我装好", "不得静默安装", "全局环境",
            "Windows", "macOS", "Linux", "Node", "nvm", "corepack", "pnpm", "yarn",
            "Python", "uv", "pip", "Java", "Maven", "Docker", "浏览器",
            "官方", "受信任", "用户级", "项目级", "sudo", "admin", "curl", "未知脚本",
            "不打印凭据", "不执行目标项目未知脚本", "安装后", "重新运行",
            "tools/efe_preflight.py", "相关 profile", "记录证据", "BLOCKED_TOOL",
            "降级", "离线", "不伪造 PASS", "可选工具",
        ):
            self.assertIn(needle, text, needle)
        self.assertIn("确认", text)
        self.assertIn("复检", text)
        self.assertIn("失败", text)
        self.assertIn("拒绝", text)
        self.assertIn("受限", text)

    def test_review_rsi_env_descriptions_and_triggers(self):
        for skill, triggers in {
            "efe-review": ("审核", "复审", "视觉", "验收", "8 条清单"),
            "efe-rsi": ("RSI", "复盘", "学习循环", "纠正固化", "信任曲线", "lessons-ledger"),
            "efe-env-setup": ("环境补齐", "缺失工具", "装好", "preflight", "安装", "确认"),
        }.items():
            text = read(SKILLS_DIR / skill / "SKILL.md")
            m_desc = re.search(r"^description:\s*(.+)$", text[4:text.find("\n---\n", 4)], re.M)
            self.assertIsNotNone(m_desc, skill)
            desc = json.loads(m_desc.group(1).strip())
            self.assertLessEqual(len(desc), 1024, skill)
            self.assertIn("已激活 EFE", desc, skill)
            self.assertIn("无需再次 $efe", desc, skill)
            for trigger in triggers:
                self.assertIn(trigger, desc, "%s missing trigger %s" % (skill, trigger))

    def test_no_old_combined_skill_residue(self):
        old = "efe-" + "review-rsi"
        self.assertFalse((SKILLS_DIR / old).exists(), old)
        offenders = []
        suffixes = {".md", ".py", ".js", ".json", ".yml", ".yaml", ".tsv", ".txt"}
        for path in REPO_ROOT.rglob("*"):
            if not path.is_file() or path.suffix not in suffixes:
                continue
            if any(part in (".git", "__pycache__", "node_modules") for part in path.parts):
                continue
            try:
                if old in path.read_text(encoding="utf-8"):
                    offenders.append(str(path.relative_to(REPO_ROOT)))
            except (UnicodeDecodeError, OSError):
                continue
        self.assertEqual(offenders, [], "old combined skill name still referenced")


class TestTemplatesAndDocs(unittest.TestCase):
    def test_verify_templates(self):
        skill_tpl = read(TEMPLATES_DIR / "verify-skill.md")
        for needle in ("name: verify-<app>", "## Launch", "## Doctor", "## Drive", "## Evidence", "## Cleanup", "## Helpers"):
            self.assertIn(needle, skill_tpl)
        feature_tpl = read(TEMPLATES_DIR / "verify-feature.md")
        for needle in (
            "## 存在什么（Sub-features）", "## 用户如何到达（How to get to it）",
            "## 如何驱动（Driving it with <harness>）", "## 哪里容易骗人（Gotchas）",
            "feature_id", "不弱化",
        ):
            self.assertIn(needle, feature_tpl)
        index_tpl = read(TEMPLATES_DIR / "verify-features-index.md")
        for needle in ("Sweep 顺序", "flow_verify", "ui_compare", "feature-map.tsv", "四问"):
            self.assertIn(needle, index_tpl)

    def test_principles_doc(self):
        doc = read(DOCS_DIR / "10-engineering-principles.md")
        for needle in (
            "规则 → 强制", "Prove It Works", "Encode Lessons in Structure",
            "Attack the Premise", "Explain the Number", "Sequence Verifiable Units",
            "Test Behavior Not Implementation", "Separate Before Serializing Shared State",
            "pstack", "brainmaxxing", "noodle", "THIRD_PARTY_NOTICES.md", "不自动合并",
        ):
            self.assertIn(needle, doc)

    def test_third_party_notices(self):
        notice = read(REPO_ROOT / "THIRD_PARTY_NOTICES.md")
        for needle in (
            "https://github.com/poteto/brainmaxxing",
            "https://github.com/cursor/plugins/tree/main/pstack",
            "https://github.com/poteto/how",
            "https://github.com/poteto/verification-skill-example",
            "https://github.com/antithesishq/bombadil",
            "https://github.com/poteto/noodle",
            "MIT", "无 LICENSE", "未复制", "Copyright (c) 2026 Lauren Tan",
            "Copyright (c) 2024 Antithesis",
        ):
            self.assertIn(needle, notice)
        # verification-skill-example's fictional sample names must not be copied into our new files.
        new_files = [
            SKILLS_DIR / "efe-verify" / "SKILL.md",
            TEMPLATES_DIR / "verify-skill.md",
            TEMPLATES_DIR / "verify-feature.md",
            TEMPLATES_DIR / "verify-features-index.md",
        ]
        for path in new_files:
            text = read(path)
            for forbidden in ("Harbor Labs", "control-atlas", "verify-atlas"):
                self.assertNotIn(forbidden, text, path)

    def test_docs_cross_references(self):
        ref = read(DOCS_DIR / "06-reference-tools.md")
        for needle in (
            "brainmaxxing", "verification-skill-example", "bombadil", "noodle",
            "https://github.com/poteto/how", "无 LICENSE", "只学结构与做法",
        ):
            self.assertIn(needle, ref)
        self_loop = read(DOCS_DIR / "04-self-loop.md")
        for needle in ("reflect", "ruminate", "meditate", "correct", "规则表", "不另起"):
            self.assertIn(needle, self_loop)
        readme = read(REPO_ROOT / "README.md")
        for needle in (
            "$efe-verify", "$efe-how", "$efe-adversarial", "$efe-playbooks",
            "$efe-review", "$efe-rsi", "$efe-env-setup", "THIRD_PARTY_NOTICES.md",
            "17 个", "v1.7.0",
        ):
            self.assertIn(needle, readme, needle)
        for doc_name in ("01-constraint-layers.md", "02-trust-curve.md", "03-three-gates.md", "05-agent-invocation.md", "07-how-to-use.md", "08-profile-entry.md", "09-delivery-outputs.md"):
            self.assertIn("10-engineering-principles.md", read(DOCS_DIR / doc_name), doc_name)
        for doc_name in ("05-agent-invocation.md", "07-how-to-use.md", "08-profile-entry.md", "09-delivery-outputs.md", "11-auto-trigger-matrix.md"):
            text = read(DOCS_DIR / doc_name)
            for needle in ("$efe-review", "$efe-rsi", "$efe-env-setup"):
                self.assertIn(needle, text, "%s missing %s" % (doc_name, needle))
        old_skill_path = "skills/" + "efe-" + "review-rsi"
        for doc_name in ("03-three-gates.md", "07-how-to-use.md", "01-constraint-layers.md", "02-trust-curve.md", "04-self-loop.md", "06-reference-tools.md", "10-engineering-principles.md"):
            text = read(DOCS_DIR / doc_name)
            self.assertNotIn(old_skill_path, text, doc_name)
        d11 = read(DOCS_DIR / "11-auto-trigger-matrix.md")
        for needle in ("17 个", "v1.7.0", "$efe-env-setup", "$efe-review", "$efe-rsi", "不静默安装", "BLOCKED_TOOL"):
            self.assertIn(needle, d11, needle)
        notices = read(REPO_ROOT / "THIRD_PARTY_NOTICES.md")
        for needle in ("skills/efe-rsi/references/learning-loop.md", "skills/efe-review/references/ui-quality-checklist.md"):
            self.assertIn(needle, notices, needle)

    def test_other_skills_reference_new_capabilities(self):
        checks = {
            "efe": ("$efe-verify", "$efe-how", "$efe-adversarial", "$efe-playbooks", "$efe-review", "$efe-rsi", "$efe-env-setup"),
            "efe-testing": ("$efe-verify", "$efe-adversarial", "$efe-review"),
            "efe-delivery": ("$efe-verify", "$efe-playbooks", "$efe-rsi", "$efe-review", "$efe-feedback"),
            "efe-swarm": ("$efe-playbooks", "$efe-how", "$efe-verify", "$efe-adversarial", "$efe-review", "$efe-rsi"),
            "efe-pc-parallel": ("ui-quality-checklist.md", "$efe-verify", "$efe-playbooks", "$efe-review"),
            "efe-miniapp-parallel": ("ui-quality-checklist.md", "$efe-verify", "$efe-playbooks", "$efe-review"),
            "efe-tools": ("Bombadil", "Hegel", "subagent.create", "$efe-env-setup"),
            "efe-profiles": ("$efe-verify", "$efe-playbooks", "$efe-env-setup"),
            "efe-feedback": ("学习循环", "$efe-rsi", "$efe-review"),
        }
        for skill, needles in checks.items():
            text = read(SKILLS_DIR / skill / "SKILL.md")
            for needle in needles:
                self.assertIn(needle, text, "%s missing %s" % (skill, needle))


class TestHumanReadableReportConsistency(unittest.TestCase):
    def test_plugin_v18_description_and_keywords(self):
        data = json.loads(read(REPO_ROOT / "plugin.json"))
        parts = [int(x) for x in data["version"].split(".")]
        self.assertGreaterEqual(tuple(parts), (1, 8, 0))
        desc = data["description"]
        for needle in (
            "v1.8.0", "human-report.html", "efe_report.py", "data URIs",
            "缺失 / 未采集", "--check-report", "$efe-review", "$efe-rsi", "$efe-env-setup",
            "auto-continuation", "never auto-merges",
        ):
            self.assertIn(needle, desc)
        keywords = set(data["keywords"])
        for kw in ("human-readable-report", "embedded-screenshots", "data-uri", "self-contained-html", "report-check", "env-setup", "review-gate", "rsi"):
            self.assertIn(kw, keywords)

    def test_split_skills_require_human_readable_reports(self):
        for skill in ("efe-review", "efe-rsi"):
            text = read(SKILLS_DIR / skill / "SKILL.md")
            for needle in ("efe_report.py", "human-report.html", "REPORT-CONVENTIONS.md"):
                self.assertIn(needle, text, "%s missing %s" % (skill, needle))
        for skill in ("efe-delivery", "efe-testing", "efe-playbooks", "efe-swarm", "efe-verify", "efe"):
            text = read(SKILLS_DIR / skill / "SKILL.md")
            self.assertIn("efe_report.py", text, skill)
            self.assertIn("human-report.html", text, skill)
        old_skill_path = "skills/" + "efe-" + "review-rsi"
        for path in (DOCS_DIR / "12-human-readable-reports.md", TEMPLATES_DIR / "REPORT-CONVENTIONS.md"):
            self.assertNotIn(old_skill_path, read(path), path.name)
        doc12 = read(DOCS_DIR / "12-human-readable-reports.md")
        for needle in ("efe_report.py", "human-report.html", "--check-report", "report-manifest.json"):
            self.assertIn(needle, doc12, needle)

    def test_templates_require_explicit_rendering(self):
        for name in ("delivery-outputs.md", "quality-gate-report.md", "worker-handoff.md", "verify-feature.md", "verify-features-index.md", "verify-skill.md"):
            text = read(TEMPLATES_DIR / name)
            self.assertIn("efe_report.py", text, name)
            self.assertIn("human-report.html", text, name)
        conventions = read(TEMPLATES_DIR / "REPORT-CONVENTIONS.md")
        for needle in ("data:image", "缺失", "裸路径", "脱敏", "分列"):
            self.assertIn(needle, conventions)
        self.assertNotIn("efe-" + "review-rsi", conventions)


class TestPortableSwarmConsistency(unittest.TestCase):
    def test_plugin_v15_harness_neutral_swarm(self):
        data = json.loads(read(REPO_ROOT / "plugin.json"))
        parts = [int(x) for x in data["version"].split(".")]
        self.assertGreaterEqual(tuple(parts), (1, 5, 0))
        desc = data["description"]
        for needle in (
            "harness-neutral", "swarm-workers/<lane>.md", "generic agent harness",
            "manual/single-agent serial", "never launches external CLIs/agents",
            "--harness", "--no-worker-briefs", "non-Capy",
        ):
            self.assertIn(needle, desc)
        keywords = set(data["keywords"])
        for kw in ("harness-neutral", "portable-dispatch", "worker-briefs", "non-capy", "manual-serial"):
            self.assertIn(kw, keywords)

    def test_non_capy_swarm_docs_and_skills_consistency(self):
        swarm_skill = read(SKILLS_DIR / "efe-swarm" / "SKILL.md")
        for needle in (
            "harness-neutral", "非 Capy", "swarm-workers", "--harness", "--no-worker-briefs",
            "不依赖 Capy", "如实标注", "不自动启动任何外部 CLI/agent",
        ):
            self.assertIn(needle, swarm_skill)
        for path in (REPO_ROOT / "README.md", DOCS_DIR / "05-agent-invocation.md", DOCS_DIR / "07-how-to-use.md"):
            text = read(path)
            for needle in ("harness-neutral", "swarm-workers", "--harness", "generic", "manual", "非 Capy"):
                self.assertIn(needle, text, "%s missing %s" % (path.name, needle))
        for skill in ("efe", "efe-playbooks"):
            text = read(SKILLS_DIR / skill / "SKILL.md")
            self.assertIn("swarm-workers", text)
            self.assertIn("非 Capy", text)


class TestMarkdownLinks(unittest.TestCase):
    LINK_RE = re.compile(r"!?\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")

    def test_relative_links_resolve(self):
        broken = []
        checked = 0
        for path in markdown_files():
            text = read(path)
            in_fence = False
            for lineno, line in enumerate(text.splitlines(), 1):
                stripped = line.strip()
                if stripped.startswith("```"):
                    in_fence = not in_fence
                    continue
                if in_fence:
                    continue
                for m in self.LINK_RE.finditer(line):
                    target = m.group(1).strip()
                    if not target or target.startswith(("http://", "https://", "mailto:", "#", "drive://", "data:")):
                        continue
                    if any(ch in target for ch in "<>{}*"):
                        continue
                    target = target.split("#", 1)[0]
                    if not target:
                        continue
                    candidate = (path.parent / target).resolve()
                    checked += 1
                    if not candidate.exists():
                        broken.append("%s:%d -> %s" % (path.relative_to(REPO_ROOT).as_posix(), lineno, target))
        self.assertGreater(checked, 50)
        self.assertEqual([], broken, "Broken relative links:\n" + "\n".join(broken))


if __name__ == "__main__":
    unittest.main()
