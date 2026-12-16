"""W4-11 (R1214-SEC-07): a failed gateway sign-in never stores a submitted username that matches no account.

People type their password into the username box; the audit log, which admins read, must not keep it.
"""

from __future__ import annotations

import json
import sqlite3

from src.gateway import store as gstore
from src.gateway.store import UNKNOWN_USERNAME, GatewayStore
from tests.gateway_rig import Rig


def test_unknown_username_is_stored_as_a_fixed_marker(tmp_path):
    rig = Rig(tmp_path)
    assert rig.browser().login("mys3cretpass", "whatever").status_code == 401
    failed = [e for e in rig.store.read_audit(50) if e["event"] == "login failed"]
    assert failed and failed[0]["actor_username"] == UNKNOWN_USERNAME
    assert "mys3cret" not in json.dumps(rig.store.read_audit(50))


def test_known_username_is_still_recorded(tmp_path):
    rig = Rig(tmp_path)
    rig.add_user("ann")
    assert rig.browser().login("ann", "wrong password here").status_code == 401
    failed = [e for e in rig.store.read_audit(50) if e["event"] == "login failed"]
    assert failed and failed[0]["actor_username"] == "ann"


def test_opening_the_store_purges_unknown_usernames_logged_before_w4_11(tmp_path):
    rig = Rig(tmp_path)
    rig.add_user("ann")
    path = tmp_path / "gateway.db"
    with sqlite3.connect(path) as conn:
        for name, event in (("ann", "login failed"), ("mys3cretpass", "login failed"), ("typo", "account locked"),
                            ("someone", "logout")):
            conn.execute("INSERT INTO audit_log(at, actor_user_id, actor_username, event) VALUES (1, NULL, ?, ?)",
                         (name, event))
    rows = {(e["event"], e["actor_username"]) for e in GatewayStore(path, scrypt_n=2**4).read_audit(50)}
    assert ("login failed", "ann") in rows and ("logout", "someone") in rows
    assert ("login failed", UNKNOWN_USERNAME) in rows and ("account locked", UNKNOWN_USERNAME) in rows
    assert not {n for _, n in rows} & {"mys3cretpass", "typo"}
    assert gstore.USERNAME_RE.match(UNKNOWN_USERNAME) is None  # the marker can never be a real username
