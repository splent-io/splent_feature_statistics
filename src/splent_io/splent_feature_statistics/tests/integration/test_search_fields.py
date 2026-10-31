"""How often a dataset is visited and downloaded, for the search
(search_fields.py): fields of its document, two orders and the least a
reader asks for."""

from splent_framework.search import (
    get_search_facet,
    get_search_fields,
    get_search_sort,
)
from splent_io.splent_feature_statistics import search_fields


def test_the_search_takes_the_figures_orders_and_minimums(test_app):
    with test_app.app_context():
        assert {"views", "downloads"} <= set(get_search_fields("dataset"))
        assert get_search_sort("most_downloaded").clauses == (("downloads", "desc"),)
        assert get_search_sort("most_viewed").clauses == (("views", "desc"),)
        assert get_search_facet("downloads").kind == "range"


def test_a_lineage_counts_its_public_versions_and_one_batch_asks_twice(
    test_app, make_user, make_dataset, monkeypatch
):
    """Every public version counts, as the dashboard's most viewed does, and
    the batch of datasets is asked for its views and downloads once each."""
    asked = []

    def per_dataset(ids, kind):
        asked.append(kind)
        return {i: 2 for i in ids}

    monkeypatch.setattr(search_fields.usage, "per_dataset", per_dataset)
    monkeypatch.setattr(
        search_fields, "_public_versions", lambda d: [d.id, d.id + 1000]
    )
    with test_app.app_context():
        first = make_dataset(make_user())
        second = make_dataset(make_user("b@example.com"), doi="10.1234/test2")
        batch = [first, second]

        assert search_fields._field("views")(batch) == [4, 4]
        assert search_fields._field("downloads")(batch) == [4, 4]
    assert asked == ["view", "download"]
