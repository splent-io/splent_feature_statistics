"""How often each dataset is visited and downloaded, for the search: fields
of its document (the framework's search registry), the orders "most
downloaded" and "most viewed", and the least a reader asks for.

A lineage counts the visitors of every public version, every source
together, as the dashboard's "most viewed" does. A batch of datasets is
counted with two queries. The figures reach the search when a dataset is
indexed, and every day when usage-rollup closes the days that are over.
"""

from __future__ import annotations

from flask_babel import lazy_gettext as _l

from splent_io.splent_feature_statistics import usage
from splent_io.splent_feature_statistics.models import DOWNLOAD, VIEW

_last: dict = {}


def _public_versions(dataset) -> list[int]:
    from splent_io.splent_feature_dataset.search_sources import public_versions

    return [version.id for version in public_versions(dataset)]


def popularity(datasets: list) -> list[dict]:
    """{views, downloads} of each dataset's lineage, in order."""
    versions = {dataset.id: _public_versions(dataset) for dataset in datasets}
    ids = [i for found in versions.values() for i in found]
    views = usage.per_dataset(ids, VIEW) if ids else {}
    downloads = usage.per_dataset(ids, DOWNLOAD) if ids else {}
    return [
        {
            "views": sum(views.get(i, 0) for i in versions[dataset.id]),
            "downloads": sum(downloads.get(i, 0) for i in versions[dataset.id]),
        }
        for dataset in datasets
    ]


def _field(name):
    def batch(items):
        # The list itself is kept: its id alone could be that of another one,
        # once this is gone.
        if _last.get("items") is not items:
            _last.update(items=items, values=popularity(items))
        return [values[name] for values in _last["values"]]

    return batch


def register() -> None:
    from splent_framework.search import (
        RANGE,
        integer,
        register_search_facet,
        register_search_field,
        register_search_sort,
    )

    register_search_field("dataset", "views", integer(), batch=_field("views"))
    register_search_field("dataset", "downloads", integer(), batch=_field("downloads"))
    register_search_sort(
        "most_downloaded", _l("Most downloaded"), ("downloads", "desc"), order=40
    )
    register_search_sort("most_viewed", _l("Most viewed"), ("views", "desc"), order=50)
    popularity_group = _l("Popularity")
    register_search_facet(
        "downloads",
        _l("Downloads"),
        field="downloads",
        kind=RANGE,
        sources=("dataset",),
        group=popularity_group,
        order=60,
    )
    register_search_facet(
        "views",
        _l("Views"),
        field="views",
        kind=RANGE,
        sources=("dataset",),
        group=popularity_group,
        order=61,
    )


def refresh_search() -> None:
    """The datasets' documents again, with the figures of the days just
    closed. Best effort: without a search feature nothing happens."""
    from flask import current_app

    from splent_framework.services.service_locator import get_service_class

    try:
        search = get_service_class(current_app._get_current_object(), "SearchService")()
    except (KeyError, RuntimeError):
        return
    if not hasattr(search, "browse"):
        return
    try:
        if search.available():
            search.reindex("dataset")
        else:
            search.faceted().reindex("dataset")
    except Exception as error:  # noqa: BLE001 - the figures stand
        current_app.logger.warning("The search did not take the new figures: %s", error)
