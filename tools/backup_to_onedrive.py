#!/usr/bin/env python3
"""Create a timestamped ZIP backup of the project (code, docs, build tooling) for off-site safekeeping.

This is the off-site safety net now that the working copy lives on the local C: drive (outside OneDrive) to avoid
OneDrive sync corruption. It is invoked automatically at the end of every build by ``build.py`` and can be run by
hand:

    python tools/backup_to_onedrive.py                       # code and tooling only (the safe default)
    python tools/backup_to_onedrive.py --include-data        # ALSO plan and financial data, ENCRYPTED

By default nothing that holds household data goes into the archive (X-13): identity and app databases, ``*.rpx``
plan files (and their version copies), ``balances.csv``, ``monarch_balances*``, ``financial_trends_log*``, the
whole ``local_state/`` folder and the top-level ``input/`` folder are skipped. ``--include-data`` adds them and then writes an ENCRYPTED archive
(``.zip.enc``: AES-256-GCM through ``src/gateway/backup_crypto.py``, key derived from a passphrase with scrypt); the
passphrase is read from ``--passphrase-file`` or asked for twice. Without a passphrase the run refuses, so a
data-bearing zip is never written in the clear. ``--decrypt <file> <out.zip>`` reverses it.

Every archive is read back (decrypted and CRC-checked) before it is accepted; ``--verify <file>`` re-checks one.
``--source <folder>`` backs up another folder instead of this project (a restore drill points it at a copy).
``--also <path>`` (repeatable, data backups only) adds a plan file or folder that lives outside the source folder,
such as an active plan kept in the user profile; it is archived under ``also/<name>``.
``--fail-on-unreadable`` exits 3 when any file could not be read (the archive is still kept), so a scheduled run
reports it instead of a WARNING nobody sees. ``--passphrase-stdin`` reads the passphrase from the first line of
standard input (the weekly scheduled task, ``tools/register_weekly_backup_task.ps1``, uses it).

Backup destination is resolved in this order:
  0. --dest <folder>                              (command-line override)
  1. env var  RP_BACKUP_DIR                       (explicit override)
  2. <OneDriveCommercial or OneDrive>/Retirement Planning/Backups, when that "Retirement Planning" folder exists
  3. a local fallback under the current user's home directory, so this script never fails or needs configuration
"""
from __future__ import annotations

import argparse
import fnmatch
import getpass
import hashlib
import os
import sqlite3
import sys
import tempfile
import zipfile
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

# --------------------------------------------------------------------------
# Configuration
# --------------------------------------------------------------------------
PROJECT_ROOT = Path(__file__).resolve().parents[1]

# Directory names skipped anywhere in the tree.  "build", "__pycache__",
# ".pytest_cache" and ".git" are pure regenerable caches / intermediate build
# artifacts.  "monarch-browser" and ".venv" are added per system review
# 2026-09-07 SEC-3: "monarch-browser" is the Monarch Extractor's Playwright
# persistent profile directory (Monarch Extractor/monarch-browser/) -- it
# holds a live, replayable browser login session, not project data, and
# .gitignore already excludes it from git for the same reason. ".venv" is a
# regenerable virtualenv that can appear under "Monarch Extractor/" too.
# dist/ (the built exe) is intentionally NOT excluded.
EXCLUDE_DIRS = {"build", "__pycache__", ".pytest_cache", ".git", "monarch-browser", ".venv"}

# Individual files (relative to PROJECT_ROOT, forward-slash) skipped
# regardless of directory. System review 2026-09-07 SEC-3: this is the
# plaintext secrets store (API keys, etc.) -- see src/secrets_store.py -- and
# should not leave the machine in an unencrypted, indefinitely-retained
# rolling backup archive.
EXCLUDE_FILES = {"local_state/secrets.local.json"}

# X-13: household data. Skipped unless --include-data (and then the archive is encrypted).
DATA_DIRS = {"local_state"}
DATA_ROOT_DIRS = {"input"}  # household CSVs: only the project's own top-level input/ (a fixture folder elsewhere is code)
# "*-wal" / "*-shm" / "*-journal" siblings of a plan or app database hold recent pages of that data: a plain
# (code-only) zip must skip them too. In a data backup they are skipped as well, because each SQLite file is
# then archived as a consistent backup-API snapshot that already contains them.
DATA_FILE_PATTERNS = ("identity.db", "app.db", "*.rpx", "*.rpx.*", "balances.csv", "monarch_balances*",
                      "financial_trends_log*", "*.rpx-*", "identity.db-*", "app.db-*")
SQLITE_SIDECAR_SUFFIXES = ("-wal", "-shm", "-journal")
SQLITE_HEADER = b"SQLite format 3\x00"

