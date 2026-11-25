"""Functional tests for the dashboard, its exports and the home card. The
sidebar entry is in test_menus.py."""

import re
from datetime import date

import pytest

from splent_framework.db import db
from splent_io.splent_feature_statistics.models import LEGACY_V2, VIEW, UsageDaily


def test_dashboard_route_renders_without_errors(
    test_client, make_user, make_dataset, isolated_slots
):
    with test_client.application.app_context():
        make_dataset(make_user(), title="Popular dataset")

    response = test_client.get("/statistics")

    assert response.status_code == 200
    body = response.data.decode()
    assert "Popular dataset" in body
    assert "Journal Article" in body or "Book" in body
    assert "statistics.bundle.js" in body


def test_an_empty_hub_says_so_instead_of_drawing_empty_charts(
    test_client, isolated_slots
):
    """DC-7: real empty states."""
    body = test_client.get("/statistics").data.decode()

    assert "Nothing was published in the last 12 months." in body
    assert "Nobody viewed or downloaded a dataset in the last 12 months." in body
    assert "data-statistics-chart" not in body


def test_the_charts_are_specs_of_plain_data(
    test_client, make_user, make_dataset, isolated_slots
):
    with test_client.application.app_context():
        make_dataset(make_user())

    body = test_client.get("/statistics").data.decode()

    assert 'data-statistics-chart="uploadsChart-spec"' in body
    spec = re.search(
        r'<script id="uploadsChart-spec" type="application/json">(.*?)</script>',
        body,
        re.S,
    )
    assert spec and '"New datasets"' in spec.group(1)


def test_the_use_carried_over_shows_beside_the_hubs_own_with_its_note(
    test_client, make_user, make_dataset, isolated_slots
):
    """DM-5: the daily figures a migration carried over apart from this
    hub's, and the note that says how they were counted."""
    from splent_io.splent_feature_statistics import usage

    with test_client.application.app_context():
        dataset = make_dataset(make_user())
        db.session.add(
            UsageDaily(
                target_type="dataset",
                target_id=dataset.id,
                kind=VIEW,
                day=date(2025, 3, 1),
                source=LEGACY_V2,
                visitors=4,
                records=7,
            )
        )
        db.session.commit()
        usage.set_note(LEGACY_V2, "Counted once a visitor a day.", date(2026, 11, 30))

    body = test_client.get("/statistics").data.decode()
    history = body[body.index('id="usage-history"') :]

    assert "legacy_v2" in history and "This hub" in history
    assert "Counted once a visitor a day." in history
    assert "2025-03-01 to 2026-11-30" in history


def test_a_hub_with_no_export_answers_404(test_client, isolated_slots):
    assert test_client.get("/statistics/export.csv").status_code == 404
    assert test_client.get("/statistics/export.json").status_code == 404
    assert "/statistics/export.csv" not in test_client.get("/statistics").data.decode()


@pytest.fixture
def corpus_export(isolated_slots):
    rows = [
        {"name": '=HYPERLINK("http://x")', "features": 3},
        {"name": "plain", "features": 4},
    ]
    isolated_slots.register_export(
        "corpus",
        "Corpus",
        lambda: ["name", "features"],
        lambda: iter(rows),
        filename="corpus-metrics",
    )
    isolated_slots.register_export(
        "other", "Other", lambda: ["a"], lambda: iter([{"a": 1}]), order=200
    )
    return isolated_slots


def _download(test_client, url):
    """The status, the type, the disposition and the body of a streamed
    export, read before the next request."""
    with test_client.get(url) as response:
        return (
            response.status_code,
            response.mimetype,
            response.headers.get("Content-Disposition", ""),
            response.get_data(as_text=True),
        )


def test_the_frozen_exports_serve_the_first_export(test_client, corpus_export):
    import json

    status, mimetype, disposition, body = _download(
        test_client, "/statistics/export.csv"
    )
    assert (status, mimetype) == (200, "text/csv")
    assert "corpus-metrics-" in disposition
    lines = body.splitlines()
    assert lines[0] == "name,features"
    # A formula is written as text (UV-12).
    assert lines[1].startswith("\"'=HYPERLINK")

    status, mimetype, _, body = _download(test_client, "/statistics/export.json")
    assert (status, mimetype) == (200, "application/json")
    assert json.loads(body) == [
        {"name": '=HYPERLINK("http://x")', "features": 3},
        {"name": "plain", "features": 4},
    ]
    _, _, _, other = _download(test_client, "/statistics/export.json?export=other")
    assert json.loads(other) == [{"a": 1}]
    assert _download(test_client, "/statistics/export.csv?export=none")[0] == 404

    page = test_client.get("/statistics").get_data(as_text=True)
    assert 'href="/statistics/export.csv"' in page
    assert 'href="/statistics/export.json?export=other"' in page


