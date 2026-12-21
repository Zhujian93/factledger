#!/usr/bin/env python3
"""
FactLedger Zero-Dependency Health Linter & Auto-Fixer (lint_wiki.py)

Validates a FactLedger local knowledge base across:
1. Case-insensitive duplicate filename stem conflicts across the vault
2. Configurable filename convention (any-no-spaces | zh | en-kebab)
3. YAML frontmatter validity (required keys, enums, length, quoted related wikilinks)
4. Evidence grounding coverage ([EVIDENCE]) & placeholder residue ([PLACEHOLDER])
5. Exact index coverage & path validity (root, projects/, and truth/ indexes)
6. Full Obsidian wikilink & embedded asset validation + truth->draft pollution check
7. Planning/process noise scan, staleness check, and log archive threshold

Supports --fix (with --dry-run), --format text|json|md, --stats, and --strict.
Zero third-party dependencies — Python 3.9+ stdlib only.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import posixpath
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

DEFAULT_CONFIG: dict[str, Any] = {
    "truth_dir": "truth",
    "projects_dir": "projects",
    "raw_dir": "raw",
    "drafts_dir": "drafts",
    "archive_dir": "archive",
    "index_filename": "INDEX.md",
    "log_filename": "log.md",
    "naming_mode": "any-no-spaces",
    "stale_days": 90,
    "max_log_entries": 150,
    "max_yaml_lines": 18,
    "max_doc_lines": 280,
    "max_doc_h2": 8,
    "check_drift": True,
    "code_roots": ["."],
    "required_yaml_keys": ["type", "domain", "status", "verified-by", "updated", "related"],
    "allowed_types": ["overview", "domain", "system", "concept", "reference", "playbook", "adr"],
    "allowed_statuses": ["confirmed", "partial", "template"],
    "evidence_tags": ["源码核验", "业务确认", "线上实测", "实战复盘", "一手出处", "一手公告"],
    "require_evidence_tag": True,
    "noise_patterns": [
        {"pattern": r"修正记录|纠错记录|自我纠错|历史误写", "tag": "process-correction-noise"},
        {
            "pattern": r"(?<![A-Za-z])(?:TODO|TBD|WIP)(?![A-Za-z])|待评审草案|待定草案",
            "tag": "planning-residue",
        },
    ],
    "allowed_line_patterns": [r"严禁混入|不含待定|噪声扫描规则"],
    "ignored_wikilinks": ["INDEX", "CLAUDE", "log"],
}

IGNORED_DIRS = {"archive", ".obsidian", ".git", "__pycache__"}

ZH_FILENAME_RE = re.compile(r"^(?:\d{2}-)?[\u4e00-\u9fffA-Za-z0-9_-]+(?:\.md)$")
HAS_CHINESE_RE = re.compile(r"[\u4e00-\u9fff]")
EN_KEBAB_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*\.md$")
ANY_NO_SPACES_RE = re.compile(r"^[^\s/\\:*?\"<>|]+\.md$")

WIKILINK_RE = re.compile(r"(!?)\[\[([^\]|#^]+?)(?:#[^\]|]*)?(?:\\?\|[^\]]*)?\]\]")
WIKILINK_MD_FIX_RE = re.compile(r"(!?\[\[[^\]|#^]+?)\.md((?:#[^\]|]*)?(?:\\?\|[^\]]*)?\]\])")
UNQUOTED_RELATED_RE = re.compile(r'^(\s*-\s*)(\[\[.+?\]\])(\s*)$')
BACKTICK_MD_RE = re.compile(r"`([^`\s]+\.md)`")
INLINE_CODE_RE = re.compile(r"`[^`\n]*`")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
LOG_ENTRY_RE = re.compile(r"^##\s+\[\d{4}-\d{2}-\d{2}\]", re.MULTILINE)
FENCE_RE = re.compile(r"^\s*(`{3,}|~{3,})")
PLACEHOLDER_RE = re.compile(r"\[请替换|\[填写|替换为你的真实")
H2_HEADING_RE = re.compile(r"^##\s+\S")
INLINE_LINE_ANCHOR_RE = re.compile(r"`([A-Za-z0-9_.\-/\\]+?\.[A-Za-z0-9_]+):\d+(?:-\d+)?`")


def read_text_safe(path: Path) -> tuple[str, bool]:
    raw = path.read_bytes()
    try:
        return raw.decode("utf-8-sig"), False
    except UnicodeDecodeError:
        return raw.decode("utf-8", errors="replace"), True


def is_ignored_dir(dirname: str) -> bool:
    return dirname in IGNORED_DIRS or dirname.startswith(".factledger-backup-")


def discover_config_and_roots(
    root_arg: str | None,
    config_arg: str | None,
) -> tuple[Path, Path, dict[str, Any], Path | None]:
    config_path: Path | None = Path(config_arg).resolve() if config_arg else None
    wiki_root: Path | None = Path(root_arg).resolve() if root_arg else None

    if config_path is None:
        search_start = wiki_root or Path.cwd().resolve()
        for candidate in [search_start, *search_start.parents]:
            cfg_file = candidate / "wiki-config.json"
            if cfg_file.is_file():
                config_path = cfg_file
                if wiki_root is None:
                    wiki_root = candidate
                break

    cfg = json.loads(json.dumps(DEFAULT_CONFIG))
    if config_path is not None:
        if not config_path.is_file():
            raise FileNotFoundError(f"Config file not found: {config_path}")
        cfg_text, _ = read_text_safe(config_path)
        user_cfg = json.loads(cfg_text)
        cfg.update(user_cfg)
        if wiki_root is None:
            wiki_root = config_path.parent

    if wiki_root is None:
        wiki_root = Path.cwd().resolve()

    truth_candidate = wiki_root / cfg["truth_dir"]
    if truth_candidate.is_dir():
        truth_root = truth_candidate
    elif (wiki_root / cfg["index_filename"]).is_file() or (wiki_root / cfg["log_filename"]).is_file():
        truth_root = wiki_root
    else:
        raise FileNotFoundError(
            f"Truth directory not found under '{wiki_root}' (expected '{cfg['truth_dir']}/')."
        )

    return wiki_root, truth_root, cfg, config_path


def check_filename(filename: str, naming_mode: str) -> str | None:
    if " " in filename:
        return "filename must not contain spaces"
    if naming_mode == "zh":
        if not HAS_CHINESE_RE.search(filename) or not ZH_FILENAME_RE.match(filename):
            return "filename should follow Chinese naming without spaces (e.g. 01-核心规则.md)"
    elif naming_mode == "en-kebab":
        if not EN_KEBAB_RE.match(filename):
            return "filename should follow lowercase kebab-case (e.g. 01-core-rules.md)"
    else:
        if not ANY_NO_SPACES_RE.match(filename):
            return "filename contains invalid characters or spaces"
    return None


def split_frontmatter(text: str) -> tuple[list[str] | None, int, list[str]]:
    """Return (header_lines_or_None, body_start_line_index, all_lines)."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return None, 0, lines
    for i in range(1, len(lines)):
        if lines[i].strip() == "---":
            return lines[1:i], i + 1, lines
    return None, 0, lines


