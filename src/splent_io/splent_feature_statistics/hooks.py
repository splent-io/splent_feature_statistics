"""Template hooks for splent_feature_statistics.

- home.aside: the "Hub statistics" card, in the side column of the home page:
  the figures of the dashboard's snapshot that its slots mark for the home
  (the datasets, their views and downloads, and what the features add,
  such as uvl's feature models).

The "Dashboard" entry of the sidebar is no hook: init_feature registers it in
the framework's menu registry, and the shell draws it.
"""

from flask import render_template

from splent_framework.hooks.template_hooks import register_template_hook


def home_statistics():
    from splent_io.splent_feature_statistics import slots
    from splent_io.splent_feature_statistics.services import DashboardService

    values = DashboardService().snapshot()["kpis"]
    figures = [
        (kpi, values[kpi.key]) for kpi in slots.kpis() if kpi.home and kpi.key in values
    ]
    return render_template("hooks/home_statistics.html", figures=figures)


register_template_hook("home.aside", home_statistics)
