"""Template hooks for splent_feature_statistics.

- layout.sidebar.top: uvlhub's "Dashboard" link, second after Explore,
- home.aside: the "Hub statistics" card, in the side column of the home page.
"""

from flask import render_template, request, url_for

from splent_framework.hooks.template_hooks import register_template_hook


def dashboard_sidebar_link():
    active = "active" if request.endpoint == "statistics.index" else ""
    return f"""
    <div class="menu-item">
        <a class="menu-link {active}" href="{url_for("statistics.index")}">
            <span class="menu-icon">
                <i class="ki-duotone ki-chart-line-up fs-2">
                    <span class="path1"></span>
                    <span class="path2"></span>
                </i>
            </span>
            <span class="menu-title">Dashboard</span>
        </a>
    </div>
    """


def home_statistics():
    from splent_io.splent_feature_dataset.services import DataSetService
    from splent_io.splent_feature_featuremodel.services import FeatureModelService
    from splent_io.splent_feature_statistics.services import StatisticsService

    statistics = StatisticsService()
    return render_template(
        "hooks/home_statistics.html",
        datasets_counter=DataSetService().count_synchronized_datasets(),
        feature_models_counter=FeatureModelService().count_feature_models(),
        total_dataset_downloads=statistics.get_datasets_downloaded(),
        total_feature_model_downloads=statistics.get_feature_models_downloaded(),
        total_dataset_views=statistics.get_datasets_viewed(),
        total_feature_model_views=statistics.get_feature_models_viewed(),
    )


register_template_hook("layout.sidebar.top", dashboard_sidebar_link, order=20)
register_template_hook("home.aside", home_statistics)
