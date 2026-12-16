"""Gateway backups leave a member's connector credentials out, and a restore keeps the live ones (R1214-SEC-13, W2-18).

Owner decision 2026-12-16: strip the sealed secret store and the Monarch token rows from each archived ``app.db``
(their bytes overwritten, not just freed), and on restore keep the live workspace's rows instead of the archive's,
so an older archive can neither carry a token off the host nor bring back one disconnected since.
"""
from __future__ import annotations

import sqlite3
from pathlib import Path

from src.gateway import backup_crypto as bc
from src.gateway import backup_store as bs

SECRET_ROWS = {
    "secrets.machine": '{"monarch.refresh_token": "c2VhbGVkLWJsb2I="}',
    "secrets.names": '["monarch.refresh_token"]',
    "monarch.connector_meta": '{"client": "x"}',
}
KEPT = {"ui.theme": "dark"}


def _member(archive: Path, master: bytes, name: str) -> bytes:
    fh, reader, tar = bs._open_tar(archive, master)
    try:
        for member in tar:
            if member.name == name:
                return tar.extractfile(member).read()
        raise AssertionError(f"{name} is not in the archive")
    finally:
        tar.close()
        fh.close()


def _app_db(data: Path, rows: dict[str, str], wal: bool = False) -> Path:
    app_db = data / "users" / "1" / "local_state" / "app.db"
    app_db.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(app_db)
    if wal:
        con.execute("PRAGMA journal_mode = WAL")
    con.execute("CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
    con.execute("DELETE FROM settings")
    con.executemany("INSERT INTO settings VALUES (?, ?)", list(rows.items()))
    con.commit()
    con.close()
    return app_db


def _settings(path: Path) -> dict[str, str]:
    con = sqlite3.connect(path)
    try:
        return dict(con.execute("SELECT key, value FROM settings").fetchall())
    finally:
        con.close()


def test_archived_app_db_holds_no_connector_rows_or_their_bytes(tmp_path):
    data = tmp_path / "data"
    _app_db(data, {**SECRET_ROWS, **KEPT}, wal=True)
    master = bc.generate_key()
    archive, report = bs.write_archive(tmp_path / "x.rpbak", master, data_root=data, user_ids=[1], gateway_db=None,
                                       now=1_800_000_000.0)
    assert report["errors"] == []
    raw = _member(archive, master, "users/1/app.db")
    for value in SECRET_ROWS.values():
        assert value.encode() not in raw
    assert b"c2VhbGVkLWJsb2I" not in raw
    image = tmp_path / "archived.db"
    image.write_bytes(raw)
    assert _settings(image) == KEPT


def test_restore_keeps_the_live_connector_rows_not_the_archives(tmp_path):
    data = tmp_path / "data"
    master = bc.generate_key()
    _app_db(data, {**KEPT})
    archive, _ = bs.write_archive(tmp_path / "x.rpbak", master, data_root=data, user_ids=[1], gateway_db=None,
                                  now=1_800_000_000.0)
    live_rows = {"secrets.machine": '{"monarch.refresh_token": "bmV3ZXI="}', "secrets.names": '["monarch.refresh_token"]'}
    app_db = _app_db(data, {"ui.theme": "light", **live_rows})
    bs.restore_user(archive, master, data_root=data, user_id=1, stamp="t1")
    assert _settings(app_db) == {**KEPT, **live_rows}
    assert not (app_db.parent / "app.db-wal").exists()


def test_restore_of_an_older_archive_does_not_bring_back_a_disconnected_token(tmp_path):
    data = tmp_path / "data"
    master = bc.generate_key()
    _app_db(data, {**SECRET_ROWS, **KEPT})
    image = bs.sqlite_bytes(data / "users" / "1" / "local_state" / "app.db")
    old = tmp_path / "old.rpbak"  # an archive written before W2-18: the whole app.db, tokens included
    original = bs.strip_secret_rows
    try:
        bs.strip_secret_rows = lambda b: b
        bs.write_archive(old, master, data_root=data, user_ids=[1], gateway_db=None, now=1_800_000_000.0)
    finally:
        bs.strip_secret_rows = original
    assert b"c2VhbGVkLWJsb2I" in _member(old, master, "users/1/app.db") and image
    app_db = _app_db(data, {**KEPT})  # the member disconnected Monarch since
    bs.restore_user(old, master, data_root=data, user_id=1, stamp="t1")
    assert _settings(app_db) == KEPT


def test_strip_leaves_an_image_without_settings_or_secrets_unchanged(tmp_path):
    con = sqlite3.connect(":memory:")
    con.execute("CREATE TABLE plan_registry (path TEXT, kind TEXT)")
    plain = con.serialize()
    con.close()
    assert bs.strip_secret_rows(plain) == plain
