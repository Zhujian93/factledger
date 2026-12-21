#!/usr/bin/env python3
"""
FactLedger Standalone Hook & Rule Enabler (enable_hooks.py)

Used when FactLedger is installed directly from a Skill marketplace (e.g. WorkBuddy,
Claude Code, Antigravity, Cursor, Codex, Trae, Qoder, Kiro) without running the
outer kit's `install.py`. Safely merges SessionStart + Stop hooks and appends the
end-of-turn self-check block into `AGENTS.md` using marker tags.

Zero third-party dependencies — Python 3.9+ stdlib only.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path
from typing import Any

if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

SKILL_DIR = Path(__file__).resolve().parent.parent
HOOKS_DIR = SKILL_DIR / "hooks"
SUPPORTED_CLIENTS = ("claude", "agents", "cursor", "codex", "workbuddy", "trae", "qoder", "kiro")
HOOK_IDENTIFIERS = ("stop_record_check.py", "session_start_brief.py")

MARKER_START = "<!-- factledger:start -->"
MARKER_END = "<!-- factledger:end -->"
MARKER_BLOCK_RE = re.compile(
    r"\n?" + re.escape(MARKER_START) + r".*?" + re.escape(MARKER_END) + r"\n?",
    re.S,
)


def infer_client_from_skill_dir(skill_dir: Path) -> str:
    parts = [p.lower() for p in skill_dir.resolve().parts]
    mapping = {
        ".workbuddy": "workbuddy",
        ".claude": "claude",
        ".cursor": "cursor",
        ".codex": "codex",
        ".trae": "trae",
        ".qoder": "qoder",
        ".kiro": "kiro",
        ".agents": "agents",
        ".gemini": "agents",
    }
    for part in reversed(parts):
        if part in mapping:
            return mapping[part]
    return "agents"


def infer_scope_from_skill_dir(skill_dir: Path, workspace: Path) -> str:
    try:
        skill_dir.resolve().relative_to(workspace.resolve())
        return "project"
    except ValueError:
        pass
    try:
        skill_dir.resolve().relative_to(Path.home().resolve())
        return "global"
    except ValueError:
        return "project"


def resolve_hook_config_path(client: str, workspace: Path, scope: str) -> Path:
    home = Path.home()
    if scope == "global":
        mapping = {
            "claude": home / ".claude" / "settings.json",
            "workbuddy": home / ".workbuddy" / "settings.json",
            "codex": home / ".codex" / "hooks.json",
            "agents": home / ".gemini" / "config" / "hooks.json",
            "cursor": home / ".cursor" / "hooks.json",
            "trae": home / ".trae" / "hooks.json",
            "qoder": home / ".qoder" / "settings.json",
            "kiro": home / ".kiro" / "hooks" / "factledger.json",
        }
    else:
        mapping = {
            "claude": workspace / ".claude" / "settings.json",
            "workbuddy": workspace / ".workbuddy" / "settings.json",
            "codex": workspace / ".codex" / "hooks.json",
            "agents": workspace / ".agents" / "hooks.json",
            "cursor": workspace / ".cursor" / "hooks.json",
            "trae": workspace / ".trae" / "hooks.json",
            "qoder": workspace / ".qoder" / "settings.json",
            "kiro": workspace / ".kiro" / "hooks" / "factledger.json",
        }
    return mapping[client]


def _strip_factledger_hooks_from_event(groups: Any) -> tuple[list[Any], bool]:
    if not isinstance(groups, list):
        return [], False
    cleaned: list[Any] = []
    removed_any = False
    for grp in groups:
        if not isinstance(grp, dict) or not isinstance(grp.get("hooks"), list):
            cleaned.append(grp)
            continue
        kept = [
            h
            for h in grp["hooks"]
            if not (isinstance(h, dict) and any(i in str(h.get("command", "")) for i in HOOK_IDENTIFIERS))
        ]
        if len(kept) != len(grp["hooks"]):
            removed_any = True
        if kept:
            new_grp = dict(grp)
            new_grp["hooks"] = kept
            cleaned.append(new_grp)
    return cleaned, removed_any


def _strip_flat_factledger_hooks(items: Any) -> tuple[list[Any], bool]:
    if not isinstance(items, list):
        return [], False
    kept = [
        item
        for item in items
        if not (isinstance(item, dict) and any(i in str(item.get("command", "")) for i in HOOK_IDENTIFIERS))
    ]
    return kept, len(kept) != len(items)


def upsert_hooks(
    client: str,
    config_path: Path,
    wiki_abs: Path,
    workspace_abs: Path,
    dry_run: bool = False,
) -> str:
    existed = config_path.is_file()
    if existed:
        raw = config_path.read_text(encoding="utf-8-sig")
        data = json.loads(raw) if raw.strip() else {}
        if not isinstance(data, dict):
            raise ValueError(f"Expected JSON object in {config_path}")
        action = "updated"
    else:
        data = {}
        action = "created"

    py_cmd = "python" if os.name == "nt" else "python3"
    stop_script = HOOKS_DIR / "stop_record_check.py"
    session_script = HOOKS_DIR / "session_start_brief.py"
    stop_cmd = f'{py_cmd} "{stop_script}" --client {client} --wiki-root "{wiki_abs}" --repo-root "{workspace_abs}"'
    session_cmd = f'{py_cmd} "{session_script}" --client {client} --wiki-root "{wiki_abs}" --repo-root "{workspace_abs}"'

    if client == "agents":
        data["factledger"] = {
            "SessionStart": [{"type": "command", "command": session_cmd}],
            "Stop": [{"type": "command", "command": stop_cmd}],
        }
    elif client == "kiro":
        data = {
            "version": "v1",
            "hooks": [
                {
                    "name": "factledger-session-start",
                    "trigger": "SessionStart",
                    "action": {"type": "command", "command": session_cmd},
                },
                {
                    "name": "factledger-stop-check",
                    "trigger": "Stop",
                    "action": {"type": "command", "command": stop_cmd},
                },
            ],
        }
    elif client == "cursor":
        data.setdefault("version", 1)
        hooks = data.get("hooks") or {}
        if not isinstance(hooks, dict):
            raise ValueError(f"Expected 'hooks' object in {config_path}")
        for ev, cmd in (("sessionStart", session_cmd), ("stop", stop_cmd)):
            kept, _ = _strip_flat_factledger_hooks(hooks.get(ev))
            kept.append({"command": cmd})
            hooks[ev] = kept
        data["hooks"] = hooks
    else:
        hooks = data.get("hooks") or {}
        if not isinstance(hooks, dict):
            raise ValueError(f"Expected 'hooks' object in {config_path}")
        events = (
            (("SessionStart", "startup", session_cmd), ("Stop", "*", stop_cmd))
            if client == "codex"
            else (("SessionStart", None, session_cmd), ("Stop", None, stop_cmd))
        )
        for ev, matcher, cmd in events:
            kept, _ = _strip_factledger_hooks_from_event(hooks.get(ev))
            entry: dict[str, Any] = {"hooks": [{"type": "command", "command": cmd}]}
            if matcher is not None:
                entry["matcher"] = matcher
            kept.append(entry)
            hooks[ev] = kept
        data["hooks"] = hooks

    if not dry_run:
        config_path.parent.mkdir(parents=True, exist_ok=True)
        config_path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    return action


def remove_hooks(client: str, config_path: Path, dry_run: bool = False) -> str:
    if not config_path.is_file():
        return "not-found"
    raw = config_path.read_text(encoding="utf-8-sig")
    try:
        data = json.loads(raw) if raw.strip() else {}
    except json.JSONDecodeError:
        return "untouched"
    if not isinstance(data, dict):
        return "untouched"

    if client == "kiro":
        if not dry_run:
            config_path.unlink()
        return "deleted"

    if client == "agents":
        if "factledger" not in data:
            return "untouched"
        del data["factledger"]
        if not data:
            if not dry_run:
                config_path.unlink()
            return "deleted"
        if not dry_run:
            config_path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
        return "stripped"

    if not isinstance(data.get("hooks"), dict):
        return "untouched"
    hooks = dict(data["hooks"])
    removed_any = False
    if client == "cursor":
        for ev in ("sessionStart", "stop"):
            if ev in hooks:
                cleaned, rem = _strip_flat_factledger_hooks(hooks[ev])
                removed_any = removed_any or rem
                if cleaned:
                    hooks[ev] = cleaned
                else:
                    del hooks[ev]
    else:
        for ev in ("SessionStart", "Stop"):
            if ev in hooks:
                cleaned, rem = _strip_factledger_hooks_from_event(hooks[ev])
                removed_any = removed_any or rem
                if cleaned:
                    hooks[ev] = cleaned
                else:
                    del hooks[ev]

    if not removed_any:
        return "untouched"
    if hooks:
        data["hooks"] = hooks
    else:
        data.pop("hooks", None)
    if not data or (client == "cursor" and set(data.keys()) == {"version"}):
        if not dry_run:
            config_path.unlink()
        return "deleted"
    if not dry_run:
        config_path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    return "stripped"


def build_agents_block(wiki_display: str, index_filename: str, evidence_tags: str) -> str:
    return (
        "# 工作区知识协作规则（FactLedger）\n\n"
        f"- **知识库位置**：`{wiki_display}/`（总索引：`{wiki_display}/{index_filename}`，配置：`{wiki_display}/wiki-config.json`）\n"
        "- **按需先查**：当任务涉及本知识库已覆盖的业务、系统或专业领域时，先通过总索引 → 域索引定位现行文档，不凭记忆臆测；无关的独立任务无需强行读库。\n"
        f"- **四层隔离**：已证实事实（附证据标签：{evidence_tags}）写入 `truth/`；在研方案与待定草案留在 `projects/`；草稿放 `drafts/`；原件归档 `raw/` 且永不修改。\n"
        "- **证据优先与缺口先行**：推翻旧结论直接覆写最新事实并记入 `truth/log.md`；关键前提缺失或冲突时先向用户报缺确认，不先斩后奏。\n"
        "- **沉淀与维护**：事实沉淀、原件编译、批量导入、体检修复与项目归档统一调用 `factledger` Skill，并严格遵守 `wiki-config.json` 中的 `auto_crystallize` 与 `crystallize_prompt` 开关。\n"
        "- **每轮收尾自检（Fact-in-the-Loop，无需等待 Skill 显式触发）**：\n"
        "  - 每次排查代码、修改实现、核对原件或解决业务问题准备结束回复前，自检本轮是否产生了未入库或与 `truth/` 冲突的新事实；\n"
        "  - 按 `auto_crystallize`（默认 `hybrid`）执行：有精确源码 `file:line` 或 `raw/` 原件锚点的客观现行事实，静默更新对应主文档并置顶记录 `truth/log.md`，回复末尾附一行 `[已静默记账] [[文档名]]：<摘要>（证据：<锚点>）`；用户口述背景或无法确认是否已落地的结论，绝不擅自写入 `truth/`，仅在末尾合并输出一行 `[待确认记账]` 轻声询问；未上线草案与讨论只留 `projects/`；\n"
        "  - 纯闲聊、通用语法问答或未产生新事实时静默跳过，不输出多余提示。"
    )


def upsert_marker_block(path: Path, block_body: str, dry_run: bool = False) -> str:
    wrapped = f"{MARKER_START}\n{block_body.strip()}\n{MARKER_END}\n"
    if path.is_file():
        existing = path.read_text(encoding="utf-8-sig")
        if MARKER_START in existing and MARKER_END in existing:
            updated = MARKER_BLOCK_RE.sub("\n" + wrapped, existing).lstrip("\n")
            action = "updated"
        else:
            sep = "\n\n" if existing.strip() else ""
            updated = existing.rstrip() + sep + wrapped
            action = "appended"
    else:
        updated = wrapped
        action = "created"
    if not dry_run:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(updated, encoding="utf-8", newline="\n")
    return action


def remove_marker_block(path: Path, dry_run: bool = False) -> str:
    if not path.is_file():
        return "not-found"
    existing = path.read_text(encoding="utf-8-sig")
    if MARKER_START not in existing or MARKER_END not in existing:
        return "untouched"
    cleaned = MARKER_BLOCK_RE.sub("\n", existing).strip()
    if not cleaned:
        if not dry_run:
            path.unlink()
        return "deleted"
    if not dry_run:
        path.write_text(cleaned + "\n", encoding="utf-8", newline="\n")
    return "stripped"


def main() -> int:
    parser = argparse.ArgumentParser(description="Enable or disable FactLedger hooks & AGENTS.md self-check.")
    parser.add_argument("--workspace", default=".", help="Workspace root directory (default: current directory).")
    parser.add_argument("--wiki-root", default=None, help="Path to FactLedger wiki root (default: <workspace>/FactLedger).")
    parser.add_argument("--client", default="auto", choices=("auto", *SUPPORTED_CLIENTS), help="Target workbench (default: auto).")
    parser.add_argument("--scope", default="auto", choices=("auto", "project", "global"), help="Hook config scope (default: auto).")
    parser.add_argument("--no-rules", action="store_true", help="Skip appending self-check block to AGENTS.md.")
    parser.add_argument("--uninstall", action="store_true", help="Safely remove hooks and AGENTS.md marker block.")
    parser.add_argument("--dry-run", action="store_true", help="Preview changes without modifying files.")
    args = parser.parse_args()

    ws_abs = Path(args.workspace).expanduser().resolve()
    wiki_abs = Path(args.wiki_root).expanduser().resolve() if args.wiki_root else (ws_abs / "FactLedger")
    client = infer_client_from_skill_dir(SKILL_DIR) if args.client == "auto" else args.client
    scope = infer_scope_from_skill_dir(SKILL_DIR, ws_abs) if args.scope == "auto" else args.scope
    hook_cfg_path = resolve_hook_config_path(client, ws_abs, scope)

    prefix = "[DRY-RUN] " if args.dry_run else ""
    if args.uninstall:
        hook_res = remove_hooks(client, hook_cfg_path, dry_run=args.dry_run)
        rule_res = remove_marker_block(ws_abs / "AGENTS.md", dry_run=args.dry_run) if not args.no_rules else "skipped"
        print(f"{prefix}FactLedger hooks disabled (client={client}, scope={scope}):")
        print(f"  Hooks ({hook_cfg_path}): {hook_res}")
        print(f"  Rules ({ws_abs / 'AGENTS.md'}): {rule_res}")
        return 0

    cfg_file = wiki_abs / "wiki-config.json"
    idx_name = "INDEX.md"
    ev_tags = "`[源码核验]` / `[业务确认]` / `[线上实测]`"
    if cfg_file.is_file():
        try:
            cfg = json.loads(cfg_file.read_text(encoding="utf-8-sig"))
            idx_name = cfg.get("index_filename", idx_name)
            tags = cfg.get("evidence_tags")
            if isinstance(tags, list) and tags:
                ev_tags = " / ".join(f"`[{t}]`" for t in tags)
        except Exception:
            pass

    try:
        wiki_display = "./" + wiki_abs.relative_to(ws_abs).as_posix()
    except ValueError:
        wiki_display = str(wiki_abs)

    hook_res = upsert_hooks(client, hook_cfg_path, wiki_abs, ws_abs, dry_run=args.dry_run)
    rule_res = (
        upsert_marker_block(ws_abs / "AGENTS.md", build_agents_block(wiki_display, idx_name, ev_tags), dry_run=args.dry_run)
        if not args.no_rules
        else "skipped"
    )

    print(f"{prefix}FactLedger hooks & self-check enabled (client={client}, scope={scope}):")
    print(f"  Hooks ({hook_cfg_path}): {hook_res}")
    print(f"  Rules ({ws_abs / 'AGENTS.md'}): {rule_res}")
    if client == "codex" and not args.dry_run:
        print("  Codex note: Run /hooks inside Codex TUI once to review and trust the newly registered hooks.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
