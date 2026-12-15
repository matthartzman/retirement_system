"""Per-source sign-in lockout and the limits on re-checks inside a session (W2-13, W2-14)."""
from __future__ import annotations

import pytest

from src import access_core
from src.http_runtime import peer_trust
from src.identity import totp as totp_lib
from tests.test_trends_access_gate_functional import PW, Rig

A = {"X-Forwarded-For": "198.51.100.1"}
B = {"X-Forwarded-For": "203.0.113.9"}


@pytest.fixture
def rig(tmp_path):
    return Rig(tmp_path)


def _signin(rig, headers, password=PW, username="ann"):
    return rig.call(rig.remote, "POST", "/api/signin", {"username": username, "password": password}, headers=headers)


def _token(resp):
    cookie = resp.headers.get("Set-Cookie", "")
    return cookie.split(";")[0].split("=", 1)[1] if cookie.startswith("trends_session=") else None


# ---- W2-13 ----
def test_failures_from_one_source_do_not_lock_another_sources_sign_in(rig):
    rig.add()
    for _ in range(access_core.MAX_FAILED_BEFORE_LOCK):
        assert _signin(rig, A, "wrong password").status_code == 401
    assert _signin(rig, A).status_code == 401                 # A is locked out, even with the right password
    ok = _signin(rig, B)                                      # a different source still gets in
    assert ok.status_code == 200 and ok.get_json()["success"] is True


def test_a_stranger_cannot_lock_out_a_known_good_source_by_spraying(rig):
    rig.add()
    assert _signin(rig, B).status_code == 200                 # B completes a sign-in: known good
    for i in range(access_core.MAX_FAILED_ACCOUNT):
        _signin(rig, {"X-Forwarded-For": f"192.0.2.{i % 250 + 1}"}, "wrong password")
        rig.now[0] += 1
    assert rig.store.list_users(now=rig.now[0])[0]["locked"] is True
    assert _signin(rig, B).status_code == 200                 # the account lock does not stop a known-good source
    assert _signin(rig, {"X-Forwarded-For": "192.0.2.254"}).status_code == 401  # a never-seen source is refused


def test_the_sign_in_delay_is_per_source(rig):
    rig.add()
    for _ in range(40):
        rig.store.verify_login("nobody", "x", rig.now[0], source="198.51.100.1")  # unknown name: only the throttle counts
    assert rig.store.global_delay(rig.now[0], "198.51.100.1") > 0
    assert rig.store.global_delay(rig.now[0], "203.0.113.9") == 0
    assert _signin(rig, A).status_code == 429
    assert _signin(rig, B).status_code == 200


def test_a_surge_from_many_sources_is_audited_once_and_refuses_no_one(rig):
    rig.add()
    for i in range(300):
        rig.store.verify_login("nobody", "x", rig.now[0], source=f"192.0.2.{i % 250}-{i}")
    resp = _signin(rig, B)
    assert resp.status_code == 200
    _signin(rig, B)
    assert len([e for e in rig.store.read_events() if e["event"] == "sign-in surge"]) == 1


def test_a_forwarded_address_from_a_non_tailscale_peer_cannot_pick_the_lockout_source(rig):
    rig.add()
    peer_trust.set_verdict(False)  # the listener's peer check said: not Tailscale
    try:
        for fake in range(access_core.MAX_FAILED_BEFORE_LOCK):
            _signin(rig, {"X-Forwarded-For": f"192.0.2.{fake + 1}"}, "wrong password")
        # all five failures landed on one source, whatever address the caller wrote
        assert _signin(rig, {"X-Forwarded-For": "192.0.2.77"}).status_code == 401
    finally:
        peer_trust.set_verdict(None)
    assert _signin(rig, B).status_code == 200


# ---- W2-14 ----
def _enrol(rig, token):
    rig.call(rig.remote, "POST", "/api/totp/begin", cookie=token, headers=A)
    secret = rig.store._pending[rig.store.get_user_by_username("ann")["id"]]["secret"]
    done = rig.call(rig.remote, "POST", "/api/totp/confirm", {"code": totp_lib.totp_at(secret, rig.now[0])}, cookie=token, headers=A)
    assert done.status_code == 200
    return secret


@pytest.mark.parametrize("path,extra", [("/api/change-password", {"new": "a brand new passphrase 77"}),
                                        ("/api/passkey/register/options", {}),
                                        ("/api/totp/recovery-codes", {"code": "000000"})])