ENC_MAGIC = b"RPZP1\n"
SCRYPT_N, SCRYPT_R, SCRYPT_P = 2 ** 15, 8, 1

# Keep at most this many backups in the destination; older ones are pruned.
KEEP_LAST = 10

BACKUP_PREFIX = "retirement_v10_"


def resolve_backup_dir(dest: Path | None = None) -> Path:
    if dest is not None:
        return Path(dest)
    override = os.environ.get("RP_BACKUP_DIR")
    if override:
        return Path(override)

    onedrive = os.environ.get("OneDriveCommercial") or os.environ.get("OneDrive")
    if onedrive:
        candidate = Path(onedrive) / "Retirement Planning" / "Backups"
        # Only accept it if the OneDrive "Retirement Planning" folder already exists (never create it).
        if candidate.parent.exists():
            return candidate

    # Last-resort fallback: a local, portable location under the current user's home directory.
    return Path.home() / "RetirementPlannerBackups"


def is_data_file(name: str) -> bool:
    return any(fnmatch.fnmatchcase(name.lower(), pat) for pat in DATA_FILE_PATTERNS)


def iter_files(root: Path, include_data: bool = False):
    excluded_dirs = EXCLUDE_DIRS if include_data else EXCLUDE_DIRS | DATA_DIRS
    for dirpath, dirnames, filenames in os.walk(root):
        # prune excluded dirs in place so os.walk doesn't descend into them
        dirnames[:] = [d for d in dirnames if d not in excluded_dirs]
        if not include_data and Path(dirpath) == Path(root):
            dirnames[:] = [d for d in dirnames if d not in DATA_ROOT_DIRS]
        for name in filenames:
            fpath = Path(dirpath) / name
            if fpath.relative_to(root).as_posix() in EXCLUDE_FILES:
                continue
            if not include_data and is_data_file(name):
                continue
            if include_data and _is_sqlite_sidecar(fpath):
                continue  # folded into its database's snapshot
            yield fpath


def _archive_entries(source: Path, also: list[Path], include_data: bool):
    """(file, archive name) pairs: the source tree under ``<source name>/``, then each ``--also`` path under
    ``also/<name>/`` (a file directly, a folder walked with the data rules)."""
    for fpath in iter_files(source, include_data=include_data):
        yield fpath, (Path(source.name) / fpath.relative_to(source)).as_posix()
    for extra in also:
        if extra.is_file():
            if not _is_sqlite_sidecar(extra):
                yield extra, f"also/{extra.name}"
            continue
        for fpath in iter_files(extra, include_data=True):
            yield fpath, (Path("also") / extra.name / fpath.relative_to(extra)).as_posix()


def _is_sqlite(path: Path) -> bool:
    try:
        with open(path, "rb") as fh:
            return fh.read(16) == SQLITE_HEADER
    except OSError:
        return False


def _is_sqlite_sidecar(path: Path) -> bool:
    for suffix in SQLITE_SIDECAR_SUFFIXES:
        if path.name.endswith(suffix) and _is_sqlite(path.with_name(path.name[: -len(suffix)])):
            return True
    return False


def sqlite_snapshot(path: Path) -> bytes:
    """A consistent image of a SQLite file (committed WAL frames included), taken with the backup API, so a
    database the app is writing is never archived torn or without its newest pages."""
    src = sqlite3.connect(f"file:{quote(path.as_posix())}?mode=ro", uri=True)
    try:
        mem = sqlite3.connect(":memory:")
        try:
            src.backup(mem)
            return mem.serialize()
        finally:
            mem.close()
    finally:
        src.close()


def derive_key(passphrase: str, salt: bytes) -> bytes:
    return hashlib.scrypt(passphrase.encode("utf-8"), salt=salt, n=SCRYPT_N, r=SCRYPT_R, p=SCRYPT_P, dklen=32,
                          maxmem=128 * 1024 * 1024)


def _crypto():
    """src/gateway/backup_crypto.py (AES-256-GCM, chunked, authenticated); imported lazily so the plain backup needs
    no third-party package."""
    sys.path.insert(0, str(PROJECT_ROOT))
    from src.gateway import backup_crypto  # noqa: PLC0415

    return backup_crypto


def open_encrypted_sink(path: Path, passphrase: str):
    """A writable stream that encrypts everything written to it into ``path``; returns (writer, file handle)."""
    bc = _crypto()
    salt = os.urandom(16)
    fh = open(path, "wb")
    fh.write(ENC_MAGIC + salt)
    return bc.EncryptingWriter(fh, derive_key(passphrase, salt)), fh


