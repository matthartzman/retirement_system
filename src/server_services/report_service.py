from __future__ import annotations

"""Feature-owned report/download/history service helpers.

This module keeps report-result behavior independent from the HTTP runtime.  It
knows how to locate build artifacts, read the Results Explorer workbook model,
and manage the small local build-history file.  Route modules remain responsible
for permissions, request parsing, JSON/file response serialization, and audits.
"""

from datetime import datetime
from pathlib import Path
from typing import Any

from .. import active_plan
from ..report_package import REPORT_PACKAGE_SCHEMA
from ..system_config import (
    load_system_config,
    upsert_system_setting,
    workbook_desktop_download_folder,
    workbook_filename_root,
)


def resolve_output_file(output_dir: Path, name: str, fallback_output_dir: Path | None = None) -> Path:
    """Return the preferred existing output file path, or the primary path.

    The returned path may not exist; callers can use this for consistent error
    messages without duplicating local/non-local fallback rules in route files.
    """
    primary = output_dir / name
    if primary.exists() or fallback_output_dir is None:
        return primary
    fallback = fallback_output_dir / name
    return fallback if fallback.exists() else primary


def downloadable_artifact(name: str, output_dir: Path, fallback_output_dir: Path | None = None) -> tuple[dict[str, Any], int]:
    path = resolve_output_file(output_dir, name, fallback_output_dir)
    if path.exists() and path.is_file():
        return {"success": True, "path": str(path), "name": name}, 200
    return {"success": False, "error": f"{name} not found; run build first", "name": name, "path": str(path)}, 404


def workbook_download_filename(now: datetime | None = None, config_path: Path | str | None = None) -> str:
    """The name presented to the browser/desktop app for a workbook download.

    Distinct from the on-disk artifact name ("retirement_plan.xlsx", which
    never changes) -- this is what the user actually sees, so it carries a
    configurable root plus a build-time timestamp instead of the same
    generic name on every download.
    """
    data = load_system_config(config_path)
    root = workbook_filename_root(data)
    stamp = (now or datetime.now()).strftime("%Y%m%d %H%M")
    return f"{root} {stamp}.xlsx"


def workbook_download_settings_payload(config_path: Path | str | None = None) -> dict[str, Any]:
    data = load_system_config(config_path)
    return {
        "success": True,
        "filename_root": workbook_filename_root(data),
        "desktop_download_folder": workbook_desktop_download_folder(data),
    }


def save_workbook_download_settings(body: dict[str, Any], config_path: Path | str | None = None) -> tuple[dict[str, Any], int]:
    path = Path(config_path) if config_path is not None else None  # an app.db; None = this install's
    if "filename_root" in body:
        # The root goes into a Content-Disposition header: no control characters, quotes or separators.
        root = "".join(c for c in str(body.get("filename_root") or "") if c.isprintable() and c not in '"\\/').strip()
        if not root:
            return {"success": False, "error": "filename_root cannot be blank"}, 400
        upsert_system_setting(path, "Downloads", "filename_root", root, units="text", notes="The start of the name given to downloaded workbooks.")
    if "desktop_download_folder" in body:
        folder = str(body.get("desktop_download_folder") or "").strip()
        upsert_system_setting(path, "Downloads", "desktop_download_folder", folder, units="path", notes="Desktop app only: folder workbook downloads are saved to. Blank uses the OS Downloads folder.")
    return workbook_download_settings_payload(path), 200


def detailed_results_payload(
    *,
    output_dir: Path,
    fallback_output_dir: Path | None = None,
    mode: str = "full",
    sheet_name: str = "",
) -> tuple[dict[str, Any], int]:
    try:
        from ..detailed_results import workbook_detailed_results, workbook_detailed_index, workbook_detailed_sheet

        workbook_path = resolve_output_file(output_dir, "retirement_plan.xlsx", fallback_output_dir)
        if mode == "index":
            payload = workbook_detailed_index(workbook_path)
        elif mode == "sheet":
            payload = workbook_detailed_sheet(workbook_path, sheet_name or "")
        else:
            payload = workbook_detailed_results(workbook_path)
    except Exception as exc:
        return {"success": False, "error": str(exc), "sheets": [], "categories": []}, 500
    return payload, 200 if payload.get("success") else 404


def report_package_payload() -> tuple[dict[str, Any], int]:
    row = active_plan.read_build_results()
    package = (row or {}).get("package")
    if package and package.get("schema") == REPORT_PACKAGE_SCHEMA:
        return package, 200
    return {
        "success": False,
        "schema": REPORT_PACKAGE_SCHEMA,
        "error": "No report package stored; run build first",
    }, 404


def _history_scope(output_dir: Path) -> str:
    return str(output_dir)


def read_history_payload(output_dir: Path) -> tuple[list[Any], int]:
    try:
        from ..app_state import open_app_store

        with open_app_store() as store:
            return store.run_history(_history_scope(output_dir)), 200
    except Exception:
        return [], 200


def append_history_payload(output_dir: Path, entry: Any, *, limit: int = 50) -> tuple[dict[str, Any], int]:
    try:
        from ..app_state import open_app_store

        with open_app_store() as store:
            count = store.append_run_history(
                _history_scope(output_dir), entry if isinstance(entry, dict) else {"value": entry}, limit=limit
            )
        return {"success": True, "count": count}, 200
    except Exception as exc:
        return {"success": False, "error": str(exc)}, 500


def local_output_file_payload(output_dir: Path, filename: str) -> tuple[dict[str, Any], int]:
    """Validate that a requested file is inside output_dir and exists."""
    root = output_dir.resolve()
    try:
        requested = (root / filename).resolve()
    except (OSError, ValueError):  # an embedded NUL or a name Windows cannot resolve
        return {"success": False, "error": "Only local output files may be served"}, 400
    try:
        requested.relative_to(root)
    except Exception:
        return {"success": False, "error": "Only local output files may be served", "filename": filename}, 403
    if not requested.exists() or not requested.is_file():
        return {"success": False, "error": "File not found", "filename": filename, "path": str(requested)}, 404
    return {"success": True, "path": str(requested), "filename": filename, "root": str(root)}, 200
