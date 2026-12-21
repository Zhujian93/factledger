#!/usr/bin/env python3
"""
FactLedger One-Click Installer & Uninstaller (install.py)

Eliminates manual placeholder replacement and protects existing workspace rule
files (AGENTS.md / CLAUDE.md / GEMINI.md) using safe marker blocks.
Supports Claude Code, Cursor, Antigravity (.agents), and Codex.

Zero third-party dependencies — Python 3.9+ stdlib only.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sys
from pathlib import Path
from typing import Any

if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

KIT_ROOT = Path(__file__).resolve().parent
SKILL_SRC = KIT_ROOT / "skill"
RULES_SRC = KIT_ROOT / "agent-rules"
SCRIPTS_DIR = SKILL_SRC / "scripts"

sys.path.insert(0, str(SCRIPTS_DIR))
import init_wiki as init_mod  # noqa: E402
import lint_wiki as lint_mod  # noqa: E402

MARKER_START = "<!-- factledger:start -->"
MARKER_END = "<!-- factledger:end -->"
MARKER_BLOCK_RE = re.compile(
    r"\n?" + re.escape(MARKER_START) + r".*?" + re.escape(MARKER_END) + r"\n?",
    re.S,
)

SUPPORTED_TOOLS = ("agents", "claude", "cursor", "codex", "workbuddy", "trae", "qoder", "kiro")
HOOK_IDENTIFIERS = ("stop_record_check.py", "session_start_brief.py")


def _strip_factledger_hooks_from_event(groups: Any) -> tuple[list[Any], bool]:
    if not isinstance(groups, list):
        return [], False
    cleaned_groups: list[Any] = []
    removed_any = False
    for grp in groups:
        if not isinstance(grp, dict) or not isinstance(grp.get("hooks"), list):
            cleaned_groups.append(grp)
            continue
        kept_hooks: list[Any] = []
        for h in grp["hooks"]:
            if isinstance(h, dict) and any(
                ident in str(h.get("command", "")) for ident in HOOK_IDENTIFIERS
            ):
                removed_any = True
            else:
                kept_hooks.append(h)
        if kept_hooks:
            new_grp = dict(grp)
            new_grp["hooks"] = kept_hooks
            cleaned_groups.append(new_grp)
    return cleaned_groups, removed_any


def _strip_flat_factledger_hooks(items: Any) -> tuple[list[Any], bool]:
    if not isinstance(items, list):
        return [], False
    kept: list[Any] = []
    removed_any = False
    for item in items:
        if isinstance(item, dict) and any(
            ident in str(item.get("command", "")) for ident in HOOK_IDENTIFIERS
        ):
            removed_any = True
        else:
            kept.append(item)
    return kept, removed_any


def resolve_hook_config_path(tool: str, workspace: Path, scope: str) -> Path:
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
    return mapping[tool]


def _load_json_dict(path: Path) -> tuple[dict[str, Any], bool]:
    existed = path.is_file()
    if not existed:
        return {}, False
    raw = path.read_text(encoding="utf-8-sig")
    try:
        data = json.loads(raw) if raw.strip() else {}
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid JSON in {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError(f"Expected JSON object in {path}")
    return data, True


def upsert_tool_hooks(
    tool: str,
    config_path: Path,
    stop_script: Path,
    session_script: Path,
    wiki_abs: Path,
    workspace_abs: Path,
    dry_run: bool = False,
) -> str:
    data, existed = _load_json_dict(config_path)
    action = "updated" if existed else "created"

    py_cmd = "python" if os.name == "nt" else "python3"
    stop_cmd = f'{py_cmd} "{stop_script}" --client {tool} --wiki-root "{wiki_abs}" --repo-root "{workspace_abs}"'
    session_cmd = f'{py_cmd} "{session_script}" --client {tool} --wiki-root "{wiki_abs}" --repo-root "{workspace_abs}"'

    if tool == "agents":
        data["factledger"] = {
            "SessionStart": [{"type": "command", "command": session_cmd}],
            "Stop": [{"type": "command", "command": stop_cmd}],
        }
    elif tool == "kiro":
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
    elif tool == "cursor":
        data.setdefault("version", 1)
        hooks = data.get("hooks")
        if hooks is None:
            hooks = {}
        elif not isinstance(hooks, dict):
            raise ValueError(f"Expected 'hooks' to be a JSON object in {config_path}")
        for event_name, cmd in (("sessionStart", session_cmd), ("stop", stop_cmd)):
            kept, _ = _strip_flat_factledger_hooks(hooks.get(event_name))
            kept.append({"command": cmd})
            hooks[event_name] = kept
        data["hooks"] = hooks
    else:
        # claude, workbuddy, codex share {"hooks": {"Stop": [...], "SessionStart": [...]}}
        hooks = data.get("hooks")
        if hooks is None:
            hooks = {}
        elif not isinstance(hooks, dict):
            raise ValueError(f"Expected 'hooks' to be a JSON object in {config_path}")
        events = (
            (("SessionStart", "startup", session_cmd), ("Stop", "*", stop_cmd))
            if tool == "codex"
            else (("SessionStart", None, session_cmd), ("Stop", None, stop_cmd))
        )
        for event_name, matcher, cmd in events:
            existing_list, _ = _strip_factledger_hooks_from_event(hooks.get(event_name))
            entry: dict[str, Any] = {"hooks": [{"type": "command", "command": cmd}]}
            if matcher is not None:
                entry["matcher"] = matcher
            existing_list.append(entry)
            hooks[event_name] = existing_list
        data["hooks"] = hooks

    if not dry_run:
        config_path.parent.mkdir(parents=True, exist_ok=True)
        config_path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    return action


def remove_tool_hooks(tool: str, config_path: Path, dry_run: bool = False) -> str:
    if not config_path.is_file():
        return "not-found"
    raw = config_path.read_text(encoding="utf-8-sig")
    try:
        data = json.loads(raw) if raw.strip() else {}
    except json.JSONDecodeError:
        return "untouched"
    if not isinstance(data, dict):
        return "untouched"

    if tool == "kiro":
        if not dry_run:
            config_path.unlink()
        return "deleted"

    if tool == "agents":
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
    removed_total = False
    if tool == "cursor":
        for event_name in ("sessionStart", "stop"):
            if event_name not in hooks:
                continue
            cleaned, removed = _strip_flat_factledger_hooks(hooks[event_name])
            if removed:
                removed_total = True
            if cleaned:
                hooks[event_name] = cleaned
            else:
                del hooks[event_name]
    else:
        for event_name in ("Stop", "SessionStart"):
            if event_name not in hooks:
                continue
            cleaned, removed = _strip_factledger_hooks_from_event(hooks[event_name])
            if removed:
                removed_total = True
            if cleaned:
                hooks[event_name] = cleaned
            else:
                del hooks[event_name]

    if not removed_total:
        return "untouched"

    if hooks:
        data["hooks"] = hooks
    else:
        data.pop("hooks", None)

    is_empty = not data or (tool == "cursor" and set(data.keys()) == {"version"})
    if is_empty:
        if not dry_run:
            config_path.unlink()
        return "deleted"

    if not dry_run:
        config_path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    return "stripped"


def detect_tools(workspace: Path) -> list[str]:
    found: list[str] = []
    home = Path.home()
    checks = {
        "agents": [workspace / ".agents"],
        "claude": [workspace / ".claude", workspace / "CLAUDE.md", home / ".claude"],
        "cursor": [workspace / ".cursor", home / ".cursor"],
        "codex": [workspace / ".codex", home / ".codex"],
        "workbuddy": [workspace / ".workbuddy", home / ".workbuddy"],
        "trae": [workspace / ".trae", home / ".trae"],
        "qoder": [workspace / ".qoder", home / ".qoder"],
        "kiro": [workspace / ".kiro", home / ".kiro"],
    }
    for tool, paths in checks.items():
        if any(p.exists() for p in paths):
            found.append(tool)
    return found or ["agents", "claude"]


def resolve_skill_dest(tool: str, workspace: Path, scope: str) -> Path:
    home = Path.home()
    if scope == "global":
        mapping = {
            "agents": home / ".gemini" / "config" / "skills" / "factledger",
            "claude": home / ".claude" / "skills" / "factledger",
            "cursor": home / ".cursor" / "skills" / "factledger",
            "codex": home / ".codex" / "skills" / "factledger",
            "workbuddy": home / ".workbuddy" / "skills" / "factledger",
            "trae": home / ".trae" / "skills" / "factledger",
            "qoder": home / ".qoder" / "skills" / "factledger",
            "kiro": home / ".kiro" / "skills" / "factledger",
        }
    else:
        mapping = {
            "agents": workspace / ".agents" / "skills" / "factledger",
            "claude": workspace / ".claude" / "skills" / "factledger",
            "cursor": workspace / ".cursor" / "skills" / "factledger",
            "codex": workspace / ".codex" / "skills" / "factledger",
            "workbuddy": workspace / ".workbuddy" / "skills" / "factledger",
            "trae": workspace / ".trae" / "skills" / "factledger",
            "qoder": workspace / ".qoder" / "skills" / "factledger",
            "kiro": workspace / ".kiro" / "skills" / "factledger",
        }
    return mapping[tool]


def render_template(template_text: str, replacements: dict[str, str]) -> str:
    out = template_text
    for k, v in replacements.items():
        out = out.replace(f"{{{{{k}}}}}", v)
    return out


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


def install_kit(
    workspace: Path,
    tools: list[str],
    scope: str,
    wiki_root: Path,
    preset_id: str,
    index_name: str,
    naming_mode: str,
    skip_init: bool = False,
    enable_hooks: bool = True,
    dry_run: bool = False,
) -> dict[str, Any]:
    workspace_abs = workspace.resolve()
    wiki_abs = wiki_root.resolve()
    presets = init_mod.load_all_presets()
    if preset_id not in presets:
        raise ValueError(f"Unknown preset '{preset_id}'. Available: {', '.join(presets.keys())}")
    preset = presets[preset_id]
    idx_name = init_mod.normalize_index_filename(index_name)

    try:
        wiki_rel_display = "./" + wiki_abs.relative_to(workspace_abs).as_posix()
    except ValueError:
        wiki_rel_display = str(wiki_abs)

    installed_skills: list[str] = []
    skill_dest_by_tool: dict[str, Path] = {}
    primary_lint_script: Path | None = None

    for tool in tools:
        dest = resolve_skill_dest(tool, workspace_abs, scope)
        installed_skills.append(str(dest))
        skill_dest_by_tool[tool] = dest
        if primary_lint_script is None:
            primary_lint_script = dest / "scripts" / "lint_wiki.py"
        if not dry_run:
            if dest.exists():
                shutil.rmtree(dest)
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copytree(SKILL_SRC, dest)

    assert primary_lint_script is not None
    evidence_tags_str = " / ".join(
        f"`[{t}]`" for t in preset["wiki_config"].get("evidence_tags", ["已核验事实"])
    )
    replacements = {
        "WIKI_ROOT": wiki_rel_display,
        "INDEX_FILENAME": idx_name,
        "EVIDENCE_TAGS": evidence_tags_str,
        "LINT_SCRIPT": str(primary_lint_script),
    }

    rule_actions: dict[str, str] = {}
    agents_tpl = (RULES_SRC / "AGENTS.md").read_text(encoding="utf-8-sig")
    rule_actions["AGENTS.md"] = upsert_marker_block(
        workspace_abs / "AGENTS.md",
        render_template(agents_tpl, replacements),
        dry_run=dry_run,
    )

    if "claude" in tools:
        claude_tpl = (RULES_SRC / "CLAUDE.md").read_text(encoding="utf-8-sig")
        rule_actions["CLAUDE.md"] = upsert_marker_block(
            workspace_abs / "CLAUDE.md",
            render_template(claude_tpl, replacements),
            dry_run=dry_run,
        )

    if "agents" in tools:
        gemini_tpl = (RULES_SRC / "GEMINI.md").read_text(encoding="utf-8-sig")
        rule_actions["GEMINI.md"] = upsert_marker_block(
            workspace_abs / "GEMINI.md",
            render_template(gemini_tpl, replacements),
            dry_run=dry_run,
        )

    if "cursor" in tools:
        mdc_tpl = (RULES_SRC / "factledger.mdc").read_text(encoding="utf-8-sig")
        mdc_dest = workspace_abs / ".cursor" / "rules" / "factledger.mdc"
        rendered_mdc = render_template(mdc_tpl, replacements)
        if not dry_run:
            mdc_dest.parent.mkdir(parents=True, exist_ok=True)
            mdc_dest.write_text(rendered_mdc, encoding="utf-8", newline="\n")
        rule_actions[".cursor/rules/factledger.mdc"] = "written"

    hook_actions: dict[str, str] = {}
    if enable_hooks:
        for tool in tools:
            tool_dest = skill_dest_by_tool[tool]
            cfg_path = resolve_hook_config_path(tool, workspace_abs, scope)
            rel_cfg = (
                cfg_path.relative_to(workspace_abs).as_posix()
                if scope == "project"
                else str(cfg_path)
            )
            hook_actions[rel_cfg] = upsert_tool_hooks(
                tool=tool,
                config_path=cfg_path,
                stop_script=tool_dest / "hooks" / "stop_record_check.py",
                session_script=tool_dest / "hooks" / "session_start_brief.py",
                wiki_abs=wiki_abs,
                workspace_abs=workspace_abs,
                dry_run=dry_run,
            )

    init_result = None
    lint_result = None
    if not skip_init:
        init_result = init_mod.init_wiki(
            target=wiki_abs,
            preset=preset,
            index_name=idx_name,
            naming_mode=naming_mode,
            dry_run=dry_run,
        )
        if not dry_run:
            w_root, t_root, cfg, _ = lint_mod.discover_config_and_roots(str(wiki_abs), None)
            lint_result = lint_mod.run_lint(w_root, t_root, cfg)

    return {
        "workspace": str(workspace_abs),
        "tools": tools,
        "scope": scope,
        "installed_skills": installed_skills,
        "rule_actions": rule_actions,
        "hook_actions": hook_actions,
        "init_result": init_result,
        "lint_result": lint_result,
        "dry_run": dry_run,
    }


def uninstall_kit(
    workspace: Path,
    tools: list[str],
    scope: str,
    dry_run: bool = False,
) -> dict[str, Any]:
    workspace_abs = workspace.resolve()
    removed_skills: list[str] = []
    for tool in tools:
        dest = resolve_skill_dest(tool, workspace_abs, scope)
        if dest.exists():
            removed_skills.append(str(dest))
            if not dry_run:
                shutil.rmtree(dest)

    rule_actions: dict[str, str] = {}
    for fname in ("AGENTS.md", "CLAUDE.md", "GEMINI.md"):
        rule_actions[fname] = remove_marker_block(workspace_abs / fname, dry_run=dry_run)

    mdc_path = workspace_abs / ".cursor" / "rules" / "factledger.mdc"
    if mdc_path.is_file():
        if not dry_run:
            mdc_path.unlink()
        rule_actions[".cursor/rules/factledger.mdc"] = "deleted"
    else:
        rule_actions[".cursor/rules/factledger.mdc"] = "not-found"

    hook_actions: dict[str, str] = {}
    for tool in tools:
        cfg_path = resolve_hook_config_path(tool, workspace_abs, scope)
        rel_cfg = (
            cfg_path.relative_to(workspace_abs).as_posix()
            if scope == "project"
            else str(cfg_path)
        )
        hook_actions[rel_cfg] = remove_tool_hooks(tool, cfg_path, dry_run=dry_run)

    return {
        "workspace": str(workspace_abs),
        "removed_skills": removed_skills,
        "rule_actions": rule_actions,
        "hook_actions": hook_actions,
        "dry_run": dry_run,
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="One-click installer & uninstaller for FactLedger (事实账本)."
    )
    parser.add_argument(
        "--workspace",
        default=".",
        help="Target workspace root directory (default: current directory).",
    )
    parser.add_argument(
        "--tools",
        default="auto",
        help="Comma-separated tools: agents,claude,cursor,codex,workbuddy,trae,qoder,kiro or 'auto' (default: auto).",
    )
    parser.add_argument(
        "--scope",
        choices=("project", "global"),
        default="project",
        help="Install skills into project workspace or user global directory (default: project).",
    )
    parser.add_argument(
        "--wiki-root",
        default=None,
        help="Directory for the knowledge base (default: <workspace>/FactLedger).",
    )
    parser.add_argument(
        "--preset",
        default=init_mod.DEFAULT_PRESET_ID,
        help=f"Industry preset (default: {init_mod.DEFAULT_PRESET_ID}).",
    )
    parser.add_argument(
        "--index-name",
        default="INDEX.md",
        help="Index filename ending with .md (default: INDEX.md).",
    )
    parser.add_argument(
        "--naming",
        choices=init_mod.VALID_NAMING_MODES,
        default="any-no-spaces",
        help="Filename naming mode (default: any-no-spaces).",
    )
    parser.add_argument(
        "--skip-init",
        action="store_true",
        help="Only install skill and rules without initializing a knowledge base.",
    )
    parser.add_argument(
        "--no-hooks",
        action="store_true",
        help="Skip configuring workbench Stop / SessionStart hooks.",
    )
    parser.add_argument(
        "--uninstall",
        action="store_true",
        help="Safely uninstall FactLedger skill, hooks, and marker blocks (preserves your wiki data).",
    )
    parser.add_argument("--dry-run", action="store_true", help="Preview actions without changing files.")
    parser.add_argument("--json", action="store_true", help="Output result as JSON.")

    args = parser.parse_args()
    workspace = Path(args.workspace).resolve()

    if args.tools == "auto":
        tools = detect_tools(workspace)
    else:
        tools = [t.strip().lower() for t in args.tools.split(",") if t.strip()]
        invalid = [t for t in tools if t not in SUPPORTED_TOOLS]
        if invalid:
            print(f"ERROR: Unsupported tool(s): {', '.join(invalid)}. Choose from {', '.join(SUPPORTED_TOOLS)}")
            return 2

    if args.uninstall:
        res = uninstall_kit(workspace, tools, args.scope, dry_run=args.dry_run)
        if args.json:
            print(json.dumps(res, ensure_ascii=False, indent=2))
        else:
            prefix = "[DRY-RUN] " if args.dry_run else ""
            print(f"{prefix}FactLedger uninstalled from {res['workspace']}")
            print(f"  Removed skills: {res['removed_skills'] or '(none)'}")
            print(f"  Rule updates  : {res['rule_actions']}")
            print(f"  Hook updates  : {res['hook_actions']}")
            print("  Note: Your knowledge base directory was NOT deleted.")
        return 0

    wiki_root = Path(args.wiki_root) if args.wiki_root else (workspace / "FactLedger")
    try:
        res = install_kit(
            workspace=workspace,
            tools=tools,
            scope=args.scope,
            wiki_root=wiki_root,
            preset_id=args.preset,
            index_name=args.index_name,
            naming_mode=args.naming,
            skip_init=args.skip_init,
            enable_hooks=not args.no_hooks,
            dry_run=args.dry_run,
        )
    except ValueError as exc:
        print(f"ERROR: {exc}")
        return 2

    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0

    prefix = "[DRY-RUN] " if args.dry_run else ""
    print(f"{prefix}FactLedger v2.0 installed successfully!")
    print(f"  Workspace : {res['workspace']}")
    print(f"  Tools     : {', '.join(res['tools'])} (scope: {res['scope']})")
    for sp in res["installed_skills"]:
        print(f"  Skill dir : {sp}")
    print(f"  Rules     : {res['rule_actions']}")
    if res.get("hook_actions"):
        print(f"  Hooks     : {res['hook_actions']}")
    if res["init_result"]:
        ir = res["init_result"]
        print(f"  Wiki root : {ir['target']} (preset: {ir['preset']}, created: {len(ir['created'])})")
    if res["lint_result"]:
        lr = res["lint_result"]
        print(
            f"  First lint: Errors={len(lr['errors'])}, Warnings={len(lr['warnings'])}, "
            f"Docs={lr['scanned_docs']} (templates={lr['template_docs']})"
        )
    if "codex" in res["tools"] and res.get("hook_actions"):
        print("\nCodex note: Run /hooks inside Codex TUI once to review and trust the newly registered hooks.")
    print("\nReminder: Restart your AI IDE/CLI or open a new session so it discovers the new 'factledger' skill.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
