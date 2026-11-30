#!/usr/bin/env python3
"""Verify, restore and encrypt the planner's desktop auto-backups (``saved_plans/auto_backups/*.rpx``).

The planner makes these copies itself (``src/local_backup_scheduler.py``) and records each one's SHA-256 in
``local_state/app.db``. This tool checks them and gets one back without touching the live plan:

    python tools/plan_backups.py list                        # every recorded backup, newest last
    python tools/plan_backups.py verify                      # check them all (hash, integrity, is a plan)
    python tools/plan_backups.py verify FILE                 # check one file (its recorded hash, if any)
    python tools/plan_backups.py restore FILE C:\\Restore\\plan    # verified copy into a NEW folder as plan.rpx
    python tools/plan_backups.py encrypt FILE --dest DIR     # encrypted, verified .zip.enc copy (off-disk storage)

``--workspace`` picks the workspace whose ``local_state/app.db`` holds the records (default: this project).
``restore`` never replaces a live plan: swap the restored file in by hand after checking it
(``documentation/OPERATIONS_RUNBOOK.md`` section 9). ``encrypt`` uses the same format and passphrase rules as
``tools/backup_to_onedrive.py``, so its ``--verify`` and ``--decrypt`` work on the result.
Exit codes: 0 all good, 1 a backup failed verification or a step failed, 2 bad arguments.
"""
from __future__ import annotations

import argparse
import sys
import zipfile
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src import local_backup_scheduler as lbs  # noqa: E402
from tools import backup_to_onedrive as bk  # noqa: E402


def _recorded(workspace: Path) -> dict[str, dict]:
    """Recorded backups keyed by their resolved path."""
    return {str(Path(b["path"]).resolve()): b for b in lbs.list_backups(workspace)}


def _print_report(report: dict) -> None:
    state = "OK    " if report["ok"] else "FAILED"
    print(f"{state} {report['path']}" + ("" if report["ok"] else ": " + "; ".join(report["problems"])))


def cmd_list(args) -> int:
    backups = lbs.list_backups(args.workspace)
    if not backups:
        print("No recorded auto-backups.")
    for b in backups:
        print(f"{b.get('created_at', '?')}  {'present' if b.get('exists') else 'MISSING'}  {b['path']}")
    return 0


def cmd_verify(args) -> int:
    if args.file:
        rec = _recorded(args.workspace).get(str(Path(args.file).resolve()), {})
        if not rec:
            print("Note: no recorded hash for this file; checking integrity only.")
        reports = [lbs.verify_backup_file(args.file, rec.get("sha256"))]
    else:
        reports = lbs.verify_backups(args.workspace)
        if not reports:
            print("No recorded auto-backups to verify.")
    for r in reports:
        _print_report(r)
    return 0 if all(r["ok"] for r in reports) else 1


def cmd_restore(args) -> int:
    rec = _recorded(args.workspace).get(str(Path(args.file).resolve()), {})
    try:
        target = lbs.restore_backup_to_folder(args.file, args.dest, expected_sha256=rec.get("sha256"))
    except (OSError, ValueError) as exc:
        print(f"Restore FAILED: {exc}", file=sys.stderr)
        return 1
    print(f"Restored a verified copy to {target}")
    print("Check it, then close the planner, rename the live plan aside and copy this file into its place.")
    return 0


def cmd_encrypt(args) -> int:
    src = Path(args.file)
    rec = _recorded(args.workspace).get(str(src.resolve()), {})
    report = lbs.verify_backup_file(src, rec.get("sha256"))
    if not report["ok"]:
        _print_report(report)
        return 1
    try:
        passphrase = bk.read_passphrase(args.passphrase_file, stdin=args.passphrase_stdin)
    except (OSError, ValueError) as exc:
        print(f"Refused: {exc}", file=sys.stderr)
        return 2
    dest = Path(args.dest)
    dest.mkdir(parents=True, exist_ok=True)
    final = dest / f"{src.name}.zip.enc"
    tmp = final.with_name(final.name + ".tmp")
    try:
        sink, raw = bk.open_encrypted_sink(tmp, passphrase)
        try:
            with zipfile.ZipFile(sink, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
                zf.write(src, src.name)
            sink.finish()
        finally:
            raw.close()
        bk.verify_backup(tmp, passphrase, encrypted=True)
        tmp.replace(final)
    except BaseException as exc:  # noqa: BLE001 - Ctrl-C too: never leave a partial archive
        tmp.unlink(missing_ok=True)
        if not isinstance(exc, Exception):
            raise
        print(f"Encrypt FAILED: {exc}", file=sys.stderr)
        return 1
    print(f"Wrote and verified {final}")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Verify, restore and encrypt the planner's desktop auto-backups.")
    ap.add_argument("--workspace", type=Path, default=PROJECT_ROOT,
                    help="workspace whose local_state/app.db records the backups (default: this project)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list", help="list the recorded backups")
    v = sub.add_parser("verify", help="check every recorded backup, or one file")
    v.add_argument("file", nargs="?", type=Path)
    r = sub.add_parser("restore", help="copy a verified backup into a new folder as plan.rpx")
    r.add_argument("file", type=Path)
    r.add_argument("dest", type=Path)
    e = sub.add_parser("encrypt", help="write an encrypted, verified .zip.enc copy of one backup")
    e.add_argument("file", type=Path)
    e.add_argument("--dest", type=Path, required=True)
    e.add_argument("--passphrase-file", type=Path)
    e.add_argument("--passphrase-stdin", action="store_true")
    args = ap.parse_args(argv)
    return {"list": cmd_list, "verify": cmd_verify, "restore": cmd_restore, "encrypt": cmd_encrypt}[args.cmd](args)


if __name__ == "__main__":
    raise SystemExit(main())
