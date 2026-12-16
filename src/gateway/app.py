"""The gateway app: the gate (Host, Origin, CSRF, session, two-factor stage, role), sign-in, admin and pages.

Everything not owned by the gateway (``/login``, ``/gateway/*``, ``/api/auth/*``) goes to the
``Upstream`` after the gate has authenticated it; see ``upstream.py`` and
``documentation/archive/multi-user/multi-user-server-gateway-design.md``.
"""
from __future__ import annotations

import hmac
import json
import logging
import math
import secrets
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Protocol
from urllib.parse import quote

import segno
from src import access_core
from src.access_core import forwarded_client_ip, has_proxy_headers, is_loopback_host
from src.gateway.signin_throttle import SignInThrottle, login_username
from src.http_runtime.wsgi_facade import Flask, HeaderMap, LocalRequest, Response, request

from . import totp
from .admin_console import register_admin_console
from .share_routes import register_share_routes
from .share_store import ShareSettings, ShareStore
from .store import ENROL_CODE_SECONDS, MEMBER, UNKNOWN_USERNAME, Actor, GatewayStore, HashBusyError, LastAdminError
from .upstream import Identity, PlaceholderUpstream, Upstream
from .viewer_api import register_viewer_api
from .viewer_routes import NOT_AVAILABLE_BODY, STATUS_RULE, VIEWER_HOME, viewer_may

LOG = logging.getLogger("retirement.gateway")
COOKIE_NAME = "__Host-rp_session"
PAGES_DIR = Path(__file__).resolve().parent / "pages"
PAGES = {"login": "login.html", "enrol": "enrol.html", "account": "account.html"}
# Deny by default: every path under these prefixes (compared case-insensitively, and as a prefix so a sibling such as
# /gateway/administrator is refused too) needs an active admin session. The gate checks this before any route runs.
ADMIN_PREFIXES = ("/gateway/admin", "/api/auth/admin", "/gateway/users")
STATIC = {"gateway.js": "text/javascript; charset=utf-8", "gateway.css": "text/css; charset=utf-8",
          "tokens.css": "text/css; charset=utf-8", "app_help.js": "text/javascript; charset=utf-8"}
# The shared design tokens of all four apps, and the shared plain-language help panel (W2-07), live with the
# planner frontend.
TOKENS_CSS = Path(__file__).resolve().parents[2] / "frontend" / "shared" / "tokens.css"
SHARED_FILES = {"tokens.css": TOKENS_CSS, "app_help.js": TOKENS_CSS.with_name("app_help.js")}
UNSAFE_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})
BODY_TYPES = frozenset({"application/json", "text/plain"})
# data: images only for the enrollment QR code, which is drawn here as an SVG data URI (no remote images).
CSP = "default-src 'self'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; form-action 'self'; object-src 'none'"
QR_SCALE, QR_BORDER = 5, 4
PUBLIC = frozenset({("GET", "/login"), ("POST", "/api/auth/login"), ("GET", "/api/auth/session")})
PENDING_ALLOWED = frozenset({"/api/auth/totp/enrol/start", "/api/auth/totp/enrol/confirm", "/api/auth/totp/verify",
                             "/api/auth/logout", "/gateway/enrol"})
MUST_CHANGE_ALLOWED = frozenset({"/api/auth/password", "/api/auth/logout", "/api/auth/session", "/gateway/account"})
LOGIN_ERROR = "Incorrect username or password, or the account is temporarily locked."
CODE_ERROR = "That code is not right. Check the time on your phone and try the newest code."


@dataclass(frozen=True)
class GatewayConfig:
    public_origins: tuple[str, ...] = ()  # e.g. "https://<node>.ts.net:8443"; the Funnel listener's allowed Origins
    throttle_window: float = 600.0
    ip_free_failures: int = 10
    ip_max_delay: float = 300.0
    # P7-O4: failures are also counted per username (unknown names alike, at most user_max_keys tracked). The
    # gateway-wide count refuses no one: above global_free_failures in a window it raises one audit event.
    user_free_failures: int = 10
    user_max_delay: float = 300.0
    user_max_keys: int = 10_000
    global_free_failures: int = 50
    # P7-O3: bodies the gateway itself reads (login, two-factor, password, admin forms) are small. Only a request
    # that passed the gate and is forwarded to a worker may carry a plan upload.
    max_body_bytes: int = 32 * 1024
    proxy_body_bytes: int = 64 * 1024 * 1024
    # Financial Insight under /insights/ (the workers mount it when the supervisor sets their flag).
    insights: bool = False
    # HH:MM server-local cutoff of the scheduled per-user FI update (src/gateway/insights_schedule.py); "" = off.
    insights_schedule: str = ""
    # Phase 9: read-only shared views for viewer accounts (multi-user-shared-view-design.md). Off: every owner and
    # viewer route answers 404 and nothing is published; stored rows and bodies are kept.
    shared_views: bool = False
    share_max_mb: int = 8
    share_default_days: int = 90
    share_max_days: int = 365
    max_shares_per_owner: int = 10
    max_viewers_per_sponsor: int = 5


