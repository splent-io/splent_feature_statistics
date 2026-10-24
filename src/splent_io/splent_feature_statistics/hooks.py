"""Template hooks for splent_feature_statistics.

- home.aside: the "Hub statistics" card, in the side column of the home page.

The "Dashboard" entry of the sidebar is no hook: init_feature registers it in
the framework's menu registry, and the shell draws it.
"""

from flask import render_template

from splent_framework.hooks.template_hooks import register_template_hook


def home_statistics():
    from splent_framework.services.service_locator import service_proxy

    from splent_io.splent_feature_dataset.services import DataSetService
    from splent_io.splent_feature_statistics.services import StatisticsService

    statistics = StatisticsService()
    return render_template(
        "hooks/home_statistics.html",
        datasets_counter=DataSetService().count_synchronized_datasets(),
        # The UVL layer's service: uvl's, featuremodel's up to 0.4.
        feature_models_counter=service_proxy(
            "FeatureModelService"
        ).count_feature_models(),
        total_dataset_downloads=statistics.get_datasets_downloaded(),
        total_feature_model_downloads=statistics.get_feature_models_downloaded(),
        total_dataset_views=statistics.get_datasets_viewed(),
        total_feature_model_views=statistics.get_feature_models_viewed(),
    )


register_template_hook("home.aside", home_statistics)
