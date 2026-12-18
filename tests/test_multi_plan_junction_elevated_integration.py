"""Multiple plans per user: directory junctions under a dedicated worker account. ELEVATED and machine-changing:
skipped unless ``RETIREMENT_ELEVATED_TESTS=1`` in an elevated shell, and run only with the owner's approval.

Owner check 2 of the multiple-plans design (``documentation/archive/multi-user/multi-user-multiple-plans-design.md``,
section 10). Run it with ``tools/multi_plan_checks/check2_junctions_worker_account.ps1``, which runs this module as
SYSTEM from an installed copy, the way the gateway service runs.

A worker account has Modify on its own folder, and a directory junction needs no privilege, so a compromised worker
can point a folder of its workspace at another user's folder. The same-account tests show the code refuses such links;
this module shows what really happens with real worker accounts and real Windows ACLs:

* the worker account can plant the junction, but cannot read or list the other user's folder through it;
* the gateway's backup (which runs with far more access than any worker) skips a plan registered through it;
* deleting the user that planted it removes the link, never the other user's files behind it.

Uses the throwaway ``C:\\rpwtest_<hex>`` box and ``rpwtest_<n>`` accounts of the worker-account suite, and removes
them afterwards (checked there). The other user's files are compared byte for byte before and after every test.
"""
from __future__ import annotations

import hashlib
import os
import secrets
import sqlite3
import time
from pathlib import Path

import pytest

from src.gateway import backup_crypto as bc
from src.gateway import backup_store as bs
from src.gateway import fsguard
from src.gateway.build_queue import BuildQueue
from src.gateway.launchers import PerAccountLauncher
from src.gateway.supervisor import Supervisor, SupervisorConfig
from src.stores.app_store import AppStore
from test_worker_accounts_elevated_integration import ROOT, _run_as, _ws, box  # noqa: F401 - box is the module fixture

pytestmark = [pytest.mark.elevated, pytest.mark.integration]

VICTIM = 921
CMD = r"C:\Windows\System32\cmd.exe"

# Run as the worker account. Plants ``link`` -> ``target`` with ``mklink /J`` (what a compromised worker would use: it
# does not need to open the target, unlike _winapi.CreateJunction), then tries to read ``probe`` and list the folder
# through the link. ``lexists``, not ``isdir``: isdir follows the link, and the worker may not open its target.
# The result file is always written.
_PLANT = chr(10).join([
    "import os, subprocess, sys",
    "cmd, link, target, probe, result = sys.argv[1:6]",
    "out = []",
    "os.makedirs(os.path.dirname(link), exist_ok=True)",
    "rc = subprocess.run([cmd, '/c', 'mklink', '/J', link, target], capture_output=True, text=True)",
    "out.append('CREATED' if rc.returncode == 0 and os.path.lexists(link) else "
    "'NOT CREATED ' + (rc.stdout + rc.stderr).strip().replace(chr(10), ' '))",
    "for action in ('read', 'list'):",
    "    try:",
    "        if action == 'read':",
    "            open(os.path.join(link, probe), 'rb').read(16)",
    "        else:",
    "            os.listdir(link)",
    "        out.append('ALLOWED')",
    "    except PermissionError:",
    "        out.append('DENIED')",
    "    except OSError as exc:",
    "        out.append('ERROR ' + repr(exc))",
    "open(result, 'w', encoding='utf-8').write(chr(10).join(out))",
])


def _db(path: Path, value: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(path))
    try:
        con.execute("CREATE TABLE IF NOT EXISTS t (v TEXT)")
        con.execute("INSERT INTO t VALUES (?)", (value,))
        con.commit()
    finally:
        con.close()


def _tree_hash(root: Path) -> str:
    h = hashlib.sha256()
    for p in sorted(root.rglob("*")):
        if p.is_file():
            h.update(str(p.relative_to(root)).encode())
            h.update(p.read_bytes())
    return h.hexdigest()


@pytest.fixture(scope="module")
def victim(box):
    """The other user: a worker account with a plan holding a sentinel nobody else may see."""
    box["mgr"].ensure(VICTIM, _ws(box, VICTIM))
    sentinel = "victim-sentinel-" + secrets.token_hex(6)
    _db(_ws(box, VICTIM) / "plan.rpx", sentinel)
    _db(_ws(box, VICTIM) / "plans" / ("e" * 32 + ".rpx"), sentinel)
    return {"dir": _ws(box, VICTIM), "sentinel": sentinel, "hash": _tree_hash(_ws(box, VICTIM))}


def _plant_as_worker(box, uid: int, link: Path, target: Path) -> list[str]:
    """Plant the junction as the worker account itself; returns the probe's lines (see ``_PLANT``)."""
    result = _ws(box, uid) / "plant_result.txt"
    result.unlink(missing_ok=True)
    code = _run_as(box, uid, [box["python"], "-E", "-s", "-c", _PLANT, CMD, str(link), str(target), "plan.rpx",
                              str(result)])
    assert code == 0, f"the probe did not finish cleanly as the worker account (exit code {code})"
    lines = result.read_text(encoding="utf-8").splitlines()
    result.unlink(missing_ok=True)
    return lines


