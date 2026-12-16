"""Plan links: the owner copies a plan file from <data-root>/linkable_plans into one member's workspace.

Authorization: only an admin can list, set or clear a link; a link reaches exactly one member's workspace; names, not
paths, cross the wire; viewers have no planner. The worker side registers and activates only the copy in its own
workspace and puts the member's previous plan back when the link is removed.
"""
from __future__ import annotations

import json
import os
import shutil
import sqlite3
from pathlib import Path
from types import SimpleNamespace

import pytest

from src.gateway import plan_links as pl
from src.gateway.app import GatewayConfig, GatewayListener, create_gateway_app
from tests.gateway_rig import FUNNEL_PORT, PUBLIC_ORIGIN, Rig

API = "/api/auth/admin/console/plan-links"


class FakeSupervisor:
    def __init__(self, data_root: Path) -> None:
        self.config = SimpleNamespace(data_root=data_root)
        self.stopped: list[tuple[int, str]] = []

    def workspace(self, uid: int) -> Path:
        return self.config.data_root / "users" / str(int(uid))

    def stop(self, uid: int, reason: str = "") -> None:
        self.stopped.append((int(uid), reason))

    def __getattr__(self, name):  # the other lifecycle hooks (user_created, ...) are not under test here
        return lambda *a, **k: None