def decrypt_file(src: Path, dest: Path, passphrase: str) -> None:
    bc = _crypto()
    with open(src, "rb") as fh:
        head = fh.read(len(ENC_MAGIC) + 16)
        if not head.startswith(ENC_MAGIC) or len(head) != len(ENC_MAGIC) + 16:
            raise ValueError("not an encrypted project backup")
        reader = bc.DecryptingReader(fh, bc.KeyRing(derive_key(passphrase, head[len(ENC_MAGIC):])))
        tmp = dest.with_suffix(dest.suffix + ".tmp")
        try:
            with open(tmp, "wb") as out:
                while chunk := reader.read(1024 * 1024):
                    out.write(chunk)
            reader.verify_to_end()
            tmp.replace(dest)
        finally:
            tmp.unlink(missing_ok=True)


def read_passphrase(path: Path | None, *, stdin: bool = False) -> str:
    if stdin:
        value = sys.stdin.readline().strip("\r\n")
    elif path is not None:
        value = path.read_text(encoding="utf-8").strip("\r\n")
    else:
        value = getpass.getpass("Backup passphrase: ")
        if getpass.getpass("Repeat it: ") != value:
            raise ValueError("the passphrases do not match")
    if len(value) < 12:
        raise ValueError("use a passphrase of at least 12 characters")
    return value


def prune_old(backup_dir: Path) -> None:
    """Keep the newest KEEP_LAST of EACH kind. Code-only zips are written on every build, so pruning both kinds
    together let ten builds silently delete the only encrypted data backup."""
    for pattern in (f"{BACKUP_PREFIX}*.zip", f"{BACKUP_PREFIX}*.zip.enc"):
        zips = sorted(backup_dir.glob(pattern), key=lambda p: p.stat().st_mtime, reverse=True)
        for stale in zips[KEEP_LAST:]:
            try:
                stale.unlink()
                print(f"  pruned old backup: {stale.name}")
            except OSError as exc:  # noqa: BLE001
                print(f"  could not prune {stale.name}: {exc}", file=sys.stderr)


