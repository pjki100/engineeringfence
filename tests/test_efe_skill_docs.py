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
        self.assertGreaterEqual(tuple(parts), (1, 4, 0))
        desc = data["description"]
        for needle in (
            "$efe-verify", "$efe-how", "$efe-adversarial", "$efe-playbooks",
            "reflect", "THIRD_PARTY_NOTICES.md", "verification-skill-example",
            "never auto-merges", "feature map", "Bombadil", "learning loop",
        ):
            self.assertIn(needle, desc)
        keywords = set(data["keywords"])
        for kw in (
            "verification-skill", "feature-map", "code-understanding",
            "architecture-critique", "blast-radius", "adversarial-testing",
            "property-based-testing", "playbooks", "learning-loop", "ui-quality",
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
            "efe-testing", "efe-delivery", "efe-review-rsi", "efe-swarm",
            "efe-tools", "efe-profiles", "efe-feedback", "efe-api-performance",
            "efe-pc-parallel", "efe-miniapp-parallel",
        ):
            self.assertIn(required, names)
        self.assertEqual(len(dirs), 15)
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

    def test_review_rsi_learning_loop_and_ui(self):
        text = read(SKILLS_DIR / "efe-review-rsi" / "SKILL.md")
        for needle in (
            "reflect", "ruminate", "meditate", "correct", "lessons-ledger.tsv",
            "①", "②", "references/learning-loop.md", "references/ui-quality-checklist.md",
            "高信号", "规则表", "no-comments", "不另起",
        ):
            self.assertIn(needle, text)
        loop = read(SKILLS_DIR / "efe-review-rsi" / "references" / "learning-loop.md")
        for needle in ("reflect", "ruminate", "meditate", "correct", "高信号", "lessons-ledger.tsv", "不另起一套", "规则表"):
            self.assertIn(needle, loop)
        ui = read(SKILLS_DIR / "efe-review-rsi" / "references" / "ui-quality-checklist.md")
        for needle in (
            "同心圆角", "tabular-nums", "40×40", "prefers-reduced-motion",
            "transition: all", "will-change", "text-wrap: balance", "空态", "错误态",
            "小程序", "不替代",
        ):
            self.assertIn(needle, ui)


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
        for needle in ("$efe-verify", "$efe-how", "$efe-adversarial", "$efe-playbooks", "THIRD_PARTY_NOTICES.md"):
            self.assertIn(needle, readme)
        for doc_name in ("01-constraint-layers.md", "02-trust-curve.md", "03-three-gates.md", "05-agent-invocation.md", "07-how-to-use.md", "08-profile-entry.md", "09-delivery-outputs.md"):
            self.assertIn("10-engineering-principles.md", read(DOCS_DIR / doc_name), doc_name)

    def test_other_skills_reference_new_capabilities(self):
        checks = {
            "efe": ("$efe-verify", "$efe-how", "$efe-adversarial", "$efe-playbooks"),
            "efe-testing": ("$efe-verify", "$efe-adversarial"),
            "efe-delivery": ("$efe-verify", "$efe-playbooks"),
            "efe-swarm": ("$efe-playbooks", "$efe-how", "$efe-verify", "$efe-adversarial"),
            "efe-pc-parallel": ("ui-quality-checklist.md", "$efe-verify", "$efe-playbooks"),
            "efe-miniapp-parallel": ("ui-quality-checklist.md", "$efe-verify", "$efe-playbooks"),
            "efe-tools": ("Bombadil", "Hegel", "subagent.create"),
            "efe-profiles": ("$efe-verify", "$efe-playbooks"),
            "efe-feedback": ("学习循环",),
        }
        for skill, needles in checks.items():
            text = read(SKILLS_DIR / skill / "SKILL.md")
            for needle in needles:
                self.assertIn(needle, text, "%s missing %s" % (skill, needle))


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
