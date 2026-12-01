"""Frontend assets are served with no-cache headers.

The save/build guard (both read the local database, never a selected folder over unsaved edits) is
run in tests/frontend/local_backups_card.test.mjs, the desktop bridge's browser-mode no-op in
tests/frontend/pywebview_bridge_mode.test.mjs, and the build's content-hash asset URLs in
tests/test_stamp_asset_urls_unit.py.
"""
from __future__ import annotations

from src.server import app


def test_frontend_assets_are_served_with_no_cache_headers():
    client = app.test_client()
    for asset in ("index.html", "js/dashboard.js", "css/dashboard.css"):
        resp = client.get("/frontend/" + asset, headers={"X-User-Role": "admin"})
        assert resp.status_code == 200, asset
        assert "no-store" in resp.headers["Cache-Control"], asset
        assert resp.headers["Pragma"] == "no-cache", asset
