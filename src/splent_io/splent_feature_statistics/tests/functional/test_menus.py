"""The dashboard's entry in the menu registry.

The sidebar link was a layout.sidebar.top hook that drew Metronic's markup,
which only a Metronic shell could show. statistics now registers the entry
and the shell draws it: in the site section, after explore's, for visitors
and accounts alike. Only uvlhub composes statistics, so the hook is gone
with no minor that keeps both.
"""

import pytest
from flask_login import login_user
from splent_framework.db import db
from splent_framework.hooks.template_hooks import get_template_hooks
from splent_framework.nav import menu_registry
from splent_framework.nav.menu_registry import get_menu_items, menu_sections

from splent_io.splent_feature_auth.models import User


@pytest.fixture
def own_menus(test_app, monkeypatch, no_access_policies):
    """The registry's verdict alone: no product hide or order, no policy."""
    monkeypatch.setitem(test_app.config, menu_registry.LAYOUT_MENU_CONFIG, {})


def _entries(test_client, path="/", user_id=None):
    """{key: (section, entry)} of the sidebar on PATH, signed in as USER_ID."""
    with test_client.application.test_request_context(path):
        if user_id:
            login_user(db.session.get(User, user_id))
        return {
            entry["key"]: (section["key"], entry)
            for section in menu_sections()
            for entry in section["entries"]
        }


def test_the_dashboard_is_registered(test_app):
    items = {item.key: item for item in get_menu_items()}

    statistics = items["statistics"]
    assert statistics.section == "site"
    assert statistics.endpoint == "statistics.index"
    assert statistics.order == 20
    assert statistics.icon == "bar-chart-2"


def test_visitors_see_the_dashboard_in_the_site_section(test_client, own_menus):
    section, entry = _entries(test_client)["statistics"]

    assert section == "site"
    assert entry["url"] == "/statistics"
    assert entry["label"] == "Dashboard"
    assert entry["active"] is False


def test_an_account_sees_the_dashboard_too(test_client, own_menus, make_user):
    with test_client.application.app_context():
        user_id = make_user().id

    section, _ = _entries(test_client, user_id=user_id)["statistics"]

    assert section == "site"


def test_the_dashboard_is_current_on_its_page(test_client, own_menus):
    _, entry = _entries(test_client, "/statistics")["statistics"]

    assert entry["active"] is True
    assert entry["aria_current"] == "page"


def test_the_sidebar_hook_is_gone(test_app):
    # The shell draws the registry; a hook would show the entry twice.
    assert not [
        hook
        for hook in get_template_hooks("layout.sidebar.top")
        if hook.__module__.startswith("splent_io.splent_feature_statistics")
    ]