def parse_frontmatter(
    text: str,
    required_keys: set[str],
    allowed_types: set[str],
    allowed_statuses: set[str],
    max_yaml_lines: int,
) -> tuple[dict[str, str] | None, list[str], int]:
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return None, ["missing opening ---"], 0

    end_idx = None
    for i in range(1, len(lines)):
        if lines[i].strip() == "---":
            end_idx = i
            break
    if end_idx is None:
        return None, ["missing closing ---"], 0

    header_lines = lines[1:end_idx]
    keys: dict[str, str] = {}
    warnings: list[str] = []
    in_related = False

    for line in header_lines:
        stripped = line.strip()
        if ":" in line and not line.startswith(" ") and not line.startswith("-"):
            k, v = line.split(":", 1)
            key_name = k.strip()
            keys[key_name] = v.strip().strip('"').strip("'")
            in_related = key_name == "related"
        elif in_related and stripped.startswith("-"):
            if UNQUOTED_RELATED_RE.match(line):
                warnings.append("unquoted wikilink in 'related' (wrap with double quotes)")

    missing = sorted(required_keys - set(keys.keys()))
    if missing:
        warnings.append(f"missing YAML keys: {', '.join(missing)}")
    if "sources" in keys:
        warnings.append("discouraged YAML key 'sources' (place source anchors inline in body)")
    if len(header_lines) > max_yaml_lines:
        warnings.append(f"YAML frontmatter too long ({len(header_lines)} > {max_yaml_lines} lines)")
    if "updated" in keys and keys["updated"] and not DATE_RE.match(keys["updated"]):
        warnings.append(f"invalid 'updated' date format '{keys['updated']}' (expected YYYY-MM-DD)")
    if allowed_types and keys.get("type") and keys["type"] not in allowed_types:
        warnings.append(f"unknown 'type' value '{keys['type']}' (allowed: {', '.join(sorted(allowed_types))})")
    if allowed_statuses and keys.get("status") and keys["status"] not in allowed_statuses:
        warnings.append(
            f"unknown 'status' value '{keys['status']}' (allowed: {', '.join(sorted(allowed_statuses))})"
        )

    return keys, warnings, end_idx + 1


def iter_non_code_lines(lines: list[str], start_idx: int = 0) -> list[tuple[int, str]]:
    """Return list of (1-based lineno, line) outside fenced ``` or ~~~ blocks."""
    out: list[tuple[int, str]] = []
    fence_char: str | None = None
    fence_len = 0

    for idx in range(start_idx, len(lines)):
        line = lines[idx]
        m = FENCE_RE.match(line)
        if m:
            token = m.group(1)
            ch = token[0]
            if fence_char is None:
                fence_char = ch
                fence_len = len(token)
                continue
            if ch == fence_char and len(token) >= fence_len:
                fence_char = None
                fence_len = 0
                continue
        if fence_char is None:
            out.append((idx + 1, line))
    return out


def clean_wikilink_target(raw_target: str) -> str:
    t = raw_target.strip()
    if t.endswith("\\"):
        t = t[:-1].strip()
    if t.lower().endswith(".md"):
        t = t[:-3]
    return t


def extract_index_covered_stems(text: str) -> set[str]:
    covered: set[str] = set()
    for m in WIKILINK_RE.finditer(text):
        target = clean_wikilink_target(m.group(2))
        if target:
            covered.add(Path(target).name.casefold())
    for pm in BACKTICK_MD_RE.finditer(text):
        ref = pm.group(1)
        covered.add(Path(ref).stem.casefold())
    return covered


