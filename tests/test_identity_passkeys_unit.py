"""Passkey rows in the shared identity store."""
from __future__ import annotations

import sqlite3

import pytest

from src.identity import IdentityStore

PW = "correct horse"


@pytest.fixture
def store(tmp_path):
    return IdentityStore(tmp_path / "identity.db", scrypt_n=2**4)


@pytest.fixture
def ann(store):
    return store.add_user("Ann", "ann", PW, must_change=False)


def _add(store, uid, cred=b"cred-1", label="Pixel", now=100.0):
    return store.add_passkey(uid, cred, b"public", 0, "pc.tail1234.ts.net", label, now=now)


def test_add_list_find_use_remove(store, ann):
    pid = _add(store, ann)
    assert store.passkey_ids(ann) == [b"cred-1"]
    assert store.list_passkeys(ann) == [{"id": pid, "label": "Pixel", "created_at": 100.0, "last_used_at": None, "last_source": ""}]
    found = store.find_passkey(b"cred-1")
    assert (found["id"], found["user_id"], found["public_key"], found["rp_id"]) == (pid, ann, b"public", "pc.tail1234.ts.net")
    store.use_passkey(pid, 7, "203.0.113.9", now=200.0)
    row = store.list_passkeys(ann)[0]
    assert (row["last_used_at"], row["last_source"]) == (200.0, "203.0.113.9")
    assert store.find_passkey(b"cred-1")["sign_count"] == 7
    assert store.remove_passkey(ann, pid) is True
    assert store.list_passkeys(ann) == [] and store.find_passkey(b"cred-1") is None


def test_duplicate_credential_is_refused(store, ann):
    _add(store, ann)
    with pytest.raises(ValueError, match="this phone is already set up"):
        _add(store, ann)
    assert len(store.list_passkeys(ann)) == 1


def test_label_is_trimmed_cut_and_defaulted(store, ann):
    _add(store, ann, b"a", "  ")
    _add(store, ann, b"b", "x" * 100)
    assert [p["label"] for p in store.list_passkeys(ann)] == ["Phone", "x" * 40]


def test_another_persons_passkey_cannot_be_removed(store, ann):
    pid = _add(store, ann)
    bob = store.add_user("Bob", "bob", PW, must_change=False)
    assert store.remove_passkey(bob, pid) is False
    assert len(store.list_passkeys(ann)) == 1


def test_admin_password_reset_removes_passkeys(store, ann):
    _add(store, ann)
    store.set_password(ann, "another horse battery", must_change=False)
    assert len(store.list_passkeys(ann)) == 1
    store.set_password(ann, "temporary horse battery", must_change=True)
    assert store.list_passkeys(ann) == []


def test_reset_totp_and_delete_user_remove_passkeys(store, ann):
    _add(store, ann)
    store.reset_totp(ann)
    assert store.list_passkeys(ann) == []
    _add(store, ann)
    store.delete_user(ann)
    assert store.find_passkey(b"cred-1") is None


def test_existing_database_gains_the_table(store, ann):
    with sqlite3.connect(store.path) as conn:
        conn.execute("DROP TABLE passkeys")
    reopened = IdentityStore(store.path, scrypt_n=2**4)
    assert _add(reopened, ann)
