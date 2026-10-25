"""What the dashboard's snapshot holds, built from the database (DC-7): the
hub's own figures, lineages apart from versions (D15), what anyone may read
only, and what the features add through its slots."""

from datetime import date

from splent_framework.db import db
from splent_io.splent_feature_statistics.models import LEGACY_V2, VIEW, UsageDaily
from splent_io.splent_feature_statistics.services import DashboardService, Lineages


def _snapshot():
    return DashboardService().snapshot(use_cache=False)


def test_a_lineage_is_one_dataset_and_its_versions_count_apart(
    clean_database, make_user, make_dataset, publish_version, isolated_slots
):
    user = make_user()
    first = make_dataset(user, doi="10.1/v1", title="Pizza v1")
    second = publish_version(first, "10.1/v2", title="Pizza v2")
    make_dataset(user, doi="10.1/other", title="Other")
    make_dataset(user, doi=None, title="A draft")

    snapshot = _snapshot()

    assert snapshot["kpis"]["datasets"] == 2
    assert snapshot["kpis"]["versions"] == 3
    # The month's new datasets and its new versions, apart.
    assert sum(snapshot["series"]["datasets"]) == 2
    assert sum(snapshot["series"]["versions"]) == 1
    latest = [row["title"] for row in snapshot["tops"]["latest"]]
    assert latest == ["Other", "Pizza v2"] or latest == ["Pizza v2", "Other"]
    lineages = Lineages()
    assert lineages.shown_of(first).id == second.id


def test_the_authors_are_counted_once_and_an_anonymous_dataset_names_none(
    clean_database, make_user, make_dataset, isolated_slots
):
    from splent_io.splent_feature_dataset.models import Author

    user = make_user()
    one = make_dataset(user, doi="10.1/one")
    two = make_dataset(user, doi="10.1/two")
    hidden = make_dataset(user, doi="10.1/hidden")
    draft = make_dataset(user, doi=None)
    db.session.add_all(
        [
            Author(
                name="Ada Lovelace",
                orcid="0000-0002-1825-0097",
                ds_meta_data_id=one.ds_meta_data_id,
            ),
            # The same ORCID, written another way: one author.
            Author(
                name="A. Lovelace",
                orcid="0000-0002-1825-0097",
                ds_meta_data_id=two.ds_meta_data_id,
            ),
            # No ORCID: the name, whatever its case and its spaces.
            Author(name="Charles Babbage", ds_meta_data_id=one.ds_meta_data_id),
            Author(name=" charles babbage ", ds_meta_data_id=two.ds_meta_data_id),
            Author(name="Nobody Public", ds_meta_data_id=hidden.ds_meta_data_id),
            Author(name="Draft Author", ds_meta_data_id=draft.ds_meta_data_id),
        ]
    )
    hidden.visibility = "anonymous"
    db.session.commit()

    assert _snapshot()["kpis"]["authors"] == 2


def test_the_most_viewed_add_up_the_versions_of_a_lineage(
    clean_database, make_user, make_dataset, publish_version, isolated_slots
):
    user = make_user()
    first = make_dataset(user, doi="10.1/v1", title="Pizza v1")
    second = publish_version(first, "10.1/v2", title="Pizza v2")
    other = make_dataset(user, doi="10.1/other", title="Other")
    for dataset, visitors in ((first, 3), (second, 2), (other, 4)):
        db.session.add(
            UsageDaily(
                target_type="dataset",
                target_id=dataset.id,
                kind=VIEW,
                day=date.today(),
                source=LEGACY_V2,
                visitors=visitors,
                records=visitors,
            )
        )
    db.session.commit()

    snapshot = _snapshot()

    rows = [(row["title"], row["value"]) for row in snapshot["tops"]["most_viewed"]]
    assert rows == [("Pizza v2", 5), ("Other", 4)]
    assert snapshot["kpis"]["views"] == 9
    assert snapshot["usage"] == {LEGACY_V2: {"dataset_view": 9}}
    assert sum(snapshot["series"]["views"]) == 9


def test_the_features_fill_the_slots_and_a_slot_that_fails_is_left_out(
    clean_database, make_user, make_dataset, isolated_slots
):
    dataset = make_dataset(make_user(), title="Counted")
    seen = []

    def models(context):
        seen.append(context)
        return 7

    isolated_slots.register_kpi("models", "Models", models, home=True, order=40)
    isolated_slots.register_kpi("broken", "Broken", lambda context: 1 / 0)
    isolated_slots.register_top(
        "mine", "Mine", lambda context, limit: [(dataset, 42)], value_label="Score"
    )
    isolated_slots.register_section(
        "corpus", lambda context: {"files": len(context.shown_ids)}, "corpus.html"
    )

    snapshot = _snapshot()

    assert snapshot["kpis"]["models"] == 7 and "broken" not in snapshot["kpis"]
    assert seen[0].shown_ids == [dataset.id] == seen[0].public_ids
    assert snapshot["tops"]["mine"] == [
        {"title": "Counted", "url": dataset.get_uvlhub_doi_path(), "value": 42}
    ]
    assert snapshot["sections"] == {"corpus": {"files": 1}}