def extract_code_anchors(
    lines: list[str],
    body_start: int,
    evidence_tags: list[str],
) -> list[str]:
    """Extract unique code file paths referenced with evidence tags or :line anchors."""
    anchors: list[str] = []
    seen: set[str] = set()
    tag_pat = "|".join(re.escape(t) for t in evidence_tags if t)
    tag_anchor_re = (
        re.compile(rf"\[(?:{tag_pat})\s+([A-Za-z0-9_.\-/\\]+?\.[A-Za-z0-9_]+)(?::\d+(?:-\d+)?)?")
        if tag_pat
        else None
    )

    def _add(raw_anchor: str) -> None:
        cleaned = re.sub(r"^(\./)+", "", raw_anchor.replace("\\", "/")).strip()
        if not cleaned or cleaned.lower().endswith(".md"):
            return
        if cleaned.startswith(("http://", "https://")):
            return
        if cleaned not in seen:
            seen.add(cleaned)
            anchors.append(cleaned)

    for _, line in iter_non_code_lines(lines, body_start):
        if tag_anchor_re is not None:
            for m in tag_anchor_re.finditer(line):
                _add(m.group(1))
        for m in INLINE_LINE_ANCHOR_RE.finditer(line):
            _add(m.group(1))
    return anchors


def resolve_code_anchor(anchor: str, search_roots: list[Path]) -> Path | None:
    """Resolve a code anchor path against candidate repository root directories."""
    if not anchor or anchor.startswith("/"):
        return None
    for root in search_roots:
        cand = root / anchor
        if cand.is_file():
            return cand
        if "/" in anchor:
            first_seg, rest = anchor.split("/", 1)
            if first_seg == root.name:
                cand2 = root / rest
                if cand2.is_file():
                    return cand2
    return None


