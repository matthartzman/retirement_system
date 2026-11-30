#!/usr/bin/env python3
"""Personal-data scan of every tracked file (system review 2026-11-28, W1-10, decision D7).

Extends the account-number scan (``tools/check_no_account_numbers.py``) to the other kinds of personal
data a public copy of this repository must not carry. Two parts, like that tool:

* pattern part (committed, runs everywhere): local user-profile paths, e-mail addresses outside example
  domains, US phone numbers, Social Security numbers and street addresses.
* list part (local only): the household's real identifiers (names, birth dates, address, employer), one
  per line, in the ignored ``local_state/personal_data.local.txt`` (or ``$PERSONAL_DATA_LIST``). Lines
  are matched case-insensitively as whole words. The list is never committed: committing it would
  publish what it protects.

Every tracked file is scanned, ``documentation/archive/`` included. Prints file:line and the kind of hit,
never the matched text. ``--max N`` fails only when there are more than N hits (the falling ceiling
``tools/fast_gates.py`` passes); without it any hit fails. A line carrying ``pii-scan: ok`` is exempt.
"""
from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LOCAL_LIST = ROOT / "local_state" / "personal_data.local.txt"
MARKER = "pii-scan: ok"
SKIP_SUFFIXES = {".png", ".jpg", ".jpeg", ".gif", ".ico", ".pdf", ".xlsx", ".zip", ".rpx", ".db", ".woff",
                 ".woff2", ".pyc", ".docx", ".sqlite"}

PATTERNS = {
    # Placeholder user names in tests and docs (x, someone, rpwtest_...) are not people.
    "user-profile path": re.compile(r"(?i)\b[A-Z]:[\\/]+Users[\\/]+(?!(?:Public|Default|runneradmin|rpwtest\w*|someone|other|x|you|me|user|username|name|example)\b|<|\{|%|\$)[A-Za-z][\w.-]*"),
    "home path": re.compile(r"(?<![\w/.:])/(?:Users|home)/(?!(?:runner|user|username|you|me|example|name|someone|other|x)\b|<|\{|\$)[a-z][\w.-]*/"),
    "e-mail address": re.compile(r"\b[\w.+-]+@(?![\w.-]*\b(?:example|invalid|test|localhost)\b|anthropic\.com\b|users\.noreply\.github\.com\b)[\w-]+(?:\.[\w-]+)*\.[a-z]{2,}\b", re.I),
    "phone number": re.compile(r"(?<![\w.$-])\(?\b[2-9]\d{2}\)?[-. ][2-9]\d{2}[-.]\d{4}\b(?![\w.-])"),
    "SSN": re.compile(r"(?<![\w.-])\d{3}-\d{2}-\d{4}(?![\w.-])"),
    "street address": re.compile(r"\b\d{2,5} (?:[NSEW]\.? )?(?!Main\b)[A-Z][a-z]+(?: [A-Z][a-z]+)? (?:Street|St|Avenue|Ave|Road|Rd|Lane|Ln|Drive|Dr|Court|Ct|Boulevard|Blvd|Way|Place|Pl|Terrace)\b\.?(?! *\()"),
}


def tracked_files() -> list[str]:
    out = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, check=True).stdout
    return [n for n in out.decode("utf-8", "replace").split("\0") if n]


def local_identifiers() -> list[str]:
    """The local list's entries; empty where the list is absent (CI, a fresh clone)."""
    path = Path(os.environ.get("PERSONAL_DATA_LIST") or LOCAL_LIST)
    if not path.is_file():
        return []
    return [ln.strip() for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip() and not ln.startswith("#")]


def load_list() -> list[re.Pattern]:
    items = local_identifiers()
    return [re.compile(r"(?<![\w])" + re.escape(i) + r"(?![\w])", re.I) for i in items]


def scan_text(text: str, listed: list[re.Pattern]) -> list[tuple[int, str]]:
    hits = []
    for n, line in enumerate(text.splitlines(), 1):
        if MARKER in line:
            continue
        if any(p.search(line) for p in listed):
            hits.append((n, "listed identifier"))
            continue
        for kind, pat in PATTERNS.items():
            if pat.search(line):
                hits.append((n, kind))
                break
    return hits


def scan(listed: list[re.Pattern]) -> list[str]:
    found = []
    for rel in tracked_files():
        p = ROOT / rel
        if p.suffix.lower() in SKIP_SUFFIXES or not p.is_file():
            continue
        try:
            text = p.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        found += [f"{rel}:{n}: {kind}" for n, kind in scan_text(text, listed)]
    return found


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--max", type=int, default=0, help="fail only above this many hits (the falling ceiling)")
    ap.add_argument("--quiet", action="store_true", help="print the count only")
    args = ap.parse_args(argv)
    listed = load_list()
    hits = scan(listed)
    if not args.quiet:
        print("\n".join(hits))
    print(f"{len(hits)} personal-data hits (ceiling {args.max}); local list {'loaded' if listed else 'absent'}")
    if len(hits) > args.max:
        print("Remove the personal data, or mark a synthetic line with 'pii-scan: ok'.")
        return 1
    if len(hits) < args.max:
        print(f"Lower the ceiling in tools/fast_gates.py to {len(hits)}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
