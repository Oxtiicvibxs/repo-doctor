#!/usr/bin/env python3
"""
RepoDoctor — Zero-dependency Python CLI that audits any local project folder
for GitHub readiness, secret leaks, broken README links, large files, and LOC stats.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Dict, List, Tuple

VERSION = "1.0.0"

SKIP_DIRS = {
    ".git",
    "node_modules",
    "__pycache__",
    ".venv",
    "venv",
    "env",
    "dist",
    "build",
    ".next",
    ".nuxt",
    ".idea",
    ".vscode",
    "target",
}

LANG_MAP = {
    ".py": "Python",
    ".js": "JavaScript",
    ".ts": "TypeScript",
    ".jsx": "JavaScript",
    ".tsx": "TypeScript",
    ".html": "HTML",
    ".css": "CSS",
    ".scss": "CSS",
    ".json": "JSON",
    ".md": "Markdown",
    ".yml": "YAML",
    ".yaml": "YAML",
    ".sh": "Shell",
    ".ps1": "PowerShell",
    ".rs": "Rust",
    ".go": "Go",
    ".java": "Java",
    ".c": "C",
    ".cpp": "C++",
    ".cs": "C#",
}

TEXT_EXTENSIONS = set(LANG_MAP.keys()) | {
    ".txt",
    ".toml",
    ".ini",
    ".cfg",
    ".env",
    ".xml",
    ".svg",
}

SECRET_PATTERNS: List[Tuple[str, re.Pattern[str]]] = [
    ("GitHub Classic Token", re.compile(r"ghp_[A-Za-z0-9]{30,}")),
    ("GitHub Fine-Grained Token", re.compile(r"github_pat_[A-Za-z0-9_]{30,}")),
    ("AWS Access Key", re.compile(r"AKIA[0-9A-Z]{16}")),
    ("Google API Key", re.compile(r"AIza[0-9A-Za-z\-_]{35}")),
    ("Private Key Header", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----")),
    ("Generic Secret Key", re.compile(r"(?i)(?:api[_-]?key|secret[_-]?key)\s*[:=]\s*['\"][A-Za-z0-9_\-]{20,}['\"]")),
]

MD_LINK_RE = re.compile(r"!?\[[^\]]*\]\(([^)]+)\)")


@dataclass
class CheckResult:
    name: str
    passed: bool
    points: int
    max_points: int
    detail: str
    hint: str = ""


@dataclass
class AuditReport:
    target: str
    score: int
    max_score: int
    grade: str
    total_files: int
    total_lines: int
    languages: Dict[str, int] = field(default_factory=dict)
    checks: List[CheckResult] = field(default_factory=list)
    secrets_found: List[str] = field(default_factory=list)
    broken_links: List[str] = field(default_factory=list)
    large_files: List[str] = field(default_factory=list)


def compute_grade(score: int) -> str:
    if score >= 95:
        return "A+"
    if score >= 88:
        return "A"
    if score >= 80:
        return "B+"
    if score >= 70:
        return "B"
    if score >= 60:
        return "C"
    if score >= 50:
        return "D"
    return "F"


def iter_project_files(root: Path) -> List[Path]:
    files: List[Path] = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for fname in filenames:
            files.append(Path(dirpath) / fname)
    return files


def scan_readme(root: Path) -> Tuple[bool, int, List[str], str]:
    readme_path = None
    for candidate in ("README.md", "readme.md", "Readme.md"):
        p = root / candidate
        if p.is_file():
            readme_path = p
            break

    if not readme_path:
        return False, 0, [], "Missing README.md"

    text = readme_path.read_text(encoding="utf-8", errors="replace")
    words = len(text.split())
    headings = len(re.findall(r"(?m)^#{1,3}\s+", text))

    broken: List[str] = []
    for match in MD_LINK_RE.finditer(text):
        raw = match.group(1).strip().split()[0]
        if (
            raw.startswith("http://")
            or raw.startswith("https://")
            or raw.startswith("mailto:")
            or raw.startswith("#")
            or raw.startswith("data:")
        ):
            continue
        clean = raw.split("#")[0].split("?")[0]
        if clean and not (root / clean).exists():
            broken.append(clean)

    points = 10
    if words >= 40:
        points += 10
    if headings >= 2:
        points += 5
    if not broken:
        points += 5

    detail = f"Found ({words} words, {headings} headings)"
    if broken:
        detail += f", {len(broken)} broken local link(s)"
    return True, points, broken, detail


def audit_repository(root: Path) -> AuditReport:
    root = root.resolve()
    files = iter_project_files(root)

    languages: Dict[str, int] = {}
    total_lines = 0
    secrets_found: List[str] = []
    large_files: List[str] = []

    for fpath in files:
        rel = fpath.relative_to(root).as_posix()
        try:
            size_bytes = fpath.stat().st_size
        except OSError:
            continue

        if size_bytes >= 10 * 1024 * 1024:
            mb = size_bytes / (1024 * 1024)
            large_files.append(f"{rel} ({mb:.1f} MB)")

        if fpath.name == ".env" or fpath.name.startswith(".env."):
            if not fpath.name.endswith(".example") and not fpath.name.endswith(".sample"):
                secrets_found.append(f"{rel} (committed .env file)")

        ext = fpath.suffix.lower()
        if ext in TEXT_EXTENSIONS and size_bytes <= 2 * 1024 * 1024:
            try:
                content = fpath.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue

            line_count = content.count("\n") + (1 if content else 0)
            total_lines += line_count
            if ext in LANG_MAP:
                lang = LANG_MAP[ext]
                languages[lang] = languages.get(lang, 0) + line_count

            # Skip self-regex definitions inside repo_doctor.py / test_repo_doctor.py
            if fpath.name not in {"repo_doctor.py", "test_repo_doctor.py"}:
                for label, pattern in SECRET_PATTERNS:
                    if pattern.search(content):
                        secrets_found.append(f"{rel} ({label})")

    checks: List[CheckResult] = []

    # 1. README quality & links (30 pts)
    has_readme, readme_pts, broken_links, readme_detail = scan_readme(root)
    checks.append(
        CheckResult(
            name="README & Links",
            passed=has_readme and not broken_links and readme_pts >= 25,
            points=readme_pts,
            max_points=30,
            detail=readme_detail,
            hint="Add a detailed README.md with usage headings and valid local links."
            if readme_pts < 30
            else "",
        )
    )

    # 2. LICENSE file (20 pts)
    has_license = any((root / name).is_file() for name in ("LICENSE", "LICENSE.md", "LICENSE.txt"))
    checks.append(
        CheckResult(
            name="Open-Source License",
            passed=has_license,
            points=20 if has_license else 0,
            max_points=20,
            detail="LICENSE found" if has_license else "No LICENSE file found",
            hint="Run with --fix to generate an MIT LICENSE." if not has_license else "",
        )
    )

    # 3. .gitignore file (15 pts)
    has_gitignore = (root / ".gitignore").is_file()
    checks.append(
        CheckResult(
            name=".gitignore Hygiene",
            passed=has_gitignore,
            points=15 if has_gitignore else 0,
            max_points=15,
            detail=".gitignore found" if has_gitignore else "Missing .gitignore",
            hint="Run with --fix to generate a tailored .gitignore." if not has_gitignore else "",
        )
    )

    # 4. Secret Leak Scan (25 pts)
    secrets_clean = len(secrets_found) == 0
    checks.append(
        CheckResult(
            name="Secret Leak Scan",
            passed=secrets_clean,
            points=25 if secrets_clean else 0,
            max_points=25,
            detail="No exposed tokens or .env files detected"
            if secrets_clean
            else f"{len(secrets_found)} potential secret(s) detected!",
            hint="Remove secrets immediately and rotate any leaked tokens." if not secrets_clean else "",
        )
    )

    # 5. Repository Size / Bloat Check (10 pts)
    size_clean = len(large_files) == 0
    checks.append(
        CheckResult(
            name="File Size Check",
            passed=size_clean,
            points=10 if size_clean else 4,
            max_points=10,
            detail="All files under 10 MB"
            if size_clean
            else f"{len(large_files)} large file(s) over 10 MB",
            hint="Avoid committing large binaries directly to Git (consider Git LFS)."
            if not size_clean
            else "",
        )
    )

    score = sum(c.points for c in checks)
    max_score = sum(c.max_points for c in checks)

    sorted_langs = dict(sorted(languages.items(), key=lambda kv: kv[1], reverse=True))

    return AuditReport(
        target=str(root),
        score=score,
        max_score=max_score,
        grade=compute_grade(score),
        total_files=len(files),
        total_lines=total_lines,
        languages=sorted_langs,
        checks=checks,
        secrets_found=secrets_found,
        broken_links=broken_links,
        large_files=large_files,
    )


def apply_safe_fixes(root: Path, report: AuditReport) -> List[str]:
    created: List[str] = []

    if not (root / ".gitignore").is_file():
        lines = [
            "# OS & Editor",
            ".DS_Store",
            "Thumbs.db",
            ".vscode/",
            ".idea/",
            "",
            "# Secrets",
            ".env",
            ".env.local",
        ]
        if "Python" in report.languages:
            lines += ["", "# Python", "__pycache__/", "*.pyc", ".venv/", "venv/", "dist/", "*.egg-info/"]
        if "JavaScript" in report.languages or "TypeScript" in report.languages:
            lines += ["", "# Node", "node_modules/", "dist/", ".next/"]
        (root / ".gitignore").write_text("\n".join(lines) + "\n", encoding="utf-8")
        created.append(".gitignore")

    if not any((root / n).is_file() for n in ("LICENSE", "LICENSE.md", "LICENSE.txt")):
        mit = (
            "MIT License\n\n"
            "Copyright (c) 2026\n\n"
            "Permission is hereby granted, free of charge, to any person obtaining a copy\n"
            "of this software and associated documentation files (the \"Software\"), to deal\n"
            "in the Software without restriction, including without limitation the rights\n"
            "to use, copy, modify, merge, publish, distribute, sublicense, and/or sell\n"
            "copies of the Software, and to permit persons to whom the Software is\n"
            "furnished to do so, subject to the following conditions:\n\n"
            "The above copyright notice and this permission notice shall be included in all\n"
            "copies or substantial portions of the Software.\n\n"
            "THE SOFTWARE IS PROVIDED \"AS IS\", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR\n"
            "IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,\n"
            "FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT.\n"
        )
        (root / "LICENSE").write_text(mit, encoding="utf-8")
        created.append("LICENSE")

    return created


def render_report(report: AuditReport, use_color: bool = True) -> str:
    def c(code: str, text: str) -> str:
        return f"\033[{code}m{text}\033[0m" if use_color else text

    grade_color = "92" if report.score >= 85 else ("93" if report.score >= 65 else "91")
    lines: List[str] = []
    lines.append(c("1;96", f"\n=== RepoDoctor v{VERSION} ==="))
    lines.append(f"Target : {report.target}")
    lines.append(
        f"Score  : {c('1;' + grade_color, f'{report.score}/{report.max_score} (Grade {report.grade})')}"
    )
    lines.append(f"Files  : {report.total_files} files | {report.total_lines:,} lines scanned\n")

    lines.append(c("1", "Health Checks:"))
    for chk in report.checks:
        icon = c("92", "[PASS]") if chk.passed else c("91", "[WARN]")
        pts = f"{chk.points:>2}/{chk.max_points:<2}"
        lines.append(f"  {icon} {chk.name:<20} ({pts})  {chk.detail}")
        if chk.hint:
            lines.append(c("90", f"         -> Tip: {chk.hint}"))

    if report.secrets_found:
        lines.append(c("1;91", "\nPotential Secrets Found:"))
        for item in report.secrets_found:
            lines.append(f"  - {item}")

    if report.broken_links:
        lines.append(c("1;93", "\nBroken Local README Links:"))
        for item in report.broken_links:
            lines.append(f"  - {item}")

    if report.languages:
        lines.append(c("1", "\nLanguage Breakdown:"))
        total_lang_lines = sum(report.languages.values()) or 1
        for lang, count in list(report.languages.items())[:6]:
            pct = (count / total_lang_lines) * 100
            bar_len = max(1, int(round(pct / 5)))
            bar = "#" * bar_len
            lines.append(f"  {lang:<12} {c('96', bar):<29} {pct:5.1f}% ({count:,} lines)")

    lines.append("")
    return "\n".join(lines)


def main(argv: List[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="repo-doctor",
        description="Audit any local project folder for GitHub readiness, secret leaks, and hygiene.",
    )
    parser.add_argument("path", nargs="?", default=".", help="Path to the project directory (default: .)")
    parser.add_argument("--json", action="store_true", help="Output the audit report as JSON")
    parser.add_argument("--fix", action="store_true", help="Safely scaffold missing .gitignore / LICENSE")
    parser.add_argument("--no-color", action="store_true", help="Disable ANSI terminal colors")
    parser.add_argument("--version", action="version", version=f"repo-doctor {VERSION}")
    args = parser.parse_args(argv)

    target = Path(args.path)
    if not target.is_dir():
        print(f"Error: '{target}' is not a valid directory.", file=sys.stderr)
        return 2

    report = audit_repository(target)

    if args.fix:
        created = apply_safe_fixes(target, report)
        if created:
            report = audit_repository(target)
            if not args.json:
                print(f"Scaffolded: {', '.join(created)}")

    if args.json:
        print(json.dumps(asdict(report), indent=2))
    else:
        use_color = (not args.no_color) and sys.stdout.isatty()
        print(render_report(report, use_color=use_color))

    return 1 if report.secrets_found else 0


if __name__ == "__main__":
    raise SystemExit(main())
