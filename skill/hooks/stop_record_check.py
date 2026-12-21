#!/usr/bin/env python3
"""
FactLedger Cross-Platform Stop Hook (stop_record_check.py)

Mechanically enforces Fact-in-the-Loop (事实在回路) across 8 local AI workbenches:
- claude    : Claude Code (.claude/settings.json)       -> {"decision": "block", "reason": ...}
- agents    : Antigravity (.agents/hooks.json)          -> {"decision": "continue", "reason": ...}
- cursor    : Cursor (.cursor/hooks.json)               -> {"followup_message": ...} / {}
- codex     : OpenAI Codex CLI (.codex/hooks.json)      -> {"decision": "block", "reason": ...}
- workbuddy : Tencent WorkBuddy (settings.json)         -> {"decision": "block", "reason": ...}
- trae      : ByteDance Trae (.trae/hooks.json)         -> {"decision": "block", "reason": ...}
- qoder     : Alibaba Qoder (.qoder/settings.json)      -> {"decision": "block", "reason": ...}
- kiro      : AWS Kiro (.kiro/hooks/factledger.json)    -> {"decision": "block", "reason": ...}

Zero third-party dependencies — Python 3.9+ stdlib only.
Never crashes or blocks on unexpected errors (fails open with exit 0).
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

SUPPORTED_CLIENTS = ("claude", "agents", "cursor", "codex", "workbuddy", "trae", "qoder", "kiro")
EXPLORE_OR_EDIT_TOOLS = {
    "Read",
    "Edit",
    "Write",
    "MultiEdit",
    "Bash",
    "Grep",
    "Glob",
    "read_file",
    "edit_file",
    "write_file",
    "run_command",
}
EDIT_TOOLS = {"Edit", "Write", "MultiEdit", "edit_file", "write_file"}
FACT_MARKERS = ("[已静默记账]", "[待确认记账]", "[无新事实]")


def emit_allow(client: str) -> int:
    if client == "cursor":
        print("{}")
    return 0


def emit_prompt(client: str, reason: str) -> int:
    if client == "agents":
        out = {"decision": "continue", "reason": reason}
    elif client == "cursor":
        out = {"followup_message": reason}
    else:
        out = {"decision": "block", "reason": reason}
    print(json.dumps(out, ensure_ascii=False))
    return 0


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


def extract_role_and_content(entry: dict[str, Any]) -> tuple[str, Any]:
    msg = entry.get("message")
    if isinstance(msg, dict):
        role = str(msg.get("role") or entry.get("type") or "").lower()
        return role, msg.get("content")
    role = str(entry.get("role") or entry.get("type") or "").lower()
    return role, entry.get("content")


def is_real_user_prompt(entry: dict[str, Any]) -> bool:
    if entry.get("isMeta"):
        return False
    role, content = extract_role_and_content(entry)
    if role != "user":
        return False
    if isinstance(content, str):
        return bool(content.strip())
    if isinstance(content, list):
        return any(
            isinstance(item, dict)
            and item.get("type") == "text"
            and bool(str(item.get("text", "")).strip())
            for item in content
        )
    return False


def parse_last_turn(transcript_path: Path) -> tuple[list[str], list[tuple[str, dict[str, Any]]]]:
    """Return (assistant_texts, tool_calls) since the last real user text message."""
    if not transcript_path.is_file():
        return [], []
    try:
        raw_lines = transcript_path.read_text(encoding="utf-8-sig", errors="replace").splitlines()
    except OSError:
        return [], []

    entries: list[dict[str, Any]] = []
    for line in raw_lines:
        s = line.strip()
        if not s:
            continue
        try:
            obj = json.loads(s)
            if isinstance(obj, dict):
                entries.append(obj)
        except json.JSONDecodeError:
            continue

    last_user_idx = -1
    for i, entry in enumerate(entries):
        if is_real_user_prompt(entry):
            last_user_idx = i

    turn_entries = entries[last_user_idx + 1 :] if last_user_idx >= 0 else entries
    assistant_texts: list[str] = []
    tool_calls: list[tuple[str, dict[str, Any]]] = []

    for entry in turn_entries:
        role, content = extract_role_and_content(entry)
        if role not in ("assistant", "model"):
            continue
        if isinstance(content, str):
            assistant_texts.append(content)
        elif isinstance(content, list):
            for item in content:
                if not isinstance(item, dict):
                    continue
                itype = item.get("type")
                if itype == "text" and item.get("text"):
                    assistant_texts.append(str(item["text"]))
                elif itype == "tool_use":
                    name = str(item.get("name") or "")
                    inp = item.get("input") or item.get("args")
                    tool_calls.append((name, inp if isinstance(inp, dict) else {}))

    return assistant_texts, tool_calls


def is_path_in_dir(raw_path: str, target_dir: Path, base_cwd: Path | None) -> bool:
    if not raw_path:
        return False
    try:
        p = Path(raw_path).expanduser()
        if not p.is_absolute() and base_cwd is not None:
            p = base_cwd / p
        p_res = p.resolve()
        t_res = target_dir.resolve()
        p_res.relative_to(t_res)
        return True
    except (OSError, ValueError):
        return False


def has_dirty_non_truth_files(repo_dir: Path | None, truth_root: Path) -> bool:
    if repo_dir is None or not repo_dir.is_dir():
        return False
    try:
        top = subprocess.run(
            ["git", "-C", str(repo_dir), "rev-parse", "--show-toplevel"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=2,
        )
        if top.returncode != 0 or not top.stdout.strip():
            return False
        git_root = Path(top.stdout.strip()).resolve()
        st = subprocess.run(
            ["git", "-C", str(git_root), "status", "--porcelain", "-z", "-uall"],
            capture_output=True,
            timeout=2,
        )
        if st.returncode != 0:
            return False
        truth_res = truth_root.resolve()
        parts = st.stdout.split(b"\x00")
        i = 0
        while i < len(parts):
            entry = parts[i]
            if len(entry) >= 4:
                xy = entry[:2].decode("utf-8", errors="replace")
                rel_p = entry[3:].decode("utf-8", errors="replace")
                if rel_p:
                    abs_p = (git_root / rel_p).resolve()
                    try:
                        abs_p.relative_to(truth_res)
                    except ValueError:
                        return True
                if xy[0] in ("R", "C") or xy[1] in ("R", "C"):
                    i += 1
            i += 1
    except (OSError, subprocess.SubprocessError):
        return False
    return False


def run_hook(args: argparse.Namespace) -> int:
    client = args.client
    try:
        raw_stdin = sys.stdin.read()
        payload = json.loads(raw_stdin) if raw_stdin.strip() else {}
        if not isinstance(payload, dict):
            return emit_allow(client)
    except Exception:
        return emit_allow(client)

    # Loop prevention & non-normal termination guards across clients
    if payload.get("stop_hook_active") or payload.get("continuationActive"):
        return emit_allow(client)
    if client == "cursor":
        if int(payload.get("loop_count") or 0) >= 1:
            return emit_allow(client)
        c_status = str(payload.get("status") or "").lower()
        if c_status and c_status != "completed":
            return emit_allow(client)
    if client == "agents":
        term_reason = str(payload.get("terminationReason") or "")
        if term_reason and term_reason != "NO_TOOL_CALL":
            return emit_allow(client)

    cwd_candidates: list[str] = []
    if payload.get("cwd"):
        cwd_candidates.append(str(payload["cwd"]))
    for key in ("workspacePaths", "workspace_roots"):
        vals = payload.get(key)
        if isinstance(vals, list):
            cwd_candidates.extend(str(v) for v in vals if v)

    base_cwd = Path(cwd_candidates[0]).expanduser().resolve() if cwd_candidates else None
    cfg_path = find_wiki_config(args.wiki_root, cwd_candidates)
    if cfg_path is None:
        return emit_allow(client)

    try:
        cfg = json.loads(cfg_path.read_text(encoding="utf-8-sig"))
    except Exception:
        return emit_allow(client)

    if cfg.get("auto_crystallize", "hybrid") == "off" or cfg.get("crystallize_prompt", "end-of-task") == "off":
        return emit_allow(client)

    wiki_root = cfg_path.parent
    truth_root = wiki_root / cfg.get("truth_dir", "truth")

    transcript_raw = payload.get("transcript_path") or payload.get("transcriptPath")
    relevant_count = 0
    edited_truth_md = False
    edited_non_truth = False

    if transcript_raw:
        assistant_texts, tool_calls = parse_last_turn(Path(str(transcript_raw)).expanduser())
        combined_text = "\n".join(assistant_texts)
        if any(marker in combined_text for marker in FACT_MARKERS):
            return emit_allow(client)

        for tool_name, tool_input in tool_calls:
            if tool_name in EXPLORE_OR_EDIT_TOOLS:
                relevant_count += 1
            if tool_name in EDIT_TOOLS:
                fp = str(tool_input.get("file_path") or tool_input.get("path") or tool_input.get("Path") or "")
                if fp.lower().endswith(".md") and is_path_in_dir(fp, truth_root, base_cwd):
                    edited_truth_md = True
                elif fp:
                    edited_non_truth = True

        if edited_truth_md:
            return emit_allow(client)
    elif client != "cursor":
        # Without a transcript on non-Cursor clients, avoid false-positive blocking
        return emit_allow(client)

    repo_dir = Path(args.repo_root).expanduser().resolve() if args.repo_root else base_cwd
    dirty_non_truth = has_dirty_non_truth_files(repo_dir, truth_root)

    if relevant_count < args.min_tool_calls and not edited_non_truth and not dirty_non_truth:
        return emit_allow(client)

    reason = (
        "FactLedger 轮末自检（Fact-in-the-Loop）：本轮你读取/修改了项目代码但尚未执行事实账本判断。"
        "请快速自检：1) 若发现带精确源码路径/行号的新现行事实，静默写入/更新 truth/ 对应主文档与 truth/log.md，"
        "并在末尾附一行 [已静默记账]；2) 若有口述背景或存疑结论，在末尾附一行 [待确认记账] 轻声询问用户确认；"
        "3) 若本轮确实无值得沉淀的长期事实，无需修改知识库，在回复末尾标注 [无新事实] 或直接简短结束即可。"
    )
    return emit_prompt(client, reason)


def main() -> int:
    parser = argparse.ArgumentParser(description="FactLedger Cross-Platform Stop Hook.")
    parser.add_argument(
        "--client",
        choices=SUPPORTED_CLIENTS,
        default="claude",
        help="Target workbench hook protocol (default: claude).",
    )
    parser.add_argument("--wiki-root", default=None, help="Path to FactLedger wiki root.")
    parser.add_argument("--repo-root", default=None, help="Path to code repository root.")
    parser.add_argument(
        "--min-tool-calls",
        type=int,
        default=4,
        help="Minimum explore/edit tool calls before triggering end-of-turn check (default: 4 to save tokens/credits).",
    )
    args = parser.parse_args()
    try:
        return run_hook(args)
    except Exception:
        return emit_allow(args.client)


if __name__ == "__main__":
    sys.exit(main())