def verify_backup(path: Path, passphrase: str | None = None, *, encrypted: bool | None = None) -> int:
    """Read a backup back completely: every zip member's CRC, and for ``.zip.enc`` the decryption and its
    authentication tag first. Returns the member count; raises on any damage or a wrong passphrase. An
    encrypted backup is decrypted into the system temp folder (never beside the backup, which may be a synced
    folder) and that plaintext copy is deleted before returning."""
    path = Path(path)
    if encrypted is None:
        encrypted = path.name.endswith(".zip.enc")
    if encrypted:
        if passphrase is None:
            raise ValueError("an encrypted backup needs its passphrase to be verified")
        with tempfile.TemporaryDirectory(prefix="rp_backup_verify_") as tmp:
            plain = Path(tmp) / "verify.zip"
            decrypt_file(path, plain, passphrase)
            return verify_backup(plain)
    with zipfile.ZipFile(path) as zf:
        bad = zf.testzip()
        if bad is not None:
            raise zipfile.BadZipFile(f"member {bad} is damaged")
        return len(zf.namelist())


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Back up the project (data only with --include-data, then encrypted).")
    ap.add_argument("--include-data", action="store_true",
                    help="also archive plan and financial data; the archive is then encrypted")
    ap.add_argument("--passphrase-file", type=Path, help="file whose first line is the passphrase (default: ask)")
    ap.add_argument("--passphrase-stdin", action="store_true",
                    help="read the passphrase from the first line of standard input (scheduled runs)")
    ap.add_argument("--also", type=Path, action="append", default=[], metavar="PATH",
                    help="with --include-data: also archive this file or folder (under also/<name>); repeatable")
    ap.add_argument("--fail-on-unreadable", action="store_true",
                    help="exit 3 when any file could not be read (the archive is kept)")
    ap.add_argument("--decrypt", nargs=2, metavar=("ENCRYPTED", "OUT_ZIP"), type=Path,
                    help="decrypt an encrypted backup to a zip and exit")
    ap.add_argument("--verify", type=Path, metavar="BACKUP",
                    help="read a backup back completely (decrypt with --passphrase-file for .zip.enc) and exit")
    ap.add_argument("--source", type=Path, default=None,
                    help="folder to back up (default: this project); a restore drill points it at a copy")
    ap.add_argument("--dest", type=Path, default=None,
                    help="backup folder (default: RP_BACKUP_DIR, then the OneDrive folder, then the home fallback)")
    args = ap.parse_args(argv)
    if args.also and not args.include_data:
        print("--also needs --include-data: it adds household data, which is only ever archived encrypted.",
              file=sys.stderr)
        return 2
    if args.verify:
        try:
            pw = None
            if args.verify.name.endswith(".zip.enc"):
                pw = (read_passphrase(args.passphrase_file, stdin=args.passphrase_stdin)
                      if args.passphrase_file or args.passphrase_stdin else getpass.getpass("Backup passphrase: "))
            members = verify_backup(args.verify, pw)
        except Exception as exc:  # noqa: BLE001
            print(f"Verify FAILED: {type(exc).__name__}: {exc}", file=sys.stderr)
            return 1
        print(f"Verified {args.verify}: {members} files, every one intact")
        return 0
    if args.decrypt:
        try:
            decrypt_file(args.decrypt[0], args.decrypt[1],
                         read_passphrase(args.passphrase_file, stdin=args.passphrase_stdin)
                         if args.passphrase_file or args.passphrase_stdin else getpass.getpass("Backup passphrase: "))
        except Exception as exc:  # noqa: BLE001
            print(f"Decrypt FAILED: {type(exc).__name__}: {exc}", file=sys.stderr)
            return 1
        print(f"Decrypted to {args.decrypt[1]}")
        return 0
    passphrase = None
    if args.include_data:
        if args.passphrase_file is None and not args.passphrase_stdin and not sys.stdin.isatty():
            print("--include-data needs --passphrase-file or --passphrase-stdin when there is no terminal: a data "
                  "backup is never written in the clear.", file=sys.stderr)
            return 2
        try:
            passphrase = read_passphrase(args.passphrase_file, stdin=args.passphrase_stdin)
        except (OSError, ValueError) as exc:
            print(f"Refused: {exc}", file=sys.stderr)
            return 2

    source = Path(args.source).resolve() if args.source else PROJECT_ROOT
    if not source.is_dir():
        print(f"--source is not a folder: {source}", file=sys.stderr)
        return 2
    also = [Path(a).resolve() for a in args.also]
    missing = [str(a) for a in also if not a.exists()]
    if missing:
        print(f"--also path not found: {', '.join(missing)}", file=sys.stderr)
        return 2
    backup_dir = resolve_backup_dir(args.dest)
    backup_dir.mkdir(parents=True, exist_ok=True)

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    suffix = ".zip.enc" if passphrase else ".zip"
    final_path = backup_dir / f"{BACKUP_PREFIX}{stamp}{suffix}"
    tmp_path = final_path.with_name(final_path.name + ".tmp")

    print(f"Backing up {source}" + ("" if args.include_data else " (code and tooling only; no household data)"))
    print(f"        -> {final_path}")

    count = 0
    total = 0
    skipped = 0
    try:
        if passphrase:
            sink, raw = open_encrypted_sink(tmp_path, passphrase)
            target = sink
        else:
            raw, sink, target = None, None, tmp_path
        try:
            with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
                for fpath, arc in _archive_entries(source, also, include_data=args.include_data):
                    # never include a backup-in-progress if root ever overlapped
                    if fpath == tmp_path:
                        continue
                    try:
                        if args.include_data and _is_sqlite(fpath):
                            image = sqlite_snapshot(fpath)
                            zf.writestr(zipfile.ZipInfo.from_file(fpath, arc), image, zipfile.ZIP_DEFLATED)
                            total += len(image)
                        else:
                            zf.write(fpath, arc)
                            total += fpath.stat().st_size
                        count += 1
                    except (OSError, sqlite3.Error) as exc:  # noqa: BLE001
                        skipped += 1
                        print(f"  skipped (locked?): {fpath.name}: {exc}", file=sys.stderr)
            if sink is not None:
                sink.finish()
        finally:
            if raw is not None:
                raw.close()
        verify_backup(tmp_path, passphrase, encrypted=bool(passphrase))  # accepted only once it reads back
        tmp_path.replace(final_path)
    except BaseException as exc:  # noqa: BLE001 - Ctrl-C too: never leave a partial archive behind
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)
        if not isinstance(exc, Exception):
            raise
        print(f"Backup FAILED: {exc}", file=sys.stderr)
        return 1
    if skipped:
        print(f"WARNING: {skipped} file(s) could not be read and are NOT in this backup (see above).",
              file=sys.stderr)

    size_mb = final_path.stat().st_size / (1024 * 1024)
    print(
        f"Backup complete: {count} files, {total / (1024*1024):.1f} MB source "
        f"-> {size_mb:.1f} MB {'encrypted ' if passphrase else ''}archive"
    )
    prune_old(backup_dir)
    if skipped and args.fail_on_unreadable:
        print(f"FAILED (--fail-on-unreadable): {skipped} file(s) missing from {final_path.name}.", file=sys.stderr)
        return 3
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
