from splent_framework.blueprints.base_blueprint import create_blueprint
from splent_framework.services.service_locator import register_service

from splent_io.splent_feature_statistics.services import (
    DashboardService,
    StatisticsService,
)

statistics_bp = create_blueprint(__name__)


def format_thousands(value):
    """1234567 -> "1 234 567", the thousands apart by a plain space."""
    try:
        return f"{int(value):,}".replace(",", " ")
    except (ValueError, TypeError):
        return value


def init_feature(app):
    register_service(app, "StatisticsService", StatisticsService)
    register_service(app, "DashboardService", DashboardService)
    app.add_template_filter(format_thousands, "format_thousands")


def inject_context_vars(app):
    return {}
