#!/usr/bin/env python3
"""SHA-256 checksum manifest for release artifacts: write it at build time, verify it anywhere.

    python tools/release_manifest.py write dist/retirement_planner      # -> dist/retirement_planner/SHA256SUMS.txt
    python tools/release_manifest.py write-files out/SHA256SUMS.txt a.zip b.zip
    python tools/release_manifest.py verify dist/retirement_planner/SHA256SUMS.txt

The format is the one ``sha256sum`` prints (``<hex>  <relative/posix/path>``, sorted), so a reader can
also check it with ``sha256sum -c SHA256SUMS.txt`` from Git Bash or Linux, or with PowerShell's
``Get-FileHash``. Paths are relative to the manifest's own folder. ``verify`` fails on a changed or
missing file and, for a folder manifest (``SHA256SUMS.txt``), on an unlisted file too: an extra file
in a manifested folder is as suspicious as a changed one.

The manifest proves integrity, not origin: who built the artifact is proven by the GitHub artifact
attestation the release workflow adds (``gh attestation verify``; see OPERATIONS_RUNBOOK.md).
"""
from __future__ import annotations

import argparse
import hashlib
import sys
from pathlib import Path

MANIFEST_NAME = "SHA256SUMS.txt"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _render(entries: dict[str, str]) -> str:
    return "".join(f"{digest}  {rel}\n" for rel, digest in sorted(entries.items()))


def write_tree_manifest(folder: Path, manifest: Path | None = None) -> Path:
    """Hash every file under ``folder`` (except the manifest itself) into ``folder/SHA256SUMS.txt``."""
    folder = folder.resolve()
    manifest = (manifest or folder / MANIFEST_NAME).resolve()
    entries = {
        p.relative_to(manifest.parent).as_posix(): sha256_file(p)
        for p in folder.rglob("*")
        if p.is_file() and p.resolve() != manifest
    }
    if not entries:
        raise ValueError(f"no files to manifest under {folder}")
    manifest.write_text(_render(entries), encoding="utf-8", newline="\n")
    return manifest


def write_files_manifest(manifest: Path, files: list[Path]) -> Path:
    """Hash the named files (all in or under the manifest's folder) into ``manifest``."""
    base = manifest.resolve().parent
    entries = {f.resolve().relative_to(base).as_posix(): sha256_file(f) for f in files}
    manifest.write_text(_render(entries), encoding="utf-8", newline="\n")
    return manifest


def parse_manifest(manifest: Path) -> dict[str, str]:
    entries: dict[str, str] = {}
    for n, line in enumerate(manifest.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        digest, sep, rel = line.partition("  ")
        if not sep or len(digest) != 64 or not rel:
            raise ValueError(f"{manifest}:{n}: not a '<sha256>  <path>' line")
        entries[rel.lstrip("*")] = digest.lower()
    return entries


def verify_manifest(manifest: Path, *, allow_unlisted: bool | None = None) -> list[str]:
    """Return a list of problems (empty when every listed file matches).

    A folder manifest (named ``SHA256SUMS.txt``) also fails on unlisted files beside it; a per-file
    manifest such as ``package.zip.sha256`` sits in a shared folder, so unlisted files are allowed.
    """
    manifest = manifest.resolve()
    base = manifest.parent
    expected = parse_manifest(manifest)
    if allow_unlisted is None:
        allow_unlisted = manifest.name != MANIFEST_NAME
    problems: list[str] = []
    for rel, digest in sorted(expected.items()):
        path = base / rel
        if not path.is_file():
            problems.append(f"missing: {rel}")
        elif sha256_file(path) != digest:
            problems.append(f"changed: {rel}")
    if not allow_unlisted:
        for path in sorted(base.rglob("*")):
            if path.is_file() and path != manifest:
                rel = path.relative_to(base).as_posix()
                if rel not in expected:
                    problems.append(f"unlisted: {rel}")
    return problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="cmd", required=True)
    w = sub.add_parser("write", help="manifest every file under a folder")
    w.add_argument("folder", type=Path)
    wf = sub.add_parser("write-files", help="manifest the named files")
    wf.add_argument("manifest", type=Path)
    wf.add_argument("files", type=Path, nargs="+")
    v = sub.add_parser("verify", help="check files against a manifest")
    v.add_argument("manifest", type=Path)
    v.add_argument("--allow-unlisted", action="store_true", default=None,
                   help="ignore files beside a SHA256SUMS.txt that it does not list "
                        "(always the case for a per-file manifest)")
    args = parser.parse_args(argv)

    if args.cmd == "write":
        out = write_tree_manifest(args.folder)
        print(f"wrote {out} ({len(parse_manifest(out))} files)")
        return 0
    if args.cmd == "write-files":
        out = write_files_manifest(args.manifest, args.files)
        print(f"wrote {out} ({len(args.files)} files)")
        return 0
    problems = verify_manifest(args.manifest, allow_unlisted=args.allow_unlisted)
    for p in problems:
        print(p)
    if problems:
        print(f"FAILED: {len(problems)} problem(s) against {args.manifest}", file=sys.stderr)
        return 1
    print(f"OK: every file matches {args.manifest} ({len(parse_manifest(args.manifest))} files)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
