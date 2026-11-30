"""Restore drill: back up a plan with each real backup tool, restore it to a fresh place, prove it is the same plan.

Everything is built from the committed FICTIONAL fixture (tests/fixtures/csv_exchange/sample_plan_frozen/) inside
pytest's tmp_path. No real workspace, plan file, OneDrive folder, key or passphrase is read or written: every tool
is pointed at temp paths through its own override (``--source`` / ``--dest`` for the project backup, ``base_dir``
and ``db_path`` for the desktop auto-backup, ``data_root`` / ``dest`` for the gateway store), and the first test
proves the override is real before any data run.

Tools drilled (see OPERATIONS_RUNBOOK.md, "Backup and restore drill"):
  1. Desktop plan auto-backup        src/local_backup_scheduler.run_backup (SQLite backup API, sha256 in manifest)
  2. Project backup, data included   tools/backup_to_onedrive.py --include-data (.zip.enc, scrypt + AES-256-GCM)
  3. Gateway encrypted data backup   src/gateway/backup_store write_archive / verify_archive / restore_user (.rpbak)

A restored plan must open, hold the same rows in every table (count and content hash) and give the golden-master
figures the frozen pins hold. Failure paths: a corrupt file, a wrong key or passphrase, a truncated (interrupted)
file and a backup interrupted while it is written; each must be refused and leave nothing half-written.
"""
from __future__ import annotations

import hashlib
import shutil
import sqlite3
import sys
import time
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tests.plan_fixture import make_plan  # noqa: E402
from tools import backup_to_onedrive as bk  # noqa: E402

PASSPHRASE = "drill passphrase, fictional only"  # pii-scan: ok


# --------------------------------------------------------------------------- helpers

def plan_fingerprint(plan: Path) -> tuple[dict[str, int], str]:
    """(row count per table, sha256 over every row of every table in a stable order) of a plan file."""
    con = sqlite3.connect(f"file:{plan.as_posix()}?mode=ro", uri=True)
    try:
        tables = [r[0] for r in con.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]
        counts, digest = {}, hashlib.sha256()
        for t in tables:
            rows = sorted(repr(r) for r in con.execute(f'SELECT * FROM "{t}"'))
            counts[t] = len(rows)
            digest.update(f"{t}\n".encode())
            for r in rows:
                digest.update(r.encode("utf-8") + b"\n")
        return counts, digest.hexdigest()
    finally:
        con.close()


def assert_plan_opens(plan: Path) -> None:
    from src.stores import PlanStore
    with PlanStore.open(plan, create=False, readonly=True) as store:
        data = store.sectioned_data()
    assert data, f"restored plan {plan} opened but holds no plan sections"


def golden_figures(workspace: Path) -> tuple[float, float]:
    """The golden-master measurement (the frozen test's own code path) run on a restored workspace instead of a
    fresh copy of the fixture: its make_plan is swapped for a copy of the restored plan file and inputs."""
    import tests.test_frozen_sample_plan_golden_master_regression as golden
    from src.planning_engines import project
    from tests.golden_pricing import FROZEN_GOLDEN_MASTER_PRICES, frozen_holdings_prices

    def restored_plan(target, withhold=()):
        target = Path(target)
        shutil.copytree(workspace / "input", target / "input", dirs_exist_ok=True)
        shutil.copy2(workspace / "plan.rpx", target / "plan.rpx")

    original = golden.make_plan
    golden.make_plan = restored_plan
    try:
        with frozen_holdings_prices(FROZEN_GOLDEN_MASTER_PRICES):
            rows = project(golden._frozen_config())
    finally:
        golden.make_plan = original
    return round(rows[-1]["total_nw"], 2), round(sum(r["total_tax"] for r in rows), 2)


def pinned_figures() -> tuple[float, float]:
    import tests.test_frozen_sample_plan_golden_master_regression as golden
    return golden.PINNED_TERMINAL_NW, golden.PINNED_LIFETIME_TAX