class GatewayLifecycle(Protocol):
    """Told about account changes after the store change succeeded (Phase 3: the supervisor, which
    starts and stops workers and manages each user's Windows account)."""

    def user_created(self, user_id: int) -> None: ...
    def user_disabled(self, user_id: int, disabled: bool) -> None: ...
    def user_deleted(self, user_id: int) -> None: ...
    def signed_out(self, user_id: int, sessions_left: int) -> None: ...


PREFLIGHT_OK_HEADER = "X-Gateway-Preflight"


class GatewayListener:
    """Tags each request with the listener it arrived on ("funnel" or "local") and that listener's port."""

    def __init__(self, app: Flask, kind: str, port: int) -> None:
        if kind not in ("funnel", "local"):
            raise ValueError("listener must be funnel or local")
        self.app, self.kind, self.port = app, kind, int(port)

    def preflight(self, method: str, target: str, headers: dict | None = None,
                  remote_addr: str = "127.0.0.1") -> tuple[Response | None, int]:
        """Run the gate on the request line and headers alone, before any body is read (P7-O3).

        ``(refusal, 0)`` when the request must be refused as it stands, else ``(None, limit)``: the largest body
        the server may then read for it."""
        req = LocalRequest(method, target, HeaderMap(headers or {}), b"", remote_addr=remote_addr,
                           environ={"listener": self.kind, "listener_port": self.port, "gateway_preflight": True})
        resp = self.app.dispatch_request(req)
        if resp.headers.get(PREFLIGHT_OK_HEADER) == "ok":
            return None, int(req.environ["gateway_body_limit"])
        return resp, 0

    def handle_http(self, method: str, target: str, headers: dict | None = None, body: bytes = b"",
                    remote_addr: str = "127.0.0.1") -> Response:
        req = LocalRequest(method, target, HeaderMap(headers or {}), body, remote_addr=remote_addr,
                           environ={"listener": self.kind, "listener_port": self.port})
        return self.app.dispatch_request(req)


class _Refusal(Exception):
    """Carries a ready response out of a helper (``_body``) to the handler registered in ``create_gateway_app``."""

    def __init__(self, response: Response) -> None:
        super().__init__("refused")
        self.response = response


def safe_next(value: str | None) -> str:
    """``value`` when it is a same-site absolute path (not the login page), else "/"."""
    v = str(value or "")
    if (not v.startswith("/") or v.startswith("//") or v.startswith("/\\") or "\\" in v
            or any(ord(c) < 0x20 or ord(c) == 0x7F for c in v)):
        return "/"
    if v == "/login" or v.startswith("/login?"):
        return "/"
    return v


def qr_svg_data_uri(text: str) -> str:
    """``text`` as a QR code (error correction M), drawn on this machine as an SVG data URI."""
    return segno.make(text, error="m", micro=False).svg_data_uri(scale=QR_SCALE, border=QR_BORDER)


def _json(payload: dict, status: int = 200) -> Response:
    return Response(json.dumps(payload), status=status, content_type="application/json")


def _redirect(location: str) -> Response:
    resp = Response(b"", status=302)
    resp.headers["Location"] = location
    return resp


def _session_cookie(token: str) -> str:
    return f"{COOKIE_NAME}={token}; Path=/; Secure; HttpOnly; SameSite=Strict"


def _clear_cookie() -> str:
    return f"{COOKIE_NAME}=; Max-Age=0; Path=/; Secure; HttpOnly; SameSite=Strict"


def _client_ip() -> str:
    """Right-most X-Forwarded-For entry on the Funnel listener (added by Funnel itself); the socket address otherwise."""
    if request.environ.get("listener") == "funnel":
        forwarded = forwarded_client_ip(request.headers)
        if forwarded:
            return forwarded
    return str(request.remote_addr or "")[:64]


def is_admin_path(path: str) -> bool:
    return str(path).lower().startswith(ADMIN_PREFIXES)


INSIGHTS_PREFIX = "/insights"
BACKGROUND_POLL_HEADER = "X-Background-Poll"
_AUDITED_SESSIONS_MAX = 10000


def _is_insights_path(path: str) -> bool:
    return path == INSIGHTS_PREFIX or path.startswith(INSIGHTS_PREFIX + "/")


def _is_api(path: str) -> bool:
    """JSON endpoints answer 401/409 instead of redirecting; Financial Insight's live under /insights/api/."""
    return path.startswith(("/api/", "/insights/api/"))


def _is_gateway_path(path: str) -> bool:
    """Paths the gateway answers itself (never forwarded); they get no-store, the CSP and the frame and referrer
    headers. Phase 9 adds the viewer and owner share APIs (C25)."""
    return (path == "/login" or path.startswith(("/gateway/", "/api/auth/", "/api/viewer/", "/api/share/"))
            or path in ("/api/viewer", "/api/share"))


