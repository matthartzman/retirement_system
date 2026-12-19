"""Multiple plans per user: how a worker's Job Object behaves with disk writes. ELEVATED and machine-changing:
skipped unless ``RETIREMENT_ELEVATED_TESTS=1`` in an elevated shell, and run only with the owner's approval.

Owner check 3 of the multiple-plans design (``documentation/archive/multi-user/multi-user-multiple-plans-design.md``,
section 10). Run it with ``tools/multi_plan_checks/check3_job_object_disk.ps1``, which runs this module (and the
quota tests of ``test_multi_plan_quota_per_account_integration.py``) as SYSTEM from an installed copy.

Every worker runs as its own account inside a kill-on-close Job Object with a memory cap. A Job Object limits memory
and process count, not disk. This module pins down what that means for plan files:

* a worker can write far more to disk than its memory cap (the file cache is not charged to the job), so the job
  never stands in for the per-user disk quota, and a large plan copy or upload is not killed by the memory cap;
* closing the job in the middle of a plan-file transaction (what the gateway does on stop, delete or a crash) kills
  the worker at once, releases its file handles, and leaves the SQLite plan file consistent with only committed data.

The quota itself (enforced by the worker, not by Windows) is checked through the gateway in
``test_multi_plan_quota_per_account_integration.py``.
"""
from __future__ import annotations

import os
import sqlite3
import time
from pathlib import Path

import pytest

from src.gateway.launchers import LaunchSpec, PerAccountLauncher
from test_worker_accounts_elevated_integration import _alive, _ws, box  # noqa: F401 - box is the module fixture

pytestmark = [pytest.mark.elevated, pytest.mark.integration]

MIB = 1024 * 1024
JOB_MEMORY_MB = 128
WRITE_MB = 3 * JOB_MEMORY_MB

# Writes ``mb`` MiB in 1 MiB chunks, flushing to disk every 32 MiB; the result file is always written.
_WRITE = chr(10).join([
    "import os, sys",
    "path, mb, result = sys.argv[1], int(sys.argv[2]), sys.argv[3]",
    "try:",
    "    block = bytes([0xA5]) * 1048576",
    "    with open(path, 'wb') as fh:",
    "        for i in range(mb):",
    "            fh.write(block)",
    "            if i % 32 == 31:",
    "                fh.flush(); os.fsync(fh.fileno())",
    "        fh.flush(); os.fsync(fh.fileno())",
    "    msg = 'OK ' + str(os.path.getsize(path))",
    "except BaseException as exc:",
    "    msg = 'FAILED ' + repr(exc)",
    "open(result, 'w', encoding='utf-8').write(msg)",
])

# Opens a plan-like SQLite file in WAL mode (as the app's stores do), commits one row, then keeps one transaction
# open, inserting 1 MiB rows until it is killed. ``marker`` appears once the open transaction holds 16 MiB.
_SQLITE = chr(10).join([
    "import sqlite3, sys",
    "db, marker = sys.argv[1], sys.argv[2]",
    "con = sqlite3.connect(db, isolation_level=None)",
    "con.execute('PRAGMA journal_mode=WAL')",
    "con.execute('CREATE TABLE t (k INTEGER PRIMARY KEY, v BLOB)')",
    "con.execute(\"INSERT INTO t (v) VALUES ('committed')\")",
    "con.execute('BEGIN')",
    "blob = bytes([0x5A]) * 1048576",
    "for n in range(1, 1025):",
    "    con.execute('INSERT INTO t (v) VALUES (?)', (blob,))",
    "    if n == 16:",
    "        open(marker, 'w').write('writing')",
])


def _launch(box, uid: int, argv: list[str], memory_mb: int):
    spec = LaunchSpec(uid, argv, Path("C:\\Windows\\System32"), {}, memory_mb * MIB, 8)
    return PerAccountLauncher(box["mgr"]).launch(spec)


def _wait(proc, timeout: float):
    deadline = time.time() + timeout
    while proc.poll() is None and time.time() < deadline:
        time.sleep(0.2)
    return proc.poll()


def test_a_worker_inside_its_job_writes_well_past_its_memory_cap_to_disk(box):
    uid = 931
    ws = _ws(box, uid)
    box["mgr"].ensure(uid, ws)
    target, result = ws / "large_write.bin", ws / "large_write.txt"
    proc = _launch(box, uid, [box["python"], "-E", "-s", "-c", _WRITE, str(target), str(WRITE_MB), str(result)],
                   JOB_MEMORY_MB)
    try:
        code = _wait(proc, 600)
        peak = proc.job.peak_memory_bytes()
    finally:
        proc.kill()
    try:
        outcome = result.read_text(encoding="utf-8") if result.is_file() else "no result file"
        print(f"MEASURED: job memory cap {JOB_MEMORY_MB} MiB, wrote {WRITE_MB} MiB: {outcome}; "
              f"peak job memory {peak / MIB:.1f} MiB; exit code {code}")
        assert code == 0, f"the worker did not finish its write inside the job (exit code {code}): {outcome}"
        assert outcome == f"OK {WRITE_MB * MIB}", outcome
        assert target.stat().st_size == WRITE_MB * MIB
        assert peak < JOB_MEMORY_MB * MIB, "the file cache was charged to the job's memory"
    finally:
        target.unlink(missing_ok=True)
        result.unlink(missing_ok=True)


def test_closing_the_job_mid_transaction_kills_the_worker_and_keeps_the_plan_file_consistent(box):
    uid = 932
    ws = _ws(box, uid)
    box["mgr"].ensure(uid, ws)
    db, marker = ws / "plan.rpx", ws / "writing.txt"
    proc = _launch(box, uid, [box["python"], "-E", "-s", "-c", _SQLITE, str(db), str(marker)], 512)
    try:
        deadline = time.time() + 120
        while not marker.is_file() and proc.poll() is None and time.time() < deadline:
            time.sleep(0.1)
        assert marker.is_file(), f"the writer never got going (exit code {proc.poll()})"
        time.sleep(1.0)
        assert proc.poll() is None, "the writer stopped by itself; the job close would prove nothing"
        pid = proc.pid
        killed_at = time.time()
    finally:
        proc.kill()  # closes the job: what the gateway does on stop, delete, idle or a crash
    deadline = time.time() + 15
    while _alive(pid) and time.time() < deadline:
        time.sleep(0.1)
    gone_after = time.time() - killed_at
    print(f"MEASURED: worker gone {gone_after:.1f} s after the job closed; files left: "
          f"{sorted(p.name + ' ' + str(p.stat().st_size) for p in ws.iterdir() if p.is_file())}")
    assert not _alive(pid), "the worker outlived its job"

    con = sqlite3.connect(str(db), timeout=5)
    try:
        assert con.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        rows = con.execute("SELECT v FROM t").fetchall()
        assert rows == [("committed",)], f"expected only the committed row, found {len(rows)} rows"
        con.execute("INSERT INTO t (v) VALUES ('after')")  # no stale lock: the gateway can write at once
        con.commit()
    finally:
        con.close()
    for p in (db, ws / "plan.rpx-wal", ws / "plan.rpx-shm", marker):
        if p.exists():
            os.remove(p)  # every handle was released: nothing is left locked
    assert not db.exists()