def flip_byte(path: Path, at: float = 0.5) -> None:
    data = bytearray(path.read_bytes())
    i = int(len(data) * at)
    data[i] ^= 0xFF
    path.write_bytes(bytes(data))


def truncate(path: Path, keep: float = 0.6) -> None:
    data = path.read_bytes()
    path.write_bytes(data[: int(len(data) * keep)])


# --------------------------------------------------------------------------- shared fixture

@pytest.fixture(scope="module")
def drill(tmp_path_factory):
    """A fictional workspace (the frozen fixture) and its fingerprint, built once per module."""
    base = tmp_path_factory.mktemp("restore_drill")
    source = base / "workspace"
    make_plan(source)
    (source / "src").mkdir()
    (source / "src" / "core.py").write_text("pass\n", encoding="utf-8")  # a code file next to the data
    pw = base / "passphrase.txt"
    pw.write_text(PASSPHRASE + "\n", encoding="utf-8")
    return {"base": base, "source": source, "plan": source / "plan.rpx", "pw": pw,
            "fingerprint": plan_fingerprint(source / "plan.rpx")}


def _project_backup(drill, dest: Path) -> Path:
    rc = bk.main(["--include-data", "--passphrase-file", str(drill["pw"]),
                  "--source", str(drill["source"]), "--dest", str(dest)])
    assert rc == 0
    (archive,) = dest.glob(f"{bk.BACKUP_PREFIX}*.zip.enc")
    return archive


# --------------------------------------------------------------------------- the overrides are real

def test_project_backup_overrides_point_away_from_the_real_project_and_onedrive(drill, monkeypatch):
    """Run first: with --source and --dest the tool touches neither the project root nor the destinations it
    would otherwise resolve. PROJECT_ROOT, RP_BACKUP_DIR and OneDrive point at sentinels that must stay empty."""
    sentinel_root = drill["base"] / "must_not_be_read"
    sentinel_root.mkdir()
    (sentinel_root / "plan.rpx").write_text("SENTINEL", encoding="utf-8")
    for var in ("RP_BACKUP_DIR", "OneDrive", "OneDriveCommercial"):
        monkeypatch.setenv(var, str(drill["base"] / f"must_not_be_written_{var}"))
    monkeypatch.setattr(bk, "PROJECT_ROOT", sentinel_root)
    dest = drill["base"] / "override_check"
    rc = bk.main(["--source", str(drill["source"]), "--dest", str(dest)])  # code only: a plain zip
    assert rc == 0
    (zpath,) = dest.iterdir()
    with zipfile.ZipFile(zpath) as zf:
        names = zf.namelist()
    assert names == [f"{drill['source'].name}/src/core.py"]  # only the source copy; no data in a plain zip
    assert not any(drill["base"].glob("must_not_be_written_*"))


# --------------------------------------------------------------------------- 1. desktop plan auto-backup

def test_desktop_auto_backup_restores_the_same_plan(drill, tmp_path):
    from src.local_backup_scheduler import run_backup, sha256_file
    ws = tmp_path / "desktop_ws"
    shutil.copytree(drill["source"], ws)
    result = run_backup(ws, ws / "plan.rpx", trigger="drill", force=True)
    assert result["created"], result
    backup = Path(result["backup"]["path"])
    assert backup.is_relative_to(ws) and sha256_file(backup) == result["backup"]["sha256"]

    restored = tmp_path / "desktop_restored"
    restored.mkdir()
    shutil.copy2(backup, restored / "plan.rpx")
    assert_plan_opens(restored / "plan.rpx")
    assert plan_fingerprint(restored / "plan.rpx") == drill["fingerprint"]

    flip_byte(backup)  # a damaged copy no longer matches the hash its manifest recorded
    assert sha256_file(backup) != result["backup"]["sha256"]


