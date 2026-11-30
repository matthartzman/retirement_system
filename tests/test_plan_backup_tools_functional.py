"""Desktop auto-backup verify / restore / encrypt (tools/plan_backups.py) and the project backup's scheduled-run
options (--passphrase-stdin, --also, --fail-on-unreadable). System review 2026-11-28, W4-09 follow-ups.

Built from the committed FICTIONAL fixture in tmp_path only; no real workspace, plan, OneDrive folder or
passphrase is touched (the same rule as tests/test_backup_restore_drill_integration.py).
"""
from __future__ import annotations

import io
import shutil
import sqlite3
import sys
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src import local_backup_scheduler as lbs  # noqa: E402
from tests.plan_fixture import make_plan  # noqa: E402
from tools import backup_to_onedrive as bk  # noqa: E402
from tools import plan_backups  # noqa: E402

PASSPHRASE = "fictional test passphrase only"  # pii-scan: ok


@pytest.fixture(scope="module")
def fixture_ws(tmp_path_factory):
    ws = tmp_path_factory.mktemp("plan_backups") / "ws"
    make_plan(ws)
    return ws


@pytest.fixture
def ws_with_backup(fixture_ws, tmp_path):
    ws = tmp_path / "ws"
    shutil.copytree(fixture_ws, ws)
    result = lbs.run_backup(ws, ws / "plan.rpx", trigger="test", force=True)
    assert result["created"], result
    return ws, Path(result["backup"]["path"])


def _flip(path: Path) -> None:
    data = bytearray(path.read_bytes())
    data[len(data) // 2] ^= 0xFF
    path.write_bytes(bytes(data))


def test_verify_passes_a_fresh_backup_and_fails_a_damaged_one(ws_with_backup, capsys):
    ws, backup = ws_with_backup
    assert plan_backups.main(["--workspace", str(ws), "verify"]) == 0
    assert lbs.verify_backups(ws)[0]["ok"]
    _flip(backup)
    assert plan_backups.main(["--workspace", str(ws), "verify"]) == 1
    report = lbs.verify_backups(ws)[0]
    assert not report["ok"] and any("SHA-256" in p for p in report["problems"])
    assert "FAILED" in capsys.readouterr().out


def test_verify_refuses_a_sqlite_file_that_is_not_a_plan(tmp_path):
    other = tmp_path / "not_a_plan.rpx"
    sqlite3.connect(other).close()
    con = sqlite3.connect(other)
    con.execute("CREATE TABLE t (x)")
    con.commit()
    con.close()
    (problem,) = lbs.verify_backup_file(other)["problems"]
    assert "not a plan database" in problem


def test_restore_writes_a_verified_copy_into_a_new_folder_only(ws_with_backup, tmp_path):
    ws, backup = ws_with_backup
    live_before = (ws / "plan.rpx").read_bytes()
    dest = tmp_path / "restore"
    assert plan_backups.main(["--workspace", str(ws), "restore", str(backup), str(dest)]) == 0
    restored = dest / "plan.rpx"
    assert lbs.sha256_file(restored) == lbs.sha256_file(backup)
    assert lbs.verify_backup_file(restored)["ok"]
    assert (ws / "plan.rpx").read_bytes() == live_before  # the live plan is never touched
    # a second restore into the same (now non-empty) folder is refused
    assert plan_backups.main(["--workspace", str(ws), "restore", str(backup), str(dest)]) == 1


def test_restore_refuses_a_damaged_backup_and_writes_nothing(ws_with_backup, tmp_path):
    ws, backup = ws_with_backup
    _flip(backup)
    dest = tmp_path / "restore"
    assert plan_backups.main(["--workspace", str(ws), "restore", str(backup), str(dest)]) == 1
    assert not dest.exists()


def test_encrypt_writes_a_verified_archive_that_decrypts_to_the_same_plan(ws_with_backup, tmp_path, monkeypatch):
    ws, backup = ws_with_backup
    out = tmp_path / "offsite"
    monkeypatch.setattr(sys, "stdin", io.StringIO(PASSPHRASE + "\n"))
    assert plan_backups.main(["--workspace", str(ws), "encrypt", str(backup), "--dest", str(out),
                              "--passphrase-stdin"]) == 0
    archive = out / f"{backup.name}.zip.enc"
    assert PASSPHRASE.encode() not in archive.read_bytes() and b"SQLite format 3" not in archive.read_bytes()
    plain = tmp_path / "plain.zip"
    bk.decrypt_file(archive, plain, PASSPHRASE)
    with zipfile.ZipFile(plain) as zf:
        assert zf.read(backup.name) == backup.read_bytes()
    assert not list(out.glob("*.tmp"))


def test_project_backup_reads_the_passphrase_from_stdin_and_archives_also_paths(fixture_ws, tmp_path, monkeypatch):
    source = tmp_path / "project"
    (source / "src").mkdir(parents=True)
    (source / "src" / "core.py").write_text("pass\n", encoding="utf-8")
    outside = tmp_path / "profile" / "my.rpx"
    outside.parent.mkdir()
    shutil.copy2(fixture_ws / "plan.rpx", outside)
    dest = tmp_path / "dest"
    monkeypatch.setattr(sys, "stdin", io.StringIO(PASSPHRASE + "\n"))
    rc = bk.main(["--include-data", "--passphrase-stdin", "--source", str(source), "--dest", str(dest),
                  "--also", str(outside), "--fail-on-unreadable"])
    assert rc == 0
    (archive,) = dest.glob("*.zip.enc")
    plain = tmp_path / "plain.zip"
    bk.decrypt_file(archive, plain, PASSPHRASE)
    with zipfile.ZipFile(plain) as zf:
        names = set(zf.namelist())
    assert "also/my.rpx" in names and "project/src/core.py" in names


def test_also_without_include_data_is_refused(tmp_path):
    extra = tmp_path / "x.rpx"
    extra.write_bytes(b"x")
    assert bk.main(["--source", str(tmp_path), "--dest", str(tmp_path / "d"), "--also", str(extra)]) == 2


def test_fail_on_unreadable_exits_3_but_keeps_the_archive(tmp_path, monkeypatch):
    source = tmp_path / "project"
    source.mkdir()
    (source / "a.py").write_text("pass\n", encoding="utf-8")
    (source / "b.py").write_text("pass\n", encoding="utf-8")
    real_write = zipfile.ZipFile.write

    def locked(self, filename, arcname=None, *a, **kw):
        if Path(filename).name == "b.py":
            raise PermissionError("locked by another process")
        return real_write(self, filename, arcname, *a, **kw)

    monkeypatch.setattr(zipfile.ZipFile, "write", locked)
    dest = tmp_path / "dest"
    assert bk.main(["--source", str(source), "--dest", str(dest)]) == 0  # default: a WARNING only
    assert bk.main(["--source", str(source), "--dest", str(dest), "--fail-on-unreadable"]) == 3
    assert len(list(dest.glob("*.zip"))) >= 1
