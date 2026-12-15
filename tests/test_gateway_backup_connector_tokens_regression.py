"""What a gateway backup holds of a member's connector credentials (R1214-SEC-13, W2-18).

The owner has not yet chosen between stripping the sealed token rows from the backed-up ``app.db`` and keeping them
with the behaviour documented (SECURITY_MODEL.md, "credential exclusion from backups"). Until then this test pins
today's behaviour so the documentation cannot drift from the code: the whole ``app.db`` is archived, including the
rows below. When the owner chooses to strip them, flip the assertion (and keep the live rows on restore).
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


def test_gateway_backup_carries_the_members_sealed_connector_rows_until_the_owner_decides(tmp_path):
    data = tmp_path / "data"
    app_db = data / "users" / "1" / "local_state" / "app.db"
    app_db.parent.mkdir(parents=True)
    con = sqlite3.connect(app_db)
    con.execute("CREATE TABLE settings (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
    con.executemany("INSERT INTO settings VALUES (?, ?)", list(SECRET_ROWS.items()))
    con.commit()
    con.close()
    master = bc.generate_key()
    archive, _ = bs.write_archive(tmp_path / "x.rpbak", master, data_root=data, user_ids=[1], gateway_db=None, now=1_800_000_000.0)

    image = tmp_path / "restored.db"
    image.write_bytes(_member(archive, master, "users/1/app.db"))
    back = sqlite3.connect(image)
    try:
        rows = dict(back.execute("SELECT key, value FROM settings").fetchall())
    finally:
        back.close()
    assert rows == SECRET_ROWS
