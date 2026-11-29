from pathlib import Path

from src.server import app
from src.version import VERSION


def _served_app_page() -> str:
    """The planner page as the local server serves it (not the file on disk)."""
    client = app.test_client()
    landing = client.get("/")
    assert landing.status_code == 302
    resp = client.get(landing.headers["Location"])
    assert resp.status_code == 200
    return resp.get_data(as_text=True)


def test_v11_version_surfaces_are_v11():
    page = _served_app_page()
    assert 'App version' in page
    assert f'<span>{VERSION}</span>' in page
    assert 'Log out' not in page


def test_v11_local_only_user_visible_package_text():
    for text in [_served_app_page(), Path('README.md').read_text(encoding='utf-8')]:
        assert 'multi_user' not in text
        assert 'SaaS' not in text
        assert 'Log out' not in text
