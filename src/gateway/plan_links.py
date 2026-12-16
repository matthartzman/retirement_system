"""Link a plan the owner chose to one remote member (owner request 2026-11-30, Wave 6 item 2).

Design (recorded in documentation/SECURITY_MODEL.md, "Plan links"):

- **Copy, not pointer.** The owner puts plan files (``.rpx``) in ``<data-root>/linkable_plans``. Linking copies the
  chosen file into the member's own workspace as ``saved_plans/linked_plan.rpx``. A worker never gets a path outside
  its workspace (every stored path goes through the workspace confinement), so pointing at the owner's file is not
  possible, and two people writing one SQLite file would conflict.
- **Who writes.** Only that member, through their own worker, writes the copy. The owner's file is read once, here,
  and never written. Other members cannot reach it: it is in one workspace only.
- **The member's existing plan** is untouched and stays in their plan list; the linked copy is added and made active
  the next time their planner starts (the worker applies ``local_state/plan_link.json``, see ``apply_plan_link``).
  Re-linking keeps the previous copy as ``linked_plan.replaced_<time>.rpx``. Removing the link takes the copy out of
  their plan list and makes their previous plan active again; the file itself is kept, never deleted.
- **Audit.** ``plan linked`` and ``plan unlinked`` in the gateway audit log, with the file name and the first 12
  hex digits of its SHA-256. The plan's contents are never logged.

Only names are accepted from the browser: one name in the folder, no separators, regular files only.
"""
from __future__ import annotations

import hashlib
import json
import logging

import re
import shutil
from pathlib import Path
from typing import Callable

from . import fsguard

LINK_DIR_NAME = "linkable_plans"
LINKED_FILE = "linked_plan.rpx"
MARKER = Path("local_state") / "plan_link.json"
NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 ._()-]{0,79}\.rpx$")
SQLITE_MAGIC = b"SQLite format 3\x00"


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


LOG = logging.getLogger("retirement.gateway.plan_links")
LINKED_FOLDER_ERROR = "this person's folder has a link where the plan goes, so nothing was changed; see the gateway log"


def _refuse_links(workspace: Path, *paths: Path) -> None:
    """W3-08 (R1214-SEC-04): the gateway account writes here, so a junction a worker planted must not redirect it."""
    for path in paths:
        if fsguard.has_reparse_point(path, workspace):
            LOG.error("plan link refused: %s is or passes through a link (junction or symlink)", path)
            raise ValueError(LINKED_FOLDER_ERROR)


class _Pinned:
    """``fsguard.pinned`` that reports a link found at the handle check as the same refusal as ``_refuse_links``."""

    def __init__(self, path: Path, workspace: Path) -> None:
        self._cm = fsguard.pinned(path, workspace)
        self._path = path

    def __enter__(self):
        try:
            return self._cm.__enter__()
        except fsguard.UnsafePathError as exc:
            LOG.error("plan link refused: %s failed the open-handle check (%s)", self._path, exc)
            raise ValueError(LINKED_FOLDER_ERROR) from exc

    def __exit__(self, *exc):
        return self._cm.__exit__(*exc)


def _write_marker(workspace: Path, data: dict) -> None:
    path = workspace / MARKER
    tmp = path.with_name(path.name + ".tmp")
    _refuse_links(workspace, path.parent, path, tmp)
    path.parent.mkdir(parents=True, exist_ok=True)
    with _Pinned(path.parent, workspace):  # held across the write and the replace (SEC-02)
        _refuse_links(workspace, path, tmp)
        tmp.write_text(json.dumps(data), encoding="utf-8")
        tmp.replace(path)


