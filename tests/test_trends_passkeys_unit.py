"""Passkey challenges and verification (financial_trends_reporter/passkeys.py)."""
from __future__ import annotations

import json

import pytest

from financial_trends_reporter import passkeys
from tests.passkey_authenticator import Authenticator, b64, unb64

RP = "pc.tail1234.ts.net"


def _registered(count_options: bytes = b"r" * 32):
    auth = Authenticator(RP)
    options = json.loads(passkeys.registration_options(RP, 7, "ann", "Ann", count_options, []))
    cred_id, public_key, count = passkeys.verify_registration(auth.register(options), count_options, RP)
    assert cred_id == auth.credential_id and count == 0
    return auth, public_key


def _signin(auth, challenge=b"s" * 32, **kw):
    options = json.loads(passkeys.signin_options(RP, challenge))
    return auth.sign(options, **kw)


def test_available_and_rp_id():
    assert passkeys.available() is True
    assert passkeys.normalise_rp_id("PC.Tail1234.ts.net:443") == RP


def test_options_require_the_user_and_name_no_credential():
    reg = json.loads(passkeys.registration_options(RP, 7, "ann", "Ann", b"r" * 32, [b"old"]))
    assert reg["authenticatorSelection"]["userVerification"] == "required"
    assert reg["authenticatorSelection"]["residentKey"] == "required"
    assert reg["rp"] == {"id": RP, "name": "Financial Insight"}
    assert [c["id"] for c in reg["excludeCredentials"]] == [b64(b"old")]
    assert unb64(reg["challenge"]) == b"r" * 32
    get = json.loads(passkeys.signin_options(RP, b"s" * 32))
    assert get["userVerification"] == "required" and not get.get("allowCredentials")


def test_round_trip():
    auth, public_key = _registered()
    credential = _signin(auth)
    assert passkeys.challenge_of(credential) == b"s" * 32
    assert passkeys.verify_signin(credential, b"s" * 32, RP, public_key, 0) == 0


@pytest.mark.parametrize("kw", [{"origin": "https://evil.example"}, {"uv": False}])
def test_bad_sign_in_is_refused(kw):
    auth, public_key = _registered()
    with pytest.raises(passkeys.PasskeyError):
        passkeys.verify_signin(_signin(auth, **kw), b"s" * 32, RP, public_key, 0)


def test_wrong_rp_challenge_and_signature_are_refused():
    auth, public_key = _registered()
    good = _signin(auth)
    with pytest.raises(passkeys.PasskeyError):
        passkeys.verify_signin(good, b"s" * 32, "other.ts.net", public_key, 0)
    with pytest.raises(passkeys.PasskeyError):
        passkeys.verify_signin(good, b"x" * 32, RP, public_key, 0)
    _, other_key = _registered()
    with pytest.raises(passkeys.PasskeyError):
        passkeys.verify_signin(good, b"s" * 32, RP, other_key, 0)


@pytest.mark.parametrize("kw", [{"origin": "https://evil.example"}, {"uv": False}])
def test_bad_registration_is_refused(kw):
    options = json.loads(passkeys.registration_options(RP, 7, "ann", "Ann", b"r" * 32, []))
    with pytest.raises(passkeys.PasskeyError):
        passkeys.verify_registration(Authenticator(RP).register(options, **kw), b"r" * 32, RP)


@pytest.mark.parametrize("stored,got", [(0, 0), (0, 5), (5, 0), (5, 6)])
def test_counter_accepted(stored, got):
    auth, public_key = _registered()
    assert passkeys.verify_signin(_signin(auth, count=got), b"s" * 32, RP, public_key, stored) == got


@pytest.mark.parametrize("stored,got", [(5, 5), (5, 4)])
def test_counter_replay_refused(stored, got):
    auth, public_key = _registered()
    with pytest.raises(passkeys.PasskeyError):
        passkeys.verify_signin(_signin(auth, count=got), b"s" * 32, RP, public_key, stored)


@pytest.mark.parametrize("junk", [{}, {"response": 1}, {"response": {"clientDataJSON": "!!"}}, None, "x"])
def test_junk_is_a_passkey_error(junk):
    with pytest.raises(passkeys.PasskeyError):
        passkeys.challenge_of(junk)


def _challenges():
    now = [1000.0]
    return passkeys.Challenges(clock=lambda: now[0]), now


def test_challenge_is_single_use_scoped_and_expires():
    table, now = _challenges()
    c = table.issue("signin", None, "a")
    assert len(c) == 32 and table.take(c, "signin", None) is True and table.take(c, "signin", None) is False
    c = table.issue("register", 7, "a")
    assert table.take(c, "signin", None) is False
    c = table.issue("register", 7, "a")
    assert table.take(c, "register", 8) is False
    c = table.issue("signin", None, "a")
    now[0] += 121
    assert table.take(c, "signin", None) is False


def test_rate_limit_per_source_and_size_cap():
    table, now = _challenges()
    for _ in range(10):
        table.issue("signin", None, "a")
    with pytest.raises(passkeys.TooManyRequests):
        table.issue("signin", None, "a")
    now[0] += 61
    table.issue("signin", None, "a")
    table, now = _challenges()
    first = table.issue("signin", None, "src-0")
    for i in range(1, passkeys.MAX_PENDING + 1):
        table.issue("signin", None, f"src-{i}")
    assert table.take(first, "signin", None) is False


def test_a_flood_does_not_push_out_a_live_challenge():
    table, _ = _challenges()
    mine = table.issue("signin", None, "owner")
    for source in range(150):
        for _ in range(10):
            table.issue("signin", None, f"stranger-{source}")
    assert table.take(mine, "signin", None) is True


def test_callers_with_no_address_do_not_share_one_small_limit():
    table, _ = _challenges()
    for _ in range(100):
        table.issue("signin", None, "")
