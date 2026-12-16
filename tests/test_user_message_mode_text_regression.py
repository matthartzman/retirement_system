"""W3-06: user-facing hand-off text names the user's launcher, never a developer command line."""

from __future__ import annotations

from src.server import admin_routes


def test_admin_hand_off_page_names_the_desktop_icon_not_a_command_line():
    page = admin_routes._HAND_OFF_PAGE
    assert "Retirement Planner Admin" in page
    assert "python -m" not in page and ".bat" not in page
