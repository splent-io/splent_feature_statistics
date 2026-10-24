"""UV-12 (P1, a patch of F0): the corpus exports hold only what is public.

Regression tests for 04-plancha-uvlhub3.md §4.8 UV-12. /statistics/
export.csv and export.json, public and citable, listed the files of every
dataset, drafts included, with their titles and their metrics, and wrote the
CSV's text cells as they came, so a title such as =HYPERLINK(…) ran as a
formula in the spreadsheet that opened it.

The F0 patch, done here: only the files of published datasets, and the text
cells of the CSV neutralised with a leading apostrophe.

F5: only what dataset's access policy calls public, and a versioned schema:
schema_version, and dataset_doi with relative_path as the key of a row. The
move of the exports to factlabel, which owns the metrics, is still to come
(H8).
"""

import csv
import io
import json

import pytest


@pytest.fixture
def corpus(test_client, make_user, make_dataset, make_hubfile):
    """A published dataset and a draft, each with one analysed file."""
    from splent_framework.db import db
    from splent_io.splent_feature_factlabel.models import HubfileMetrics

    with test_client.application.app_context():
        user = make_user()
        published = make_dataset(user, title='=HYPERLINK("http://evil/","x")')
        draft = make_dataset(user, doi=None, title="Secret draft")
        for dataset, name in ((published, "public.uvl"), (draft, "secret.uvl")):
            hubfile = make_hubfile(dataset, name=name)
            # factlabel may have analysed the file already, as it is created.
            metrics = db.session.get(HubfileMetrics, hubfile.id) or HubfileMetrics(
                hubfile_id=hubfile.id
            )
            metrics.extractor_version = "1"
            metrics.features = 3
            db.session.add(metrics)
        db.session.commit()


def test_the_json_export_holds_no_draft(test_client, corpus):
    rows = json.loads(test_client.get("/statistics/export.json").data)

    assert [row["hubfile_name"] for row in rows] == ["public.uvl"]
    assert all(row["dataset_doi"] for row in rows)


def test_the_csv_export_holds_no_draft(test_client, corpus):
    body = test_client.get("/statistics/export.csv").data.decode()

    assert "secret.uvl" not in body
    assert "Secret draft" not in body
    assert "public.uvl" in body


def test_the_csv_export_writes_no_formula(test_client, corpus):
    body = test_client.get("/statistics/export.csv").data.decode()
    [row] = list(csv.DictReader(io.StringIO(body)))

    assert row["dataset_title"] == '\'=HYPERLINK("http://evil/","x")'


# ── The schema ────────────────────────────────────────────────────────────────


def test_every_row_says_its_schema_and_is_keyed_by_doi_and_path(test_client, corpus):
    rows = json.loads(test_client.get("/statistics/export.json").data)

    assert rows and all("schema_version" in row for row in rows)
    assert all("relative_path" in row for row in rows)


def test_the_csv_carries_the_schema_and_the_key_too(test_client, corpus):
    body = test_client.get("/statistics/export.csv").data.decode()
    [row] = list(csv.DictReader(io.StringIO(body)))

    assert row["schema_version"] == "1"
    assert row["relative_path"] == "public.uvl"
    assert row["dataset_doi"] == "10.1234/test1"


def test_a_withdrawn_dataset_leaves_the_exports(test_client, corpus):
    from splent_framework.db import db
    from splent_io.splent_feature_dataset.models import DataSet

    with test_client.application.app_context():
        for dataset in DataSet.query.all():
            if dataset.status == "published":
                dataset.status = "withdrawn"
        db.session.commit()

    assert json.loads(test_client.get("/statistics/export.json").data) == []
