"""Shared identity store: accounts, app grants, session epochs, activity and the admin audit.

Generalised from the Financial Insights ``AccessStore``. One SQLite file (``local_state/identity.db``)
holds every sign-in for every app. Passwords are scrypt-hashed and never stored or logged readably.
Schema version starts at 3 so it continues from ``access.db``'s ``user_version = 2``; version 4 adds
``users.totp_required`` (two-factor sign-in, see ``totp.py``); version 5 adds the ``passkeys`` table; version 6 adds
``login_sources`` (failure counts and locks per person and client address, W2-13).
"""
from __future__ import annotations

import hashlib
import hmac
import json
import sqlite3
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Literal

from src import access_core
from . import totp as totp_lib
from src.access_core import LOCK_SECONDS, MAX_FAILED_BEFORE_LOCK, MIN_PASSWORD_LENGTH  # noqa: F401 - public names

DB_FILENAME = "identity.db"
LEGACY_ACCESS_DB = "access.db"
SCHEMA_VERSION = 6
# W4-11: what a failed sign-in logs instead of a submitted username that matches no account (often a password typed
# into the username box). The parentheses keep it from being a username.
UNKNOWN_USERNAME = "(unknown username)"
_PURGE_UNKNOWN_USERNAMES = (
    "UPDATE activity SET details = ? WHERE person = '(not signed in)' AND details NOT IN ('', ?)"
    " AND event IN ('locked out', 'sign-in failed', 'two-factor code failed')"
    " AND lower(trim(details)) NOT IN (SELECT username FROM users)")
MAX_PASSKEY_LABEL = 40
PENDING_ENROLMENT_SECONDS = 10 * 60
MAX_ENROLMENT_ATTEMPTS = 5
THROTTLE_WINDOW_SECONDS = 10 * 60
THROTTLE_FREE_FAILURES = 20
THROTTLE_MAX_DELAY_SECONDS = 60.0
HASH_SLOTS = 3
SURGE_FAILURES = 200  # failures from all sources within the window that count as a spray (audit only, never a refusal)
MONEY_VIEWS = ("dollars", "percent", "both")
APPS = ("insights", "planner")
ROLES = ("admin", "user")
STATUSES = ("active", "disabled")

_SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    display_name TEXT NOT NULL,
    username TEXT NOT NULL UNIQUE,
    pw_hash BLOB NOT NULL,
    pw_salt BLOB NOT NULL,
    scrypt_n INTEGER NOT NULL,
    must_change INTEGER NOT NULL DEFAULT 1,
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL,
    failed_count INTEGER NOT NULL DEFAULT 0,
    locked_until REAL NOT NULL DEFAULT 0,
    last_signin_at REAL,
    role TEXT NOT NULL DEFAULT 'user',
    status TEXT NOT NULL DEFAULT 'active',
    expires_at REAL,
    session_epoch INTEGER NOT NULL DEFAULT 0,
    notes TEXT NOT NULL DEFAULT '',
    totp_required INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS app_grants (
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    app TEXT NOT NULL,
    money_view TEXT,
    views TEXT,
    granted_by TEXT NOT NULL DEFAULT '',
    granted_at REAL NOT NULL DEFAULT 0,
    PRIMARY KEY (user_id, app)
);
CREATE TABLE IF NOT EXISTS totp (
    user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    secret BLOB NOT NULL,
    enrolled_at REAL NOT NULL,
    last_used_step INTEGER NOT NULL DEFAULT 0,
    recovery_codes TEXT NOT NULL DEFAULT '[]'
);
CREATE TABLE IF NOT EXISTS activity (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    at REAL NOT NULL,
    person TEXT NOT NULL,
    listener TEXT NOT NULL,
    event TEXT NOT NULL,
    details TEXT NOT NULL DEFAULT '',
    source TEXT NOT NULL DEFAULT '',
    app TEXT NOT NULL DEFAULT 'insights'
);
CREATE TABLE IF NOT EXISTS passkeys (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    credential_id BLOB NOT NULL UNIQUE,
    public_key BLOB NOT NULL,
    sign_count INTEGER NOT NULL DEFAULT 0,
    rp_id TEXT NOT NULL,
    label TEXT NOT NULL,
    created_at REAL NOT NULL,
    last_used_at REAL,
    last_source TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS live_sessions (
    key TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    app TEXT NOT NULL,
    listener TEXT NOT NULL,
    source TEXT NOT NULL DEFAULT '',
    started_at REAL NOT NULL,
    last_seen REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS login_sources (
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    source TEXT NOT NULL,
    failed_count INTEGER NOT NULL DEFAULT 0,
    locked_until REAL NOT NULL DEFAULT 0,
    last_fail_at REAL NOT NULL DEFAULT 0,
    last_ok_at REAL NOT NULL DEFAULT 0,
    PRIMARY KEY (user_id, source)
);
CREATE TABLE IF NOT EXISTS admin_audit (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    at REAL NOT NULL,
    admin TEXT NOT NULL,
    action TEXT NOT NULL,
    target_user TEXT NOT NULL DEFAULT '',
    details TEXT NOT NULL DEFAULT ''
);
"""


@dataclass(frozen=True)
class LoginResult:
    ok: bool
    user_id: int | None
    must_change: bool
    reason: Literal["ok", "bad", "locked", "totp", "bad_code"]  # "totp": password right, a code is needed
    needs_enrolment: bool = False  # signed in, but must enroll a second factor before anything else


class LastAdminError(ValueError):
    """The change would leave no active administrator."""


def default_db_path() -> Path:
    from src import platform_runtime

    return platform_runtime.workspace_root() / "local_state" / DB_FILENAME


class IdentityStore:
    def __init__(self, path: Path, scrypt_n: int = 2**15, totp_key: Callable[[], bytes] | None = None) -> None:
        self.path = Path(path)
        self._n = scrypt_n
        self._totp_key_fn = totp_key or totp_lib.default_key
        self._totp_key_cache: bytes | None = None
        self._pending: dict[int, dict] = {}
        self._lock = threading.RLock()
        # W2-13: the delay after repeated failures is per client address, so one source cannot slow everyone else's
        # sign-in. A separate all-sources count only raises the alarm (``surge``); it never refuses anyone.
        self._throttle = access_core.KeyedThrottle(THROTTLE_WINDOW_SECONDS, THROTTLE_FREE_FAILURES, THROTTLE_MAX_DELAY_SECONDS)
        self._surge = access_core.FailureThrottle(THROTTLE_WINDOW_SECONDS, SURGE_FAILURES, THROTTLE_MAX_DELAY_SECONDS)
        self._surge_announced = 0.0
        # A scrypt check costs ~64 MiB and ~100 ms: at most a few at once, however many sessions are guessing (W2-14).
        self._hash_slots = threading.BoundedSemaphore(HASH_SLOTS)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._lock:
            conn = self._conn()
            try:
                conn.executescript(_SCHEMA)
                if "totp_required" not in {r["name"] for r in conn.execute("PRAGMA table_info(users)")}:
                    # Existing people default to required, so they are prompted to enroll at next sign-in.
                    conn.execute("ALTER TABLE users ADD COLUMN totp_required INTEGER NOT NULL DEFAULT 1")
                # W4-11: rows logged before unknown usernames stopped being recorded lose that text. Idempotent.
                conn.execute(_PURGE_UNKNOWN_USERNAMES, (UNKNOWN_USERNAME, UNKNOWN_USERNAME))
                conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
                conn.commit()
            finally:
                conn.close()

    def _conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path, timeout=10)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _run(self, sql: str, params: tuple = ()) -> "_Result":
        """Execute one statement, commit, and return a result whose rows are already fetched."""
        with self._lock:
            conn = self._conn()
            try:
                cur = conn.execute(sql, params)
                rows = cur.fetchall()
                conn.commit()
                return _Result(rows, cur.lastrowid, cur.rowcount)
            finally:
                conn.close()

    @staticmethod
    def _now(now: float | None) -> float:
        return time.time() if now is None else float(now)

    @staticmethod
    def _check_money_view(money_view: str) -> None:
        if money_view not in MONEY_VIEWS:
            raise ValueError("money view must be dollars, percent or both")

    @staticmethod
    def _check_app(app: str) -> None:
        if app not in APPS:
            raise ValueError("app must be insights or planner")

    # ---- admin rule ----
    @staticmethod
    def _is_active_admin(user: dict, now: float) -> bool:
        return (user["role"] == "admin" and user["status"] == "active"
                and (user["expires_at"] is None or user["expires_at"] > now))

    def _other_active_admins(self, user_id: int, now: float) -> int:
        rows = self._run("SELECT * FROM users WHERE role='admin' AND status='active' AND id<>?", (user_id,)).fetchall()
        return sum(1 for r in rows if r["expires_at"] is None or r["expires_at"] > now)

    def _guard_last_admin(self, user_id: int, now: float) -> None:
        user = self.get_user(user_id)
        if user and self._is_active_admin(user, now) and self._other_active_admins(user_id, now) == 0:
            raise LastAdminError("the last active administrator cannot be demoted, disabled, expired or deleted")

    # ---- people ----
    def add_user(self, display_name: str, username: str, temp_password: str, now: float | None = None, *,
                 role: str = "user", expires_at: float | None = None, notes: str = "",
                 money_view: str | None = "percent", insights: bool = True, must_change: bool = True,
                 granted_by: str = "", totp_required: bool = True) -> int:
        """Create an account. ``insights=True`` (the default) also gives the Financial Insights grant."""
        now = self._now(now)
        username = (username or "").strip().lower()
        if not username or not (display_name or "").strip():
            raise ValueError("name and username are required")
        if role not in ROLES:
            raise ValueError("role must be admin or user")
        access_core.check_password_policy(temp_password)
        if insights:
            self._check_money_view(money_view or "percent")
        salt = access_core.new_salt()
        try:
            cur = self._run(
                "INSERT INTO users(display_name, username, pw_hash, pw_salt, scrypt_n, must_change, created_at, updated_at,"
                " role, expires_at, notes, totp_required) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                (display_name.strip(), username, access_core.hash_password(temp_password, salt, self._n), salt, self._n,
                 int(must_change), now, now, role, expires_at, (notes or "")[:500], int(totp_required)),
            )
        except sqlite3.IntegrityError:
            raise ValueError("that username is already in use") from None
        uid = int(cur.lastrowid)
        if insights:
            self.set_grant(uid, "insights", money_view=money_view or "percent", granted_by=granted_by, now=now, bump=False)
        return uid

    def get_user(self, user_id: int) -> dict | None:
        rows = self._run("SELECT * FROM users WHERE id=?", (user_id,)).fetchall()
        if not rows:
            return None
        user = dict(rows[0])
        grant = self.get_grant(user_id, "insights")
        user["money_view"] = (grant or {}).get("money_view") or "percent"  # Financial Insights compatibility shape
        return user

    def get_user_by_username(self, username: str) -> dict | None:
        rows = self._run("SELECT id FROM users WHERE username=?", ((username or "").strip().lower(),)).fetchall()
        return self.get_user(rows[0]["id"]) if rows else None

    def list_users(self, now: float | None = None) -> list[dict]:
        now = self._now(now)
        out = []
        for r in self._run("SELECT * FROM users ORDER BY display_name").fetchall():
            grants = self.list_grants(r["id"])
            out.append({
                "id": r["id"], "display_name": r["display_name"], "username": r["username"], "role": r["role"],
                "status": r["status"], "expires_at": r["expires_at"], "notes": r["notes"], "created_at": r["created_at"],
                "expired": r["expires_at"] is not None and r["expires_at"] <= now,
                "last_signin_at": r["last_signin_at"], "must_change": bool(r["must_change"]),
                "locked": r["locked_until"] > now or self._any_source_locked(r["id"], now), "session_epoch": r["session_epoch"],
                "totp_required": bool(r["totp_required"]), "totp_enrolled": self.totp_enrolled(r["id"]),
                "money_view": next((g["money_view"] for g in grants if g["app"] == "insights"), None) or "percent",
                "grants": grants,
            })
        return out

    def update_user(self, user_id: int, *, display_name: str | None = None, role: str | None = None,
                    expires_at: float | None | Literal["keep"] = "keep", notes: str | None = None,
                    now: float | None = None) -> None:
        now = self._now(now)
        user = self.get_user(user_id)
        if not user:
            raise ValueError("no such user")
        sets: list[str] = []
        params: list = []
        bump = False
        if display_name is not None:
            if not display_name.strip():
                raise ValueError("name is required")
            sets.append("display_name=?")
            params.append(display_name.strip())
        if role is not None:
            if role not in ROLES:
                raise ValueError("role must be admin or user")
            if role != user["role"] and user["role"] == "admin":
                self._guard_last_admin(user_id, now)
            sets.append("role=?")
            params.append(role)
        if expires_at != "keep":
            if expires_at is not None and expires_at <= now:
                self._guard_last_admin(user_id, now)
                bump = True
            sets.append("expires_at=?")
            params.append(expires_at)
        if notes is not None:
            sets.append("notes=?")
            params.append(notes[:500])
        if not sets:
            return
        sets.append("updated_at=?")
        params.append(now)
        if bump:
            sets.append("session_epoch=session_epoch+1")
        self._run(f"UPDATE users SET {', '.join(sets)} WHERE id=?", (*params, user_id))

    def set_status(self, user_id: int, status: str, now: float | None = None) -> None:
        if status not in STATUSES:
            raise ValueError("status must be active or disabled")
        now = self._now(now)
        if status == "disabled":
            self._guard_last_admin(user_id, now)
        self._run("UPDATE users SET status=?, updated_at=?, session_epoch=session_epoch+?, failed_count=0 WHERE id=?",
                  (status, now, 1 if status == "disabled" else 0, user_id))

    def delete_user(self, user_id: int, now: float | None = None) -> None:
        self._guard_last_admin(user_id, self._now(now))
        self._run("DELETE FROM app_grants WHERE user_id=?", (user_id,))
        self._run("DELETE FROM totp WHERE user_id=?", (user_id,))
        self.remove_passkeys(user_id)
        self._run("DELETE FROM users WHERE id=?", (user_id,))

    def set_password(self, user_id: int, new_password: str, must_change: bool, now: float | None = None,
                     end_sessions: bool = True) -> None:
        """Set a password and clear any lockout. Ends the person's sessions unless ``end_sessions`` is False."""
        access_core.check_password_policy(new_password)
        salt = access_core.new_salt()
        self._run(
            "UPDATE users SET pw_hash=?, pw_salt=?, scrypt_n=?, must_change=?, updated_at=?, failed_count=0, locked_until=0,"
            " session_epoch=session_epoch+? WHERE id=?",
            (access_core.hash_password(new_password, salt, self._n), salt, self._n, int(must_change), self._now(now),
             1 if end_sessions else 0, user_id),
        )
        self._run("UPDATE login_sources SET failed_count=0, locked_until=0 WHERE user_id=?", (user_id,))
        if must_change:  # an admin reset: the account may be compromised, so its phones are cut off too
            self.remove_passkeys(user_id)

    # ---- passkeys (fingerprint sign-in); only public keys are held ----
    def add_passkey(self, user_id: int, credential_id: bytes, public_key: bytes, sign_count: int, rp_id: str,
                    label: str, now: float | None = None) -> int:
        label = (label or "").strip()[:MAX_PASSKEY_LABEL] or "Phone"
        try:
            cur = self._run(
                "INSERT INTO passkeys(user_id, credential_id, public_key, sign_count, rp_id, label, created_at)"
                " VALUES (?,?,?,?,?,?,?)",
                (user_id, credential_id, public_key, int(sign_count), rp_id, label, self._now(now)))
        except sqlite3.IntegrityError:
            raise ValueError("this phone is already set up") from None
        return int(cur.lastrowid)

    def find_passkey(self, credential_id: bytes) -> dict | None:
        rows = self._run("SELECT * FROM passkeys WHERE credential_id=?", (credential_id,)).fetchall()
        return dict(rows[0]) if rows else None

    def list_passkeys(self, user_id: int) -> list[dict]:
        rows = self._run("SELECT id, label, created_at, last_used_at, last_source FROM passkeys WHERE user_id=?"
                         " ORDER BY id", (user_id,)).fetchall()
        return [dict(r) for r in rows]

    def passkey_ids(self, user_id: int) -> list[bytes]:
        rows = self._run("SELECT credential_id FROM passkeys WHERE user_id=? ORDER BY id", (user_id,)).fetchall()
        return [bytes(r["credential_id"]) for r in rows]

    def use_passkey(self, passkey_id: int, sign_count: int, source: str, now: float | None = None) -> None:
        self._run("UPDATE passkeys SET sign_count=?, last_source=?, last_used_at=? WHERE id=?",
                  (int(sign_count), source[:100], self._now(now), passkey_id))

    def remove_passkey(self, user_id: int, passkey_id: int) -> bool:
        return bool(self._run("DELETE FROM passkeys WHERE id=? AND user_id=?", (passkey_id, user_id)).rowcount)

    def remove_passkeys(self, user_id: int) -> int:
        return self._run("DELETE FROM passkeys WHERE user_id=?", (user_id,)).rowcount

    def end_sessions(self, user_id: int) -> int:
        """Bump the epoch so every app ends this person's sessions on its next request."""
        self._run("UPDATE users SET session_epoch=session_epoch+1 WHERE id=?", (user_id,))
        self.drop_user_sessions(user_id)
        return self.session_epoch(user_id) or 0

    def reset_totp(self, user_id: int) -> bool:
        """Remove a person's second factor (they enroll again) and end their sessions. True if one was enrolled."""
        self._pending.pop(user_id, None)
        had = bool(self._run("DELETE FROM totp WHERE user_id=?", (user_id,)).rowcount)
        self.remove_passkeys(user_id)
        self.end_sessions(user_id)
        return had

    def session_epoch(self, user_id: int) -> int | None:
        rows = self._run("SELECT session_epoch FROM users WHERE id=?", (user_id,)).fetchall()
        return int(rows[0]["session_epoch"]) if rows else None

    # ---- live session registry: a read-only mirror so the Admin app can list who is signed in ----
    # An app registers a session when it creates one, refreshes ``last_seen`` on person-driven activity and
    # drops the row when the session ends. The row key is a hash of the cookie token (the token itself is never
    # stored); ending a session is still the epoch bump above, which every app already honours.
    @staticmethod
    def session_key(token: str) -> str:
        return hashlib.sha256(token.encode("utf-8")).hexdigest()[:24]

    def register_session(self, token: str, user_id: int, app: str, listener: str, source: str = "",
                         now: float | None = None) -> None:
        now = self._now(now)
        self._run("INSERT OR REPLACE INTO live_sessions(key, user_id, app, listener, source, started_at, last_seen)"
                  " VALUES (?,?,?,?,?,?,?)", (self.session_key(token), user_id, app, listener, source[:100], now, now))

    def touch_session(self, token: str, last_seen: float) -> None:
        self._run("UPDATE live_sessions SET last_seen=MAX(last_seen, ?) WHERE key=?", (last_seen, self.session_key(token)))

    def drop_session(self, token: str | None) -> None:
        if token:
            self._run("DELETE FROM live_sessions WHERE key=?", (self.session_key(token),))

    def drop_user_sessions(self, user_id: int) -> int:
        return self._run("DELETE FROM live_sessions WHERE user_id=?", (user_id,)).rowcount

    def clear_app_sessions(self, app: str) -> None:
        """An app that restarted holds no sessions, so its rows are stale."""
        self._run("DELETE FROM live_sessions WHERE app=?", (app,))

    def list_live_sessions(self, now: float | None = None, max_idle: float = 900.0) -> list[dict]:
        """Sessions seen within ``max_idle`` seconds, newest activity first; older rows are pruned."""
        now = self._now(now)
        self._run("DELETE FROM live_sessions WHERE last_seen < ?", (now - 86400,))
        rows = self._run("SELECT s.app, s.listener, s.source, s.started_at, s.last_seen, u.id AS user_id, u.display_name,"
                         " u.username FROM live_sessions s JOIN users u ON u.id = s.user_id WHERE s.last_seen >= ?"
                         " ORDER BY s.last_seen DESC", (now - max_idle,)).fetchall()
        return [dict(r) for r in rows]

    def touch_last_signin(self, user_id: int, now: float) -> None:
        self._run("UPDATE users SET last_signin_at=? WHERE id=?", (now, user_id))

    def check_current_password(self, user_id: int, password: str) -> bool:
        user = self.get_user(user_id)
        if not user:
            return False
        with self._hash_slots:  # W2-14: bounded concurrent scrypt work for re-checks by signed-in sessions
            return access_core.password_matches(password, user["pw_salt"], user["scrypt_n"], user["pw_hash"])

    def can_sign_in(self, user_id: int, now: float | None = None) -> bool:
        """Active and not expired (an app grant is checked separately with ``get_grant``)."""
        now = self._now(now)
        user = self.get_user(user_id)
        return bool(user) and user["status"] == "active" and (user["expires_at"] is None or user["expires_at"] > now)

    # ---- grants ----
    def set_grant(self, user_id: int, app: str, *, money_view: str | None = None, views: list[str] | None = None,
                  granted_by: str = "", now: float | None = None, bump: bool = True) -> None:
        self._check_app(app)
        if app == "insights":
            money_view = money_view or "percent"
            self._check_money_view(money_view)
        else:
            money_view, views = None, None
        if not self.get_user(user_id):
            raise ValueError("no such user")
        existing = self.get_grant(user_id, app)
        changed = existing is not None and (existing["money_view"] != money_view or existing["views"] != views)
        self._run(
            "INSERT INTO app_grants(user_id, app, money_view, views, granted_by, granted_at) VALUES (?,?,?,?,?,?)"
            " ON CONFLICT(user_id, app) DO UPDATE SET money_view=excluded.money_view, views=excluded.views,"
            " granted_by=excluded.granted_by, granted_at=excluded.granted_at",
            (user_id, app, money_view, None if views is None else json.dumps(list(views)), granted_by, self._now(now)),
        )
        if bump and changed:
            self.end_sessions(user_id)

    def set_money_view(self, user_id: int, money_view: str) -> None:
        self._check_money_view(money_view)
        grant = self.get_grant(user_id, "insights")
        if not grant:
            raise ValueError("this person has no Financial Insights access")
        self.set_grant(user_id, "insights", money_view=money_view, views=grant["views"],
                       granted_by=grant["granted_by"], now=grant["granted_at"])

    def revoke_grant(self, user_id: int, app: str) -> None:
        self._check_app(app)
        if self.get_grant(user_id, app) is not None:
            self._run("DELETE FROM app_grants WHERE user_id=? AND app=?", (user_id, app))
            self.end_sessions(user_id)

    @staticmethod
    def _grant_dict(r: sqlite3.Row) -> dict:
        return {"user_id": r["user_id"], "app": r["app"], "money_view": r["money_view"],
                "views": None if r["views"] is None else json.loads(r["views"]),
                "granted_by": r["granted_by"], "granted_at": r["granted_at"]}

    def get_grant(self, user_id: int, app: str) -> dict | None:
        rows = self._run("SELECT * FROM app_grants WHERE user_id=? AND app=?", (user_id, app)).fetchall()
        return self._grant_dict(rows[0]) if rows else None

    def list_grants(self, user_id: int) -> list[dict]:
        rows = self._run("SELECT * FROM app_grants WHERE user_id=? ORDER BY app", (user_id,)).fetchall()
        return [self._grant_dict(r) for r in rows]

    # ---- two-factor (TOTP) ----
    def _key(self) -> bytes:
        if self._totp_key_cache is None:
            self._totp_key_cache = self._totp_key_fn()
        return self._totp_key_cache

    def set_totp_required(self, user_id: int, required: bool, now: float | None = None) -> None:
        if not self.get_user(user_id):
            raise ValueError("no such user")
        self._run("UPDATE users SET totp_required=?, updated_at=? WHERE id=?", (int(bool(required)), self._now(now), user_id))

    def totp_enrolled(self, user_id: int) -> bool:
        return bool(self._run("SELECT 1 FROM totp WHERE user_id=?", (user_id,)).fetchall())

    def recovery_codes_left(self, user_id: int) -> int:
        rows = self._run("SELECT recovery_codes FROM totp WHERE user_id=?", (user_id,)).fetchall()
        return len(json.loads(rows[0]["recovery_codes"])) if rows else 0

    def begin_enrolment(self, user_id: int, now: float | None = None) -> str:
        """Start enrolling a second factor; returns the new secret (base32), shown to the person once.
        The secret is held in memory only until ``confirm_enrolment`` proves their authenticator works."""
        now = self._now(now)
        if not self.get_user(user_id):
            raise ValueError("no such user")
        if self.totp_enrolled(user_id):
            raise ValueError("two-factor sign-in is already set up")
        self._key()  # fail early (credential store unavailable) rather than after the person scanned it
        secret = totp_lib.new_secret()
        with self._lock:
            self._pending[user_id] = {"secret": secret, "expires": now + PENDING_ENROLMENT_SECONDS, "attempts": 0}
        return secret

    def confirm_enrolment(self, user_id: int, code: str, now: float | None = None) -> list[str] | None:
        """Finish enrollment with a code from the new secret. Returns the recovery codes (shown once), or None for a
        wrong code. After a few wrong codes the pending secret is dropped and ``begin_enrolment`` must be repeated."""
        now = self._now(now)
        with self._lock:
            pend = self._pending.get(user_id)
            if pend is None or pend["expires"] <= now:
                self._pending.pop(user_id, None)
                raise ValueError("start the setup again")
            step = totp_lib.match_step(pend["secret"], code, now)
            if step is None:
                pend["attempts"] += 1
                self._note_failure(now, "")
                if pend["attempts"] >= MAX_ENROLMENT_ATTEMPTS:
                    self._pending.pop(user_id, None)
                return None
            del self._pending[user_id]
            key = self._key()
            codes = totp_lib.new_recovery_codes()
            try:
                self._run("INSERT INTO totp(user_id, secret, enrolled_at, last_used_step, recovery_codes) VALUES (?,?,?,?,?)",
                          (user_id, totp_lib.seal(pend["secret"].encode(), key, user_id), now, step,
                           json.dumps([totp_lib.hash_recovery(c, key) for c in codes])))
            except sqlite3.IntegrityError:
                raise ValueError("two-factor sign-in is already set up") from None
            return codes

    def regenerate_recovery_codes(self, user_id: int, code: str, now: float | None = None) -> list[str] | None:
        """New recovery codes (the old ones stop working), after a valid authenticator code. None if the code is wrong."""
        now = self._now(now)
        with self._lock:
            if not self.totp_enrolled(user_id) or not self._accept_second_factor(user_id, code, now, allow_recovery=False):
                self._note_failure(now, "")
                return None
            key = self._key()
            codes = totp_lib.new_recovery_codes()
            self._run("UPDATE totp SET recovery_codes=? WHERE user_id=?",
                      (json.dumps([totp_lib.hash_recovery(c, key) for c in codes]), user_id))
            return codes

    def _accept_second_factor(self, user_id: int, code: str, now: float, allow_recovery: bool = True) -> bool:
        """True if ``code`` is a fresh authenticator code (a step newer than the last accepted: replay is refused)
        or an unused recovery code (consumed). Never raises for a bad code; raises only if the key is unavailable."""
        rows = self._run("SELECT secret, last_used_step, recovery_codes FROM totp WHERE user_id=?", (user_id,)).fetchall()
        if not rows:
            return False
        key = self._key()
        if totp_lib.looks_like_recovery(code):
            if not allow_recovery:
                return False
            hashes = json.loads(rows[0]["recovery_codes"])
            want = totp_lib.hash_recovery(code, key)
            match = next((h for h in hashes if hmac.compare_digest(h.encode(), want.encode())), None)
            if match is None:
                return False
            left = [h for h in hashes if h != match]
            # compare-and-swap so two simultaneous uses of one code cannot both succeed
            return bool(self._run("UPDATE totp SET recovery_codes=? WHERE user_id=? AND recovery_codes=?",
                                  (json.dumps(left), user_id, rows[0]["recovery_codes"])).rowcount)
        try:
            secret = totp_lib.unseal(rows[0]["secret"], key, user_id).decode()
        except totp_lib.SealError:
            return False  # a secret we cannot read never lets anyone in
        step = totp_lib.match_step(secret, code, now)
        if step is None or step <= int(rows[0]["last_used_step"]):
            return False
        return bool(self._run("UPDATE totp SET last_used_step=? WHERE user_id=? AND last_used_step<?",
                              (step, user_id, step)).rowcount)

    # ---- sign-in ----
    # Lockout design (W2-13, ported from the gateway's SEC-05). Failures are counted per (person, source address) in
    # ``login_sources``: five lock that source for LOCK_SECONDS, so a stranger can lock only himself out. Every failure
    # also feeds the account-wide ``users.failed_count``; at MAX_FAILED_ACCOUNT (a spray from many sources)
    # ``users.locked_until`` locks the account against sources that have never completed a sign-in. A source with a
    # completed sign-in in the last KNOWN_GOOD_SECONDS is exempt from the account-wide lock, never from its own
    # five-failure lock. A caller with no source (CLI, tests) uses the "" source, which behaves like any other.
    def _note_failure(self, now: float, source: str) -> None:
        self._throttle.record(source or "", now)
        self._surge.record(now)

    def _known_good(self, conn: sqlite3.Connection, user_id: int, source: str, now: float) -> bool:
        if not source:
            return False
        row = conn.execute("SELECT last_ok_at FROM login_sources WHERE user_id=? AND source=?", (user_id, source)).fetchone()
        return bool(row and row["last_ok_at"] and row["last_ok_at"] > now - access_core.KNOWN_GOOD_SECONDS)

    def _any_source_locked(self, user_id: int, now: float) -> bool:
        return bool(self._run("SELECT 1 FROM login_sources WHERE user_id=? AND locked_until>?", (user_id, now)).fetchall())

    def is_locked(self, user_id: int, now: float, source: str = "") -> bool:
        """True when ``source`` may not sign in to this account right now."""
        with self._lock:
            conn = self._conn()
            try:
                src = conn.execute("SELECT locked_until FROM login_sources WHERE user_id=? AND source=?",
                                   (user_id, source or "")).fetchone()
                if src and src["locked_until"] > now:
                    return True
                user = conn.execute("SELECT locked_until FROM users WHERE id=?", (user_id,)).fetchone()
                if user is None or user["locked_until"] <= now:
                    return False
                return not self._known_good(conn, user_id, source or "", now)
            finally:
                conn.close()

    def record_failure(self, user_id: int, now: float, source: str = "") -> bool:
        """Count one wrong password or code; True when ``source`` is now (or already) locked out of this account."""
        source = source or ""
        with self._lock:
            conn = self._conn()
            try:
                row = conn.execute("SELECT failed_count, locked_until FROM users WHERE id=?", (user_id,)).fetchone()
                if row is None:
                    return False
                src = conn.execute("SELECT failed_count, locked_until FROM login_sources WHERE user_id=? AND source=?",
                                   (user_id, source)).fetchone()
                if src is not None and src["locked_until"] > now:
                    return True  # a failure that raced past the lock check must not erase the lock
                s_failed, s_locked = access_core.failure_outcome(src["failed_count"] if src else 0, now)
                conn.execute("INSERT INTO login_sources(user_id, source, failed_count, locked_until, last_fail_at)"
                             " VALUES (?,?,?,?,?) ON CONFLICT(user_id, source) DO UPDATE SET"
                             " failed_count=excluded.failed_count, locked_until=excluded.locked_until,"
                             " last_fail_at=excluded.last_fail_at", (user_id, source, s_failed, s_locked, now))
                conn.execute("DELETE FROM login_sources WHERE last_ok_at=0 AND locked_until<=? AND last_fail_at<?",
                             (now, now - access_core.KNOWN_GOOD_SECONDS))
                a_failed, a_locked = row["failed_count"], row["locked_until"]
                if a_locked <= now:
                    a_failed, a_locked = access_core.failure_outcome(a_failed, now, max_failed=access_core.MAX_FAILED_ACCOUNT)
                    conn.execute("UPDATE users SET failed_count=?, locked_until=? WHERE id=?", (a_failed, a_locked, user_id))
                account_locks_source = a_locked > now and not self._known_good(conn, user_id, source, now)
                conn.commit()
                return bool(s_locked) or account_locks_source
            finally:
                conn.close()

    def _signed_in(self, user_id: int, now: float, source: str) -> None:
        """A sign-in completed: clear the account-wide count and this source's count; remember the source as known-good."""
        with self._lock:
            conn = self._conn()
            try:
                conn.execute("UPDATE users SET failed_count=0 WHERE id=?", (user_id,))
                if source:
                    conn.execute("INSERT INTO login_sources(user_id, source, last_ok_at) VALUES (?,?,?)"
                                 " ON CONFLICT(user_id, source) DO UPDATE SET failed_count=0, last_ok_at=excluded.last_ok_at",
                                 (user_id, source, now))
                conn.commit()
            finally:
                conn.close()

    def verify_login(self, username: str, password: str, now: float, code: str | None = None,
                     source: str = "") -> LoginResult:
        """Check username and password, then the second factor when one is enrolled.

        A disabled or expired account is refused exactly like a wrong password. With a second factor enrolled and no
        ``code`` the result is ``reason="totp"`` (nothing is counted). A wrong code counts toward the same lockout and
        throttle as a wrong password, and a right password alone never clears the failure count for such a person, so
        guessing codes while re-sending the password cannot dodge the lockout. ``source`` is the client address the
        failures are counted against (see the lockout design above).
        """
        username = (username or "").strip().lower()
        source = source or ""
        with self._lock:
            rows = self._run("SELECT * FROM users WHERE username=?", (username,)).fetchall()
            if not rows:
                access_core.burn_password_check(password, self._n)
                self._note_failure(now, source)
                return LoginResult(False, None, False, "bad")
            row = rows[0]
            if row["status"] != "active" or (row["expires_at"] is not None and row["expires_at"] <= now):
                access_core.burn_password_check(password, self._n)
                return LoginResult(False, None, False, "bad")
            # X-8: do the same password work whether or not the account is locked, so response time does not say
            # which usernames are locked (the lock check then decides; a locked account's right password still fails).
            matched = access_core.password_matches(password, row["pw_salt"], row["scrypt_n"], row["pw_hash"])
            if self.is_locked(row["id"], now, source):
                access_core.burn_password_check(password, self._n)  # same work as any other refusal: timing says nothing (X-8)
                return LoginResult(False, row["id"], False, "locked")
            if matched:
                enrolled = self.totp_enrolled(row["id"])
                if enrolled:
                    if not (code or "").strip():
                        return LoginResult(False, row["id"], False, "totp")
                    if not self._accept_second_factor(row["id"], code, now):
                        self._note_failure(now, source)
                        locked = self.record_failure(row["id"], now, source)
                        return LoginResult(False, row["id"], False, "locked" if locked else "bad_code")
                self._signed_in(row["id"], now, source)
                return LoginResult(True, row["id"], bool(row["must_change"]), "ok",
                                   needs_enrolment=bool(row["totp_required"]) and not enrolled)
            self._note_failure(now, source)
            locked = self.record_failure(row["id"], now, source)
            return LoginResult(False, row["id"], False, "locked" if locked else "bad")

    def note_reauth_failure(self, user_id: int, now: float, source: str = "") -> bool:
        """A wrong current password or second-factor code from inside a session counts toward the same lock and delay
        as a wrong sign-in (W2-14). True when ``source`` is now locked out of this account."""
        self._note_failure(now, source or "")
        return self.record_failure(user_id, now, source or "")

    def verify_second_factor(self, user_id: int, code: str, now: float | None = None) -> bool:
        """True for a fresh authenticator code (a recovery code is not accepted); the step is consumed, so the same code
        cannot be used twice. Raises ``SecretStoreUnavailable`` when the key cannot be read."""
        now = self._now(now)
        with self._lock:
            return self.totp_enrolled(user_id) and self._accept_second_factor(user_id, code, now, allow_recovery=False)

    def global_delay(self, now: float, source: str = "") -> float:
        """Seconds of delay owed to ``source`` after its own repeated failures (other sources are not slowed)."""
        return self._throttle.delay(source or "", now)

    def last_failure_at(self, source: str = "") -> float:
        return self._throttle.last_failure_at(source or "")

    def surge_started(self, now: float) -> bool:
        """True once per window when failures from all sources together pass SURGE_FAILURES. Detection only: no one is refused."""
        if self._surge.delay(now) <= 0 or now - self._surge_announced < THROTTLE_WINDOW_SECONDS:
            return False
        self._surge_announced = now
        return True

    # ---- activity log (never holds passwords, tokens or cookies) ----
    def log_event(self, person: str, listener: str, event: str, details: str = "", source: str = "",
                  now: float | None = None, app: str = "insights") -> None:
        self._run(
            "INSERT INTO activity(at, person, listener, event, details, source, app) VALUES (?,?,?,?,?,?,?)",
            (self._now(now), person, listener, event, details[:300], source[:100], app),
        )

    def read_events(self, person: str | None = None, since: float | None = None, until: float | None = None,
                    limit: int = 500, app: str | None = None) -> list[dict]:
        clauses: list[str] = []
        params: list = []
        for col, op, val in (("person", "=", person), ("at", ">=", since), ("at", "<=", until), ("app", "=", app)):
            if val is not None and val != "":
                clauses.append(f"{col}{op}?")
                params.append(val)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        rows = self._run(f"SELECT at, person, listener, event, details, source, app FROM activity {where}"
                         " ORDER BY at DESC, id DESC LIMIT ?", (*params, int(limit))).fetchall()
        return [dict(r) for r in rows]

    def activity_people(self, app: str | None = None) -> list[str]:
        """Each person with recorded activity, once, sorted (blank names left out); for the Activity filter."""
        sql, params = "SELECT DISTINCT person FROM activity WHERE person<>''", ()
        if app:
            sql, params = sql + " AND app=?", (app,)
        return sorted((r["person"] for r in self._run(sql, params).fetchall()), key=str.casefold)

    # ---- admin audit (never passwords, codes, secrets, amounts or full account numbers) ----
    def log_admin(self, admin: str, action: str, target_user: str = "", details: str = "", now: float | None = None) -> None:
        self._run("INSERT INTO admin_audit(at, admin, action, target_user, details) VALUES (?,?,?,?,?)",
                  (self._now(now), admin[:100], action[:100], target_user[:100], details[:300]))

    def read_audit(self, limit: int = 500) -> list[dict]:
        rows = self._run("SELECT at, admin, action, target_user, details FROM admin_audit ORDER BY at DESC, id DESC LIMIT ?",
                         (int(limit),)).fetchall()
        return [dict(r) for r in rows]

    # ---- migration from the Financial Insights access.db ----
    def migrate_access_db(self, access_path: Path) -> dict:
        """Copy users, hashes and activity from ``access.db`` once, then rename it to ``access.db.migrated``.

        Does nothing unless the file exists and this store has no users yet. Hashes and salts are copied
        unchanged, so nobody resets a password. The old ``money_view`` becomes the ``insights`` grant.
        The old file is renamed, never deleted.
        """
        access_path = Path(access_path)
        result: dict = {"migrated": False, "users": 0, "events": 0, "renamed_to": None}
        if not access_path.exists():
            return result
        with self._lock:
            if self._run("SELECT COUNT(*) AS n FROM users").fetchall()[0]["n"]:
                return result
            src = sqlite3.connect(access_path)
            src.row_factory = sqlite3.Row
            try:
                cols = {r["name"] for r in src.execute("PRAGMA table_info(users)")}
                users = [dict(r) for r in src.execute("SELECT * FROM users")] if cols else []
                has_activity = bool(src.execute("SELECT 1 FROM sqlite_master WHERE name='activity'").fetchall())
                events = [dict(r) for r in src.execute("SELECT * FROM activity ORDER BY id")] if has_activity else []
            finally:
                src.close()
            conn = self._conn()
            try:
                with conn:
                    for u in users:
                        conn.execute(
                            "INSERT INTO users(id, display_name, username, pw_hash, pw_salt, scrypt_n, must_change, created_at,"
                            " updated_at, failed_count, locked_until, last_signin_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                            (u["id"], u["display_name"], u["username"], u["pw_hash"], u["pw_salt"], u["scrypt_n"],
                             u["must_change"], u["created_at"], u["updated_at"], u["failed_count"], u["locked_until"],
                             u["last_signin_at"]))
                        mv = u["money_view"] if "money_view" in cols and u["money_view"] in MONEY_VIEWS else "percent"
                        conn.execute("INSERT INTO app_grants(user_id, app, money_view, views, granted_by, granted_at)"
                                     " VALUES (?, 'insights', ?, NULL, 'migration', ?)", (u["id"], mv, u["created_at"]))
                    for e in events:
                        conn.execute("INSERT INTO activity(at, person, listener, event, details, source, app)"
                                     " VALUES (?,?,?,?,?,?,'insights')",
                                     (e["at"], e["person"], e["listener"], e["event"], e["details"], e["source"]))
            finally:
                conn.close()
            target = access_path.with_name(access_path.name + ".migrated")
            n = 1
            while target.exists():
                n += 1
                target = access_path.with_name(f"{access_path.name}.migrated.{n}")
            access_path.rename(target)
            result.update(migrated=True, users=len(users), events=len(events), renamed_to=str(target))
        return result


def open_identity_store(path: Path | None = None, *, legacy_access_path: Path | None = None,
                        scrypt_n: int = 2**15, totp_key: Callable[[], bytes] | None = None) -> IdentityStore:
    """Open (creating if needed) the identity store, migrating a legacy ``access.db`` on first start."""
    store = IdentityStore(path or default_db_path(), scrypt_n=scrypt_n, totp_key=totp_key)
    if legacy_access_path is not None:
        store.migrate_access_db(legacy_access_path)
    return store


class _Result:
    def __init__(self, rows: list, lastrowid: int | None, rowcount: int = -1) -> None:
        self._rows = rows
        self.lastrowid = lastrowid
        self.rowcount = rowcount

    def fetchall(self) -> list:
        return self._rows
