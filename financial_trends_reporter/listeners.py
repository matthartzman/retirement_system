"""Which listener a request arrived on, and the checks that keep the two apart.

Tailscale Funnel delivers every internet request from 127.0.0.1, so the client address cannot
tell the owner from a guest. The port is the trust boundary: 5057 (local) and 5058 (remote) each
get their own ``ListenerApp`` wrapper that tags requests, and nothing infers it any other way.
"""
from __future__ import annotations

import subprocess
from typing import Any, Literal

from src.access_core import has_proxy_headers, is_loopback_host, tailscale_serves_port  # noqa: F401 - re-exported
from src.http_runtime.wsgi_facade import HeaderMap, LocalRequest, request

Listener = Literal["local", "remote", "worker"]

# Body limits for the internet-facing listener (W2-11), applied after a header-only check and before any body is read:
# a few KiB before sign-in (a password, a code or a passkey assertion), a small cap once a guest holds a session.
PRE_AUTH_BODY_LIMIT = 8 * 1024
GUEST_BODY_LIMIT = 256 * 1024


class ListenerApp:
    """Wraps the shared app so each request carries ``environ["listener"]``."""

    def __init__(self, app: Any, listener: Listener) -> None:
        self.app = app
        self.listener = listener

    def handle_http(self, method: str, target: str, headers: dict | None = None, body: bytes = b"", remote_addr: str = "127.0.0.1"):
        req = LocalRequest(method, target, HeaderMap(headers or {}), body, remote_addr=remote_addr, environ={"listener": self.listener})
        return self.app.dispatch_request(req)

    def preflight(self, method: str, target: str, headers: dict | None = None, remote_addr: str = "127.0.0.1"):  # noqa: ARG002
        """``(None, body_limit)`` for the hardened server: sized by whether the request carries a live guest session."""
        check = getattr(self.app, "guest_session_check", None)
        signed_in = bool(check and check(HeaderMap(headers or {})))
        return None, (GUEST_BODY_LIMIT if signed_in else PRE_AUTH_BODY_LIMIT)


def current_listener() -> str:
    """"remote" only when the request came through the remote wrapper; a bare app is local."""
    return str(request.environ.get("listener") or "local")


def check_funnel_target(local_port: int = 5057, run=subprocess.run) -> str | None:
    """A message when Tailscale serves or funnels the local port (a misconfiguration), else None.

    Skipped (None) when the ``tailscale`` command is unavailable or its output is unreadable.
    """
    if tailscale_serves_port(local_port, run=run):
        return (f"Tailscale is configured to serve port {local_port}, which has no sign-in. "
                "Run 'tailscale funnel reset' and point Funnel at the remote port only.")
    return None