def _ensure_link(box, uid: int, link: Path, target: Path) -> None:
    """The worker plants the link; if Windows refused it that, the gateway plants it, so the gateway-side checks
    still run (and the report says which)."""
    lines = _plant_as_worker(box, uid, link, target)
    if lines[0] != "CREATED":
        print(f"NOTE: the worker account could not plant {link.name} ({lines[0]}); planted by the gateway instead")
        import _winapi  # noqa: PLC0415

        link.parent.mkdir(parents=True, exist_ok=True)
        if not os.path.lexists(link):
            _winapi.CreateJunction(str(target), str(link))
    assert fsguard.has_reparse_point(link, _ws(box, uid)), f"{link} is not a link"


def _drop_links(box, uid: int) -> None:
    ws = _ws(box, uid)
    if ws.exists():
        fsguard.remove_reparse_points(ws)


def test_the_worker_can_plant_a_junction_but_cannot_read_or_list_through_it(box, victim):
    uid = 911
    box["mgr"].ensure(uid, _ws(box, uid))
    link = _ws(box, uid) / "saved_plans" / "to_other_user"
    try:
        lines = _plant_as_worker(box, uid, link, victim["dir"])
        print(f"MEASURED: worker account {box['mgr'].account_name(uid)}: plant={lines[0]!r} read={lines[1]!r} list={lines[2]!r}")
        if lines[0] == "CREATED":
            assert lines[1:] == ["DENIED", "DENIED"], (
                f"the worker account reached the other user's folder through its junction: {lines}")
        else:  # stricter than expected: the link itself was refused, so nothing behind it is reachable
            assert all(x != "ALLOWED" for x in lines[1:]), lines
            print("NOTE: Windows refused the junction itself; record this, it is safer than the design assumed")
    finally:
        _drop_links(box, uid)
    assert _tree_hash(victim["dir"]) == victim["hash"]


def test_the_gateway_backup_skips_a_plan_registered_through_the_workers_junction(box, victim):
    """The worker swaps its whole ``plans`` folder for a junction to the other user's ``plans`` folder and registers
    the other user's plan file under a name the backup's member pattern accepts. The backup runs with the gateway's
    access, which the ACLs do not stop, so only the link check stands between the two users here."""
    uid = 912
    ws = _ws(box, uid)
    box["mgr"].ensure(uid, ws)
    stolen = "e" * 32
    try:
        _ensure_link(box, uid, ws / "plans", victim["dir"] / "plans")
        _db(ws / "plan.rpx", "own plan")
        (ws / "local_state").mkdir(parents=True, exist_ok=True)
        with AppStore.open(ws / "local_state" / "app.db") as store:
            store.register_plan(ws / "plan.rpx", "My Plan", "user", plan_id="plan")
            store.register_plan(ws / "plans" / f"{stolen}.rpx", "Stolen", "user", plan_id=stolen)
        key = bc.generate_key()
        dest = box["gw"] / f"check2-{secrets.token_hex(3)}.rpbak"
        path, report = bs.write_archive(dest, key, data_root=box["data"], user_ids=[uid], gateway_db=None,
                                        now=time.time())
        manifest = bs.verify_archive(path, key)
        print(f"MEASURED: backup members: {manifest['members']}")
        print(f"MEASURED: backup errors : {report['errors']}")
        assert f"users/{uid}/plan.rpx" in manifest["members"], "the user's own plan is missing from the backup"
        assert not any(m.startswith(f"users/{uid}/plans/") for m in manifest["members"]), "the backup followed the junction"
        assert not any(m.startswith(f"users/{VICTIM}/") for m in manifest["members"])
        assert any(f"plans/{stolen}.rpx: link inside the workspace" in e for e in report["errors"]), (
            "the skipped plan is not reported")
        path.unlink(missing_ok=True)
    finally:
        _drop_links(box, uid)
    assert _tree_hash(victim["dir"]) == victim["hash"]


def test_deleting_the_user_removes_the_link_but_never_the_other_users_files(box, victim):
    uid = 913
    ws = _ws(box, uid)
    box["mgr"].ensure(uid, ws)
    try:
        _ensure_link(box, uid, ws / "saved_plans" / "to_other_user", victim["dir"])
        _ensure_link(box, uid, ws / "plans" / "loop", ws)  # a loop back into its own folder
        cfg = SupervisorConfig(data_root=box["data"], install_dir=ROOT, python=box["python"], provision="demo")
        sup = Supervisor(cfg, PerAccountLauncher(box["mgr"]), accounts=box["mgr"], build_queue=BuildQueue(1))
        try:
            started = time.time()
            sup.user_deleted(uid)
            took = time.time() - started
        finally:
            sup.shutdown()
        print(f"MEASURED: user deletion took {took:.1f} s")
        assert not ws.exists(), "the deleted user's folder is still there"
        assert box["store"].get_worker_account(uid) is None
    finally:
        _drop_links(box, uid)
    assert (victim["dir"] / "plan.rpx").is_file(), "deleting one user removed the other user's plan"
    assert _tree_hash(victim["dir"]) == victim["hash"], "deleting one user changed the other user's files"
