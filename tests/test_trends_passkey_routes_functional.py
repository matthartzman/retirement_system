"""Passkey set-up, sign-in and removal on the Financial Insight remote listener."""
from __future__ import annotations

import pytest

from financial_trends_reporter import passkeys
from financial_trends_reporter.sessions import IDLE_SECONDS
from tests.passkey_authenticator import Authenticator
from tests.test_trends_access_gate_functional import PW, Rig

RP = "pc.tail1234.ts.net"
REFUSAL = "Fingerprint sign-in did not work. Use your password."


@pytest.fixture
def rig(tmp_path):
    return Rig(tmp_path)


def _post(rig, path, body=None, cookie=None, headers=None):
    return rig.call(rig.remote, "POST", path, body or {}, cookie=cookie, headers=headers)


def _set_up(rig, username="ann", headers=None):
    """Add a person, sign in with the password and register a software phone."""
    uid = rig.add(username)
    _, token = rig.signin(username)
    phone = Authenticator(RP)
    options = _post(rig, "/api/passkey/register/options", {"current": PW}, token, headers).get_json()["options"]
    resp = _post(rig, "/api/passkey/register", {"name": "Pixel", "credential": phone.register(options)}, token, headers)
    assert resp.status_code == 200, resp.get_data(as_text=True)
    return uid, token, phone


def _options(rig, headers=None):
    return _post(rig, "/api/passkey/signin/options", headers=headers).get_json()["options"]


def _use(rig, phone, headers=None, **kw):
    return _post(rig, "/api/passkey/signin", {"credential": phone.sign(_options(rig, headers), **kw)}, headers=headers)


def _token(resp):
    return resp.headers.get("Set-Cookie", "").split(";")[0].split("=", 1)[1]


def _events(rig, name):
    return [e for e in rig.store.read_events() if e["event"] == name]


def test_set_up_then_sign_in_with_no_password(rig):
    uid, _, phone = _set_up(rig)
    resp = _use(rig, phone)
    assert resp.status_code == 200 and resp.get_json()["success"] is True
    cookie = resp.headers["Set-Cookie"]
    assert "Secure" in cookie and "HttpOnly" in cookie and "SameSite=Strict" in cookie
    assert rig.call(rig.remote, "GET", "/api/history", cookie=_token(resp)).status_code == 200
    assert rig.store.list_passkeys(uid)[0]["last_used_at"] == rig.now[0]
    assert len(_events(rig, "passkey added")) == 1 and len(_events(rig, "signed in (passkey)")) == 1
    listed = rig.call(rig.remote, "GET", "/api/passkey", cookie=_token(resp)).get_json()
    assert listed["available"] is True and [p["label"] for p in listed["passkeys"]] == ["Pixel"]


def test_available_is_public(rig):
    assert rig.call(rig.remote, "GET", "/api/passkey/available").get_json() == {"available": True}


def test_wrong_current_password_gets_no_options(rig):
    rig.add()
    _, token = rig.signin()
    resp = _post(rig, "/api/passkey/register/options", {"current": "wrong password!"}, token)
    assert resp.status_code == 400 and "options" not in resp.get_json()


@pytest.mark.parametrize("kw", [{"must_change": True}, {"totp_required": True}])
def test_unfinished_accounts_cannot_set_up(rig, kw):
    rig.add(**kw)
    _, token = rig.signin()
    assert _post(rig, "/api/passkey/register/options", {"current": PW}, token).status_code == 409


def _removed(rig, uid):
    rig.store.remove_passkeys(uid)


def _disabled(rig, uid):
    rig.store.set_status(uid, "disabled", now=rig.now[0])


def _expired(rig, uid):
    rig.store.update_user(uid, expires_at=rig.now[0] - 1, now=rig.now[0])


def _revoked(rig, uid):
    rig.store.revoke_grant(uid, "insights")


def _must_change(rig, uid):
    rig.store._run("UPDATE users SET must_change=1 WHERE id=?", (uid,))


@pytest.mark.parametrize("cut", [_removed, _disabled, _expired, _revoked, _must_change])
def test_refusals_are_identical(rig, cut):
    uid, _, phone = _set_up(rig)
    cut(rig, uid)
    resp = _use(rig, phone)
    assert (resp.status_code, resp.get_json()) == (401, {"success": False, "error": REFUSAL})
    assert "Set-Cookie" not in resp.headers and len(_events(rig, "passkey sign-in failed")) == 1