class GitDriftChecker:
    """Cached git history & working-tree checker for referenced code anchors."""

    def __init__(self) -> None:
        self._dir_to_git_root: dict[Path, Path | None] = {}
        self._dirty_cache: dict[Path, set[str]] = {}
        self._commit_date_cache: dict[tuple[Path, str], str | None] = {}

    def find_git_root(self, file_path: Path) -> Path | None:
        parent = file_path.resolve().parent
        if parent in self._dir_to_git_root:
            return self._dir_to_git_root[parent]
        try:
            res = subprocess.run(
                ["git", "-C", str(parent), "rev-parse", "--show-toplevel"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=3,
            )
            if res.returncode == 0 and res.stdout.strip():
                root = Path(res.stdout.strip()).resolve()
                self._dir_to_git_root[parent] = root
                return root
        except (OSError, subprocess.SubprocessError):
            pass
        self._dir_to_git_root[parent] = None
        return None

    def get_dirty_files(self, git_root: Path) -> set[str]:
        if git_root in self._dirty_cache:
            return self._dirty_cache[git_root]
        dirty: set[str] = set()
        try:
            res = subprocess.run(
                ["git", "-C", str(git_root), "status", "--porcelain", "-z", "-uall"],
                capture_output=True,
                timeout=3,
            )
            if res.returncode == 0:
                parts = res.stdout.split(b"\x00")
                i = 0
                while i < len(parts):
                    entry = parts[i]
                    if len(entry) >= 4:
                        xy = entry[:2].decode("utf-8", errors="replace")
                        p_str = entry[3:].decode("utf-8", errors="replace").replace("\\", "/")
                        if p_str:
                            dirty.add(p_str)
                        if xy[0] in ("R", "C") or xy[1] in ("R", "C"):
                            i += 1
                    i += 1
        except (OSError, subprocess.SubprocessError):
            pass
        self._dirty_cache[git_root] = dirty
        return dirty

    def get_last_commit_date(self, git_root: Path, rel_posix: str) -> str | None:
        cache_key = (git_root, rel_posix)
        if cache_key in self._commit_date_cache:
            return self._commit_date_cache[cache_key]
        commit_date: str | None = None
        try:
            res = subprocess.run(
                ["git", "-C", str(git_root), "log", "-1", "--format=%cs", "--", rel_posix],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=3,
            )
            if res.returncode == 0:
                val = res.stdout.strip()
                if DATE_RE.match(val):
                    commit_date = val
        except (OSError, subprocess.SubprocessError):
            pass
        self._commit_date_cache[cache_key] = commit_date
        return commit_date


def run_lint(
    wiki_root: Path,
    truth_root: Path,
    cfg: dict[str, Any],
    warn_templates: bool = False,
    check_drift: bool | None = None,
    repo_roots: list[str | Path] | None = None,
) -> dict[str, Any]:
    index_filename = cfg["index_filename"]
    log_filename = cfg["log_filename"]
    special_files = {index_filename, log_filename}
    naming_mode = cfg.get("naming_mode", "any-no-spaces")
    required_keys = set(cfg.get("required_yaml_keys", DEFAULT_CONFIG["required_yaml_keys"]))
    allowed_types = set(cfg.get("allowed_types", DEFAULT_CONFIG["allowed_types"]))
    allowed_statuses = set(cfg.get("allowed_statuses", DEFAULT_CONFIG["allowed_statuses"]))
    max_yaml_lines = int(cfg.get("max_yaml_lines", 18))
    max_doc_lines = int(cfg.get("max_doc_lines", 280))
    max_doc_h2 = int(cfg.get("max_doc_h2", 8))
    effective_check_drift = bool(cfg.get("check_drift", True)) if check_drift is None else check_drift
    stale_days = int(cfg.get("stale_days", 90))
    max_log_entries = int(cfg.get("max_log_entries", 150))
    evidence_tags = list(cfg.get("evidence_tags", DEFAULT_CONFIG["evidence_tags"]))
    require_evidence_tag = bool(cfg.get("require_evidence_tag", True))
    ignored_wikilinks = {x.casefold() for x in cfg.get("ignored_wikilinks", [])}
    ignored_wikilinks.update({Path(index_filename).stem.casefold(), Path(log_filename).stem.casefold()})

    errors: list[str] = []
    warnings: list[str] = []

    noise_patterns: list[tuple[re.Pattern[str], str]] = []
    for item in cfg.get("noise_patterns", []):
        try:
            noise_patterns.append((re.compile(item["pattern"]), item.get("tag", "noise")))
        except re.error as exc:
            warnings.append(f"[CONFIG] invalid noise regex '{item.get('pattern')}': {exc}")

    allowed_line_patterns: list[re.Pattern[str]] = []
    for p in cfg.get("allowed_line_patterns", []):
        try:
            allowed_line_patterns.append(re.compile(p))
        except re.error as exc:
            warnings.append(f"[CONFIG] invalid allowed_line regex '{p}': {exc}")

    # Walk entire wiki_root for full-vault wikilink, asset & duplicate-name resolution
    vault_md_files: list[Path] = []
    vault_assets_by_name: set[str] = set()
    vault_assets_by_rel: set[str] = set()
    vault_md_by_rel: set[str] = set()

    for dp, dirnames, fs in os.walk(wiki_root):
        dirnames[:] = [d for d in dirnames if not is_ignored_dir(d)]
        dp_path = Path(dp)
        for f in sorted(fs):
            p = dp_path / f
            rel_vault = p.relative_to(wiki_root).as_posix()
            if f.endswith(".md"):
                vault_md_files.append(p)
                vault_md_by_rel.add(rel_vault)
            else:
                vault_assets_by_name.add(f.casefold())
                vault_assets_by_rel.add(rel_vault.casefold())

    # Partition truth_root files
    knowledge_files: list[Path] = []
    truth_index_files: list[Path] = []
    truth_md_files: list[Path] = []

    for p in vault_md_files:
        try:
            p.relative_to(truth_root)
        except ValueError:
            continue
        truth_md_files.append(p)
        if p.name == index_filename:
            truth_index_files.append(p)
        elif p.name in special_files:
            continue
        else:
            knowledge_files.append(p)

    # Build case-insensitive lookup maps across the whole vault
    vault_lookup: dict[str, list[Path]] = {}
    dup_stems: dict[str, list[str]] = {}
    for p in vault_md_files:
        rel_vault = p.relative_to(wiki_root).as_posix()
        stem_cf = p.stem.casefold()
        keys_to_index = {stem_cf, rel_vault[:-3].casefold()}
        try:
            rel_truth = p.relative_to(truth_root).as_posix()
            keys_to_index.add(rel_truth[:-3].casefold())
        except ValueError:
            pass
        for k in keys_to_index:
            vault_lookup.setdefault(k, [])
            if p not in vault_lookup[k]:
                vault_lookup[k].append(p)
        if p.name not in special_files:
            dup_stems.setdefault(stem_cf, []).append(rel_vault)

    # 1. Case-insensitive duplicate stems across vault
    for stem_cf, paths in sorted(dup_stems.items()):
        if len(paths) > 1:
            errors.append(f"[DUP_NAME] Duplicate filename (case-insensitive) '{stem_cf}.md': {paths}")

    truth_dir_name = cfg.get("truth_dir", "truth")
    projects_dir_name = cfg.get("projects_dir", "projects")
    drafts_dir_name = cfg.get("drafts_dir", "drafts")

    inbound_counts: dict[str, int] = {
        p.relative_to(truth_root).as_posix(): 0 for p in knowledge_files
    }
    today = dt.date.today()
    confirmed_docs = 0
    evidenced_confirmed_docs = 0
    template_docs = 0
    partial_docs = 0
    oversize_docs = 0
    drift_count = 0
    resolved_code_anchors = 0

    search_roots: list[Path] = []
    seen_roots: set[Path] = set()

    def _add_search_root(candidate: Path) -> None:
        try:
            resolved = candidate.resolve()
        except OSError:
            return
        if resolved.is_dir() and resolved not in seen_roots:
            seen_roots.add(resolved)
            search_roots.append(resolved)

    for rr in repo_roots or []:
        _add_search_root(Path(rr))
    for cr in cfg.get("code_roots", ["."]):
        cr_path = Path(cr)
        if cr_path.is_absolute():
            _add_search_root(cr_path)
        else:
            _add_search_root(wiki_root.parent / cr_path)
            _add_search_root(wiki_root / cr_path)
    _add_search_root(wiki_root)
    _add_search_root(wiki_root.parent)

    drift_checker = GitDriftChecker()

    # 2, 3, 4, 7. Per-knowledge-doc checks
    for p in knowledge_files:
        rel = p.relative_to(truth_root).as_posix()
        name_err = check_filename(p.name, naming_mode)
        if name_err:
            errors.append(f"[NAME] {rel}: {name_err}")

        text, had_enc_err = read_text_safe(p)
        if had_enc_err:
            warnings.append(f"[ENCODING] {rel}: non-UTF-8 bytes detected (decoded with replacement)")

        keys, fm_warns, body_start = parse_frontmatter(
            text, required_keys, allowed_types, allowed_statuses, max_yaml_lines
        )
        for w in fm_warns:
            warnings.append(f"[YAML] {rel}: {w}")

        status = (keys or {}).get("status", "")
        if status == "template":
            template_docs += 1
            if warn_templates:
                warnings.append(f"[PLACEHOLDER] {rel}: document is still marked 'status: template'")
        elif status == "partial":
            partial_docs += 1
        elif status == "confirmed":
            confirmed_docs += 1

        lines = text.splitlines()
        body_text = "\n".join(lines[body_start:])

        if status == "confirmed":
            if require_evidence_tag and evidence_tags:
                if any(tag in body_text for tag in evidence_tags):
                    evidenced_confirmed_docs += 1
                else:
                    warnings.append(
                        f"[EVIDENCE] {rel}: confirmed doc lacks any configured evidence tag "
                        f"({', '.join(evidence_tags)})"
                    )
            if PLACEHOLDER_RE.search(body_text):
                warnings.append(f"[PLACEHOLDER] {rel}: confirmed doc still contains template placeholder text")

        # Staleness check
        if keys and stale_days > 0 and status != "template":
            upd = keys.get("updated", "")
            if DATE_RE.match(upd):
                try:
                    upd_date = dt.date.fromisoformat(upd)
                    age = (today - upd_date).days
                    if age > stale_days:
                        warnings.append(
                            f"[STALE] {rel}: last verified {age} days ago ({upd} > {stale_days}d)"
                        )
                except ValueError:
                    pass

        # Oversize / auto-split threshold check
        non_code_body = iter_non_code_lines(lines, body_start)
        h2_count = sum(1 for _, ln in non_code_body if H2_HEADING_RE.match(ln))
        if (max_doc_lines > 0 and len(lines) > max_doc_lines) or (max_doc_h2 > 0 and h2_count > max_doc_h2):
            oversize_docs += 1
            warnings.append(
                f"[OVERSIZE] {rel}: {len(lines)} lines, {h2_count} H2 sections "
                f"(limit: {max_doc_lines} lines / {max_doc_h2} H2) — consider splitting by subdomain"
            )

        # Code evidence drift check via git log / working tree
        if effective_check_drift and keys and status in ("confirmed", "partial"):
            upd = keys.get("updated", "")
            if DATE_RE.match(upd):
                for anchor in extract_code_anchors(lines, body_start, evidence_tags):
                    code_file = resolve_code_anchor(anchor, search_roots)
                    if code_file is None:
                        continue
                    resolved_code_anchors += 1
                    git_root = drift_checker.find_git_root(code_file)
                    if git_root is None:
                        continue
                    try:
                        rel_git = code_file.resolve().relative_to(git_root).as_posix()
                    except ValueError:
                        continue
                    dirty_files = drift_checker.get_dirty_files(git_root)
                    if rel_git in dirty_files:
                        drift_count += 1
                        warnings.append(
                            f"[DRIFT] {rel}: referenced code '{anchor}' has uncommitted local changes; "
                            "verify fact accuracy"
                        )
                    else:
                        last_commit_date = drift_checker.get_last_commit_date(git_root, rel_git)
                        if last_commit_date and last_commit_date > upd:
                            drift_count += 1
                            warnings.append(
                                f"[DRIFT] {rel}: referenced code '{anchor}' changed on {last_commit_date} "
                                f"(after doc updated {upd}); verify fact accuracy"
                            )

        # Noise scan (outside fenced code blocks)
        for lineno, line in non_code_body:
            if any(ap.search(line) for ap in allowed_line_patterns):
                continue
            for pat, tag in noise_patterns:
                if pat.search(line):
                    warnings.append(f"[NOISE:{tag}] {rel}:{lineno}: {line.strip()[:80]}")

    # 5 & 6. Wikilink, asset & pollution checks for truth_md_files
    for p in truth_md_files:
        if p.name == log_filename:
            continue
        rel_truth = p.relative_to(truth_root).as_posix()
        is_index = p.name == index_filename
        text, had_enc_err = read_text_safe(p)
        if had_enc_err and is_index:
            warnings.append(f"[ENCODING] {rel_truth}: non-UTF-8 bytes detected")

        header_lines, body_start, all_lines = split_frontmatter(text)

        # Scan wikilinks in YAML frontmatter (e.g. related) + non-code body lines
        scan_segments: list[str] = []
        if header_lines is not None:
            scan_segments.extend(header_lines)
        for _, line in iter_non_code_lines(all_lines, body_start):
            scan_segments.append(INLINE_CODE_RE.sub("", line))

        for seg in scan_segments:
            for m in WIKILINK_RE.finditer(seg):
                is_embed = m.group(1) == "!"
                raw_target = m.group(2).strip().rstrip("\\").strip()
                if not raw_target:
                    continue

                # Check embedded non-markdown assets (images, PDFs, etc.)
                suffix = Path(raw_target).suffix.lower()
                if is_embed and suffix and suffix != ".md":
                    t_cf = raw_target.casefold()
                    name_cf = Path(raw_target).name.casefold()
                    if t_cf not in vault_assets_by_rel and name_cf not in vault_assets_by_name:
                        errors.append(f"[BROKEN_ASSET] {rel_truth} -> ![[{raw_target}]]")
                    continue

                target = clean_wikilink_target(raw_target)
                target_cf = target.casefold()
                if not target_cf or target_cf in ignored_wikilinks:
                    continue

                matched_paths = vault_lookup.get(target_cf)
                if not matched_paths:
                    errors.append(f"[BROKEN_LINK] {rel_truth} -> [[{target}]]")
                    continue

                # Check truth -> projects/drafts pollution
                if not is_index:
                    all_in_draft_or_proj = all(
                        mp.relative_to(wiki_root).parts[0] in (projects_dir_name, drafts_dir_name)
                        for mp in matched_paths
                    )
                    if all_in_draft_or_proj:
                        warnings.append(
                            f"[TRUTH_LINKS_DRAFT] {rel_truth} links to non-truth note [[{target}]]"
                        )

                # Count inbound links excluding indexes and self-links
                if not is_index:
                    for mp in matched_paths:
                        try:
                            dst_rel = mp.relative_to(truth_root).as_posix()
                        except ValueError:
                            continue
                        if dst_rel in inbound_counts and dst_rel != rel_truth:
                            inbound_counts[dst_rel] += 1

    # 5b. Validate relative paths in root index, projects/ index, and all truth/ indexes
    indexes_to_check: list[Path] = list(truth_index_files)
    root_idx = wiki_root / index_filename
    if root_idx.is_file() and root_idx not in indexes_to_check:
        indexes_to_check.append(root_idx)
    proj_idx = wiki_root / projects_dir_name / index_filename
    if proj_idx.is_file() and proj_idx not in indexes_to_check:
        indexes_to_check.append(proj_idx)

    for idx_path in indexes_to_check:
        rel_idx = idx_path.relative_to(wiki_root).as_posix()
        text, _ = read_text_safe(idx_path)
        idx_dir_rel = idx_path.parent.relative_to(wiki_root).as_posix()
        for _, line in iter_non_code_lines(text.splitlines(), 0):
            stripped = line.strip()
            # Only validate structured navigation lines (tables or arrow routes)
            if not (stripped.startswith("|") or "→" in stripped or "->" in stripped):
                continue
            for pm in BACKTICK_MD_RE.finditer(line):
                ref_path = pm.group(1)
                if ref_path.startswith("<") or ref_path.startswith("archive/"):
                    continue
                if idx_dir_rel == ".":
                    joined = posixpath.normpath(ref_path)
                else:
                    joined = posixpath.normpath(f"{idx_dir_rel}/{ref_path}")
                norm_direct = posixpath.normpath(ref_path)
                if joined not in vault_md_by_rel and norm_direct not in vault_md_by_rel:
                    errors.append(f"[STALE_INDEX_PATH] {rel_idx} references missing path `{ref_path}`")

    # 5c. Exact index coverage check for truth/ knowledge docs
    index_covered_map: dict[str, set[str]] = {}
    for idx_path in truth_index_files:
        dir_rel = idx_path.parent.relative_to(truth_root).as_posix()
        text, _ = read_text_safe(idx_path)
        index_covered_map[dir_rel] = extract_index_covered_stems(text)

    for p in knowledge_files:
        rel = p.relative_to(truth_root).as_posix()
        stem_cf = p.stem.casefold()
        dir_rel = p.parent.relative_to(truth_root).as_posix()
        parent_rel = Path(dir_rel).parent.as_posix() if dir_rel != "." else "."
        covered = (
            (dir_rel in index_covered_map and stem_cf in index_covered_map[dir_rel])
            or (parent_rel in index_covered_map and stem_cf in index_covered_map[parent_rel])
        )
        if not covered:
            errors.append(f"[UNINDEXED] {rel} is not listed in its domain {index_filename}")

    # 6b. True orphan check (excluding index & log inbound links)
    for rel, cnt in sorted(inbound_counts.items()):
        if cnt == 0:
            warnings.append(
                f"[ORPHAN] {rel} has 0 inbound wikilinks from other truth docs (excluding indexes/{log_filename})"
            )

    # 7b. Log archive check
    log_path = truth_root / log_filename
    log_entries = 0
    if log_path.is_file():
        log_text, had_enc_err = read_text_safe(log_path)
        if had_enc_err:
            warnings.append(f"[ENCODING] {log_filename}: non-UTF-8 bytes detected")
        log_entries = len(LOG_ENTRY_RE.findall(log_text))
        if max_log_entries > 0 and log_entries > max_log_entries:
            warnings.append(
                f"[LOG_ARCHIVE] {log_filename} has {log_entries} entries (> {max_log_entries}); "
                "archive older entries into archive/ and keep the latest 50."
            )

    evidence_coverage_pct = (
        round((evidenced_confirmed_docs / confirmed_docs) * 100.0, 1)
        if confirmed_docs > 0
        else None
    )
    avg_inbound = (
        round(sum(inbound_counts.values()) / len(inbound_counts), 2) if inbound_counts else 0.0
    )

    return {
        "wiki_root": str(wiki_root),
        "truth_root": str(truth_root),
        "truth_dir": truth_dir_name,
        "scanned_docs": len(knowledge_files),
        "confirmed_docs": confirmed_docs,
        "partial_docs": partial_docs,
        "template_docs": template_docs,
        "evidenced_confirmed_docs": evidenced_confirmed_docs,
        "evidence_coverage_pct": evidence_coverage_pct,
        "oversize_docs": oversize_docs,
        "drift_count": drift_count,
        "resolved_code_anchors": resolved_code_anchors,
        "avg_inbound_links": avg_inbound,
        "scanned_indexes": len(indexes_to_check),
        "log_entries": log_entries,
        "errors": errors,
        "warnings": warnings,
    }


def _atomic_write_utf8(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=".fl-tmp-", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(content)
        os.replace(tmp_name, path)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def run_auto_fix(
    wiki_root: Path,
    truth_root: Path,
    cfg: dict[str, Any],
    dry_run: bool = False,
    backup_dir_out: list[str] | None = None,
) -> list[str]:
    """Safely auto-fix deterministic hygiene issues with pre-edit backup and atomic writes."""
    index_filename = cfg["index_filename"]
    log_filename = cfg["log_filename"]
    special_files = {index_filename, log_filename}
    required_keys = cfg.get("required_yaml_keys", DEFAULT_CONFIG["required_yaml_keys"])
    today = dt.date.today().isoformat()
    actions: list[str] = []
    backup_dir: Path | None = None
    ts = dt.datetime.now().strftime("%Y%m%d-%H%M%S")

    def _backup_and_write(target_path: Path, content: str) -> None:
        nonlocal backup_dir
        if backup_dir is None:
            backup_dir = wiki_root / f".factledger-backup-lint-{ts}"
            if backup_dir_out is not None:
                backup_dir_out.append(str(backup_dir))
        try:
            rel_b = target_path.resolve().relative_to(wiki_root.resolve())
        except ValueError:
            rel_b = Path(target_path.name)
        bpath = backup_dir / rel_b
        bpath.parent.mkdir(parents=True, exist_ok=True)
        if target_path.is_file():
            shutil.copy2(target_path, bpath)
        _atomic_write_utf8(target_path, content)

    knowledge_files: list[Path] = []
    truth_index_files: list[Path] = []
    for dp, dirnames, fs in os.walk(truth_root):
        dirnames[:] = [d for d in dirnames if not is_ignored_dir(d)]
        dp_path = Path(dp)
        for f in sorted(fs):
            if not f.endswith(".md"):
                continue
            p = dp_path / f
            if f == index_filename:
                truth_index_files.append(p)
            elif f not in special_files:
                knowledge_files.append(p)

    # Fix 1-3: YAML quoting, missing required YAML keys, and [[x.md]] wikilinks
    for p in knowledge_files:
        rel = p.relative_to(truth_root).as_posix()
        text, _ = read_text_safe(p)
        header_lines, body_start, all_lines = split_frontmatter(text)
        changed = False
        file_notes: list[str] = []

        if header_lines is not None:
            new_header: list[str] = []
            present_keys: set[str] = set()
            in_related = False
            for line in header_lines:
                if ":" in line and not line.startswith(" ") and not line.startswith("-"):
                    k = line.split(":", 1)[0].strip()
                    present_keys.add(k)
                    in_related = k == "related"
                    new_header.append(line)
                elif in_related and UNQUOTED_RELATED_RE.match(line):
                    m = UNQUOTED_RELATED_RE.match(line)
                    assert m is not None
                    new_header.append(f'{m.group(1)}"{m.group(2)}"{m.group(3)}')
                    changed = True
                    file_notes.append("quoted related wikilink")
                else:
                    new_header.append(line)

            defaults = {
                "type": "domain",
                "domain": p.parent.relative_to(truth_root).as_posix()
                if p.parent != truth_root
                else "root",
                "status": "partial",
                "verified-by": "source",
                "updated": today,
                "related": "",
            }
            for rk in required_keys:
                if rk not in present_keys:
                    if rk == "related":
                        new_header.append("related:")
                        new_header.append(f'  - "[[{Path(index_filename).stem}]]"')
                    else:
                        new_header.append(f"{rk}: {defaults.get(rk, 'unknown')}")
                    changed = True
                    file_notes.append(f"added missing YAML key '{rk}'")
        else:
            new_header = None

        # Normalize [[foo.md]] -> [[foo]] in non-code body lines
        new_body_lines = list(all_lines[body_start:])
        fence_char: str | None = None
        fence_len = 0
        for idx, line in enumerate(new_body_lines):
            fm = FENCE_RE.match(line)
            if fm:
                token = fm.group(1)
                if fence_char is None:
                    fence_char = token[0]
                    fence_len = len(token)
                    continue
                if token[0] == fence_char and len(token) >= fence_len:
                    fence_char = None
                    fence_len = 0
                    continue
            if fence_char is None and ".md" in line and "[[" in line:
                fixed_line = WIKILINK_MD_FIX_RE.sub(r"\1\2", line)
                if fixed_line != line:
                    new_body_lines[idx] = fixed_line
                    changed = True
                    file_notes.append("normalized [[*.md]] wikilink")

        if changed:
            if new_header is not None:
                rebuilt = "\n".join(["---", *new_header, "---", *new_body_lines]) + "\n"
            else:
                rebuilt = "\n".join(new_body_lines) + "\n"
            unique_notes = sorted(set(file_notes))
            actions.append(f"{rel}: {', '.join(unique_notes)}")
            if not dry_run:
                _backup_and_write(p, rebuilt)

    # Fix 4: Append unindexed knowledge docs into their domain index
    index_covered_map: dict[str, set[str]] = {}
    for idx_path in truth_index_files:
        dir_rel = idx_path.parent.relative_to(truth_root).as_posix()
        text, _ = read_text_safe(idx_path)
        index_covered_map[dir_rel] = extract_index_covered_stems(text)

    pending_by_index: dict[Path, list[tuple[str, str]]] = {}
    for p in knowledge_files:
        stem = p.stem
        stem_cf = stem.casefold()
        dir_rel = p.parent.relative_to(truth_root).as_posix()
        parent_rel = Path(dir_rel).parent.as_posix() if dir_rel != "." else "."
        covered = (
            (dir_rel in index_covered_map and stem_cf in index_covered_map[dir_rel])
            or (parent_rel in index_covered_map and stem_cf in index_covered_map[parent_rel])
        )
        if not covered:
            target_idx = p.parent / index_filename
            if not target_idx.is_file():
                target_idx = truth_root / index_filename
            if target_idx.is_file():
                rel_from_idx = p.relative_to(target_idx.parent).as_posix()
                pending_by_index.setdefault(target_idx, []).append((stem, rel_from_idx))

    for idx_path, entries in pending_by_index.items():
        text, _ = read_text_safe(idx_path)
        idx_rel = idx_path.relative_to(truth_root).as_posix()
        add_lines = [f"| [[{stem}]] | `{rel_from_idx}` | (auto-indexed) |" for stem, rel_from_idx in entries]
        actions.append(
            f"{idx_rel}: added {len(entries)} unindexed doc(s): {', '.join(s for s, _ in entries)}"
        )
        if not dry_run:
            suffix = "" if text.endswith("\n") else "\n"
            updated_text = text + suffix + "\n".join(add_lines) + "\n"
            _backup_and_write(idx_path, updated_text)

    return actions


def format_markdown_report(report: dict[str, Any], cfg: dict[str, Any]) -> str:
    cov = (
        f"`{report['evidence_coverage_pct']}%`（{report['evidenced_confirmed_docs']}/{report['confirmed_docs']}）"
        if report["evidence_coverage_pct"] is not None
        else "N/A（尚无已确认文档）"
    )
    lines = [
        f"## FactLedger 体检报告（{dt.date.today().isoformat()}）",
        "",
        f"- **知识库路径**：`{report['truth_root']}`",
        f"- **文档总数**：{report['scanned_docs']}（已确认 `{report['confirmed_docs']}` / 部分确认 `{report['partial_docs']}` / 待替换模板 `{report['template_docs']}`）",
        f"- **证据覆盖率**：{cov}",
        f"- **漂移与超长**：证据漂移（`[DRIFT]`）`{report['drift_count']}` · 超长待拆分（`[OVERSIZE]`）`{report['oversize_docs']}`",
        f"- **平均入链数**：`{report['avg_inbound_links']}` · **索引文件**：`{report['scanned_indexes']}` · **日志条目**：`{report['log_entries']}`",
        f"- **结果**：Errors `{len(report['errors'])}` · Warnings `{len(report['warnings'])}`",
    ]
    if report["errors"]:
        lines.extend(["", "### Errors"])
        lines.extend(f"- `{e}`" for e in report["errors"])
    if report["warnings"]:
        lines.extend(["", "### Warnings"])
        lines.extend(f"- `{w}`" for w in report["warnings"])
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="Lint and auto-fix a FactLedger local knowledge base.")
    parser.add_argument(
        "--root",
        default=None,
        help="Path to wiki root (containing wiki-config.json) or directly the truth/ folder.",
    )
    parser.add_argument("--config", default=None, help="Explicit path to wiki-config.json.")
    parser.add_argument(
        "--format",
        choices=("text", "json", "md"),
        default="text",
        help="Output format (default: text).",
    )
    parser.add_argument("--json", action="store_true", help="Alias for --format json.")
    parser.add_argument("--stats", action="store_true", help="Include detailed knowledge base stats.")
    parser.add_argument(
        "--warn-templates",
        action="store_true",
        help="Emit [PLACEHOLDER] warnings for documents still marked 'status: template'.",
    )
    parser.add_argument(
        "--fix",
        action="store_true",
        help="Auto-fix safe deterministic issues (unindexed docs, YAML quotes/keys, [[x.md]]).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview --fix changes without modifying files.",
    )
    parser.add_argument(
        "--repo-root",
        action="append",
        default=None,
        help="Additional repository root directory for resolving code anchors in [DRIFT] checks (repeatable).",
    )
    parser.add_argument(
        "--no-drift",
        action="store_true",
        help="Skip git-based [DRIFT] code anchor checks.",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Exit with code 1 on warnings as well as errors.",
    )
    args = parser.parse_args()
    out_format = "json" if args.json else args.format

    try:
        wiki_root, truth_root, cfg, cfg_path = discover_config_and_roots(args.root, args.config)
    except Exception as exc:
        if out_format == "json":
            print(json.dumps({"error": str(exc)}, ensure_ascii=False, indent=2))
        else:
            print(f"ERROR: {exc}")
        return 2

    fix_actions: list[str] = []
    backup_dirs: list[str] = []
    if args.fix:
        fix_actions = run_auto_fix(wiki_root, truth_root, cfg, dry_run=args.dry_run, backup_dir_out=backup_dirs)

    report = run_lint(
        wiki_root,
        truth_root,
        cfg,
        warn_templates=args.warn_templates,
        check_drift=False if args.no_drift else None,
        repo_roots=args.repo_root,
    )
    report["config_path"] = str(cfg_path) if cfg_path else None
    if args.fix:
        report["fix_dry_run"] = args.dry_run
        report["fix_actions"] = fix_actions
        if backup_dirs:
            report["fix_backup_dir"] = backup_dirs[0]

    if out_format == "json":
        print(json.dumps(report, ensure_ascii=False, indent=2))
    elif out_format == "md":
        print(format_markdown_report(report, cfg))
    else:
        if args.fix:
            prefix = "[DRY-RUN] " if args.dry_run else ""
            print(f"{prefix}Auto-fix actions ({len(fix_actions)}):")
            for act in fix_actions:
                print(f"  - {act}")
            if not fix_actions:
                print("  (nothing to fix)")
            if backup_dirs:
                print(f"  Backup saved to: {backup_dirs[0]}")
            print()

        print(f"FactLedger Lint Report ({report['truth_root']})")
        if cfg_path:
            print(f"Config: {cfg_path}")
        print(
            f"Scanned {report['scanned_docs']} docs "
            f"(confirmed: {report['confirmed_docs']}, partial: {report['partial_docs']}, "
            f"template: {report['template_docs']}), "
            f"{report['scanned_indexes']} indexes, {report['log_entries']} log entries."
        )
        if args.stats or report["confirmed_docs"] > 0:
            cov_text = (
                f"{report['evidence_coverage_pct']}% "
                f"({report['evidenced_confirmed_docs']}/{report['confirmed_docs']} confirmed)"
                if report["evidence_coverage_pct"] is not None
                else "N/A (0 confirmed docs)"
            )
            print(
                f"Evidence Coverage: {cov_text} | "
                f"Avg Inbound Links: {report['avg_inbound_links']}"
            )
        if args.stats or report["drift_count"] > 0 or report["oversize_docs"] > 0:
            print(
                f"Drift Warnings: {report['drift_count']} (resolved anchors: {report['resolved_code_anchors']}) | "
                f"Oversize Docs: {report['oversize_docs']}"
            )
        print(f"Errors: {len(report['errors'])}, Warnings: {len(report['warnings'])}")
        for e in report["errors"]:
            print("ERROR:", e)
        for w in report["warnings"]:
            print("WARN :", w)

    if report["errors"]:
        return 1
    if args.strict and report["warnings"]:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
