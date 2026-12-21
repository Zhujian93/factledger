#!/usr/bin/env python3
"""
FactLedger Release Packager (scripts/build_release.py)

Builds a clean, distribution-ready zip archive containing only user-facing
files (excludes .git/, site/, docs/, dist/, __pycache__/, and OS junk).

Usage:
  python3 scripts/build_release.py
  python3 scripts/build_release.py --version 2.2.0 --out dist/factledger-v2.2.0.zip
"""

from __future__ import annotations

import argparse
import sys
import zipfile
from pathlib import Path

KIT_ROOT = Path(__file__).resolve().parent.parent

INCLUDE_FILES = (
    "README.md",
    "INSTALL-BY-AGENT.md",
    "LICENSE",
    "LICENSE.md",
    "CHANGELOG.md",
    "install.py",
)

INCLUDE_DIRS = (
    "skill",
    "agent-rules",
    "sample-vault",
    "tests",
)

EXCLUDED_NAMES = {
    ".DS_Store",
    "Thumbs.db",
    "__pycache__",
    ".pytest_cache",
    ".git",
}


def should_exclude(path: Path) -> bool:
    for part in path.parts:
        if part in EXCLUDED_NAMES or part.startswith(".factledger-backup-"):
            return True
    if path.suffix in (".pyc", ".pyo"):
        return True
    return False


def build_zip(version: str, out_path: Path) -> list[str]:
    prefix = f"factledger-v{version}"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    packed: list[str] = []

    with zipfile.ZipFile(out_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for rel_file in INCLUDE_FILES:
            src = KIT_ROOT / rel_file
            if not src.is_file():
                raise FileNotFoundError(f"Required release file missing: {src}")
            arcname = f"{prefix}/{rel_file}"
            zf.write(src, arcname)
            packed.append(arcname)

        for rel_dir in INCLUDE_DIRS:
            src_dir = KIT_ROOT / rel_dir
            if not src_dir.is_dir():
                raise FileNotFoundError(f"Required release directory missing: {src_dir}")
            for p in sorted(src_dir.rglob("*")):
                if p.is_dir():
                    continue
                rel = p.relative_to(KIT_ROOT)
                if should_exclude(rel):
                    continue
                arcname = f"{prefix}/{rel.as_posix()}"
                zf.write(p, arcname)
                packed.append(arcname)

    return packed


def build_skill_zip(out_path: Path) -> list[str]:
    """Build a standard Skill marketplace zip with SKILL.md at archive root."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    skill_dir = KIT_ROOT / "skill"
    if not (skill_dir / "SKILL.md").is_file():
        raise FileNotFoundError(f"Missing {skill_dir / 'SKILL.md'}")

    packed: list[str] = []
    with zipfile.ZipFile(out_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for p in sorted(skill_dir.rglob("*")):
            if p.is_dir():
                continue
            rel = p.relative_to(skill_dir)
            if should_exclude(rel):
                continue
            arcname = rel.as_posix()
            zf.write(p, arcname)
            packed.append(arcname)

        lic = KIT_ROOT / "LICENSE.md"
        if lic.is_file() and "LICENSE.md" not in packed:
            zf.write(lic, "LICENSE.md")
            packed.append("LICENSE.md")

    return packed


def main() -> int:
    parser = argparse.ArgumentParser(description="Build clean FactLedger release zip archives.")
    parser.add_argument("--version", default="2.2.0", help="Release version string (default: 2.2.0).")
    parser.add_argument("--out", default=None, help="Output full-kit zip path (default: dist/factledger-v<version>.zip).")
    parser.add_argument(
        "--skill-out",
        default=None,
        help="Output standard Skill zip path with SKILL.md at root (default: dist/factledger-skill-v<version>.zip).",
    )
    args = parser.parse_args()

    out_path = Path(args.out) if args.out else (KIT_ROOT / "dist" / f"factledger-v{args.version}.zip")
    skill_out = (
        Path(args.skill_out)
        if args.skill_out
        else (KIT_ROOT / "dist" / f"factledger-skill-v{args.version}.zip")
    )

    packed = build_zip(args.version, out_path)
    size_kb = out_path.stat().st_size / 1024.0
    print(f"Full kit archive created : {out_path}")
    print(f"  Total files: {len(packed)} | Size: {size_kb:.1f} KB")

    skill_packed = build_skill_zip(skill_out)
    skill_kb = skill_out.stat().st_size / 1024.0
    print(f"Skill upload archive     : {skill_out}")
    print(f"  Total files: {len(skill_packed)} | Size: {skill_kb:.1f} KB (SKILL.md at root)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
