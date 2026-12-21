#!/usr/bin/env python3
"""
FactLedger Zero-Dependency Initializer (init_wiki.py)

Bootstraps a clean, Obsidian-ready, evidence-backed local knowledge base from
a built-in industry preset. Runs on Windows, macOS, and Linux with Python 3.9+
standard library only.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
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

SCRIPT_DIR = Path(__file__).resolve().parent
PRESET_CANDIDATE_DIRS = [
    SCRIPT_DIR.parent / "presets",
    SCRIPT_DIR.parent.parent / "presets",
]

VALID_NAMING_MODES = ("any-no-spaces", "zh", "en-kebab")
DEFAULT_PRESET_ID = "product-manager"
PRESET_ORDER = ("product-manager", "developer", "general", "research-consulting")
LINK_TOKEN_RE = re.compile(r"\{\{link:([a-zA-Z0-9_-]+)\}\}")


def find_presets_dir() -> Path:
    for d in PRESET_CANDIDATE_DIRS:
        if d.is_dir():
            return d
    raise FileNotFoundError(
        f"Presets directory not found. Checked: {[str(p) for p in PRESET_CANDIDATE_DIRS]}"
    )


def load_all_presets() -> dict[str, dict[str, Any]]:
    presets_dir = find_presets_dir()
    raw: dict[str, dict[str, Any]] = {}
    for p in sorted(presets_dir.glob("*.json")):
        data = json.loads(p.read_text(encoding="utf-8-sig"))
        pid = data.get("preset_id") or p.stem
        raw[pid] = data

    ordered: dict[str, dict[str, Any]] = {}
    for pid in PRESET_ORDER:
        if pid in raw:
            ordered[pid] = raw[pid]
    for pid, data in raw.items():
        if pid not in ordered:
            ordered[pid] = data
    return ordered


def normalize_index_filename(name: str) -> str:
    cleaned = name.strip()
    if not cleaned:
        return "INDEX.md"
    if "/" in cleaned or "\\" in cleaned:
        raise ValueError(f"Index filename must not contain path separators: '{cleaned}'")
    if not cleaned.endswith(".md"):
        raise ValueError(
            f"Index filename must end with '.md' (got '{cleaned}', e.g. INDEX.md or CLAUDE.md)"
        )
    return cleaned


def resolve_doc_rel_path(doc: dict[str, Any], naming_mode: str) -> str:
    if naming_mode == "en-kebab":
        return doc.get("rel_path_en") or doc["rel_path"]
    return doc["rel_path"]


def build_doc_link_map(docs: list[dict[str, Any]], naming_mode: str) -> dict[str, str]:
    mapping: dict[str, str] = {}
    for d in docs:
        rel = resolve_doc_rel_path(d, naming_mode)
        stem = Path(rel).stem
        if "id" in d:
            mapping[d["id"]] = stem
    return mapping


def render_links(text: str, link_map: dict[str, str]) -> str:
    def _sub(m: re.Match[str]) -> str:
        doc_id = m.group(1)
        stem = link_map.get(doc_id, doc_id)
        return f"[[{stem}]]"

    return LINK_TOKEN_RE.sub(_sub, text)


def render_frontmatter(
    doc: dict[str, Any],
    today: str,
    link_map: dict[str, str],
    index_stem: str,
) -> str:
    related_items: list[str] = []
    if doc.get("related_ids"):
        for rid in doc["related_ids"]:
            if rid in link_map:
                related_items.append(f"[[{link_map[rid]}]]")
    elif doc.get("related"):
        related_items.extend(doc["related"])

    lines = [
        "---",
        f"type: {doc.get('type', 'domain')}",
        f"domain: {doc.get('domain', 'root')}",
        "status: template",
        f"verified-by: {doc.get('verified_by', 'source')}",
        f"updated: {today}",
        "related:",
    ]
    if related_items:
        for item in related_items:
            lines.append(f'  - "{item}"')
    else:
        lines.append(f'  - "[[{index_stem}]]"')
    lines.append("---")
    return "\n".join(lines) + "\n\n"


def build_root_index(
    wiki_title: str,
    preset: dict[str, Any],
    cfg: dict[str, Any],
) -> str:
    idx = cfg["index_filename"]
    truth_dir = cfg["truth_dir"]
    projects_dir = cfg["projects_dir"]
    raw_dir = cfg["raw_dir"]
    drafts_dir = cfg["drafts_dir"]
    archive_dir = cfg.get("archive_dir", "archive")
    log_file = cfg["log_filename"]
    evidence_tags = " / ".join(f"`[{t}]`" for t in cfg.get("evidence_tags", ["已核验事实"]))

    lines = [
        f"# {wiki_title}",
        "",
        f"> 预设场景：{preset.get('name', preset.get('preset_id', 'general'))} — {preset.get('tagline', '')}",
        "> 基于 **FactLedger（事实账本）v2.2** 构建：四层数据隔离、证据锚定、Obsidian 原生双链图谱与自动化体检。",
        "",
        "## 四层目录边界",
        "",
        "| 目录 | 定位 | 维护规则 |",
        "|---|---|---|",
        f"| `{truth_dir}/` | **已验证事实层（唯一真相源）** | 仅允许带证据标签（{evidence_tags}）的既定事实入库；入口 `{truth_dir}/{idx}` |",
        f"| `{projects_dir}/` | **在研工作区** | 进行中方案、待审草案与讨论全部留在此处；入口 `{projects_dir}/{idx}` |",
        f"| `{raw_dir}/` | **只读原件库** | 原始文档、纪要、公告与截图原样归档，永不改写 |",
        f"| `{drafts_dir}/` | **灵感与草稿区** | 临时想法与复用模板，不作为权威依据；入口 `{drafts_dir}/{idx}` |",
        f"| `{archive_dir}/` | **历史归档区** | 已完结/中止项目快照与轮转旧日志 |",
        "",
        "## 快速路由",
        "",
        f"- **事实层总索引** → `{truth_dir}/{idx}`",
    ]
    for dom in preset.get("starter_domains", []):
        lines.append(
            f"- **{dom['title']}** → `{truth_dir}/{dom['dir']}/{idx}`（{dom['description']}）"
        )
    lines.extend(
        [
            f"- **事实演进日志** → `{truth_dir}/{log_file}`（倒序置顶）",
            f"- **当前在研项目** → `{projects_dir}/{idx}`",
            "",
        ]
    )
    return "\n".join(lines)


def build_truth_index(
    preset: dict[str, Any],
    cfg: dict[str, Any],
    target_abs: Path,
) -> str:
    idx = cfg["index_filename"]
    log_file = cfg["log_filename"]
    naming_mode = cfg["naming_mode"]
    evidence_tags = " / ".join(f"`[{t}]`" for t in cfg.get("evidence_tags", ["已核验事实"]))
    docs = preset.get("starter_docs", [])
    root_docs = [d for d in docs if "/" not in resolve_doc_rel_path(d, naming_mode)]
    lint_script = (SCRIPT_DIR / "lint_wiki.py").resolve()

    lines = [
        "# Truth — 已验证事实层总索引",
        "",
        f"> **准入红线**：本目录仅存已证实的现行事实（须附证据标签：{evidence_tags}）。严禁混入未定规划或过程争论。",
        "> 初始生成的样板文档标记为 `status: template`，替换为真实内容后请改为 `status: confirmed`。",
        "",
        "## 根级全局文档",
        "",
        "| 文档 | 相对路径 | 说明 |",
        "|---|---|---|",
    ]
    for d in root_docs:
        rel = resolve_doc_rel_path(d, naming_mode)
        stem = Path(rel).stem
        lines.append(f"| [[{stem}]] | `{rel}` | 初始模板，按需替换为真实全局口径 |")

    lines.extend(["", "## 分域索引（预设域可按需增删）", ""])
    lines.append("| 域目录 | 索引入口 | 职责范围 |")
    lines.append("|---|---|---|")
    for dom in preset.get("starter_domains", []):
        lines.append(
            f"| `{dom['dir']}/` | `{dom['dir']}/{idx}` | {dom['title']} — {dom['description']} |"
        )

    lines.extend(
        [
            "",
            "## 演进与自动化体检",
            f"- 变更账本：`{log_file}`（倒序置顶，超过 {cfg.get('max_log_entries', 150)} 条归档至 `archive/`）",
            f'- 体检命令：`python3 "{lint_script}" --root "{target_abs}"`',
            f'- 自动修复预览：`python3 "{lint_script}" --root "{target_abs}" --fix --dry-run`',
            "",
        ]
    )
    return "\n".join(lines)


def build_domain_index(
    dom: dict[str, Any],
    dom_docs: list[dict[str, Any]],
    naming_mode: str,
) -> str:
    lines = [
        f"# {dom['title']}",
        "",
        f"> {dom['description']}",
        "",
        "## 域内文档清单（SSOT 归属）",
        "",
        "| 文档 | 文件名 | 说明 |",
        "|---|---|---|",
    ]
    for d in dom_docs:
        rel = resolve_doc_rel_path(d, naming_mode)
        fname = Path(rel).name
        stem = Path(rel).stem
        lines.append(f"| [[{stem}]] | `{fname}` | 初始模板（status: template），替换为真实内容后改 confirmed |")
    lines.append("")
    return "\n".join(lines)


def build_log_md(today: str, preset_id: str, max_entries: int) -> str:
    return (
        "# FactLedger 事实变更日志（倒序置顶）\n\n"
        f"> 每次执行 `record`、`compile`、`migrate`、`audit` 或 `archive` 时，将最新记录**置顶追加**到本说明下方。"
        f"条目超过 {max_entries} 条时将最旧条目归档至 `archive/log-YYYY-MM-DD.md` 并保留最近 50 条。\n\n"
        f"## [{today}] bootstrap | 初始化 FactLedger 知识库（预设：{preset_id}）\n"
        "- 完成四层目录结构、`wiki-config.json`、各级索引与初始模板文档创建。\n"
    )


def interactive_prompt(
    presets: dict[str, dict[str, Any]],
    existing_args: argparse.Namespace,
) -> argparse.Namespace:
    print("=== FactLedger（事实账本）交互式初始化向导 ===")
    preset_keys = list(presets.keys())
    default_preset = existing_args.preset if existing_args.preset in presets else preset_keys[0]

    print("\n可选行业预设：")
    for i, pid in enumerate(preset_keys, 1):
        p = presets[pid]
        marker = " [推荐]" if pid == DEFAULT_PRESET_ID else ""
        print(f"  {i}. {pid:<20} - {p['name']}{marker}")

    while True:
        raw_choice = input(f"\n1) 请选择预设编号或名称 [默认 {default_preset}]: ").strip()
        if not raw_choice:
            preset_id = default_preset
            break
        if raw_choice.isdigit() and 1 <= int(raw_choice) <= len(preset_keys):
            preset_id = preset_keys[int(raw_choice) - 1]
            break
        if raw_choice in presets:
            preset_id = raw_choice
            break
        print(f"未识别预设 '{raw_choice}'，请重新输入（1-{len(preset_keys)} 或预设名称）。")

    default_target = existing_args.target or "./MyFactLedger"
    target = input(f"2) 知识库存放目录路径 [默认 {default_target}]: ").strip() or default_target

    default_title = existing_args.title or ""
    title_hint = f" [默认 {default_title}]" if default_title else " [留空自动生成]"
    title = input(f"3) 知识库标题{title_hint}: ").strip() or default_title

    default_idx = existing_args.index_name or "INDEX.md"
    while True:
        raw_idx = input(f"4) 索引文件名（INDEX.md 或 CLAUDE.md）[默认 {default_idx}]: ").strip() or default_idx
        if not raw_idx.endswith(".md") and "/" not in raw_idx and "\\" not in raw_idx:
            raw_idx = f"{raw_idx}.md"
            print(f"   已自动补齐扩展名：{raw_idx}")
        try:
            index_name = normalize_index_filename(raw_idx)
            break
        except ValueError as exc:
            print(f"   输入无效：{exc}")

    default_naming = existing_args.naming or "any-no-spaces"
    while True:
        raw_naming = (
            input(f"5) 命名模式（any-no-spaces / zh / en-kebab）[默认 {default_naming}]: ").strip()
            or default_naming
        )
        if raw_naming in VALID_NAMING_MODES:
            naming = raw_naming
            break
        print(f"   无效命名模式 '{raw_naming}'，可选值：{', '.join(VALID_NAMING_MODES)}")

    return argparse.Namespace(
        target=target,
        preset=preset_id,
        title=title or None,
        index_name=index_name,
        naming=naming,
        force=existing_args.force,
        overwrite_protected=existing_args.overwrite_protected,
        dry_run=existing_args.dry_run,
        list_presets=False,
        interactive=True,
    )


def init_wiki(
    target: Path,
    preset: dict[str, Any],
    wiki_title: str | None = None,
    index_name: str | None = None,
    naming_mode: str | None = None,
    force: bool = False,
    overwrite_protected: bool = False,
    dry_run: bool = False,
) -> dict[str, Any]:
    target_abs = target.resolve()
    cfg = json.loads(json.dumps(preset["wiki_config"]))  # deep copy
    if index_name:
        cfg["index_filename"] = normalize_index_filename(index_name)
    if naming_mode:
        if naming_mode not in VALID_NAMING_MODES:
            raise ValueError(
                f"Invalid naming mode '{naming_mode}'. Choose from {', '.join(VALID_NAMING_MODES)}"
            )
        cfg["naming_mode"] = naming_mode

    title = wiki_title or f"{target_abs.name} — FactLedger 事实账本"
    cfg["wiki_title"] = title
    cfg["preset"] = preset["preset_id"]
    idx = cfg["index_filename"]
    idx_stem = Path(idx).stem
    log_file = cfg["log_filename"]
    log_stem = Path(log_file).stem
    cfg.setdefault("ignored_wikilinks", sorted({idx_stem, log_stem}))

    today = dt.date.today().isoformat()
    truth_dir = target_abs / cfg["truth_dir"]
    projects_dir = target_abs / cfg["projects_dir"]
    raw_dir = target_abs / cfg["raw_dir"]
    drafts_dir = target_abs / cfg["drafts_dir"]
    archive_dir = target_abs / cfg.get("archive_dir", "archive")

    raw_guide_name = "raw-guide.md" if cfg["naming_mode"] == "en-kebab" else "原件归档说明.md"

    docs = preset.get("starter_docs", [])
    link_map = build_doc_link_map(docs, cfg["naming_mode"])

    # Prepare planned files: (path, content, is_protected)
    planned: list[tuple[Path, str, bool]] = [
        (target_abs / "wiki-config.json", json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", True),
        (target_abs / idx, build_root_index(title, preset, cfg), False),
        (
            raw_dir / raw_guide_name,
            "# Raw — 只读原件库\n\n将原始文档、会议原稿、公告、导出表格或截图原样存入本目录。\n**铁律**：永不直接修改原件；提炼后的事实写入 `truth/` 并通过 `[[原件文件名]]` 标注出处。\n",
            False,
        ),
        (
            drafts_dir / idx,
            "# Drafts — 灵感与草稿区\n\n低门槛记录碎片想法与可复用模板。本目录内容不作为 AI 的权威事实依据。\n",
            False,
        ),
        (
            projects_dir / idx,
            "# Projects — 在研工作区索引\n\n> 所有进行中的方案、待审草案与临时调研按独立子目录存放于此；完结或中止后请执行 **Archive** 工作流。\n\n| 项目目录 | 状态 | 一句话目标 |\n|---|---|---|\n| *(暂无活跃项目)* | - | 新建项目时同步登记于此 |\n",
            False,
        ),
        (truth_dir / idx, build_truth_index(preset, cfg, target_abs), False),
        (
            truth_dir / log_file,
            build_log_md(today, preset["preset_id"], cfg.get("max_log_entries", 150)),
            True,
        ),
        (archive_dir / "projects" / ".gitkeep", "", False),
    ]

    for dom in preset.get("starter_domains", []):
        dom_path = truth_dir / dom["dir"]
        dom_docs = [
            d for d in docs if resolve_doc_rel_path(d, cfg["naming_mode"]).startswith(dom["dir"] + "/")
        ]
        planned.append((dom_path / idx, build_domain_index(dom, dom_docs, cfg["naming_mode"]), False))

    for d in docs:
        rel = resolve_doc_rel_path(d, cfg["naming_mode"])
        doc_path = truth_dir / rel
        rendered_body = render_links(d["body"].lstrip("\n"), link_map)
        full_md = render_frontmatter(d, today, link_map, idx_stem) + rendered_body
        planned.append((doc_path, full_md, False))

    non_empty_target = target_abs.exists() and any(target_abs.iterdir())
    created: list[str] = []
    overwritten: list[str] = []
    skipped: list[str] = []
    protected_skipped: list[str] = []
    backup_dir: Path | None = None

    ts = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    for path, content, is_protected in planned:
        rel = path.relative_to(target_abs).as_posix()
        exists = path.exists()

        if exists:
            if is_protected and not overwrite_protected:
                protected_skipped.append(rel)
                continue
            if not force:
                skipped.append(rel)
                continue
            overwritten.append(rel)
            if not dry_run:
                if backup_dir is None:
                    backup_dir = target_abs / f".factledger-backup-{ts}"
                bpath = backup_dir / rel
                bpath.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(path, bpath)
                path.write_text(content, encoding="utf-8", newline="\n")
        else:
            created.append(rel)
            if not dry_run:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(content, encoding="utf-8", newline="\n")

    return {
        "target": str(target_abs),
        "preset": preset["preset_id"],
        "naming_mode": cfg["naming_mode"],
        "index_filename": idx,
        "dry_run": dry_run,
        "non_empty_target": non_empty_target,
        "created": created,
        "overwritten": overwritten,
        "skipped": skipped,
        "protected_skipped": protected_skipped,
        "backup_dir": str(backup_dir) if backup_dir else None,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Initialize a FactLedger local knowledge base.")
    parser.add_argument("--target", help="Target directory path for the new knowledge base.")
    parser.add_argument(
        "--preset",
        default=DEFAULT_PRESET_ID,
        help=f"Industry preset id (default: {DEFAULT_PRESET_ID}; see --list-presets).",
    )
    parser.add_argument("--title", help="Custom knowledge base title.")
    parser.add_argument(
        "--index-name",
        default=None,
        help="Index filename ending with .md (e.g. INDEX.md or CLAUDE.md).",
    )
    parser.add_argument(
        "--naming",
        choices=VALID_NAMING_MODES,
        default=None,
        help="Filename naming convention.",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Overwrite existing non-protected files (auto-backs up before overwriting).",
    )
    parser.add_argument(
        "--overwrite-protected",
        action="store_true",
        help="Allow --force to also overwrite protected files (wiki-config.json and log.md).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview planned file operations without writing to disk.",
    )
    parser.add_argument("--list-presets", action="store_true", help="List available presets.")
    parser.add_argument("--interactive", action="store_true", help="Launch interactive setup wizard.")

    args = parser.parse_args()
    presets = load_all_presets()

    if args.list_presets:
        print("Available FactLedger presets:")
        for pid, p in presets.items():
            tag = " [featured]" if pid == DEFAULT_PRESET_ID else ""
            print(f"  - {pid:<20} | {p['name']}{tag} ({p['target_audience']})")
        return 0

    if args.interactive or not args.target:
        if not sys.stdin.isatty():
            print(
                "ERROR: Missing required '--target' in non-interactive environment. "
                "Pass --target <PATH> (or run in an interactive terminal with --interactive)."
            )
            return 2
        args = interactive_prompt(presets, args)

    if args.preset not in presets:
        print(f"ERROR: Unknown preset '{args.preset}'. Available: {', '.join(presets.keys())}")
        return 2

    try:
        result = init_wiki(
            target=Path(args.target),
            preset=presets[args.preset],
            wiki_title=args.title,
            index_name=args.index_name,
            naming_mode=args.naming,
            force=args.force,
            overwrite_protected=args.overwrite_protected,
            dry_run=args.dry_run,
        )
    except ValueError as exc:
        print(f"ERROR: {exc}")
        return 2

    prefix = "[DRY-RUN] " if result["dry_run"] else ""
    if result["non_empty_target"]:
        print(f"{prefix}Notice: target directory is non-empty ({result['target']}).")
    print(f"{prefix}FactLedger initialized at: {result['target']}")
    print(
        f"Preset: {result['preset']} | Naming: {result['naming_mode']} | Index: {result['index_filename']}"
    )
    print(f"{prefix}Created ({len(result['created'])}): {', '.join(result['created']) or '(none)'}")
    if result["overwritten"]:
        print(f"{prefix}Overwritten ({len(result['overwritten'])}): {', '.join(result['overwritten'])}")
    if result["backup_dir"]:
        print(f"Backup saved to: {result['backup_dir']}")
    if result["skipped"]:
        print(f"Skipped existing ({len(result['skipped'])}): {', '.join(result['skipped'])}")
    if result["protected_skipped"]:
        print(
            f"Protected files preserved ({len(result['protected_skipped'])}): "
            f"{', '.join(result['protected_skipped'])}"
        )
    if not result["dry_run"]:
        print("\nNext step: verify health with:")
        print(f'  python3 "{SCRIPT_DIR / "lint_wiki.py"}" --root "{result["target"]}"')
    return 0


if __name__ == "__main__":
    sys.exit(main())
