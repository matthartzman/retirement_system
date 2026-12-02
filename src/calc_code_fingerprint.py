"""A fingerprint of the calculation code, so "the plan changed" and "the app was updated" are told apart.

A build records it in its snapshot. Build preflight compares it with the code on disk now: the reports are stale
because of the plan when the plan state differs, and because of the app when this fingerprint differs. The two
reasons are shown differently (see ``stale_because`` in the build preflight payload).

What counts as calculation code: the projection stages and pipeline, the reporting package, the core module and
the tax modules, plus the version label. A frozen build has no source files, so it falls back to the version and
the executable's size and modified time (a new install changes both). Contents are hashed, not modified times,
so switching branches or touching a file without changing it does not look like an update."""
from __future__ import annotations

import hashlib
import sys
from pathlib import Path

from .version import VERSION

_SRC = Path(__file__).resolve().parent
_PARTS = ("projection_stages", "reporting")
_FILES = ("projection_pipeline.py", "core.py")
_cache: dict[str, object] = {"sig": None, "digest": ""}


def _source_files() -> list[Path]:
    found: list[Path] = [p for name in _PARTS for p in sorted((_SRC / name).rglob("*.py"))] if _SRC.is_dir() else []
    found += [_SRC / n for n in _FILES if (_SRC / n).is_file()]
    found += sorted(p for p in _SRC.glob("*tax*.py") if p.is_file())
    return sorted(set(found))


def calc_code_fingerprint() -> str:
    """Hex digest of the calculation code; recomputed only when a file's size or modified time moves."""
    files = _source_files()
    if not files:  # frozen build, or a stripped install: the executable stands in for the code
        try:
            st = Path(sys.executable).stat()
            return hashlib.sha256(f"{VERSION}|{st.st_size}|{st.st_mtime_ns}".encode()).hexdigest()
        except OSError:
            return ""
    sig = tuple((str(p), p.stat().st_size, p.stat().st_mtime_ns) for p in files)
    if _cache["sig"] != sig:
        h = hashlib.sha256(VERSION.encode())
        for p in files:
            h.update(b"\0" + p.relative_to(_SRC).as_posix().encode() + b"\0")
            h.update(p.read_bytes())
        _cache["sig"], _cache["digest"] = sig, h.hexdigest()
    return str(_cache["digest"])