def test_unknown_phone_replay_and_stale_challenge_are_refused(rig):
    _, _, phone = _set_up(rig)
    assert _use(rig, Authenticator(RP)).get_json() == {"success": False, "error": REFUSAL}
    credential = phone.sign(_options(rig))
    assert _post(rig, "/api/passkey/signin", {"credential": credential}).status_code == 200
    assert _post(rig, "/api/passkey/signin", {"credential": credential}).status_code == 401
    stale = phone.sign(_options(rig))
    rig.now[0] += 121
    assert _post(rig, "/api/passkey/signin", {"credential": stale}).status_code == 401
    assert _use(rig, phone).status_code == 200  # a new tap asks for a new challenge
    assert _post(rig, "/api/passkey/signin", {"credential": "junk"}).status_code == 401


def test_password_lock_does_not_block_a_passkey_and_a_bad_passkey_does_not_lock(rig):
    uid, _, phone = _set_up(rig)
    for _ in range(8):
        _use(rig, phone, uv=False)
    assert rig.signin()[0].status_code == 200  # still not locked
    for _ in range(6):
        rig.signin(password="not the password")
    rig.now[0] += 61
    assert rig.signin()[0].status_code == 401  # locked
    assert _use(rig, phone).status_code == 200


def test_host_with_port_and_capitals_still_matches(rig):
    odd = {"Host": "PC.Tail1234.ts.net:443"}
    _, _, phone = _set_up(rig, headers=odd)
    assert _use(rig, phone, headers=odd).status_code == 200
    assert _use(rig, phone).status_code == 200


def test_second_set_up_of_same_phone_is_refused(rig):
    uid, token, phone = _set_up(rig)
    options = _post(rig, "/api/passkey/register/options", {"current": PW}, token).get_json()["options"]
    assert len(options["excludeCredentials"]) == 1
    resp = _post(rig, "/api/passkey/register", {"name": "Again", "credential": phone.register(options)}, token)
    assert resp.status_code == 409 and "already set up" in resp.get_json()["error"]
    assert len(rig.store.list_passkeys(uid)) == 1


def test_a_registration_challenge_belongs_to_its_person(rig):
    _, token, _ = _set_up(rig)
    options = _post(rig, "/api/passkey/register/options", {"current": PW}, token).get_json()["options"]
    rig.add("bob")
    _, bob = rig.signin("bob")
    resp = _post(rig, "/api/passkey/register", {"credential": Authenticator(RP).register(options)}, bob)
    assert resp.status_code == 400


def test_removing_own_passkey_ends_other_sessions_only(rig):
    uid, token, phone = _set_up(rig)
    other = _token(_use(rig, phone))
    pid = rig.store.list_passkeys(uid)[0]["id"]
    assert _post(rig, "/api/passkey/remove", {"id": pid}, token).status_code == 200
    assert rig.store.list_passkeys(uid) == [] and len(_events(rig, "passkey removed")) == 1
    assert rig.call(rig.remote, "GET", "/api/history", cookie=token).status_code == 200
    assert rig.call(rig.remote, "GET", "/api/history", cookie=other).status_code == 401
    assert _post(rig, "/api/passkey/remove", {"id": pid}, token).status_code == 404


def test_idle_session_ends_and_one_touch_signs_in_again(rig):
    _, token, phone = _set_up(rig)
    rig.now[0] += IDLE_SECONDS + 1
    assert _use(rig, phone).status_code == 200


def test_options_are_rate_limited_per_source(rig):
    for _ in range(10):
        assert _post(rig, "/api/passkey/signin/options").status_code == 200
    assert _post(rig, "/api/passkey/signin/options").status_code == 429


def test_missing_library(rig, monkeypatch):
    monkeypatch.setattr(passkeys, "available", lambda: False)
    rig.add()
    resp, token = rig.signin()
    assert resp.status_code == 200
    assert rig.call(rig.remote, "GET", "/api/passkey/available").get_json() == {"available": False}
    assert _post(rig, "/api/passkey/signin/options").status_code == 503
    assert _post(rig, "/api/passkey/register/options", {"current": PW}, token).status_code == 503


def test_local_listener_cannot_set_up(rig):
    resp = rig.call(rig.local, "POST", "/api/passkey/register/options", {"current": PW})
    assert resp.status_code == 400
