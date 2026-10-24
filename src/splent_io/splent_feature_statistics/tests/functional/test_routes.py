"""Functional tests for the dashboard, its exports, the counters the
signals keep, the home card and the sync command. The sidebar entry is in
test_menus.py."""

import re

from splent_io.splent_feature_auth.repositories import UserRepository
from splent_io.splent_feature_dataset.models import PublicationType
from splent_io.splent_feature_dataset.repositories import (
    DataSetRepository,
    DSMetaDataRepository,
    DSViewRecordRepository,
)
from splent_io.splent_feature_statistics.repositories import feature_model_class


def _feature_models():
    """The UVL layer's repository of feature models, uvl's or
    featuremodel's, whichever the product pins."""
    from splent_framework.repositories.BaseRepository import BaseRepository

    return BaseRepository(feature_model_class())


def test_dashboard_route_renders_without_errors(test_client, clean_database):
    user = UserRepository().create(email="dashint@example.com", password="test1234")
    meta = DSMetaDataRepository().create(
        title="Popular dataset",
        description="Popular",
        publication_type=PublicationType.JOURNAL_ARTICLE,
        dataset_doi="10.9/popular",
    )
    dataset = DataSetRepository().create(user_id=user.id, ds_meta_data_id=meta.id)
    _feature_models().create(dataset_id=dataset.id)
    DSViewRecordRepository().create(dataset_id=dataset.id, view_cookie="v1")

    response = test_client.get("/statistics")

    assert response.status_code == 200
    body = response.data.decode()
    assert "Popular dataset" in body
    assert "Journal Article" in body


def test_export_csv_streams_a_csv(test_client):
    response = test_client.get("/statistics/export.csv")

    assert response.status_code == 200
    assert response.mimetype == "text/csv"


def test_export_json_streams_json(test_client):
    response = test_client.get("/statistics/export.json")

    assert response.status_code == 200
    assert response.mimetype == "application/json"


# ── SPLENT: the counters follow the signals; home card and sidebar ───────────


def test_visits_and_downloads_count_through_the_signals(
    test_client, make_user, make_dataset, make_hubfile
):
    from unittest.mock import patch

    from splent_io.splent_feature_statistics.services import StatisticsService

    with test_client.application.app_context():
        dataset = make_dataset(make_user())
        with patch("splent_io.splent_feature_hubfile.tasks.run_task"):
            hubfile_id = make_hubfile(dataset).id
        dataset_id = dataset.id

    test_client.get("/doi/10.1234/test1/")
    test_client.get(f"/hubfiles/{hubfile_id}/workbench-content")
    test_client.get(f"/hubfiles/download/{hubfile_id}")

    with test_client.application.app_context():
        stats = StatisticsService().get_statistics()
        assert (stats.datasets_viewed, stats.feature_models_viewed) == (1, 1)
        assert stats.feature_models_downloaded == 1
        assert dataset_id


def test_home_shows_the_hub_statistics_card(test_client):
    body = test_client.get("/").data.decode()

    assert "Hub statistics" in body
    assert "View full dashboard" in body


def test_the_card_goes_in_the_side_column_of_the_home(test_app):
    """home.aside is the slot public's home renders beside its sections."""
    from splent_framework.hooks.template_hooks import get_template_hooks

    from splent_io.splent_feature_statistics.hooks import home_statistics

    assert home_statistics in get_template_hooks("home.aside")
    assert home_statistics not in get_template_hooks("home.sidebar")


def test_the_dashboard_is_drawn_with_bootstrap(test_client, clean_database):
    user = UserRepository().create(email="dashbs@example.com", password="test1234")
    meta = DSMetaDataRepository().create(
        title="Modelled dataset",
        description="Modelled",
        publication_type=PublicationType.JOURNAL_ARTICLE,
        dataset_doi="10.9/modelled",
    )
    dataset = DataSetRepository().create(user_id=user.id, ds_meta_data_id=meta.id)
    _feature_models().create(dataset_id=dataset.id)

    body = test_client.get("/statistics").data.decode()
    page = body[body.index("Platform usage") : body.index('id="dashboard-data"')]

    # The counts are Bootstrap 5.2 badges, where the previous shell had its
    # own light badges, dashed tables and spacing past Bootstrap's scale.
    assert '<span class="badge text-bg-primary">1</span>' in page
    assert "badge-light-" not in page
    assert "table-row-dashed" not in page
    assert not re.search(r'class="[^"]*\b[mp][tbsexy]?-[6-9]\b', page)


def test_counters_sync_command(test_client, make_user, make_dataset):
    from click.testing import CliRunner

    from splent_io.splent_feature_statistics.commands import counters_sync

    with test_client.application.app_context():
        make_dataset(make_user())
        result = CliRunner().invoke(counters_sync, ["--dry-run"])

    assert "Dry-run" in result.output, result.output
    assert "Datasets (DOI-synced)" in result.output