def _plan_file(path: Path, marker: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.execute("CREATE TABLE meta (k TEXT, v TEXT)")
    conn.execute("INSERT INTO meta VALUES ('fixture', ?)", (marker,))
    conn.commit()
    conn.close()
    return path


@pytest.fixture()
def rig(tmp_path):
    r = Rig(tmp_path)
    r.sup = FakeSupervisor(tmp_path / "data")
    r.app = create_gateway_app(r.store, config=GatewayConfig(public_origins=(PUBLIC_ORIGIN,)),
                               clock=lambda: r.now[0], upstream=r.upstream, lifecycle=r.sup)
    r.funnel = GatewayListener(r.app, "funnel", FUNNEL_PORT)
    r.folder = tmp_path / "data" / pl.LINK_DIR_NAME
    _plan_file(r.folder / "Household A.rpx", "plan-a")
    _plan_file(r.folder / "Second.rpx", "plan-b")
    (r.folder / "notes.txt").write_text("not a plan", encoding="utf-8")
    (r.folder / "fake.rpx").write_text("not sqlite", encoding="utf-8")
    return r


def test_only_admins_reach_plan_links(rig):
    admin, _ = rig.signed_in("root", role="admin")
    user, uid = rig.signed_in("ann")
    assert user.get(API).status_code == 403
    assert user.post(API + "/set", json={"id": uid, "plan": "Household A.rpx"}).status_code == 403
    assert user.post(API + "/clear", json={"id": uid}).status_code == 403
    assert rig.browser(ip="203.0.113.77").get(API).status_code in (302, 401)
    assert not (rig.sup.workspace(uid) / "saved_plans").exists()
    listed = admin.get(API).get_json()
    assert [p["name"] for p in listed["plans"]] == ["fake.rpx", "Household A.rpx", "Second.rpx"]  # names only, .rpx only
    assert listed["links"] == {}


def test_a_link_reaches_exactly_one_member_and_is_audited(rig):
    admin, _ = rig.signed_in("root", role="admin")
    ann = rig.add_user("ann")
    bob = rig.add_user("bob")
    r = admin.post(API + "/set", json={"id": ann, "plan": "Household A.rpx"})
    assert r.status_code == 200, r.get_json()
    copy = rig.sup.workspace(ann) / "saved_plans" / pl.LINKED_FILE
    assert sqlite3.connect(copy).execute("SELECT v FROM meta").fetchone()[0] == "plan-a"
    assert json.loads((rig.sup.workspace(ann) / pl.MARKER).read_text())["action"] == "activate"
    assert not rig.sup.workspace(bob).exists()  # the other member's workspace is never touched
    assert rig.sup.stopped == [(ann, "plan linked")]  # the worker restarts on the copy
    owners = sqlite3.connect(rig.folder / "Household A.rpx")
    assert owners.execute("SELECT v FROM meta").fetchone()[0] == "plan-a"  # the owner's file stays, unchanged
    owners.close()
    links = admin.get(API).get_json()["links"]
    assert list(links) == [str(ann)] and links[str(ann)]["plan"] == "Household A.rpx"
    events = [(e["event"], e["target_username"], e["details"]) for e in rig.store.read_audit()]
    linked = [e for e in events if e[0] == "plan linked"]
    assert linked and linked[0][1] == "ann" and linked[0][2].startswith("Household A.rpx sha256=")
    assert str(rig.folder) not in linked[0][2]  # no paths in the log


def test_relink_keeps_the_previous_copy_and_unlink_releases_it(rig):
    admin, _ = rig.signed_in("root", role="admin")
    ann = rig.add_user("ann")
    assert admin.post(API + "/set", json={"id": ann, "plan": "Household A.rpx"}).status_code == 200
    rig.advance(5)
    assert admin.post(API + "/set", json={"id": ann, "plan": "Second.rpx"}).status_code == 200
    saved = rig.sup.workspace(ann) / "saved_plans"
    assert len(list(saved.glob("linked_plan.replaced_*.rpx"))) == 1
    assert admin.post(API + "/clear", json={"id": ann}).status_code == 200
    assert json.loads((rig.sup.workspace(ann) / pl.MARKER).read_text())["action"] == "release"
    assert (saved / pl.LINKED_FILE).is_file()  # kept: the member may have edited it
    assert admin.get(API).get_json()["links"] == {}
    assert admin.post(API + "/clear", json={"id": ann}).status_code == 400  # nothing to remove


@pytest.mark.parametrize("name", ["../Household A.rpx", "sub/Second.rpx", "C:\\x.rpx", "/etc/x.rpx", "notes.txt",
                                  "fake.rpx", "missing.rpx", "", None, 5, "..\\Second.rpx"])
def test_only_a_plan_file_named_in_the_folder_can_be_linked(rig, name):
    admin, _ = rig.signed_in("root", role="admin")
    ann = rig.add_user("ann")
    r = admin.post(API + "/set", json={"id": ann, "plan": name})
    assert r.status_code == 400
    assert not (rig.sup.workspace(ann) / "saved_plans").exists() and rig.sup.stopped == []


def test_viewers_and_unknown_accounts_cannot_get_a_plan(rig):
    admin, _ = rig.signed_in("root", role="admin")
    sponsor = rig.add_user("ann")
    vic = rig.add_viewer("vic", sponsor=sponsor)
    assert admin.post(API + "/set", json={"id": vic, "plan": "Second.rpx"}).status_code == 400
    assert admin.post(API + "/set", json={"id": 9999, "plan": "Second.rpx"}).status_code == 404


def test_without_a_data_root_the_routes_do_not_exist(tmp_path):
    r = Rig(tmp_path)  # lifecycle None: no workspaces to copy into
    admin, _ = r.signed_in("root", role="admin")
    assert admin.get(API).status_code == 404


class FakeRegistry:
    """The worker's plan registry, in memory: enough to check what apply_plan_link changes."""

    def __init__(self, workspace: Path) -> None:
        self.plans = {"mine": {"plan_id": "mine", "path": str(workspace / "plan.rpx")}}
        self.active = "mine"
        self.settings: dict = {}

    def active_record(self):
        return dict(self.plans[self.active])

    def register_plan_file(self, path, name=None):
        for rec in self.plans.values():
            if rec["path"] == str(path):
                return rec
        self.plans["linked"] = {"plan_id": "linked", "path": str(path), "name": name}
        return self.plans["linked"]

    def activate(self, plan_id):
        self.active = plan_id

    def record_for_path(self, path):
        return next((r for r in self.plans.values() if r["path"] == str(path)), None)

    def list_plans(self):
        return list(self.plans.values())

    def workspace_plan_file(self):
        return Path(self.plans["mine"]["path"])

    def plan_id_for_path(self, path):
        rec = self.record_for_path(path)
        return rec and rec["plan_id"]

    def forget(self, plan_id):
        assert plan_id != self.active, "the active plan cannot be forgotten"
        del self.plans[plan_id]


def test_worker_activates_only_its_own_copy_and_restores_the_previous_plan(tmp_path, monkeypatch):
    import src.plan_registry as real

    ws = tmp_path / "users" / "7"
    reg = FakeRegistry(ws)
    for name in ("active_record", "register_plan_file", "activate", "record_for_path", "list_plans",
                 "workspace_plan_file", "plan_id_for_path", "forget"):
        monkeypatch.setattr(real, name, getattr(reg, name))
    monkeypatch.setattr(pl, "_remember", lambda k, v: reg.settings.__setitem__(k, v))
    monkeypatch.setattr(pl, "_recall", lambda k: reg.settings.get(k))
    _plan_file(ws / "saved_plans" / pl.LINKED_FILE, "plan-a")
    pl._write_marker(ws, {"action": "activate", "file": f"saved_plans/{pl.LINKED_FILE}", "name": "Household A"})
    assert pl.apply_plan_link(ws) == "linked"
    assert reg.active == "linked" and set(reg.plans) == {"mine", "linked"}  # the member's own plan is still listed
    assert not (ws / pl.MARKER).exists()
    pl._write_marker(ws, {"action": "release", "file": f"saved_plans/{pl.LINKED_FILE}"})
    assert pl.apply_plan_link(ws) == "released"
    assert reg.active == "mine" and set(reg.plans) == {"mine"}
    # A marker naming any other file is ignored and removed: the worker only ever applies its own linked copy.
    pl._write_marker(ws, {"action": "activate", "file": "../8/saved_plans/linked_plan.rpx", "name": "x"})
    assert pl.apply_plan_link(ws) == "none" and reg.active == "mine" and not (ws / pl.MARKER).exists()


# ---- W3-08 (R1214-SEC-04): a junction a member's worker planted cannot redirect a gateway write -------------------
# On Windows a worker account can turn its own folder into a junction with no privilege; a symlink is the Linux
# equivalent, and fsguard treats both as links.
def _point_at(link: Path, target: Path) -> None:
    target.mkdir(parents=True, exist_ok=True)
    link.parent.mkdir(parents=True, exist_ok=True)
    if link.exists():
        shutil.rmtree(link)  # the worker replaces its own folder
    if os.name == "nt":  # a junction, as a worker account would make: it needs no privilege
        import _winapi  # noqa: PLC0415

        _winapi.CreateJunction(str(target), str(link))
    else:
        link.symlink_to(target, target_is_directory=True)


def test_a_junctioned_saved_plans_folder_is_refused_and_the_other_member_is_untouched(rig):
    admin, _ = rig.signed_in("root", role="admin")
    ann, bob = rig.add_user("ann"), rig.add_user("bob")
    bobs = rig.sup.workspace(bob) / "saved_plans"
    _plan_file(bobs / pl.LINKED_FILE, "bob's own")
    _point_at(rig.sup.workspace(ann) / "saved_plans", bobs)
    r = admin.post(API + "/set", json={"id": ann, "plan": "Household A.rpx"})
    assert r.status_code == 400 and "link" in r.get_json()["error"]
    assert sorted(p.name for p in bobs.iterdir()) == [pl.LINKED_FILE]  # nothing renamed aside, nothing copied in
    assert sqlite3.connect(bobs / pl.LINKED_FILE).execute("SELECT v FROM meta").fetchone()[0] == "bob's own"
    assert rig.sup.stopped == [] and admin.get(API).get_json()["links"] == {}


def test_a_junctioned_local_state_blocks_link_and_unlink_markers(rig):
    admin, _ = rig.signed_in("root", role="admin")
    ann, bob = rig.add_user("ann"), rig.add_user("bob")
    assert admin.post(API + "/set", json={"id": ann, "plan": "Household A.rpx"}).status_code == 200
    bobs_state = rig.sup.workspace(bob) / "local_state"
    _point_at(rig.sup.workspace(ann) / "local_state", bobs_state)
    assert admin.post(API + "/clear", json={"id": ann}).status_code == 400
    assert admin.post(API + "/set", json={"id": ann, "plan": "Second.rpx"}).status_code == 400
    assert not (bobs_state / "plan_link.json").exists()  # no 'release' marker reached the other member


def test_the_supervisor_will_not_start_a_worker_through_a_junctioned_local_state(tmp_path):
    from src.gateway.supervisor import Supervisor, SupervisorConfig, WorkerUnavailable

    class NeverLaunch:
        def launch(self, spec):
            raise AssertionError("the worker must not be launched")

    sup = Supervisor(SupervisorConfig(data_root=tmp_path / "data"), NeverLaunch(), is_member=lambda uid: True)
    other = sup.workspace(8) / "local_state"
    (other / "worker.port.json").parent.mkdir(parents=True)
    (other / "worker.port.json").write_text("{}", encoding="utf-8")
    _point_at(sup.workspace(7) / "local_state", other)
    with pytest.raises(WorkerUnavailable):
        sup.endpoint(7)
    assert (other / "worker.port.json").exists() and not (other / "tmp").exists()
    sup.shutdown()