def test_wrong_current_passwords_end_the_session_at_the_limit_and_count_toward_the_lock(rig, path, extra):
    rig.add()
    _, token = rig.signin()
    if path == "/api/totp/recovery-codes":
        _enrol(rig, token)
    from financial_trends_reporter.access_routes import MAX_REAUTH_FAILURES  # noqa: PLC0415
    last = None
    for _ in range(MAX_REAUTH_FAILURES):
        last = rig.call(rig.remote, "POST", path, {"current": "wrong password!", **extra}, cookie=token, headers=A)
    assert last.status_code == 401 and last.get_json()["signed_out"] is True
    assert rig.call(rig.remote, "GET", "/api/whoami", cookie=token, headers=A).status_code == 401  # the session is gone
    assert [e for e in rig.store.read_events() if e["event"] == "session ended"]


def test_the_limit_is_per_session_and_the_good_password_still_works_below_it(rig):
    rig.add()
    _, token = rig.signin()
    for _ in range(2):
        assert rig.call(rig.remote, "POST", "/api/change-password", {"current": "wrong password!", "new": "x"},
                        cookie=token, headers=A).status_code == 400
    ok = rig.call(rig.remote, "POST", "/api/change-password", {"current": PW, "new": "a brand new passphrase 77"},
                  cookie=token, headers=A)
    assert ok.status_code == 200


def test_current_password_failures_feed_the_accounts_lock_for_that_source(rig):
    uid = rig.add()
    _, token = rig.signin()
    from financial_trends_reporter.access_routes import MAX_REAUTH_FAILURES  # noqa: PLC0415
    for _ in range(MAX_REAUTH_FAILURES):
        rig.call(rig.remote, "POST", "/api/change-password", {"current": "wrong password!", "new": "x"}, cookie=token, headers=A)
    assert rig.store.is_locked(uid, rig.now[0], "198.51.100.1") is False  # four of five: not yet
    _, token2 = rig.signin()
    rig.call(rig.remote, "POST", "/api/change-password", {"current": "wrong password!", "new": "x"}, cookie=token2, headers=A)
    assert rig.store.is_locked(uid, rig.now[0], "198.51.100.1") is True
    assert rig.store.is_locked(uid, rig.now[0], "203.0.113.9") is False


def test_passkey_set_up_needs_a_fresh_authenticator_code_when_one_is_enrolled(rig):
    rig.add()
    _, token = rig.signin()
    secret = _enrol(rig, token)
    refused = rig.call(rig.remote, "POST", "/api/passkey/register/options", {"current": PW}, cookie=token, headers=A)
    assert refused.status_code == 400 and refused.get_json()["needs_code"] is True and "options" not in refused.get_json()
    rig.now[0] += 60  # the enrolment code's step is spent; a later step is fresh
    ok = rig.call(rig.remote, "POST", "/api/passkey/register/options",
                  {"current": PW, "code": totp_lib.totp_at(secret, rig.now[0])}, cookie=token, headers=A)
    assert ok.status_code == 200 and "options" in ok.get_json()
    replay = rig.call(rig.remote, "POST", "/api/passkey/register/options",
                      {"current": PW, "code": totp_lib.totp_at(secret, rig.now[0])}, cookie=token, headers=A)
    assert replay.status_code == 400  # the same code cannot be used twice


def test_a_self_service_password_change_removes_passkeys(rig):
    uid = rig.add()
    _, token = rig.signin()
    rig.store.add_passkey(uid, b"cred-1", b"pub", 0, "pc.tail1234.ts.net", "Pixel", now=rig.now[0])
    assert rig.store.list_passkeys(uid)
    resp = rig.call(rig.remote, "POST", "/api/change-password", {"current": PW, "new": "a brand new passphrase 77"},
                    cookie=token, headers=A)
    assert resp.status_code == 200
    assert rig.store.list_passkeys(uid) == []
    assert [e for e in rig.store.read_events() if e["event"] == "passkeys removed"]


def test_password_rechecks_share_a_small_pool_of_hash_slots(rig):
    uid = rig.add()
    import threading  # noqa: PLC0415

    active, peak, lock = [0], [0], threading.Lock()
    real = access_core.password_matches

    def counting(*a, **k):
        with lock:
            active[0] += 1
            peak[0] = max(peak[0], active[0])
        try:
            import time  # noqa: PLC0415

            time.sleep(0.05)
            return real(*a, **k)
        finally:
            with lock:
                active[0] -= 1

    access_core.password_matches = counting
    try:
        threads = [threading.Thread(target=rig.store.check_current_password, args=(uid, "x")) for _ in range(12)]
        [t.start() for t in threads]
        [t.join() for t in threads]
    finally:
        access_core.password_matches = real
    from src.identity.store import HASH_SLOTS  # noqa: PLC0415

    assert 1 <= peak[0] <= HASH_SLOTS
