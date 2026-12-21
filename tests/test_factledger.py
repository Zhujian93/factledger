#!/usr/bin/env python3
"""
Comprehensive zero-dependency test suite for FactLedger v2.0.
Run with: python3 -m unittest discover -s tests -v
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

KIT_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = KIT_ROOT / "skill" / "scripts"
HOOKS_DIR = KIT_ROOT / "skill" / "hooks"
SAMPLE_VAULT = KIT_ROOT / "sample-vault"

sys.path.insert(0, str(SCRIPTS_DIR))
sys.path.insert(0, str(KIT_ROOT))

import init_wiki as init_mod  # noqa: E402
import install as install_mod  # noqa: E402
import lint_wiki as lint_mod  # noqa: E402


class TestPresetsAndInit(unittest.TestCase):
    def test_all_presets_across_naming_modes_pass_strict_lint(self) -> None:
        presets = init_mod.load_all_presets()
        self.assertEqual(
            set(presets.keys()),
            {"product-manager", "developer", "general", "research-consulting"},
        )
        for pid, preset in presets.items():
            for naming in ("any-no-spaces", "zh", "en-kebab"):
                for idx_name in ("INDEX.md", "CLAUDE.md"):
                    with self.subTest(preset=pid, naming=naming, index=idx_name):
                        with tempfile.TemporaryDirectory() as tmp:
                            target = Path(tmp) / "vault"
                            res = init_mod.init_wiki(
                                target=target,
                                preset=preset,
                                index_name=idx_name,
                                naming_mode=naming,
                            )
                            self.assertGreater(len(res["created"]), 5)
                            w_root, t_root, cfg, _ = lint_mod.discover_config_and_roots(
                                str(target), None
                            )
                            report = lint_mod.run_lint(w_root, t_root, cfg)
                            self.assertEqual(report["errors"], [], f"Errors: {report['errors']}")
                            self.assertEqual(report["warnings"], [], f"Warnings: {report['warnings']}")
                            self.assertGreater(report["template_docs"], 0)
                            self.assertEqual(report["confirmed_docs"], 0)
                            self.assertIsNone(report["evidence_coverage_pct"])

    def test_init_dry_run_and_force_backup_protects_log_and_config(self) -> None:
        presets = init_mod.load_all_presets()
        preset = presets["product-manager"]
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "vault"
            dry = init_mod.init_wiki(target=target, preset=preset, dry_run=True)
            self.assertFalse(target.exists())
            self.assertGreater(len(dry["created"]), 5)

            init_mod.init_wiki(target=target, preset=preset)
            log_path = target / "truth" / "log.md"
            log_path.write_text(log_path.read_text(encoding="utf-8") + "\nCUSTOM_HISTORY\n", encoding="utf-8")

            res2 = init_mod.init_wiki(target=target, preset=preset, force=True)
            self.assertIn("truth/log.md", res2["protected_skipped"])
            self.assertIn("wiki-config.json", res2["protected_skipped"])
            self.assertIsNotNone(res2["backup_dir"])
            self.assertTrue(Path(res2["backup_dir"]).is_dir())
            self.assertIn("CUSTOM_HISTORY", log_path.read_text(encoding="utf-8"))

    def test_init_dot_target_and_non_tty_cli(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            proc_missing = subprocess.run(
                [sys.executable, str(SCRIPTS_DIR / "init_wiki.py")],
                cwd=tmp,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc_missing.returncode, 2)
            self.assertIn("--target", proc_missing.stdout)

            proc_bad_idx = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPTS_DIR / "init_wiki.py"),
                    "--target",
                    ".",
                    "--index-name",
                    "index",
                ],
                cwd=tmp,
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc_bad_idx.returncode, 2)

            proc_dot = subprocess.run(
                [sys.executable, str(SCRIPTS_DIR / "init_wiki.py"), "--target", "."],
                cwd=tmp,
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc_dot.returncode, 0, proc_dot.stdout + proc_dot.stderr)
            root_idx = (Path(tmp) / "INDEX.md").read_text(encoding="utf-8")
            self.assertFalse(root_idx.startswith("#  —"))
            self.assertNotIn("<SKILL_DIR>", (Path(tmp) / "truth" / "INDEX.md").read_text(encoding="utf-8"))


class TestLintEdgeCasesAndAutoFix(unittest.TestCase):
    def _make_base_vault(self, tmp: str) -> Path:
        target = Path(tmp) / "vault"
        presets = init_mod.load_all_presets()
        init_mod.init_wiki(target=target, preset=presets["general"])
        return target

    def test_obsidian_syntax_assets_raw_links_and_code_blocks(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            target = self._make_base_vault(tmp)
            # Create raw note & asset
            (target / "raw" / "2026-访谈原稿.md").write_text("# Raw\n", encoding="utf-8")
            (target / "raw" / "diagram.png").write_bytes(b"\x89PNG\r\n\x1a\n")
            (target / "projects" / "draft-plan.md").write_text("# Draft\n", encoding="utf-8")

            doc = target / "truth" / "个人定位与受众画像.md"
            doc.write_text(
                "---\n"
                "type: overview\n"
                "domain: root\n"
                "status: confirmed\n"
                "verified-by: practice\n"
                "updated: 2026-12-16\n"
                "related:\n"
                '  - "[[对外口径与表达红线]]"\n'
                "---\n\n"
                "# 个人定位与受众画像\n\n"
                "正文引用 `[一手出处 [[2026-访谈原稿]] §1]`，带后缀 [[对外口径与表达红线.md]]。\n"
                "| 列 | 链接 |\n"
                "|---|---|\n"
                "| 表格别名 | [[对外口径与表达红线\\|口径别名]] |\n\n"
                "![[diagram.png]]\n\n"
                "行内代码 `[[not-a-link]]` 不应报错。\n\n"
                "```python\n"
                "# TODO [[also-not-a-link]]\n"
                "```\n\n"
                "~~~\n"
                "TODO [[tilde-not-a-link]]\n"
                "~~~\n",
                encoding="utf-8",
            )
            w_root, t_root, cfg, _ = lint_mod.discover_config_and_roots(str(target), None)
            report = lint_mod.run_lint(w_root, t_root, cfg)
            self.assertEqual(report["errors"], [])
            self.assertEqual(report["warnings"], [])
            self.assertEqual(report["evidence_coverage_pct"], 100.0)

            # Now add missing asset + truth->projects link + Chinese-adjacent TODO
            doc.write_text(
                doc.read_text(encoding="utf-8")
                + "\n![[missing.png]]\n误链 [[draft-plan]]\n这是TODO残留\n",
                encoding="utf-8",
            )
            report2 = lint_mod.run_lint(w_root, t_root, cfg)
            self.assertTrue(any("[BROKEN_ASSET]" in e for e in report2["errors"]))
            self.assertTrue(any("[TRUTH_LINKS_DRAFT]" in w for w in report2["warnings"]))
            self.assertTrue(any("[NOISE:planning-residue]" in w for w in report2["warnings"]))

    def test_bom_gbk_encoding_and_bad_regex_do_not_crash(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            target = self._make_base_vault(tmp)
            # Rewrite config with UTF-8 BOM and an invalid regex
            cfg_path = target / "wiki-config.json"
            cfg_data = json.loads(cfg_path.read_text(encoding="utf-8"))
            cfg_data["noise_patterns"].append({"pattern": "[unclosed", "tag": "bad"})
            cfg_path.write_text(json.dumps(cfg_data, ensure_ascii=False), encoding="utf-8-sig")

            # Rewrite a doc with UTF-8 BOM
            doc = target / "truth" / "对外口径与表达红线.md"
            doc.write_text(doc.read_text(encoding="utf-8"), encoding="utf-8-sig")

            # Write a GBK-encoded file
            gbk_doc = target / "truth" / "编码测试文档.md"
            gbk_doc.write_bytes(
                (
                    "---\ntype: reference\ndomain: root\nstatus: confirmed\n"
                    "verified-by: practice\nupdated: 2026-12-16\nrelated:\n  - \"[[个人定位与受众画像]]\"\n---\n"
                    "# 编码测试\n中文内容 [实战复盘]\n"
                ).encode("gbk")
            )
            w_root, t_root, cfg, _ = lint_mod.discover_config_and_roots(str(target), None)
            report = lint_mod.run_lint(w_root, t_root, cfg)
            self.assertTrue(any("[ENCODING]" in w for w in report["warnings"]))
            self.assertTrue(any("[CONFIG]" in w for w in report["warnings"]))
            self.assertFalse(any("missing opening ---" in w for w in report["warnings"]))

    def test_exact_index_coverage_orphan_dup_name_evidence_and_autofix(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            target = self._make_base_vault(tmp)
            # 1. Substring trap: SOP.md should NOT be covered by "内容生产与复盘SOP"
            # 2. Unquoted related + missing updated key + [[x.md]] + missing evidence tag
            sop = target / "truth" / "playbooks" / "SOP.md"
            sop.write_text(
                "---\n"
                "type: playbook\n"
                "domain: playbooks\n"
                "status: confirmed\n"
                "verified-by: practice\n"
                "related:\n"
                "  - [[个人定位与受众画像]]\n"
                "---\n\n"
                "# SOP\n\n"
                "参考 [[对外口径与表达红线.md]]。\n",
                encoding="utf-8",
            )
            # 3. Case-insensitive duplicate name in projects/
            (target / "projects" / "sop.md").write_text("# Dup\n", encoding="utf-8")

            w_root, t_root, cfg, _ = lint_mod.discover_config_and_roots(str(target), None)
            report = lint_mod.run_lint(w_root, t_root, cfg)
            self.assertTrue(any("[UNINDEXED]" in e and "SOP.md" in e for e in report["errors"]))
            self.assertTrue(any("[DUP_NAME]" in e for e in report["errors"]))
            self.assertTrue(any("[EVIDENCE]" in w and "SOP.md" in w for w in report["warnings"]))
            self.assertTrue(any("[ORPHAN]" in w and "SOP.md" in w for w in report["warnings"]))
            self.assertTrue(any("unquoted wikilink" in w for w in report["warnings"]))
            self.assertTrue(any("missing YAML keys: updated" in w for w in report["warnings"]))

            # Dry-run fix should not modify files
            dry_actions = lint_mod.run_auto_fix(w_root, t_root, cfg, dry_run=True)
            self.assertGreaterEqual(len(dry_actions), 2)
            self.assertIn("[[对外口径与表达红线.md]]", sop.read_text(encoding="utf-8"))

            # Real fix (must create pre-edit backup in .factledger-backup-lint-*)
            backups: list[str] = []
            actions = lint_mod.run_auto_fix(w_root, t_root, cfg, dry_run=False, backup_dir_out=backups)
            self.assertGreaterEqual(len(actions), 2)
            self.assertEqual(len(backups), 1)
            self.assertTrue((Path(backups[0]) / "truth" / "playbooks" / "SOP.md").is_file())
            fixed_text = sop.read_text(encoding="utf-8")
            self.assertIn('- "[[个人定位与受众画像]]"', fixed_text)
            self.assertIn("updated:", fixed_text)
            self.assertIn("[[对外口径与表达红线]]", fixed_text)
            self.assertNotIn("[[对外口径与表达红线.md]]", fixed_text)

            # Remove dup and re-lint -> UNINDEXED & YAML issues should be gone
            (target / "projects" / "sop.md").unlink()
            report_after = lint_mod.run_lint(w_root, t_root, cfg)
            self.assertEqual(report_after["errors"], [])


class TestInstallerAndSampleVault(unittest.TestCase):
    def test_install_preserves_existing_rules_and_clean_uninstall(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp) / "workspace"
            ws.mkdir()
            (ws / "AGENTS.md").write_text("# My Existing Project Rules\nKeep me intact.\n", encoding="utf-8")

            res = install_mod.install_kit(
                workspace=ws,
                tools=["agents", "claude", "cursor", "codex"],
                scope="project",
                wiki_root=ws / "MyFactLedger",
                preset_id="product-manager",
                index_name="INDEX.md",
                naming_mode="any-no-spaces",
            )
            self.assertEqual(res["rule_actions"]["AGENTS.md"], "appended")
            self.assertEqual(res["lint_result"]["errors"], [])
            self.assertEqual(res["lint_result"]["warnings"], [])

            agents_text = (ws / "AGENTS.md").read_text(encoding="utf-8")
            self.assertIn("Keep me intact.", agents_text)
            self.assertIn("./MyFactLedger/", agents_text)
            self.assertNotIn("{{WIKI_ROOT}}", agents_text)
            self.assertTrue((ws / ".cursor" / "rules" / "factledger.mdc").is_file())
            self.assertTrue((ws / ".codex" / "skills" / "factledger" / "SKILL.md").is_file())

            # Uninstall must strip marker block but preserve original AGENTS.md and wiki
            un = install_mod.uninstall_kit(
                workspace=ws,
                tools=["agents", "claude", "cursor", "codex"],
                scope="project",
            )
            self.assertEqual(un["rule_actions"]["AGENTS.md"], "stripped")
            self.assertEqual((ws / "AGENTS.md").read_text(encoding="utf-8").strip(), "# My Existing Project Rules\nKeep me intact.")
            self.assertFalse((ws / ".cursor" / "rules" / "factledger.mdc").exists())
            self.assertFalse((ws / ".claude" / "skills" / "factledger").exists())
            self.assertTrue((ws / "MyFactLedger" / "wiki-config.json").is_file())

    def test_sample_vault_passes_strict_lint_with_100_percent_evidence(self) -> None:
        w_root, t_root, cfg, _ = lint_mod.discover_config_and_roots(str(SAMPLE_VAULT), None)
        report = lint_mod.run_lint(w_root, t_root, cfg, warn_templates=True)
        self.assertEqual(report["errors"], [], f"Sample vault errors: {report['errors']}")
        self.assertEqual(report["warnings"], [], f"Sample vault warnings: {report['warnings']}")
        self.assertEqual(report["scanned_docs"], 8)
        self.assertEqual(report["confirmed_docs"], 8)
        self.assertEqual(report["template_docs"], 0)
        self.assertEqual(report["evidence_coverage_pct"], 100.0)
        self.assertGreaterEqual(report["log_entries"], 8)


class TestDriftOversizeAndHooks(unittest.TestCase):
    def _git(self, repo: Path, *args: str, date_iso: str | None = None) -> None:
        env = os.environ.copy()
        if date_iso:
            env["GIT_AUTHOR_DATE"] = f"{date_iso}T12:00:00+08:00"
            env["GIT_COMMITTER_DATE"] = f"{date_iso}T12:00:00+08:00"
        proc = subprocess.run(
            ["git", "-C", str(repo), *args],
            env=env,
            capture_output=True,
            text=True,
        )
        self.assertEqual(proc.returncode, 0, f"git {' '.join(args)} failed: {proc.stderr}")

    def test_oversize_and_drift_detection_with_real_git_repo(self) -> None:
        presets = init_mod.load_all_presets()
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            repo.mkdir()
            self._git(repo, "init")
            self._git(repo, "config", "user.name", "Test")
            self._git(repo, "config", "user.email", "test@example.com")

            src_file = repo / "src" / "ttl.py"
            src_file.parent.mkdir(parents=True)
            src_file.write_text("TTL = 900\n", encoding="utf-8")
            self._git(repo, "add", "src/ttl.py")
            self._git(repo, "commit", "-m", "initial ttl", date_iso="2026-11-01")

            wiki_root = repo / "FactLedger"
            init_mod.init_wiki(target=wiki_root, preset=presets["developer"])

            cfg_path = wiki_root / "wiki-config.json"
            cfg_data = json.loads(cfg_path.read_text(encoding="utf-8"))
            cfg_data["max_doc_lines"] = 25
            cfg_data["max_doc_h2"] = 3
            cfg_path.write_text(json.dumps(cfg_data, ensure_ascii=False, indent=2), encoding="utf-8")

            doc_path = wiki_root / "truth" / "工程全景与代码地图.md"
            doc_path.write_text(
                "---\n"
                "type: overview\n"
                "domain: root\n"
                "status: confirmed\n"
                "verified-by: code\n"
                "updated: 2026-11-15\n"
                "related:\n"
                '  - "[[核心服务与调用契约]]"\n'
                "---\n\n"
                "# 工程全景与代码地图\n\n"
                "锁座超时为 900 秒 `[源码核验 src/ttl.py:1]`。\n"
                "关联 [[核心服务与调用契约]]。\n",
                encoding="utf-8",
            )

            w_root, t_root, cfg, _ = lint_mod.discover_config_and_roots(str(wiki_root), None)
            # 1) Code committed BEFORE doc updated -> 0 drift, 1 resolved anchor
            rep1 = lint_mod.run_lint(w_root, t_root, cfg, repo_roots=[repo])
            self.assertEqual(rep1["resolved_code_anchors"], 1)
            self.assertEqual(rep1["drift_count"], 0)
            self.assertFalse(any("[DRIFT]" in w for w in rep1["warnings"]))

            # 2) Uncommitted local modification -> triggers [DRIFT]
            src_file.write_text("TTL = 600\n", encoding="utf-8")
            rep_dirty = lint_mod.run_lint(w_root, t_root, cfg, repo_roots=[repo])
            self.assertEqual(rep_dirty["drift_count"], 1)
            self.assertTrue(any("[DRIFT]" in w and "uncommitted" in w for w in rep_dirty["warnings"]))

            # 3) Code committed AFTER doc updated -> triggers [DRIFT] with commit date
            self._git(repo, "add", "src/ttl.py")
            self._git(repo, "commit", "-m", "update ttl to 600", date_iso="2026-12-10")
            rep_committed = lint_mod.run_lint(w_root, t_root, cfg, repo_roots=[repo])
            self.assertEqual(rep_committed["drift_count"], 1)
            self.assertTrue(any("[DRIFT]" in w and "2026-12-10" in w for w in rep_committed["warnings"]))

            # 4) check_drift=False suppresses [DRIFT]
            rep_nodrift = lint_mod.run_lint(w_root, t_root, cfg, check_drift=False, repo_roots=[repo])
            self.assertEqual(rep_nodrift["drift_count"], 0)

            # 5) Exceeding max_doc_h2 triggers [OVERSIZE]
            doc_path.write_text(
                doc_path.read_text(encoding="utf-8")
                + "\n## S1\n\n## S2\n\n## S3\n\n## S4\n",
                encoding="utf-8",
            )
            rep_h2 = lint_mod.run_lint(w_root, t_root, cfg, check_drift=False)
            self.assertEqual(rep_h2["oversize_docs"], 1)
            self.assertTrue(any("[OVERSIZE]" in w for w in rep_h2["warnings"]))

            # 6) Exceeding max_doc_lines triggers [OVERSIZE]
            doc_path.write_text(
                "---\n"
                "type: overview\n"
                "domain: root\n"
                "status: confirmed\n"
                "verified-by: code\n"
                "updated: 2026-11-15\n"
                "related:\n"
                '  - "[[核心服务与调用契约]]"\n'
                "---\n\n"
                "# 工程全景与代码地图\n\n"
                "锁座超时为 900 秒 `[源码核验 src/ttl.py:1]`。\n"
                + ("- 事实条目\n" * 30),
                encoding="utf-8",
            )
            rep_lines = lint_mod.run_lint(w_root, t_root, cfg, check_drift=False)
            self.assertEqual(rep_lines["oversize_docs"], 1)
            self.assertTrue(any("[OVERSIZE]" in w for w in rep_lines["warnings"]))

    def test_claude_stop_and_session_start_hooks(self) -> None:
        presets = init_mod.load_all_presets()
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            repo.mkdir()
            wiki_root = repo / "FactLedger"
            init_mod.init_wiki(target=wiki_root, preset=presets["developer"])

            stop_script = HOOKS_DIR / "stop_record_check.py"
            session_script = HOOKS_DIR / "session_start_brief.py"
            transcript = Path(tmp) / "transcript.jsonl"

            def _run_stop(payload: dict) -> subprocess.CompletedProcess:
                return subprocess.run(
                    [sys.executable, str(stop_script), "--wiki-root", str(wiki_root)],
                    input=json.dumps(payload, ensure_ascii=False),
                    capture_output=True,
                    text=True,
                )

            def _write_transcript(entries: list[dict]) -> None:
                transcript.write_text(
                    "\n".join(json.dumps(e, ensure_ascii=False) for e in entries) + "\n",
                    encoding="utf-8",
                )

            # 1) stop_hook_active=True -> exit 0, no block
            p1 = _run_stop({"cwd": str(repo), "stop_hook_active": True, "transcript_path": str(transcript)})
            self.assertEqual(p1.returncode, 0)
            self.assertEqual(p1.stdout.strip(), "")

            # 2) Pure Q&A (< 2 tool calls, no edits) -> pass
            _write_transcript([
                {"type": "user", "message": {"role": "user", "content": "Python 里字典怎么合并？"}},
                {"type": "assistant", "message": {"role": "assistant", "content": [{"type": "text", "text": "用 d1 | d2。"}]}},
            ])
            p2 = _run_stop({"cwd": str(repo), "stop_hook_active": False, "transcript_path": str(transcript)})
            self.assertEqual(p2.returncode, 0)
            self.assertEqual(p2.stdout.strip(), "")

            # 2b) Light 2-call read-only lookup (< 4 tool calls, no edits) -> pass (saves credits/tokens)
            _write_transcript([
                {"type": "user", "message": {"role": "user", "content": "顺手看下锁座常量"}},
                {
                    "type": "assistant",
                    "message": {
                        "role": "assistant",
                        "content": [
                            {"type": "tool_use", "name": "Grep", "input": {"pattern": "TTL"}},
                            {"type": "tool_use", "name": "Read", "input": {"file_path": "src/ttl.py"}},
                            {"type": "text", "text": "TTL=900 秒。"},
                        ],
                    },
                },
            ])
            p2b = _run_stop({"cwd": str(repo), "stop_hook_active": False, "transcript_path": str(transcript)})
            self.assertEqual(p2b.returncode, 0)
            self.assertEqual(p2b.stdout.strip(), "")

            # 3) >= 4 explore/edit tool calls without fact markers or truth edit -> block
            _write_transcript([
                {"type": "user", "message": {"role": "user", "content": "帮我深度排查锁座超时与回调逻辑"}},
                {
                    "type": "assistant",
                    "message": {
                        "role": "assistant",
                        "content": [
                            {"type": "tool_use", "name": "Grep", "input": {"pattern": "TTL"}},
                            {"type": "tool_use", "name": "Read", "input": {"file_path": "src/ttl.py"}},
                            {"type": "tool_use", "name": "Read", "input": {"file_path": "src/callback.py"}},
                            {"type": "tool_use", "name": "Read", "input": {"file_path": "src/config.py"}},
                            {"type": "text", "text": "已定位，TTL=900 秒。"},
                        ],
                    },
                },
            ])
            p3 = _run_stop({"cwd": str(repo), "stop_hook_active": False, "transcript_path": str(transcript)})
            self.assertEqual(p3.returncode, 0)
            out3 = json.loads(p3.stdout)
            self.assertEqual(out3["decision"], "block")
            self.assertIn("FactLedger", out3["reason"])

            # 4) Emitted [已静默记账] marker -> pass
            _write_transcript([
                {"type": "user", "message": {"role": "user", "content": "帮我查下锁座超时逻辑"}},
                {
                    "type": "assistant",
                    "message": {
                        "role": "assistant",
                        "content": [
                            {"type": "tool_use", "name": "Grep", "input": {"pattern": "TTL"}},
                            {"type": "tool_use", "name": "Read", "input": {"file_path": "src/ttl.py"}},
                            {"type": "text", "text": "已定位。\n[已静默记账] [[工程全景与代码地图]]：TTL=900"},
                        ],
                    },
                },
            ])
            p4 = _run_stop({"cwd": str(repo), "stop_hook_active": False, "transcript_path": str(transcript)})
            self.assertEqual(p4.stdout.strip(), "")

            # 5) Edited truth/*.md directly -> pass
            _write_transcript([
                {"type": "user", "message": {"role": "user", "content": "查一下并更新文档"}},
                {
                    "type": "assistant",
                    "message": {
                        "role": "assistant",
                        "content": [
                            {"type": "tool_use", "name": "Read", "input": {"file_path": "src/ttl.py"}},
                            {
                                "type": "tool_use",
                                "name": "Edit",
                                "input": {"file_path": str(wiki_root / "truth" / "工程全景与代码地图.md")},
                            },
                            {"type": "text", "text": "已更新。"},
                        ],
                    },
                },
            ])
            p5 = _run_stop({"cwd": str(repo), "stop_hook_active": False, "transcript_path": str(transcript)})
            self.assertEqual(p5.stdout.strip(), "")

            # 6) auto_crystallize="off" -> pass even with 2+ tool calls
            cfg_path = wiki_root / "wiki-config.json"
            cfg_data = json.loads(cfg_path.read_text(encoding="utf-8"))
            cfg_data["auto_crystallize"] = "off"
            cfg_data["max_doc_h2"] = 1
            cfg_path.write_text(json.dumps(cfg_data, ensure_ascii=False, indent=2), encoding="utf-8")

            _write_transcript([
                {"type": "user", "message": {"role": "user", "content": "再查下"}},
                {
                    "type": "assistant",
                    "message": {
                        "role": "assistant",
                        "content": [
                            {"type": "tool_use", "name": "Grep", "input": {"pattern": "TTL"}},
                            {"type": "tool_use", "name": "Read", "input": {"file_path": "src/ttl.py"}},
                            {"type": "text", "text": "好了。"},
                        ],
                    },
                },
            ])
            p6 = _run_stop({"cwd": str(repo), "stop_hook_active": False, "transcript_path": str(transcript)})
            self.assertEqual(p6.stdout.strip(), "")

            # 7) SessionStart brief outputs additionalContext with [OVERSIZE] / [DRIFT]
            subprocess.run(["git", "-C", str(repo), "init"], check=True, capture_output=True)
            subprocess.run(["git", "-C", str(repo), "config", "user.name", "Test"], check=True, capture_output=True)
            subprocess.run(["git", "-C", str(repo), "config", "user.email", "test@example.com"], check=True, capture_output=True)
            src_file = repo / "src" / "ttl.py"
            src_file.parent.mkdir(parents=True)
            src_file.write_text("TTL = 900\n", encoding="utf-8")
            doc_path = wiki_root / "truth" / "工程全景与代码地图.md"
            doc_path.write_text(
                "---\n"
                "type: overview\n"
                "domain: root\n"
                "status: confirmed\n"
                "verified-by: code\n"
                "updated: 2026-11-15\n"
                "related:\n"
                '  - "[[核心服务与调用契约]]"\n'
                "---\n\n"
                "# 工程全景与代码地图\n\n"
                "## 一\n\n## 二\n\n"
                "锁座 `[源码核验 src/ttl.py:1]`。\n",
                encoding="utf-8",
            )
            ps = subprocess.run(
                [sys.executable, str(session_script), "--wiki-root", str(wiki_root), "--repo-root", str(repo)],
                input=json.dumps({"cwd": str(repo)}),
                capture_output=True,
                text=True,
            )
            self.assertEqual(ps.returncode, 0)
            out_s = json.loads(ps.stdout)
            ctx = out_s["hookSpecificOutput"]["additionalContext"]
            self.assertIn("[DRIFT]", ctx)
            self.assertIn("[OVERSIZE]", ctx)

    def test_install_claude_hooks_merge_and_clean_uninstall(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp) / "workspace"
            claude_dir = ws / ".claude"
            claude_dir.mkdir(parents=True)
            settings_file = claude_dir / "settings.json"
            existing_settings = {
                "env": {"MY_VAR": "1"},
                "hooks": {
                    "PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": "echo pre"}]}],
                },
            }
            settings_file.write_text(json.dumps(existing_settings, indent=2), encoding="utf-8")

            res = install_mod.install_kit(
                workspace=ws,
                tools=["claude"],
                scope="project",
                wiki_root=ws / "FactLedger",
                preset_id="product-manager",
                index_name="INDEX.md",
                naming_mode="any-no-spaces",
            )
            self.assertEqual(res["hook_actions"][".claude/settings.json"], "updated")
            agents_text = (ws / "AGENTS.md").read_text(encoding="utf-8")
            self.assertIn("每轮收尾自检", agents_text)

            # Re-install must be idempotent (no duplicate hooks)
            install_mod.install_kit(
                workspace=ws,
                tools=["claude"],
                scope="project",
                wiki_root=ws / "FactLedger",
                preset_id="product-manager",
                index_name="INDEX.md",
                naming_mode="any-no-spaces",
            )
            merged = json.loads(settings_file.read_text(encoding="utf-8"))
            self.assertEqual(merged["env"], {"MY_VAR": "1"})
            self.assertEqual(len(merged["hooks"]["PreToolUse"]), 1)
            self.assertEqual(len(merged["hooks"]["Stop"]), 1)
            self.assertEqual(len(merged["hooks"]["SessionStart"]), 1)

            # Uninstall strips FactLedger hooks while preserving existing settings
            un = install_mod.uninstall_kit(workspace=ws, tools=["claude"], scope="project")
            self.assertEqual(un["hook_actions"][".claude/settings.json"], "stripped")
            after = json.loads(settings_file.read_text(encoding="utf-8"))
            self.assertEqual(after["env"], {"MY_VAR": "1"})
            self.assertIn("PreToolUse", after["hooks"])
            self.assertNotIn("Stop", after["hooks"])
            self.assertNotIn("SessionStart", after["hooks"])

    def test_cross_platform_hook_protocols(self) -> None:
        presets = init_mod.load_all_presets()
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            repo.mkdir()
            self._git(repo, "init")
            self._git(repo, "config", "user.name", "Test")
            self._git(repo, "config", "user.email", "test@example.com")
            (repo / "app.py").write_text("x = 1\n", encoding="utf-8")

            wiki_root = repo / "FactLedger"
            init_mod.init_wiki(target=wiki_root, preset=presets["developer"])
            stop_script = HOOKS_DIR / "stop_record_check.py"
            session_script = HOOKS_DIR / "session_start_brief.py"
            transcript = Path(tmp) / "t.jsonl"
            transcript.write_text(
                "\n".join([
                    json.dumps({"type": "user", "message": {"role": "user", "content": "查一下 app.py"}}),
                    json.dumps({
                        "type": "assistant",
                        "message": {
                            "role": "assistant",
                            "content": [
                                {"type": "tool_use", "name": "read_file", "args": {"Path": "app.py"}},
                                {"type": "tool_use", "name": "run_command", "args": {"CommandLine": "pytest"}},
                                {"type": "text", "text": "查完了。"},
                            ],
                        },
                    }),
                ]) + "\n",
                encoding="utf-8",
            )

            # 1) Antigravity (agents): Stop returns decision="continue"; continuationActive/USER_CANCELED pass
            p_ag = subprocess.run(
                [sys.executable, str(stop_script), "--client", "agents", "--wiki-root", str(wiki_root)],
                input=json.dumps({
                    "cwd": str(repo),
                    "continuationActive": False,
                    "terminationReason": "NO_TOOL_CALL",
                    "transcriptPath": str(transcript),
                }),
                capture_output=True,
                text=True,
            )
            self.assertEqual(json.loads(p_ag.stdout)["decision"], "continue")

            p_ag_loop = subprocess.run(
                [sys.executable, str(stop_script), "--client", "agents", "--wiki-root", str(wiki_root)],
                input=json.dumps({"cwd": str(repo), "continuationActive": True, "transcriptPath": str(transcript)}),
                capture_output=True,
                text=True,
            )
            self.assertEqual(p_ag_loop.stdout.strip(), "")

            p_ag_cancel = subprocess.run(
                [sys.executable, str(stop_script), "--client", "agents", "--wiki-root", str(wiki_root)],
                input=json.dumps({"cwd": str(repo), "terminationReason": "USER_CANCELED", "transcriptPath": str(transcript)}),
                capture_output=True,
                text=True,
            )
            self.assertEqual(p_ag_cancel.stdout.strip(), "")

            p_ag_ss = subprocess.run(
                [sys.executable, str(session_script), "--client", "agents", "--wiki-root", str(wiki_root)],
                input=json.dumps({"workspacePaths": [str(repo)]}),
                capture_output=True,
                text=True,
            )
            ag_ss = json.loads(p_ag_ss.stdout)
            self.assertIn("injectSteps", ag_ss)
            self.assertIn("FactLedger", ag_ss["injectSteps"][0]["systemMessage"]["systemMessage"])

            # 2) Cursor: Stop returns followup_message when dirty & loop_count==0; {} when loop_count>=1
            p_cur = subprocess.run(
                [sys.executable, str(stop_script), "--client", "cursor", "--wiki-root", str(wiki_root)],
                input=json.dumps({"status": "completed", "loop_count": 0, "workspace_roots": [str(repo)]}),
                capture_output=True,
                text=True,
            )
            self.assertIn("followup_message", json.loads(p_cur.stdout))

            p_cur_loop = subprocess.run(
                [sys.executable, str(stop_script), "--client", "cursor", "--wiki-root", str(wiki_root)],
                input=json.dumps({"status": "completed", "loop_count": 1, "workspace_roots": [str(repo)]}),
                capture_output=True,
                text=True,
            )
            self.assertEqual(json.loads(p_cur_loop.stdout), {})

            p_cur_ss = subprocess.run(
                [sys.executable, str(session_script), "--client", "cursor", "--wiki-root", str(wiki_root)],
                input=json.dumps({"workspace_roots": [str(repo)]}),
                capture_output=True,
                text=True,
            )
            self.assertIn("additional_context", json.loads(p_cur_ss.stdout))

            # 3) Codex, WorkBuddy, Trae, Qoder, Kiro
            for client in ("codex", "workbuddy", "trae", "qoder", "kiro"):
                p_c = subprocess.run(
                    [sys.executable, str(stop_script), "--client", client, "--wiki-root", str(wiki_root)],
                    input=json.dumps({"cwd": str(repo), "stop_hook_active": False, "transcript_path": str(transcript)}),
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(json.loads(p_c.stdout)["decision"], "block")

    def test_install_all_five_workbenches_hooks_merge_and_uninstall(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp) / "workspace"
            (ws / ".agents").mkdir(parents=True)
            (ws / ".cursor").mkdir(parents=True)
            (ws / ".codex").mkdir(parents=True)
            (ws / ".workbuddy").mkdir(parents=True)

            (ws / ".agents" / "hooks.json").write_text(
                json.dumps({"custom-hook": {"Stop": [{"type": "command", "command": "echo ok"}]}}),
                encoding="utf-8",
            )
            (ws / ".cursor" / "hooks.json").write_text(
                json.dumps({"version": 1, "hooks": {"afterFileEdit": [{"command": "echo fmt"}]}}),
                encoding="utf-8",
            )
            (ws / ".codex" / "hooks.json").write_text(
                json.dumps({"hooks": {"PreToolUse": [{"matcher": "*", "hooks": [{"type": "command", "command": "echo c"}]}]}}),
                encoding="utf-8",
            )
            (ws / ".workbuddy" / "settings.json").write_text(
                json.dumps({"theme": "dark"}),
                encoding="utf-8",
            )

            all_tools = ["agents", "claude", "cursor", "codex", "workbuddy", "trae", "qoder", "kiro"]
            res = install_mod.install_kit(
                workspace=ws,
                tools=all_tools,
                scope="project",
                wiki_root=ws / "FactLedger",
                preset_id="product-manager",
                index_name="INDEX.md",
                naming_mode="any-no-spaces",
            )
            self.assertEqual(len(res["hook_actions"]), 8)
            # Re-install idempotency check
            install_mod.install_kit(
                workspace=ws,
                tools=all_tools,
                scope="project",
                wiki_root=ws / "FactLedger",
                preset_id="product-manager",
                index_name="INDEX.md",
                naming_mode="any-no-spaces",
            )

            ag_cfg = json.loads((ws / ".agents" / "hooks.json").read_text(encoding="utf-8"))
            self.assertIn("custom-hook", ag_cfg)
            self.assertIn("factledger", ag_cfg)
            self.assertEqual(len(ag_cfg["factledger"]["Stop"]), 1)

            cur_cfg = json.loads((ws / ".cursor" / "hooks.json").read_text(encoding="utf-8"))
            self.assertEqual(cur_cfg["version"], 1)
            self.assertIn("afterFileEdit", cur_cfg["hooks"])
            self.assertEqual(len(cur_cfg["hooks"]["stop"]), 1)
            self.assertEqual(len(cur_cfg["hooks"]["sessionStart"]), 1)

            codex_cfg = json.loads((ws / ".codex" / "hooks.json").read_text(encoding="utf-8"))
            self.assertEqual(len(codex_cfg["hooks"]["Stop"]), 1)
            self.assertEqual(codex_cfg["hooks"]["Stop"][0]["matcher"], "*")

            wb_cfg = json.loads((ws / ".workbuddy" / "settings.json").read_text(encoding="utf-8"))
            self.assertEqual(wb_cfg["theme"], "dark")
            self.assertEqual(len(wb_cfg["hooks"]["Stop"]), 1)

            self.assertEqual(len(json.loads((ws / ".trae" / "hooks.json").read_text(encoding="utf-8"))["hooks"]["Stop"]), 1)
            self.assertEqual(len(json.loads((ws / ".qoder" / "settings.json").read_text(encoding="utf-8"))["hooks"]["Stop"]), 1)
            self.assertEqual(len(json.loads((ws / ".kiro" / "hooks" / "factledger.json").read_text(encoding="utf-8"))["hooks"]), 2)

            # Clean uninstall must preserve all user-defined hooks/settings
            install_mod.uninstall_kit(workspace=ws, tools=all_tools, scope="project")
            self.assertNotIn("factledger", json.loads((ws / ".agents" / "hooks.json").read_text(encoding="utf-8")))
            self.assertIn("custom-hook", json.loads((ws / ".agents" / "hooks.json").read_text(encoding="utf-8")))
            cur_after = json.loads((ws / ".cursor" / "hooks.json").read_text(encoding="utf-8"))
            self.assertIn("afterFileEdit", cur_after["hooks"])
            self.assertNotIn("stop", cur_after["hooks"])
            wb_after = json.loads((ws / ".workbuddy" / "settings.json").read_text(encoding="utf-8"))
            self.assertEqual(wb_after, {"theme": "dark"})
            self.assertFalse((ws / ".claude" / "settings.json").exists())
            self.assertFalse((ws / ".trae" / "hooks.json").exists())
            self.assertFalse((ws / ".qoder" / "settings.json").exists())
            self.assertFalse((ws / ".kiro" / "hooks" / "factledger.json").exists())

    def test_standalone_enable_hooks_script_autodetects_workbuddy_and_uninstalls(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp) / "workspace"
            wb_dir = ws / ".workbuddy"
            wb_dir.mkdir(parents=True)
            (wb_dir / "settings.json").write_text(json.dumps({"theme": "light"}), encoding="utf-8")
            (ws / "AGENTS.md").write_text("# User Rules\n", encoding="utf-8")

            # Simulate Skill installed via WorkBuddy Marketplace into .workbuddy/skills/factledger
            installed_skill = wb_dir / "skills" / "factledger"
            import shutil

            shutil.copytree(KIT_ROOT / "skill", installed_skill)
            wiki_root = ws / "FactLedger"
            init_mod.init_wiki(target=wiki_root, preset=init_mod.load_all_presets()["product-manager"])

            enable_script = installed_skill / "scripts" / "enable_hooks.py"
            dry = subprocess.run(
                [sys.executable, str(enable_script), "--workspace", str(ws), "--wiki-root", str(wiki_root), "--dry-run"],
                capture_output=True,
                text=True,
            )
            self.assertEqual(dry.returncode, 0, dry.stdout + dry.stderr)
            self.assertIn("client=workbuddy", dry.stdout)
            self.assertNotIn("hooks", json.loads((wb_dir / "settings.json").read_text(encoding="utf-8")))

            run = subprocess.run(
                [sys.executable, str(enable_script), "--workspace", str(ws), "--wiki-root", str(wiki_root)],
                capture_output=True,
                text=True,
            )
            self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
            settings = json.loads((wb_dir / "settings.json").read_text(encoding="utf-8"))
            self.assertEqual(settings["theme"], "light")
            self.assertIn("Stop", settings["hooks"])
            self.assertIn("SessionStart", settings["hooks"])
            agents_text = (ws / "AGENTS.md").read_text(encoding="utf-8")
            self.assertIn("# User Rules", agents_text)
            self.assertIn("每轮收尾自检", agents_text)

            un = subprocess.run(
                [sys.executable, str(enable_script), "--workspace", str(ws), "--wiki-root", str(wiki_root), "--uninstall"],
                capture_output=True,
                text=True,
            )
            self.assertEqual(un.returncode, 0, un.stdout + un.stderr)
            self.assertEqual(json.loads((wb_dir / "settings.json").read_text(encoding="utf-8")), {"theme": "light"})
            self.assertEqual((ws / "AGENTS.md").read_text(encoding="utf-8").strip(), "# User Rules")


    def test_progressive_disclosure_skill_structure_and_size(self) -> None:
        skill_md = KIT_ROOT / "skill" / "SKILL.md"
        text = skill_md.read_text(encoding="utf-8")
        lines = text.splitlines()
        self.assertLessEqual(
            len(lines),
            85,
            f"SKILL.md should stay lightweight for progressive disclosure (got {len(lines)} lines)",
        )
        self.assertIn("分支 0", text)
        self.assertIn("0 工具调用", text)
        for rel in (
            "references/bootstrap.md",
            "references/record-and-format.md",
            "references/ops-migrate-audit.md",
        ):
            self.assertIn(rel, text)
            ref_path = KIT_ROOT / "skill" / rel
            self.assertTrue(ref_path.is_file(), f"Missing reference file: {ref_path}")
            self.assertGreater(len(ref_path.read_text(encoding="utf-8")), 200)


if __name__ == "__main__":
    unittest.main()
