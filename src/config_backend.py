from __future__ import annotations
"""Local-only configuration backend for v11.

The plan rows are read from the active plan file (``plan.rpx``, ``src/active_plan.py``):
``load_active_config`` returns its sectioned view with the runtime Market Pricing settings
(``app.db``, ``system_config``) and the engine-knob code defaults (``engine_defaults``) merged in.
Nothing mirrors plan data into CSV, JSON or YAML files any more (WP4.5); CSV import/export
is ``csv_exchange`` (WP9). The legacy local database is not read here any more: its
snapshots, prices and build events move into ``app.db`` once at startup
(``src/legacy_store_migration.py``, R1128-ARC-03); its ``client_files`` are not read
(the one-time legacy converter was removed in Wave 5). Compatibility functions keep older route call sites working, but all
identity/client arguments are ignored and resolved to the single local plan.
"""

import hashlib
import json
import os
from pathlib import Path
from typing import Dict, Tuple, Optional as _Optional

from .engine_defaults import with_engine_defaults
from .system_config import load_system_config
from . import platform_runtime

# PROJECT_ROOT stays the code/package root (read-only assets). Writable data
# (input/, local_state/) hangs off the workspace root, which equals the package
# root on desktop and app-private storage on mobile.
PROJECT_ROOT = platform_runtime.package_root()
SettingMap = Dict[str, Dict[str, Dict[str, str]]]

# Runtime settings (app.db) the engine reads from the plan view; they win over plan rows.
SYSTEM_CONFIG_SECTIONS = {"Market Pricing"}
# The backend name the config payloads report: the plan file is a SQLite database.
ACTIVE_BACKEND = "SQLITE"


def setting(data: SettingMap, section: str, subsection: str, label: str, default: str = "") -> str:
    return data.get(section, {}).get(subsection, {}).get(label, default)


def _merge_system_config_sections(data: SettingMap, system_data: SettingMap) -> SettingMap:
    merged: SettingMap = {sec: {sub: dict(vals) for sub, vals in subs.items()} for sec, subs in data.items()}
    for sec in SYSTEM_CONFIG_SECTIONS:
        if sec in system_data:
            merged.setdefault(sec, {})
            for sub, values in system_data[sec].items():
                merged[sec].setdefault(sub, {}).update(values)
    return merged


def load_active_config() -> Tuple[SettingMap, Dict[str, str]]:
    """The active plan's sectioned rows with runtime settings and engine defaults, plus meta.

    Reads ``plan_rows`` of the active plan file (``active_plan.active_plan_data``), overlays the
    runtime Market Pricing settings and fills every engine knob the plan does not hold from
    ``engine_defaults``. ``meta['plan_db']`` is the plan file the build checkpoints and
    snapshots; ``meta['app_db']`` the settings database (KPI and build history included).
    """
    from .active_plan import active_plan_data, active_plan_path
    from .app_state import app_store_path
    app_db = app_store_path()
    system_data = load_system_config(app_db)
    plan_db = active_plan_path()
    data = with_engine_defaults(_merge_system_config_sections(active_plan_data(), system_data))
    return data, {"backend": ACTIVE_BACKEND, "path": str(plan_db), "plan_db": str(plan_db),
                  "app_db": str(app_db), "workspace_id": "local", "client_id": "local"}


# Compatibility functions for older route call sites. They are local-only and do not create hosted identities.
def token_hash(token: str) -> str:
    return hashlib.sha256(str(token or "").encode("utf-8")).hexdigest()

def create_user(*args, **kwargs) -> dict:
    return {"user_id": "local", "email": "local", "role": "advisor", "active": 1}

def create_api_token(*args, **kwargs) -> dict:
    return {"token": "", "token_hash": "", "user_id": "local", "role": "advisor"}

def lookup_api_token(*args, **kwargs) -> _Optional[dict]:
    return None
