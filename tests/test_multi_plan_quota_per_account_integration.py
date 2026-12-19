"""Multiple plans per user: the per-user disk quota with real per-account workers behind a real gateway. ELEVATED:
skipped unless ``RETIREMENT_ELEVATED_TESTS=1`` in an elevated shell, and then it requires the per-account mode of the
isolation gate (``tests/isolation_per_account.py``); ``tools/multi_plan_checks/`` sets both.

Owner checks 2 and 3 of the multiple-plans design (``documentation/archive/multi-user/multi-user-multiple-plans-design.md``,
section 10) each run one test here, through ``tools/multi_plan_checks/``:

* check 3 (Job Object disk behaviour): a Job Object does not limit disk, so the quota the worker enforces is the only
  per-user disk guard. With real worker accounts the quota must arrive in the worker, see every file of the
  workspace, and refuse create, duplicate and upload once the workspace is over it.
* check 2 (junctions under a worker account): the quota walk runs as the worker account. A junction to another user's
  folder or back into the user's own folder must neither count foreign bytes nor loop.

The ballast and links are written by the test (SYSTEM, like the gateway) inside the throwaway ``C:\\rpwtest_*`` box,
and removed afterwards.
"""
from __future__ import annotations

import base64
import json
import os
import time
from pathlib import Path

import pytest

import isolation_per_account as ipa
from test_multi_user_isolation_integration import Client, launch_gateway

pytestmark = [pytest.mark.elevated, pytest.mark.integration, pytest.mark.e2e]

MIB = 1024 * 1024
QUOTA_MB = 64
CACHE_WAIT = 6.0  # the worker caches its disk walk for 5 s (src/plan_limits.py)


@pytest.fixture(scope="module")
def gateway(tmp_path_factory):
    assert ipa.per_account_requested(), (
        f"per-account only: run it through tools/multi_plan_checks/ (sets {ipa.LAUNCHER_ENV}=per-account)")
    yield from launch_gateway(tmp_path_factory.mktemp("quota"), {"alice": "user", "bob": "user", "carol": "user"},
                              extra_args=("--user-disk-quota-mb", str(QUOTA_MB)))


def _mint(gateway, name: str) -> Client:
    c = Client(gateway["ready"]["local_port"])
    token, csrf = gateway["store"].create_session(gateway["users"][name][0], "active", time.time(), "127.0.0.1")
    c.cookie, c.csrf = f"__Host-rp_session={token}", csrf
    return c


def _ws(gateway, name: str) -> Path:
    return gateway["data_root"] / "users" / str(gateway["users"][name][0])


def _fill(path: Path, mb: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    block = b"\0" * MIB
    with open(path, "wb") as fh:
        for _ in range(mb):
            fh.write(block)


def _bytes_not_following_links(root: Path) -> int:
    from src.gateway import fsguard  # noqa: PLC0415

    total, stack = 0, [root]
    while stack:
        with os.scandir(stack.pop()) as it:
            for entry in it:
                p = Path(entry.path)
                if fsguard._is_link(p):
                    continue
                if entry.is_dir(follow_symlinks=False):
                    stack.append(p)
                elif entry.is_file(follow_symlinks=False):
                    total += entry.stat(follow_symlinks=False).st_size
    return total


def _limits(client: Client) -> tuple[int, dict]:
    status, body = client.json("GET", "/api/plans")
    assert status == 200, body
    return status, body


def test_the_disk_quota_holds_for_a_per_account_worker_inside_its_job(gateway):
    from src.gateway import winapi  # noqa: PLC0415

    alice = _mint(gateway, "alice")
    _, body = _limits(alice)
    assert body["limits"]["disk_quota_mb"] == QUOTA_MB, "the gateway's quota did not reach the worker"
    ws = _ws(gateway, "alice")
    pid = json.loads((ws / "local_state" / "worker.port.json").read_text(encoding="utf-8"))["pid"]
    assert winapi.process_user_sid(pid) != winapi.current_user_sid(), "the worker is not running as its own account"
    before = sorted(p["plan_id"] for p in body["plans"])
    own = next(p for p in body["plans"] if p["kind"] != "demo")
    _, _h, content = alice.request("GET", "/api/plan/download")
    assert content.startswith(b"SQLite format 3")

    ballast = ws / "output" / "quota_ballast.bin"
    _fill(ballast, QUOTA_MB + 16)
    try:
        time.sleep(CACHE_WAIT)
        _, body = _limits(alice)
        used = body["limits"]["disk_used_mb"]
        print(f"MEASURED: quota {QUOTA_MB} MB; the worker counts {used} MB with {QUOTA_MB + 16} MB of ballast")
        assert used >= QUOTA_MB + 16, "the worker's walk does not see every file of its workspace"
        refused = {}
        for path, payload in (("/api/plans/create", {"name": "Over quota", "from": "blank"}),
                              ("/api/plans/duplicate", {"plan_id": own["plan_id"]}),
                              ("/api/plan/upload", {"filename": "over.rpx", "mode": "open",
                                                    "content_base64": base64.b64encode(content).decode()})):
            status, resp = alice.json("POST", path, payload)
            refused[path] = status
            assert status == 409, (path, status, resp)
        print(f"MEASURED: refused over quota: {refused}")
        _, body = _limits(alice)
        assert sorted(p["plan_id"] for p in body["plans"]) == before, "a refused request still added a plan"
    finally:
        ballast.unlink(missing_ok=True)
    time.sleep(CACHE_WAIT)
    status, resp = alice.json("POST", "/api/plans/create", {"name": "Fits again", "from": "blank"})
    assert status == 200, ("the quota did not release after the ballast was removed", status, resp)


def test_junctions_neither_inflate_nor_hang_the_workers_quota_walk(gateway):
    import _winapi  # noqa: PLC0415

    bob, carol = _mint(gateway, "bob"), _mint(gateway, "carol")
    _limits(bob)  # starts Bob's worker, which provisions his folder
    _limits(carol)
    bob_ws, carol_ws = _ws(gateway, "bob"), _ws(gateway, "carol")
    ballast = bob_ws / "output" / "victim_ballast.bin"
    _fill(ballast, QUOTA_MB)
    (carol_ws / "output").mkdir(exist_ok=True)
    links = [(carol_ws / "output" / "to_bob", bob_ws), (carol_ws / "output" / "loop", carol_ws)]
    for link, target in links:
        _winapi.CreateJunction(str(target), str(link))
    try:
        true_mb = _bytes_not_following_links(carol_ws) / MIB
        time.sleep(CACHE_WAIT)
        started = time.time()
        status, body = carol.json("GET", "/api/plans")
        took = time.time() - started
        assert status == 200, body
        used = body["limits"]["disk_used_mb"]
        print(f"MEASURED: Carol's folder holds {true_mb:.1f} MB; her worker counts {used} MB in {took:.1f} s "
              f"(links: to Bob's folder with {QUOTA_MB} MB of ballast, and back into her own folder)")
        assert took < 30, "the quota walk took too long: it is following the loop"
        assert used <= true_mb + 8, "the quota walk counted bytes behind a junction"
        status, resp = carol.json("POST", "/api/plans/create", {"name": "Still fits", "from": "blank"})
        assert status == 200, ("the junctions locked Carol out of her own quota", status, resp)
    finally:
        for link, _target in links:
            if os.path.lexists(link):
                os.rmdir(link)  # removes the junction only
        ballast.unlink(missing_ok=True)
