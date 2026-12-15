"""Who may vouch for a client address (W2-12, review SEC-08).

Tailscale Funnel and Serve reach the loopback listeners from ``tailscaled.exe`` and append the real client to
``X-Forwarded-For``. Any other local process can open the same port and write whatever header it likes, so a listener
that sits behind Funnel trusts the header only when the TCP peer's owning process is ``tailscaled.exe`` in a Program
Files folder (a path a worker account cannot write to).

A server opts in by setting ``forwarder_check``; ``LocalHTTPServer`` then records the verdict for the request thread, and
``access_core.forwarded_client_ip`` reads it. With no check configured (tests, the local listeners) nothing changes. On a
platform that cannot answer (not Windows) the check is left unset, so behaviour there is as before; on Windows a lookup that
fails counts as untrusted.
"""
from __future__ import annotations

import logging
import ntpath
import os
import threading
from typing import Callable

LOG = logging.getLogger("retirement.peer_trust")

#: Reported as the client address when a forwarded address came from a peer that may not vouch for it.
UNTRUSTED_SOURCE = "untrusted-local"
TAILSCALE_DAEMON = "tailscaled.exe"

_state = threading.local()


def set_verdict(trusted: bool | None) -> None:
    """Record, for the current request thread, whether the TCP peer may vouch for ``X-Forwarded-For`` (None: no policy)."""
    _state.trusted = trusted


def forwarded_trusted() -> bool:
    """True when this thread's request may use ``X-Forwarded-For`` (also when no policy applies)."""
    return getattr(_state, "trusted", None) is not False


def _program_files_dirs() -> list[str]:
    dirs = [os.environ.get("ProgramFiles", r"C:\Program Files"), os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"),
            os.environ.get("ProgramW6432", "")]
    return [ntpath.normcase(ntpath.normpath(d)) for d in dirs if d]


def is_tailscale_image(path: str) -> bool:
    """True for ``<Program Files>\\...\\tailscaled.exe``."""
    norm = ntpath.normcase(ntpath.normpath(path or ""))
    if ntpath.basename(norm) != TAILSCALE_DAEMON:
        return False
    return any(norm.startswith(root + "\\") for root in _program_files_dirs())


def tailscale_peer(client_address: tuple, server_address: tuple, *, pid_of: Callable[[int, int], int | None] | None = None,
                   image_of: Callable[[int], str] | None = None) -> bool:
    """True when the process that owns the client end of this loopback connection is Tailscale's daemon."""
    try:
        host, client_port = str(client_address[0]), int(client_address[1])
        if host not in ("127.0.0.1", "::1", "::ffff:127.0.0.1"):
            return False
        if pid_of is None or image_of is None:
            from src.gateway import winapi  # noqa: PLC0415

            pid_of, image_of = pid_of or winapi.tcp_connection_pid, image_of or winapi.process_image_path
        pid = pid_of(client_port, int(server_address[1]))
        return pid is not None and is_tailscale_image(image_of(pid))
    except (OSError, ValueError, IndexError, TypeError, ImportError, AttributeError):
        LOG.warning("could not identify the process behind a loopback connection; treating it as not Tailscale", exc_info=True)
        return False


def default_check() -> Callable[[tuple, tuple], bool] | None:
    """The check for a listener behind Funnel on this platform, or None where it cannot be done (not Windows)."""
    return tailscale_peer if os.name == "nt" else None