# --------------------------------------------------------------------------- 2. project backup (encrypted data)

def test_project_backup_with_data_restores_the_same_plan_and_golden_figures(drill, tmp_path):
    archive = _project_backup(drill, tmp_path / "dest")
    raw = archive.read_bytes()
    assert raw.startswith(bk.ENC_MAGIC) and b"PK\x03\x04" not in raw  # nothing readable in the clear
    assert bk.main(["--verify", str(archive), "--passphrase-file", str(drill["pw"])]) == 0

    plain = tmp_path / "restored.zip"
    assert bk.main(["--decrypt", str(archive), str(plain), "--passphrase-file", str(drill["pw"])]) == 0
    restored_root = tmp_path / "restored"
    with zipfile.ZipFile(plain) as zf:
        assert zf.testzip() is None
        zf.extractall(restored_root)
    workspace = restored_root / drill["source"].name
    assert not any(workspace.glob("plan.rpx-*")), "WAL/SHM sidecars belong inside the snapshot, not beside it"
    assert_plan_opens(workspace / "plan.rpx")
    assert plan_fingerprint(workspace / "plan.rpx") == drill["fingerprint"]
    assert golden_figures(workspace) == pinned_figures()


@pytest.mark.parametrize("damage", ["corrupt", "truncated"])
def test_project_backup_damage_is_refused_and_writes_nothing(drill, tmp_path, damage):
    archive = _project_backup(drill, tmp_path / "dest")
    (flip_byte if damage == "corrupt" else truncate)(archive)
    out = tmp_path / "out.zip"
    assert bk.main(["--decrypt", str(archive), str(out), "--passphrase-file", str(drill["pw"])]) == 1
    assert bk.main(["--verify", str(archive), "--passphrase-file", str(drill["pw"])]) == 1
    assert not out.exists() and not list(tmp_path.glob("out.zip*"))


def test_project_backup_wrong_passphrase_is_refused(drill, tmp_path):
    archive = _project_backup(drill, tmp_path / "dest")
    wrong = tmp_path / "wrong.txt"
    wrong.write_text("another passphrase entirely\n", encoding="utf-8")
    out = tmp_path / "out.zip"
    assert bk.main(["--decrypt", str(archive), str(out), "--passphrase-file", str(wrong)]) == 1
    assert not out.exists()


@pytest.mark.parametrize("interrupt", [RuntimeError("simulated crash"), KeyboardInterrupt()])
def test_project_backup_interrupted_mid_write_leaves_no_archive(drill, tmp_path, monkeypatch, interrupt):
    calls = {"n": 0}
    real_write = zipfile.ZipFile.write

    def failing_write(self, *a, **kw):
        calls["n"] += 1
        if calls["n"] == 3:  # part-way through the file list
            raise interrupt
        return real_write(self, *a, **kw)

    monkeypatch.setattr(zipfile.ZipFile, "write", failing_write)
    dest = tmp_path / "dest"
    args = ["--include-data", "--passphrase-file", str(drill["pw"]), "--source", str(drill["source"]),
            "--dest", str(dest)]
    if isinstance(interrupt, KeyboardInterrupt):
        with pytest.raises(KeyboardInterrupt):
            bk.main(args)
    else:
        assert bk.main(args) == 1
    assert list(dest.iterdir()) == []  # neither a final archive nor a .tmp left behind


def test_code_backups_never_prune_the_data_backups(tmp_path):
    for i in range(bk.KEEP_LAST + 3):
        (tmp_path / f"{bk.BACKUP_PREFIX}2026010{i % 10}_{i:06d}.zip").write_bytes(b"x")
    (tmp_path / f"{bk.BACKUP_PREFIX}20250101_000000.zip.enc").write_bytes(b"x")  # oldest of all
    bk.prune_old(tmp_path)
    assert len(list(tmp_path.glob("*.zip"))) == bk.KEEP_LAST
    assert len(list(tmp_path.glob("*.zip.enc"))) == 1


