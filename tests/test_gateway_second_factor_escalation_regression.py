"""W3-09 (R1214-SEC-06): repeated wrong two-factor codes after a correct password escalate the account lock, raise an
admin alert, and are reported at the next completed sign-in.

Before this, someone with a member's password could rotate source addresses and guess about 1,500 codes a day: the
account-wide lock lasted a fixed 15 minutes and nothing alerted the admin.
"""

from __future__ import annotations

import pytest

from src.gateway import health as h
from src.gateway import store as gstore
from tests.gateway_rig import Rig


@pytest.fixture()
def rig(tmp_path):
    return Rig(tmp_path)


def _bad(rig, uid):
    return "000000" if rig.code(uid) != "000000" else "111111"


def _guess_from_new_sources(rig, uid, count, first_ip=1):
    """Each guess from a fresh address, spaced out, as an attacker rotating Funnel sources would."""
    statuses = []
    for i in range(count):
        rig.advance(70)
        b = rig.browser(ip=f"198.51.{(first_ip + i) // 250}.{(first_ip + i) % 250 + 1}")
        r = b.login("ann")
        if r.status_code != 200:
            statuses.append(("login", r.status_code))
            continue
        statuses.append(("code", b.post("/api/auth/totp/verify", json={"code": _bad(rig, uid)}).status_code))
    return statuses


def test_every_tenth_wrong_code_locks_unknown_sources_for_a_doubling_time(rig):
    _, uid = rig.signed_in("ann")
    statuses = _guess_from_new_sources(rig, uid, gstore.SECOND_FACTOR_LOCK_EVERY)
    assert statuses[:-1] == [("code", 400)] * (gstore.SECOND_FACTOR_LOCK_EVERY - 1)
    assert statuses[-1] == ("code", 401)  # the tenth: locked, pending session ended
    locks = [e for e in rig.store.read_audit(100) if e["event"] == "account locked"]
    assert locks and "repeated totp failures, 15 min" in locks[0]["details"]
    assert _guess_from_new_sources(rig, uid, 1, first_ip=100) == [("login", 401)]  # a new source is refused
    rig.advance(gstore.LOCK_SECONDS)
    statuses = _guess_from_new_sources(rig, uid, gstore.SECOND_FACTOR_LOCK_EVERY, first_ip=200)
    assert statuses[-1] == ("code", 401)
    locks = [e for e in rig.store.read_audit(200) if e["event"] == "account locked"]
    assert "repeated totp failures, 30 min" in locks[0]["details"]  # the second lock is twice as long
    rig.advance(gstore.LOCK_SECONDS + 1)  # past the first lock's length, inside the second's
    assert _guess_from_new_sources(rig, uid, 1, first_ip=300) == [("login", 401)]


def test_the_members_own_recent_source_still_signs_in_and_hears_about_the_codes(rig):
    owner_browser, uid = rig.signed_in("ann", ip="203.0.113.5")
    _guess_from_new_sources(rig, uid, gstore.SECOND_FACTOR_LOCK_EVERY)
    b = rig.browser(ip="203.0.113.5")  # a source with a completed sign-in: exempt from the account-wide lock
    assert b.login("ann").status_code == 200
    r = b.post("/api/auth/totp/verify", json={"code": rig.code(uid)})
    assert r.status_code == 200 and r.get_json()["failed_code_attempts"] == gstore.SECOND_FACTOR_LOCK_EVERY
    rig.advance(31)
    again = rig.browser(ip="203.0.113.5")
    again.login("ann")
    r = again.post("/api/auth/totp/verify", json={"code": rig.code(uid)})
    assert r.status_code == 200 and "failed_code_attempts" not in r.get_json()  # told once, then counting restarts


def test_the_admin_health_report_flags_the_account(rig):
    _, uid = rig.signed_in("ann")
    _, other = rig.signed_in("bob", ip="203.0.113.6")
    assert rig.store.second_factor_alerts(rig.now[0]) == []
    _guess_from_new_sources(rig, uid, gstore.SECOND_FACTOR_ALERT_AT)
    alerts = rig.store.second_factor_alerts(rig.now[0])
    assert alerts == [{"user_id": uid, "username": "ann", "failures": gstore.SECOND_FACTOR_ALERT_AT}]
    rep = h.build_health(started_at=0.0, schema_version=7, workers_running=0, build_running=0, build_waiting=0,
                         data_root=None, backup_dir=None, second_factor_alerts=alerts, clock=lambda: rig.now[0])
    assert rep["status"] == "warning" and rep["second_factor_alerts"] == alerts
    assert any("two-factor" in w and "ann (10)" in w for w in rep["warnings"])
    rig.advance(gstore.SECOND_FACTOR_WINDOW_SECONDS + 1)
    assert rig.store.second_factor_alerts(rig.now[0]) == []  # a day later the alert clears
