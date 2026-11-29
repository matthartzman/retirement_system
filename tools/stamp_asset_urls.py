"""Content-hashed script and style URLs for the frontend pages, applied at build time (system review 2026-11-28, W3-04).

The source pages reference ``js/x.js``, ``css/x.css`` and ``shared/x.css`` with no query string: the planner server
sends every ``/frontend/`` file with ``Cache-Control: no-store``, so server mode never serves a stale script. The
desktop exe loads ``frontend/index.html`` from disk in WebView2, so the PyInstaller spec bundles copies of the pages
whose local references carry ``?v=<first 12 hex of the file's SHA-256>``: a changed file gets a new URL, an unchanged
one keeps its URL. This replaces the hand-bumped ``?v=N`` numbers.

    python tools/stamp_asset_urls.py --out build/stamped_html   # what the spec does
    python tools/stamp_asset_urls.py --check                     # source pages carry no hand-written ?v=
"""
from __future__ import annotations

import argparse
import hashlib
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FRONTEND = ROOT / "frontend"
# A local script or stylesheet reference, with or without an old ?v= query.
_REF = re.compile(r'''(?P<attr>\b(?:src|href)=)(?P<q>["'])(?P<path>(?:js|css|shared)/[^"'?#]+)(?P<query>\?v=[^"'#]*)?(?P=q)''')


def asset_hash(path: Path) -> str:
    """First 12 hex characters of the file's SHA-256, line endings normalised so a checkout's CRLF does not matter."""
    data = path.read_bytes().replace(b"\r\n", b"\n")
    return hashlib.sha256(data).hexdigest()[:12]


def stamp_html(html: str, frontend_dir: Path = FRONTEND) -> str:
    """Give every local js/css/shared reference whose file exists a ?v=<content hash>; leave everything else alone."""
    def _sub(m: re.Match) -> str:
        target = frontend_dir / m.group("path")
        if not target.is_file():
            return m.group(0)
        return f'{m.group("attr")}{m.group("q")}{m.group("path")}?v={asset_hash(target)}{m.group("q")}'

    return _REF.sub(_sub, html)


def hand_versions(html: str) -> list[str]:
    """Local references that still carry a hand-written ?v= query (the source pages should have none)."""
    return [m.group(0) for m in _REF.finditer(html) if m.group("query")]


def pages(frontend_dir: Path = FRONTEND) -> list[Path]:
    return sorted(frontend_dir.glob("*.html"))


def write_stamped(out_dir: Path, frontend_dir: Path = FRONTEND) -> list[Path]:
    """Write stamped copies of the frontend pages into ``out_dir``; returns the written files."""
    out_dir.mkdir(parents=True, exist_ok=True)
    written = []
    for page in pages(frontend_dir):
        target = out_dir / page.name
        target.write_text(stamp_html(page.read_text(encoding="utf-8"), frontend_dir), encoding="utf-8", newline="\n")
        written.append(target)
    return written


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--out", type=Path, help="write stamped copies of frontend/*.html here")
    ap.add_argument("--check", action="store_true", help="fail if a source page has a hand-written ?v= query")
    args = ap.parse_args(argv)
    if args.check:
        bad = [f"{p.name}: {ref}" for p in pages() for ref in hand_versions(p.read_text(encoding="utf-8"))]
        for line in bad:
            print(line)
        print(f"{len(bad)} hand-written ?v= reference(s); the build stamps content hashes (tools/stamp_asset_urls.py)")
        return 1 if bad else 0
    if args.out:
        for path in write_stamped(args.out):
            print(path)
        return 0
    ap.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