def test_home_shows_the_hub_statistics_card(test_client, isolated_slots):
    if not any(
        rule.rule == "/" for rule in test_client.application.url_map.iter_rules()
    ):
        pytest.skip("the app has no home page")

    body = test_client.get("/").data.decode()

    assert "Hub statistics" in body
    assert "View full dashboard" in body


def test_the_card_draws_the_figures_marked_for_the_home(test_app, isolated_slots):
    from flask import render_template_string

    from splent_io.splent_feature_statistics.hooks import home_statistics

    isolated_slots.register_kpi("models", "Feature models", lambda c: 1234, home=True)
    isolated_slots.register_kpi("hidden", "Not on the home", lambda c: 1)

    with test_app.test_request_context("/"):
        card = render_template_string("{{ card }}", card=home_statistics())

    assert "Hub statistics" in card
    assert "Feature models" in card and "1 234" in card
    assert "Datasets" in card and "Dataset views" in card
    assert "Not on the home" not in card and "Versions" not in card


def test_the_card_goes_in_the_side_column_of_the_home(test_app):
    """home.aside is the slot public's home renders beside its sections."""
    from splent_framework.hooks.template_hooks import get_template_hooks

    from splent_io.splent_feature_statistics.hooks import home_statistics

    assert home_statistics in get_template_hooks("home.aside")
    assert home_statistics not in get_template_hooks("home.sidebar")


def test_the_dashboard_is_drawn_with_bootstrap(
    test_client, make_user, make_dataset, isolated_slots
):
    with test_client.application.app_context():
        make_dataset(make_user(), title="Modelled dataset")

    body = test_client.get("/statistics").data.decode()
    page = body[body.index("Platform usage") :]

    # The counts are Bootstrap 5.2 badges, where the previous shell had its
    # own light badges, dashed tables and spacing past Bootstrap's scale.
    assert '<span class="badge text-bg-info">1</span>' in page
    assert "badge-light-" not in page
    assert "table-row-dashed" not in page
    assert not re.search(r'class="[^"]*\b[mp][tbsexy]?-[6-9]\b', page)


def test_the_usage_commands(test_client, make_user, make_dataset):
    from click.testing import CliRunner

    from splent_io.splent_feature_statistics import usage
    from splent_io.splent_feature_statistics.commands import usage_note, usage_rollup

    with test_client.application.app_context():
        runner = CliRunner()
        rolled = runner.invoke(usage_rollup)
        noted = runner.invoke(
            usage_note, [LEGACY_V2, "From the previous hub.", "--until", "2026-11-30"]
        )
        bad = runner.invoke(usage_note, [LEGACY_V2, "x", "--until", "soon"])

        assert "Rolled up 0 days of use." in rolled.output, rolled.output
        assert noted.exit_code == 0, noted.output
        assert usage.sources()[0]["note"] == "From the previous hub."
        assert bad.exit_code != 0
        assert runner.invoke(usage_note, [LEGACY_V2, "--clear"]).exit_code == 0
        assert usage.sources() == []


def test_a_ranking_keeps_its_values_in_view(test_app):
    """A long name used to push the value out of its card, and the whole page
    past the screen: it is cut with an ellipsis now, and the value stays."""
    with test_app.test_request_context("/statistics"):
        html = test_app.jinja_env.from_string(
            '{% from "statistics/_macros.html" import top_table %}'
            "{{ top_table('Top', rows, 'Files', 'text-bg-primary', 'hash', "
            "name_label='Model') }}"
        ).render(
            rows=[
                {
                    "title": "a_very_long_name.uvl",
                    "detail": "Its dataset",
                    "url": "/x",
                    "value": 3,
                },
                {"title": "short.uvl", "url": "/y", "value": 2},
            ]
        )

    assert "<table" not in html
    assert ">Model<" in html and ">Files<" in html
    assert 'title="a_very_long_name.uvl"' in html
    assert 'title="Its dataset"' in html
    assert html.count("text-truncate") == 5
    assert html.count("flex-shrink-0") == 2