def create_gateway_app(store: GatewayStore, *, config: GatewayConfig | None = None, upstream: Upstream | None = None,
                       clock: Callable[[], float] = time.time, lifecycle: GatewayLifecycle | None = None,
                       health: Callable[[], dict] | None = None, shares: ShareStore | None = None,
                       publisher=None) -> Flask:  # noqa: ANN001 - src/gateway/share_publish.SharePublisher
    cfg = config or GatewayConfig()
    if cfg.shared_views and not cfg.insights:
        raise ValueError("shared views need Financial Insight (--insights)")
    up: Upstream = upstream or PlaceholderUpstream()
    if shares is None:
        shares = ShareStore(store, None, ShareSettings(max_shares_per_owner=cfg.max_shares_per_owner,
                                                       default_days=cfg.share_default_days,
                                                       max_days=cfg.share_max_days,
                                                       max_bytes=cfg.share_max_mb * 1024 * 1024))
    app = Flask("retirement_gateway")
    signin = SignInThrottle(window=cfg.throttle_window, ip_free=cfg.ip_free_failures, ip_max_delay=cfg.ip_max_delay,
                            user_free=cfg.user_free_failures, user_max_delay=cfg.user_max_delay,
                            user_max_keys=cfg.user_max_keys, surge_threshold=cfg.global_free_failures)
    page_cache: dict[str, str] = {}
    insights_audited: set[str] = set()

    def _notify(event: str, user_id: int, *args, member: bool | None = None) -> str | None:
        """Run a lifecycle hook; a failure is logged and audited, never shown with details.

        Only members have a workspace and a worker: the hooks never run for a viewer (Phase 9, C3). ``member`` is
        given by callers that act after the row is gone (delete)."""
        if lifecycle is None:
            return None
        if not (store.is_member(user_id) if member is None else member):
            return None
        try:
            getattr(lifecycle, event)(user_id, *args)
        except Exception:
            LOG.exception("lifecycle hook %s failed for user %s", event, user_id)
            store.audit("worker cleanup failed" if event == "user_deleted" else f"{event.replace('_', ' ')} hook failed",
                        now=clock(), actor=_actor(), target_user_id=user_id)
            return "The account change was saved, but the server could not finish preparing or cleaning up the user's workspace."
        return None

    def _page(name: str) -> Response:
        if name not in page_cache:
            page_cache[name] = SHARED_FILES.get(name, PAGES_DIR / name).read_text(encoding="utf-8")
        ctype = STATIC.get(name, "text/html; charset=utf-8")
        return Response(page_cache[name], content_type=ctype)

    def _actor(user_id: int | None = None, username: str = "") -> Actor:
        ident: Identity | None = request.environ.get("gateway_identity")
        if ident is not None and user_id is None:
            user_id, username = ident.user_id, ident.username
        return Actor(user_id, username, request.environ.get("client_ip", ""), request.environ.get("listener", "local"))

    def _unauthenticated(path: str) -> Response:
        if _is_api(path):
            return _json({"success": False, "authenticated": False, "error": "sign in required"}, 401)
        raw = request.full_path
        nxt = safe_next(raw)
        return _redirect("/login" if nxt != raw else "/login?next=" + quote(nxt, safe=""))

    def _refused(message: str, status: int = 403) -> Response:
        return _json({"success": False, "error": message}, status)

    @app.before_request
    def _gate():
        verdict = _run_gate()
        if request.environ.get("gateway_preflight") and verdict is None:
            return Response(b"", status=204, headers={PREFLIGHT_OK_HEADER: "ok"})
        return verdict

    def _run_gate():
        env = request.environ
        env["gateway_body_limit"] = cfg.max_body_bytes
        listener = env.setdefault("listener", "local")
        port = int(env.get("listener_port") or 0)
        path, method = request.path, request.method
        env["client_ip"] = _client_ip()
        if listener == "local":
            if not is_loopback_host(str(request.headers.get("Host", "") or "")):
                return _refused("misdirected request", 421)
            if has_proxy_headers(request.headers):
                return _refused("proxied requests are not allowed on this listener")
            allowed = {f"http://127.0.0.1:{port}", f"http://localhost:{port}"}
        else:
            allowed = set(cfg.public_origins)
        if str(request.headers.get("Sec-Fetch-Site", "") or "").lower() == "cross-site":
            return _refused("cross-site requests are not allowed")
        unsafe = method in UNSAFE_METHODS
        if unsafe:
            origin = str(request.headers.get("Origin", "") or "").rstrip("/")
            if origin not in allowed:
                return _refused("cross-origin requests are not allowed")
            if _is_api(path) and request.get_data():
                ctype = str(request.headers.get("Content-Type", "") or "").split(";", 1)[0].strip().lower()
                if ctype not in BODY_TYPES:
                    return _refused("unsupported Content-Type")
        now = clock()
        if str(request.headers.get("Cookie", "") or "").count(COOKIE_NAME + "=") > 1:
            # Two session cookies: the cookie parser would silently pick one. Refuse instead of guessing.
            return _refused("more than one session cookie", 400)
        token = request.cookies.get(COOKIE_NAME)
        sess = store.get_session(token, now) if token else None
        env["session"], env["session_token"] = sess, token if sess else None
        if (method, path) in PUBLIC or (method == "GET" and path.startswith("/gateway/static/")):
            return None
        if sess is None:
            return _unauthenticated(path)
        sent = str(request.headers.get("X-CSRF-Token", "") or "")
        if unsafe and not (sent and hmac.compare_digest(sent, sess["csrf_token"])):
            return _refused("missing or invalid CSRF token")
        if sess["stage"] != "active":
            if path in PENDING_ALLOWED:
                return None
            if _is_api(path):
                return _json({"success": False, "authenticated": False, "error": "finish two-factor sign-in"}, 401)
            if store.totp_status(sess["user_id"]) != "enrolled":
                return _redirect("/gateway/enrol")
            return _unauthenticated(path)
        # Phase 9: anything but exactly "member" is a viewer (fail closed). A viewer's request is matched after
        # routing, on the registered rule, against the viewer table.
        kind = sess.get("kind")
        member = kind == MEMBER
        rule = None
        if not member:
            route, _kwargs = app._match(path, method)
            rule = route.rule if route is not None else None
        # A Financial Insight page left open polls in the background; those requests must not keep the session
        # (or the worker) alive, so an idle tab signs out like any other. Only /insights/ requests (and a viewer's
        # status poll) may say so.
        # Session activity policy (owner decision R1214 W0-02, 2026-12-16): a key press, click or tap, the tab coming
        # back into view, and scrolling (wheel, trackpad or scroll bar) count as activity. The pages turn activity into
        # at most one plain request a minute (frontend/shared/session_warning.js); background polls never count, and
        # the 15-minute idle and 12-hour absolute limits are unchanged.
        background = ((cfg.insights and _is_insights_path(path)) or (not member and rule == STATUS_RULE)) \
            and str(request.headers.get(BACKGROUND_POLL_HEADER, "") or "").strip() == "1"
        env["gateway_background_poll"] = background
        if not background:
            store.touch_session(token, now)
        ident = Identity(sess["user_id"], sess["username"], sess["display_name"], sess["role"],
                         kind if isinstance(kind, str) else "")
        env["gateway_identity"] = ident
        if sess["must_change"] and path not in MUST_CHANGE_ALLOWED:
            if _is_api(path):
                return _json({"success": False, "must_change": True, "error": "choose a new password first"}, 409)
            return _redirect("/gateway/account")
        if not member:
            # The viewer branch (C1): before the admin check, the gateway-path return and the forward, so nothing
            # below it, and no worker, ever sees a viewer's request. Body limit stays at the gateway's 32 KiB.
            return _viewer_gate(path, method, rule)
        if is_admin_path(path) and not ident.is_admin:
            return _refused("admins only")
        if _is_gateway_path(path):
            if app._match(path, method)[0] is None:
                # Answered here rather than by the router, so an unknown gateway path gets the gateway's headers
                # (no-store, the CSP, frame and referrer) like every other gateway response (C25).
                return _refused("Not found", 404)
            return None
        env["gateway_body_limit"] = cfg.proxy_body_bytes
        if env.get("gateway_preflight"):
            return None
        if cfg.insights and _is_insights_path(path):
            early = _insights_entry(path, method, token, now)
            if early is not None:
                return early
        return up.forward(request._get(), ident)  # the Phase 3 seam

    def _viewer_gate(path: str, method: str, rule: str | None) -> Response | None:
        request.environ["gateway_viewer"] = True  # every response to a viewer gets the protective headers (C25)
        if viewer_may(method, rule):
            return None
        if _is_api(path):
            return Response(NOT_AVAILABLE_BODY, status=404, content_type="application/json")
        return _redirect(VIEWER_HOME)

    def _insights_entry(path: str, method: str, token: str, now: float) -> Response | None:
        """``/insights`` -> ``/insights/`` (relative URLs need the slash), and one audit event per session."""
        if path == INSIGHTS_PREFIX and method in ("GET", "HEAD"):
            query = str(request.query_string or "")
            return _redirect(INSIGHTS_PREFIX + "/" + ("?" + query if query else ""))
        if path == INSIGHTS_PREFIX + "/" and method == "GET" and token not in insights_audited:
            if len(insights_audited) >= _AUDITED_SESSIONS_MAX:
                insights_audited.clear()
            insights_audited.add(token)
            store.audit("insights_opened", now=now, actor=_actor(), details=path)  # the path only, never data
        return None

    @app.after_request
    def _headers(resp: Response) -> Response:
        resp.headers.setdefault("X-Content-Type-Options", "nosniff")
        if request.environ.get("listener") == "funnel":
            resp.headers.setdefault("Strict-Transport-Security", "max-age=31536000")
        if (_is_gateway_path(request.path) or request.environ.get("gateway_viewer")
                or resp.status_code in (302, 401, 403, 409, 421, 429)):
            resp.headers["Cache-Control"] = "no-store"
            resp.headers["X-Frame-Options"] = "DENY"
            resp.headers["Referrer-Policy"] = "no-referrer"
            resp.headers["Content-Security-Policy"] = CSP
        return resp

    @app.errorhandler(Exception)
    def _unhandled(exc):
        error_id = secrets.token_hex(6)
        LOG.error("gateway error %s", error_id, exc_info=exc)
        return _json({"success": False, "error": "Something went wrong.", "error_id": error_id}, 500)

    # Registered after the catch-all: handlers are tried newest first.
    @app.errorhandler(_Refusal)
    def _refusal(exc):
        return exc.response

    @app.errorhandler(HashBusyError)
    def _hash_busy(_exc):
        resp = _refused("The server is busy. Try again in a moment.", 503)
        resp.headers["Retry-After"] = "5"
        return resp

    # ---- pages ----
    @app.route("/login", methods=["GET"])
    def login_page():
        sess = request.environ.get("session")
        if sess and sess["stage"] == "active":
            return _redirect(safe_next(request.args.get("next")))
        return _page(PAGES["login"])

    @app.route("/gateway/enrol", methods=["GET"])
    def enrol_page():
        sess = request.environ["session"]
        if sess["stage"] == "active" or store.totp_status(sess["user_id"]) == "enrolled":
            return _redirect("/")
        return _page(PAGES["enrol"])

    @app.route("/gateway/account", methods=["GET"])
    def account_page():
        return _page(PAGES["account"])

    @app.route("/gateway/users", methods=["GET"])
    def users_page():
        """The old Users page was removed (Wave 6): people are managed in the Admin console; old links land there."""
        return _redirect("/gateway/admin#users")

    def _file_page(path: Path, ctype: str) -> Response:
        key = str(path)
        if key not in page_cache:
            try:
                page_cache[key] = path.read_text(encoding="utf-8")
            except OSError:
                LOG.error("admin console file missing: %s", path.name)
                return _refused("Not found", 404)
        return Response(page_cache[key], content_type=ctype)

    @app.route("/gateway/static/<name>", methods=["GET"])
    def static_file(name: str):
        if name not in STATIC:
            return _refused("Not found", 404)
        return _page(name)

    # ---- sign-in ----
    def _throttled(now: float, username: str) -> Response | None:
        wait = signin.retry_after(request.environ["client_ip"], username, now)
        if wait <= 0:
            return None
        store.audit("login throttled", now=now, actor=_actor(), details=f"{math.ceil(wait)} s")
        resp = _refused("Too many attempts. Try again shortly.", 429)
        resp.headers["Retry-After"] = str(max(1, math.ceil(wait)))
        return resp

    def _count_failure(now: float, username: str) -> None:
        surge = signin.record(request.environ["client_ip"], username, now)
        if surge is not None:  # detection only, once per window; nobody is refused for it
            store.audit("login failure surge", now=now, actor=_actor(),
                        details=f"{surge} failures in {round(cfg.throttle_window)} s")

    def _body(now: float | None = None, username: str = "") -> dict:
        """The JSON object body (``{}`` when there is none); any other JSON value is a 400 (SEC-11).

        With ``now`` (a pre-auth route) the bad request is first checked against, then counted toward, the sign-in
        throttle, so a client cannot use it to skip the throttle."""
        body = request.get_json(silent=True)
        if body is None or isinstance(body, dict):
            return body or {}
        if now is not None:
            refused = _throttled(now, username)
            if refused is not None:
                raise _Refusal(refused)
            _count_failure(now, username)
        raise _Refusal(_refused("Request body must be a JSON object.", 400))

    @app.route("/api/auth/login", methods=["POST"])
    def login():
        now = clock()
        body = _body(now)
        username = login_username(body.get("username"))
        refused = _throttled(now, username)
        if refused is not None:
            return refused
        check = store.verify_password(username, str(body.get("password") or ""), now, request.environ["client_ip"])
        if not check.ok:
            _count_failure(now, username)
            event = "account locked" if check.reason == "locked" else "login failed"
            # W4-11: a name that matches no account is not stored (it is often a password typed in the wrong box).
            logged = username if check.user_id is not None else UNKNOWN_USERNAME
            store.audit(event, now=now, actor=_actor(check.user_id, logged), details=f"reason {check.reason}")
            return _refused(LOGIN_ERROR, 401)
        old = request.environ.get("session_token")
        if old:
            store.end_session(old)
        token, csrf = store.create_session(check.user_id, "pending", now, request.environ["client_ip"])
        store.audit("password accepted", now=now, actor=_actor(check.user_id, username))
        resp = _json({"success": True, "next": "totp" if store.totp_status(check.user_id) == "enrolled" else "enrol",
                      "csrf_token": csrf})
        resp.headers["Set-Cookie"] = _session_cookie(token)
        return resp

    def _pending_user() -> tuple[dict, str] | Response:
        sess = request.environ["session"]
        if sess["stage"] != "pending":
            return _refused("already signed in", 409)
        return sess, request.environ["session_token"]

    def _promote(sess: dict, token: str, now: float, event: str) -> Response:
        # W3-09: counted before touch_login moves last_login_at, so the person hears of codes tried since last time.
        failed_codes = store.second_factor_failures_since_last_login(sess["user_id"])
        new_token, csrf = store.rotate_session(token, "active", now)
        store.touch_login(sess["user_id"], now, request.environ["client_ip"])
        actor = _actor(sess["user_id"], sess["username"])
        store.audit(event, now=now, actor=actor)
        store.audit("login succeeded", now=now, actor=actor)
        resp = _json({"success": True, "csrf_token": csrf, **({"failed_code_attempts": failed_codes} if failed_codes else {})})
        resp.headers["Set-Cookie"] = _session_cookie(new_token)
        return resp

    def _code_failed(sess: dict, now: float) -> Response:
        _count_failure(now, sess["username"])
        locked = store.record_failure(sess["user_id"], now, request.environ["client_ip"])
        actor = _actor(sess["user_id"], sess["username"])
        store.audit("totp failed", now=now, actor=actor)
        escalated = store.escalate_second_factor_lock(sess["user_id"], now)  # W3-09
        if escalated:
            store.audit("account locked", now=now, actor=actor,
                        details=f"reason repeated totp failures, {int(escalated // 60)} min")
        # A source with a recent completed sign-in is exempt from the account-wide lock, so it keeps its session.
        if locked or (escalated and store.is_locked(sess["user_id"], now, request.environ["client_ip"])):
            if locked:
                store.audit("account locked", now=now, actor=actor, details="reason totp")
            store.end_session(request.environ["session_token"])
            resp = _json({"success": False, "authenticated": False, "error": LOGIN_ERROR}, 401)
            resp.headers["Set-Cookie"] = _clear_cookie()
            return resp
        return _refused(CODE_ERROR, 400)

    def _enrol_code_failed(sess: dict, now: float) -> Response:
        """A wrong enrollment code counts like a wrong password or TOTP code (sign-in throttle and per-source lock)."""
        _count_failure(now, sess["username"])
        locked = store.record_failure(sess["user_id"], now, request.environ["client_ip"])
        actor = _actor(sess["user_id"], sess["username"])
        store.audit("enrol code failed", now=now, actor=actor)
        if locked:
            store.audit("account locked", now=now, actor=actor, details="reason enroll code")
            store.end_session(request.environ["session_token"])
            resp = _json({"success": False, "authenticated": False, "error": LOGIN_ERROR}, 401)
            resp.headers["Set-Cookie"] = _clear_cookie()
            return resp
        return _json({"success": False, "enrol_code_required": True,
                      "error": "That enrollment code is not right, or it has expired."}, 403)

    def _code_step(enrolled: bool, event: str) -> Response:
        pending = _pending_user()
        if isinstance(pending, Response):
            return pending
        sess, token = pending
        now = clock()
        refused = _throttled(now, sess["username"])
        if refused is not None:
            return refused
        if store.is_locked(sess["user_id"], now, request.environ["client_ip"]):
            store.end_session(token)
            return _json({"success": False, "authenticated": False, "error": LOGIN_ERROR}, 401)
        if (store.totp_status(sess["user_id"]) == "enrolled") != enrolled:
            return _refused("wrong two-factor step", 409)
        code = str(_body(now, sess["username"]).get("code") or "")
        ok = (store.verify_totp if enrolled else store.confirm_totp)(sess["user_id"], code, now)
        if ok and not enrolled:
            store.spend_enrol_code(sess["user_id"], now=now, actor=_actor(sess["user_id"], sess["username"]))
        return _promote(sess, token, now, event) if ok else _code_failed(sess, now)

    @app.route("/api/auth/totp/verify", methods=["POST"])
    def totp_verify():
        return _code_step(True, "totp verified")

    @app.route("/api/auth/totp/enrol/confirm", methods=["POST"])
    def totp_enrol_confirm():
        return _code_step(False, "totp enrolled")

    @app.route("/api/auth/totp/enrol/start", methods=["POST"])
    def totp_enrol_start():
        pending = _pending_user()
        if isinstance(pending, Response):
            return pending
        sess, _token = pending
        now = clock()
        refused = _throttled(now, sess["username"])
        if refused is not None:
            return refused
        # SEC-04: the temporary password alone is not enough; the admin-issued one-time code is also required.
        code = str(_body(now, sess["username"]).get("enrol_code") or "")
        if store.enrol_code_state(sess["user_id"], now) != "active":
            return _json({"success": False, "enrol_code_required": True,
                          "error": "Ask your administrator for a new enrollment code."}, 403)
        if not store.verify_enrol_code(sess["user_id"], code, now):
            return _enrol_code_failed(sess, now)
        try:
            secret = store.begin_totp_enrolment(sess["user_id"], now)
        except ValueError as exc:
            return _refused(str(exc), 409)
        uri = totp.provisioning_uri(secret, sess["username"])
        return _json({"success": True, "secret": secret, "otpauth_uri": uri, "qr_svg_data_uri": qr_svg_data_uri(uri)})

    @app.route("/api/auth/logout", methods=["POST"])
    def logout():
        sess = request.environ["session"]
        store.end_session(request.environ["session_token"])
        store.audit("logout", now=clock(), actor=_actor(sess["user_id"], sess["username"]))
        member = sess.get("kind") == MEMBER
        if member:
            _notify("signed_out", sess["user_id"], store.count_user_sessions(sess["user_id"], clock()), member=True)
        resp = _json({"success": True, "logged_out": True})
        resp.headers["Set-Cookie"] = _clear_cookie()
        if not member:
            resp.headers["Clear-Site-Data"] = '"cache"'  # a shared computer keeps no copy of a record (C26)
        return resp

    @app.route("/api/auth/session", methods=["GET"])
    def session_info():
        sess = request.environ.get("session")
        if not sess:
            # "insights" here only says the server offers Financial Insight, so the sign-in page can show its app choice.
            return _json({"success": False, "authenticated": False, "insights": bool(cfg.insights)}, 401)
        member = sess.get("kind") == MEMBER
        return _json({
            "success": True, "authenticated": sess["stage"] == "active", "stage": sess["stage"],
            "csrf_token": sess["csrf_token"], "insights": bool(cfg.insights and member and sess["stage"] == "active"),
            "shared_views": bool(cfg.shared_views and member and sess["stage"] == "active"),
            "kind": MEMBER if member else "viewer",
            # Seconds left before the session's 12-hour limit, so a page can warn before it (W2-07). Not the account's
            # expiry, which a member never sees (tests/test_gateway_admin_phase2_functional.py): no "expires" key.
            "session_seconds_left": max(0, int(float(sess["expires_at"]) - clock())),
            "user": {"id": sess["user_id"], "username": sess["username"], "display_name": sess["display_name"],
                     "role": sess["role"], "must_change": bool(sess["must_change"])},
        })

    @app.route("/api/auth/password", methods=["POST"])
    def change_password():
        ident: Identity = request.environ["gateway_identity"]
        now = clock()
        # SEC-10: the same throttle and lock as sign-in, checked before the current password is tried, so a stolen
        # session cannot guess it without limit and a locked source is refused even with the right one.
        blocked = _throttled(now, ident.username)
        if blocked is None and store.is_locked(ident.user_id, now, request.environ["client_ip"]):
            blocked = _refused("Too many attempts. Try again shortly.", 429)
            blocked.headers["Retry-After"] = str(int(access_core.LOCK_SECONDS))
        if blocked is not None:
            return blocked
        body = _body(now, ident.username)
        if not store.check_current_password(ident.user_id, str(body.get("current") or "")):
            _count_failure(now, ident.username)
            store.record_failure(ident.user_id, now, request.environ["client_ip"])
            return _refused("Your current password is not right.", 400)
        try:
            store.set_password(ident.user_id, str(body.get("new") or ""), must_change=False, now=now, actor=_actor(),
                               event="password changed", keep_session=request.environ["session_token"])
        except ValueError as exc:
            return _refused(str(exc), 400)
        return _json({"success": True})

    # ---- admin (the gate has already checked the role) ----
    def _enrol_code_fields(uid: int) -> dict:
        """The one-time enrollment code for an account that still has to enroll (SEC-04); {} for an enrolled one."""
        if store.totp_status(uid) == "enrolled":
            return {}
        return {"enrol_code": store.issue_enrol_code(uid, now=clock(), actor=_actor()),
                "enrol_code_minutes": ENROL_CODE_SECONDS // 60}

    def _admin_call(fn: Callable[[], object], after: Callable[[object], str | None] | None = None) -> Response:
        try:
            result = fn()
        except LastAdminError as exc:
            return _json({"success": False, "last_admin": True, "error": str(exc)}, 409)
        except LookupError:
            return _refused("no such user", 404)
        except ValueError as exc:
            return _refused(str(exc), 400)
        warning = after(result) if after is not None else None
        extra = {"warning": warning} if warning else {}
        return _json({"success": True, **(result if isinstance(result, dict) else {}), **extra})

    @app.route("/api/auth/admin/users", methods=["GET"])
    def admin_users():
        return _json({"success": True, "users": store.list_users(now=clock())})

    @app.route("/api/auth/admin/users", methods=["POST"])
    def admin_create_user():
        b = _body()

        def create() -> dict:
            uid = store.create_user(
                str(b.get("username") or ""), str(b.get("display_name") or ""), str(b.get("role") or "user"),
                str(b.get("temp_password") or ""), now=clock(), actor=_actor(), must_change=True)
            return {"id": uid, **_enrol_code_fields(uid)}
        return _admin_call(create, after=lambda r: _notify("user_created", r["id"], member=True))

    @app.route("/api/auth/admin/users/<int:uid>/role", methods=["POST"])
    def admin_role(uid: int):
        role = str(_body().get("role") or "")
        return _admin_call(lambda: store.set_role(uid, role, now=clock(), actor=_actor()))

    @app.route("/api/auth/admin/users/<int:uid>/disabled", methods=["POST"])
    def admin_disabled(uid: int):
        disabled = _body().get("disabled")
        if not isinstance(disabled, bool):
            return _refused("disabled must be true or false", 400)
        return _admin_call(lambda: store.set_disabled(uid, disabled, now=clock(), actor=_actor()),
                           after=lambda _r: _notify("user_disabled", uid, disabled))

    def _delete_account(uid: int) -> Response:
        """Delete an account. Captured first: whether it had a workspace, and the bodies of the shares it owns (the
        rows cascade with the account; the bodies are removed here, with the sweep as the backstop, C36)."""
        was_member = store.is_member(uid)
        owned = [r["id"] for r in shares.owner_list(uid, clock())] if was_member else []

        def after(_r):
            for sid in owned:
                shares.delete_body(sid)
            return _notify("user_deleted", uid, member=was_member)
        return _admin_call(lambda: store.delete_user(uid, now=clock(), actor=_actor()), after=after)

    @app.route("/api/auth/admin/users/<int:uid>/delete", methods=["POST"])
    def admin_delete(uid: int):
        return _delete_account(uid)

    @app.route("/api/auth/admin/users/<int:uid>/unlock", methods=["POST"])
    def admin_unlock(uid: int):
        return _admin_call(lambda: store.unlock(uid, now=clock(), actor=_actor()))

    @app.route("/api/auth/admin/users/<int:uid>/reset-password", methods=["POST"])
    def admin_reset_password(uid: int):
        temp = str(_body().get("temp_password") or "")

        def reset() -> dict:
            store.set_password(uid, temp, must_change=True, now=clock(), actor=_actor(), event="password reset")
            return _enrol_code_fields(uid)
        return _admin_call(reset)

    @app.route("/api/auth/admin/users/<int:uid>/reset-totp", methods=["POST"])
    def admin_reset_totp(uid: int):
        def reset() -> dict:
            store.reset_totp(uid, now=clock(), actor=_actor())
            return _enrol_code_fields(uid)
        return _admin_call(reset)

    @app.route("/api/auth/admin/users/<int:uid>/enrol-code", methods=["POST"])
    def admin_enrol_code(uid: int):
        """Issue a fresh one-time enrollment code (SEC-04); shown to the admin once, never stored in clear."""
        return _admin_call(lambda: _enrol_code_fields(uid))

    @app.route("/api/auth/admin/health", methods=["GET"])
    def admin_health():
        """Admin-only (the gate above): loopback proves nothing behind Funnel, and workers can reach loopback."""
        try:
            payload = health() if health is not None else {"status": "unknown", "warnings": ["health provider not connected"]}
        except Exception:
            LOG.exception("health report failed")
            return _json({"success": False, "error": "the health report could not be built"}, 500)
        sign_in = signin.surge.status(clock())
        warnings = list(payload.get("warnings") or [])
        if sign_in["high"]:
            warnings.append(f"many failed sign-ins: {sign_in['failures_in_window']} in the last "
                            f"{sign_in['window_seconds']} s (no one is refused for it; see the audit log)")
        status = "warning" if warnings and payload.get("status") == "ok" else payload.get("status")
        return _json({"success": True, **payload, "status": status, "warnings": warnings, "sign_in": sign_in})

    @app.route("/api/auth/admin/audit", methods=["GET"])
    def admin_audit():
        try:
            limit = int(request.args.get("limit") or 200)
        except (TypeError, ValueError):
            limit = 200
        return _json({"success": True, "events": store.read_audit(limit=limit)})

    def _plan_links():
        """Plan links need the supervisor's workspaces; a gateway without --data-root has none."""
        if lifecycle is None or not hasattr(lifecycle, "workspace") or not hasattr(lifecycle, "config"):
            return None
        from .plan_links import PlanLinks  # noqa: PLC0415
        return PlanLinks(store, data_root=lifecycle.config.data_root, workspace=lifecycle.workspace,
                         stop_worker=lifecycle.stop)

    register_admin_console(app, store, clock=clock, actor=_actor, admin_call=_admin_call, notify=_notify,
                           refused=_refused, page=_page, file_page=_file_page, json_response=_json,
                           delete_account=_delete_account, shared_views=cfg.shared_views,
                           max_viewers_per_sponsor=cfg.max_viewers_per_sponsor, enrol_fields=_enrol_code_fields,
                           plan_links=_plan_links())
    register_viewer_api(app, store, shares, enabled=cfg.shared_views, clock=clock, actor=_actor, page=_page,
                        file_page=_file_page, json_response=_json)
    register_share_routes(app, store, shares, publisher, enabled=cfg.shared_views, clock=clock, actor=_actor,
                          page=_page, file_page=_file_page, json_response=_json)
    app.share_store = shares
    return app