class PlanLinks:
    """The owner's side: list the linkable plans, link one to a member, remove a link."""

    def __init__(self, store, *, data_root: Path, workspace: Callable[[int], Path], stop_worker: Callable[[int, str], None]):
        self.store = store
        self.folder = Path(data_root) / LINK_DIR_NAME
        self.workspace = workspace
        self.stop_worker = stop_worker

    def available(self) -> list[dict]:
        if not self.folder.is_dir():
            return []
        out = []
        for p in sorted(self.folder.iterdir(), key=lambda x: x.name.lower()):
            if NAME_RE.match(p.name) and p.is_file() and not p.is_symlink():
                out.append({"name": p.name, "size": p.stat().st_size, "modified_at": p.stat().st_mtime})
        return out

    def _source(self, name: object) -> Path:
        if not isinstance(name, str) or not NAME_RE.match(name):
            raise ValueError("choose a plan from the list")
        folder = self.folder.resolve()
        path = (folder / name)
        if path.is_symlink() or not path.is_file() or path.resolve().parent != folder:
            raise ValueError("that plan is no longer in the linkable plans folder")
        with path.open("rb") as fh:
            if fh.read(len(SQLITE_MAGIC)) != SQLITE_MAGIC:
                raise ValueError("that file is not a plan file")
        return path

    def links(self) -> dict[int, dict]:
        return {int(r["user_id"]): {"plan": r["source_name"], "sha256": r["sha256"], "linked_at": r["linked_at"],
                                    "linked_by": r["linked_by"]}
                for r in self.store._read("SELECT * FROM plan_links")}

    def link(self, user_id: int, name: object, *, now: float, actor) -> dict:
        user = self.store.get_user(int(user_id))
        if user is None:
            raise LookupError(user_id)
        if not self.store.is_member(int(user_id)):
            raise ValueError("only a planner member can have a plan; viewers have no planner")
        source = self._source(name)
        digest = _sha256(source)
        workspace = self.workspace(int(user_id))
        dest_dir = workspace / "saved_plans"
        dest = dest_dir / LINKED_FILE
        tmp = dest.with_name(dest.name + ".copying")
        _refuse_links(workspace, dest_dir, dest, tmp, workspace / MARKER)
        self.stop_worker(int(user_id), "plan linked")
        dest_dir.mkdir(parents=True, exist_ok=True)
        with _Pinned(dest_dir, workspace):  # the verified folder is the one written, until the copy is in place
            _refuse_links(workspace, dest, tmp)
            if dest.exists():
                dest.replace(dest_dir / f"linked_plan.replaced_{int(now)}.rpx")
            for suffix in ("-wal", "-shm"):
                dest.with_name(dest.name + suffix).unlink(missing_ok=True)
            shutil.copyfile(source, tmp)
            if _sha256(tmp) != digest:
                tmp.unlink(missing_ok=True)
                raise ValueError("the plan changed while it was being copied; try again")
            tmp.replace(dest)
        _write_marker(workspace, {"action": "activate", "file": f"saved_plans/{LINKED_FILE}",
                                  "name": Path(str(name)).stem})
        by = (getattr(actor, "username", "") or "")[:64]
        with self.store._tx() as conn:
            conn.execute("INSERT INTO plan_links(user_id, source_name, sha256, linked_at, linked_by) VALUES (?,?,?,?,?)"
                         " ON CONFLICT(user_id) DO UPDATE SET source_name=excluded.source_name, sha256=excluded.sha256,"
                         " linked_at=excluded.linked_at, linked_by=excluded.linked_by",
                         (int(user_id), str(name), digest, now, by))
            self.store.audit("plan linked", now=now, actor=actor, target_user_id=int(user_id),
                             target_username=user["username"], details=f"{name} sha256={digest[:12]}", conn=conn)
        return {"plan": str(name), "sha256": digest}

    def unlink(self, user_id: int, *, now: float, actor) -> dict:
        user = self.store.get_user(int(user_id))
        if user is None:
            raise LookupError(user_id)
        current = self.links().get(int(user_id))
        if current is None:
            raise ValueError("this person has no linked plan")
        workspace = self.workspace(int(user_id))
        _refuse_links(workspace, workspace / MARKER)
        self.stop_worker(int(user_id), "plan unlinked")
        _write_marker(workspace, {"action": "release", "file": f"saved_plans/{LINKED_FILE}"})
        with self.store._tx() as conn:
            conn.execute("DELETE FROM plan_links WHERE user_id=?", (int(user_id),))
            self.store.audit("plan unlinked", now=now, actor=actor, target_user_id=int(user_id),
                             target_username=user["username"], details=current["plan"], conn=conn)
        return {}


def apply_plan_link(workspace: Path) -> str:
    """The member's side, run by the worker at start (after provisioning): apply a pending link or removal.

    Returns what was done: ``linked``, ``released`` or ``none``. Plan rows are not touched; only the plan registry
    (which plans are listed, which is active) changes, inside this workspace.
    """
    from src import plan_registry  # noqa: PLC0415 - the worker has pinned the workspace before this runs

    marker = Path(workspace) / MARKER
    try:
        data = json.loads(marker.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return "none"
    if not isinstance(data, dict) or data.get("file") != f"saved_plans/{LINKED_FILE}":
        marker.unlink(missing_ok=True)
        return "none"
    path = Path(workspace) / data["file"]
    state_key = "plans.linked_previous"
    if data.get("action") == "activate" and path.is_file():
        previous = plan_registry.active_record()
        rec = plan_registry.register_plan_file(path, name=f"{data.get('name') or 'Linked plan'} (from the owner)")
        if previous.get("plan_id") != rec["plan_id"]:
            _remember(state_key, previous.get("plan_id"))
        plan_registry.activate(rec["plan_id"])
        done = "linked"
    elif data.get("action") == "release":
        rec = plan_registry.record_for_path(path)
        if rec is not None:
            if plan_registry.active_record().get("plan_id") == rec["plan_id"]:
                back = _recall(state_key)
                ids = {p["plan_id"] for p in plan_registry.list_plans()}
                target = back if back in ids and back != rec["plan_id"] else plan_registry.plan_id_for_path(
                    plan_registry.workspace_plan_file())
                if target:
                    plan_registry.activate(target)
            plan_registry.forget(rec["plan_id"])
        done = "released"
    else:
        done = "none"
    marker.unlink(missing_ok=True)
    return done


def _remember(key: str, value) -> None:
    from src import app_state  # noqa: PLC0415

    with app_state.open_app_store() as store:
        store.set_setting(key, value)


def _recall(key: str):
    from src import app_state  # noqa: PLC0415

    with app_state.open_app_store() as store:
        return store.get_setting(key)


__all__ = ["LINK_DIR_NAME", "LINKED_FILE", "MARKER", "PlanLinks", "apply_plan_link"]
