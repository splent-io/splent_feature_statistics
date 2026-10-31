from flask_babel import lazy_gettext as _l
from splent_framework.blueprints.base_blueprint import create_blueprint
from splent_framework.nav.menu_registry import register_menu_item
from splent_framework.services.service_locator import register_service

from splent_io.splent_feature_statistics.services import (
    DashboardService,
    register_core_slots,
)

statistics_bp = create_blueprint(__name__)


def format_thousands(value):
    """1234567 -> "1 234 567", the thousands apart by a plain space; a
    fraction keeps two decimals (1.666 -> "1.67")."""
    if isinstance(value, float) and not value.is_integer():
        return f"{value:,.2f}".replace(",", " ")
    try:
        return f"{int(value):,}".replace(",", " ")
    except (ValueError, TypeError):
        return value


def init_feature(app):
    register_service(app, "DashboardService", DashboardService)
    app.add_template_filter(format_thousands, "format_thousands")
    register_menus()
    # The hub's own figures, the first of the dashboard's slots (slots.py);
    # the features that know more fill the rest from their init_feature.
    register_core_slots()
    # How often each dataset is visited and downloaded, for the search
    # (search_fields.py).
    from splent_io.splent_feature_statistics.search_fields import register

    register()


def register_menus():
    """The dashboard's entry in the application shell's sidebar.

    In the site section, which visitors and accounts see alike, after
    explore's. It replaces the layout.sidebar.top hook that drew the link
    in the markup of uvlhub's previous shell: only uvlhub composes
    statistics, so there is no minor that keeps both.
    """
    register_menu_item(
        "statistics",
        _l("Dashboard"),
        endpoint="statistics.index",
        icon="bar-chart-2",
        section="site",
        order=20,
    )


def inject_context_vars(app):
    return {}
