#!/usr/bin/env python3
"""
FactLedger Cross-Platform SessionStart Hook (session_start_brief.py)

Runs a fast health check (including git-backed [DRIFT], [OVERSIZE], [STALE], and Errors)
at session startup and injects a concise summary into the workbench context across 8 workbenches:
- claude / codex / workbuddy / trae / qoder : {"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": ...}}
- agents (Antigravity)                      : {"injectSteps": [{"systemMessage": {"systemMessage": ...}}]}
- cursor                                    : {"additional_context": ...}
- kiro                                      : {"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": ...}}

Zero third-party dependencies — Python 3.9+ stdlib only.
Never crashes or blocks session startup on unexpected errors (fails open with exit 0).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

HOOK_DIR = Path(__file__).resolve().parent
SCRIPTS_DIR = HOOK_DIR.parent / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

import lint_wiki as lint_mod  # noqa: E402

SUPPORTED_CLIENTS = ("claude", "agents", "cursor", "codex", "workbuddy", "trae", "qoder", "kiro")
MAX_CONTEXT_CHARS = 1800


def find_wiki_config(wiki_root_arg: str | None, cwd_candidates: list[str]) -> Path | None:
    candidates: list[Path] = []
    if wiki_root_arg:
        candidates.append(Path(wiki_root_arg).expanduser())
    for cwd_str in cwd_candidates:
        if not cwd_str:
            continue
        cwd_path = Path(cwd_str).expanduser()
        candidates.append(cwd_path)
        candidates.append(cwd_path / "FactLedger")
        for parent in cwd_path.parents:
            candidates.append(parent)
            candidates.append(parent / "FactLedger")

    seen: set[Path] = set()
    for cand in candidates:
        try:
            resolved = cand.resolve()
        except OSError:
            continue
        if resolved in seen:
            continue
        seen.add(resolved)
        cfg_file = resolved / "wiki-config.json"
        if cfg_file.is_file():
            return cfg_file
    return None


def build_brief(report: dict, wiki_root: Path) -> str:
    errors = list(report.get("errors", []))
    warnings = list(report.get("warnings", []))

    drift_warns = [w for w in warnings if w.startswith("[DRIFT]")]
    oversize_warns = [w for w in warnings if w.startswith("[OVERSIZE]")]
    stale_warns = [w for w in warnings if w.startswith("[STALE]")]

    prioritized = drift_warns + errors + oversize_warns + stale_warns
    if not prioritized:
        cov_str = (
            f"证据覆盖率 {report['evidence_coverage_pct']}%"
            if report.get("evidence_coverage_pct") is not None
            else "尚无已确认文档"
        )
        return (
            f"[FactLedger] 账本健康（{wiki_root}）："
            f"已确认 {report['confirmed_docs']} 篇 / 模板 {report['template_docs']} 篇，"
            f"{cov_str}，0 漂移，0 错误。"
        )

    lines = [
        f"[FactLedger 巡检提醒] 知识库 `{wiki_root}` 发现需要关注的变化（共 {len(prioritized)} 项）：",
    ]
    for item in prioritized[:8]:
        lines.append(f"- {item}")
    if len(prioritized) > 8:
        lines.append(f"- ...另有 {len(prioritized) - 8} 项，可运行 `lint_wiki.py --stats` 查看完整清单。")
    lines.append("请在本次协作涉及相关模块时，主动提醒用户复核并同步更新 `truth/` 事实账本。")

    text = "\n".join(lines)
    if len(text) > MAX_CONTEXT_CHARS:
        text = text[: MAX_CONTEXT_CHARS - 20].rstrip() + "\n...(truncated)"
    return text


def format_output(client: str, context: str) -> dict:
    if client == "agents":
        return {
            "injectSteps": [
                {
                    "systemMessage": {
                        "systemMessage": context,
                    }
                }
            ]
        }
    if client == "cursor":
        return {"additional_context": context}
    return {
        "hookSpecificOutput": {
            "hookEventName": "SessionStart",
            "additionalContext": context,
        }
    }


def run_hook(args: argparse.Namespace) -> int:
    try:
        raw_stdin = sys.stdin.read()
        payload = json.loads(raw_stdin) if raw_stdin.strip() else {}
        if not isinstance(payload, dict):
            payload = {}
    except Exception:
        payload = {}

    cwd_candidates: list[str] = []
    if payload.get("cwd"):
        cwd_candidates.append(str(payload["cwd"]))
    for key in ("workspacePaths", "workspace_roots"):
        vals = payload.get(key)
        if isinstance(vals, list):
            cwd_candidates.extend(str(v) for v in vals if v)

    cfg_path = find_wiki_config(args.wiki_root, cwd_candidates)
    if cfg_path is None:
        return 0

    repo_roots: list[str] = []
    if args.repo_root:
        repo_roots.extend(args.repo_root)
    repo_roots.extend(cwd_candidates)

    w_root, t_root, cfg, _ = lint_mod.discover_config_and_roots(None, str(cfg_path))
    report = lint_mod.run_lint(
        w_root,
        t_root,
        cfg,
        warn_templates=False,
        check_drift=True,
        repo_roots=repo_roots,
    )
    context = build_brief(report, w_root)
    print(json.dumps(format_output(args.client, context), ensure_ascii=False))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="FactLedger Cross-Platform SessionStart Hook.")
    parser.add_argument(
        "--client",
        choices=SUPPORTED_CLIENTS,
        default="claude",
        help="Target workbench hook protocol (default: claude).",
    )
    parser.add_argument("--wiki-root", default=None, help="Path to FactLedger wiki root.")
    parser.add_argument(
        "--repo-root",
        action="append",
        default=None,
        help="Additional repository root directory for [DRIFT] checks (repeatable).",
    )
    args = parser.parse_args()
    try:
        return run_hook(args)
    except Exception:
        return 0


if __name__ == "__main__":
    sys.exit(main())