def test_plain_backup_never_holds_plan_sidecar_files(tmp_path):
    root = tmp_path / "proj"
    (root / "src").mkdir(parents=True)
    (root / "src" / "a.py").write_text("pass\n", encoding="utf-8")
    for name in ("plan.rpx", "plan.rpx-wal", "plan.rpx-shm", "app.db-wal"):
        (root / name).write_bytes(b"household pages")
    names = {p.relative_to(root).as_posix() for p in bk.iter_files(root)}
    assert names == {"src/a.py"}


# --------------------------------------------------------------------------- 3. gateway encrypted backup

@pytest.fixture()
def gateway_set(drill, tmp_path):
    pytest.importorskip("cryptography")
    from src.gateway import backup_crypto, backup_store
    data_root = tmp_path / "data"
    shutil.copytree(drill["source"], data_root / "users" / "1")
    master = backup_crypto.generate_key()  # a throwaway key made for this test only
    archive, report = backup_store.write_archive(tmp_path / "set.rpbak", master, data_root=data_root,
                                                 user_ids=[1], gateway_db=None, now=time.time())
    assert report["errors"] == [] and "users/1/plan.rpx" in report["members"]
    return {"archive": archive, "master": master, "store": backup_store, "crypto": backup_crypto}


def test_gateway_backup_restores_the_same_plan_into_a_fresh_data_root(drill, tmp_path, gateway_set):
    gs = gateway_set
    assert gs["store"].verify_archive(gs["archive"], gs["master"])["users"] == [1]
    fresh = tmp_path / "fresh_data_root"
    result = gs["store"].restore_user(gs["archive"], gs["master"], data_root=fresh, user_id=1)
    assert result["restored"] == ["plan.rpx"]
    plan = fresh / "users" / "1" / "plan.rpx"
    assert_plan_opens(plan)
    assert plan_fingerprint(plan) == drill["fingerprint"]


@pytest.mark.parametrize("damage", ["wrong_key", "corrupt", "truncated"])
def test_gateway_backup_damage_or_wrong_key_is_refused_and_changes_nothing(drill, tmp_path, gateway_set, damage):
    gs = gateway_set
    master = gs["crypto"].generate_key() if damage == "wrong_key" else gs["master"]
    if damage == "corrupt":
        flip_byte(gs["archive"])
    elif damage == "truncated":
        truncate(gs["archive"])
    live = tmp_path / "live_root"
    shutil.copytree(drill["source"], live / "users" / "1")
    before = plan_fingerprint(live / "users" / "1" / "plan.rpx")
    with pytest.raises(gs["crypto"].BackupCryptoError):
        gs["store"].verify_archive(gs["archive"], master)
    with pytest.raises(gs["crypto"].BackupCryptoError):
        gs["store"].restore_user(gs["archive"], master, data_root=live, user_id=1)
    assert plan_fingerprint(live / "users" / "1" / "plan.rpx") == before
    assert not list((live / "users").glob(".restore-*")) and not list((live / "users" / "1").glob("*before-restore*"))


def test_gateway_interrupted_backup_leaves_no_partial_set(drill, tmp_path, monkeypatch):
    pytest.importorskip("cryptography")
    from src.gateway import backup_crypto, backup_store
    data_root = tmp_path / "data"
    shutil.copytree(drill["source"], data_root / "users" / "1")

    def boom(*_a, **_kw):
        raise KeyboardInterrupt

    monkeypatch.setattr(backup_store, "verify_archive", boom)  # dies after writing, before the set is accepted
    with pytest.raises(KeyboardInterrupt):
        backup_store.write_archive(tmp_path / "set.rpbak", backup_crypto.generate_key(), data_root=data_root,
                                   user_ids=[1], gateway_db=None, now=time.time())
    assert not list(tmp_path.glob("set.rpbak*"))
