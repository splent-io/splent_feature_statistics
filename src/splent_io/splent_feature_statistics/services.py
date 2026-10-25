"""The dashboard (/statistics) and the home page's card, read from one
snapshot of the hub's figures (DC-7).

Every figure is derived from the records, with dataset's access policy
(DS-2): only what anyone may read now counts, no draft and nothing
withdrawn. A dataset counts once per lineage, at the version it shows
(D15), and its versions apart. The use comes from the registry of use
(usage.py), the hub's own days and the ones the migration carried over
(DM-5) together, and the dashboard says how much of it each source holds.
What a hub of a kind adds (the feature models of uvlhub, the votes) comes
from the features that know it, through the dashboard's slots (slots.py).

uvlhub kept six counters in a table, read and written back on every visit,
and a command to rebuild them when they drifted. Both are gone: the
snapshot is computed from the records, and cached for CACHE_TTL seconds in
the cache of splent_feature_redis (REDIS_CACHE_URL). One process builds it
at a time (a SET NX lock); the others serve the last one, a day old at
most, meanwhile. Without Redis it is computed for every page.
"""

from __future__ import annotations

import json
import logging
from datetime import date, datetime, timezone

import sqlalchemy as sa
from flask import current_app
from flask_babel import lazy_gettext as _l

from splent_framework.db import db
from splent_io.splent_feature_statistics import slots, usage
from splent_io.splent_feature_statistics.models import DOWNLOAD, VIEW
from splent_io.splent_feature_statistics.slots import DashboardContext

logger = logging.getLogger(__name__)

#: The months of the dashboard's series: these many, the current one last.
WINDOW_MONTHS = 12
TOP_N = 5
TITLE_MAX_LEN = 50

#: The shape of a snapshot; one cached in another shape is built again.
SNAPSHOT_VERSION = 4
CACHE_KEY = f"statistics:dashboard:v{SNAPSHOT_VERSION}"
STALE_KEY = f"{CACHE_KEY}:stale"
LOCK_KEY = f"{CACHE_KEY}:lock"
CACHE_TTL = 300
STALE_TTL = 86400
LOCK_TTL = 60

_redis_clients: dict = {}


def public_datasets():
    """The filter on datasets that keeps what anyone may read: dataset's
    access policy (DS-2)."""
    from splent_io.splent_feature_dataset.access import DatasetAccessPolicy

    return DatasetAccessPolicy.public_clause()


def _published(dataset) -> datetime:
    return getattr(dataset, "published_at", None) or dataset.created_at


def month_labels(now: date | None = None, months: int = WINDOW_MONTHS) -> list[str]:
    """The last ``months`` months, "YYYY-MM", oldest first, the current one
    last: twelve labels for twelve months."""
    now = now or datetime.now(timezone.utc).date()
    year, month = now.year, now.month
    labels = []
    for _ in range(months):
        labels.append(f"{year:04d}-{month:02d}")
        year, month = (year - 1, 12) if month == 1 else (year, month - 1)
    return labels[::-1]


class Lineages:
    """The public datasets of the hub, by lineage: every public version,
    and the one each lineage shows, its newest public one (D15)."""

    def __init__(self):
        from splent_io.splent_feature_dataset.models import DataSet, DSMetaData

        parents = dict(db.session.query(DataSet.id, DataSet.dataset_origin_id).all())
        self.versions = (
            db.session.query(DataSet)
            .join(DSMetaData, DataSet.ds_meta_data_id == DSMetaData.id)
            .filter(public_datasets())
            .all()
        )
        self.by_id = {dataset.id: dataset for dataset in self.versions}
        self.roots = {
            dataset.id: self._root(dataset.id, parents) for dataset in self.versions
        }
        by_lineage: dict[int, list] = {}
        for dataset in self.versions:
            by_lineage.setdefault(self.roots[dataset.id], []).append(dataset)
        self.lineages = {
            root: sorted(versions, key=lambda v: (v.dataset_version or 1, v.id))
            for root, versions in by_lineage.items()
        }
        self.shown = {root: versions[-1] for root, versions in self.lineages.items()}

    @staticmethod
    def _root(dataset_id, parents):
        seen = {dataset_id}
        while parents.get(dataset_id) is not None and parents[dataset_id] not in seen:
            dataset_id = parents[dataset_id]
            seen.add(dataset_id)
        return dataset_id

    def context(self) -> DashboardContext:
        return DashboardContext(
            public_ids=sorted(self.by_id),
            shown_ids=sorted(dataset.id for dataset in self.shown.values()),
            roots=dict(self.roots),
        )

    def shown_of(self, dataset):
        """The version ``dataset``'s lineage shows, or None when no version
        of it may be read by anyone. A first version nobody may read (one
        withdrawn) still names its lineage."""
        return self.shown.get(self.roots.get(dataset.id, dataset.id))


# ── statistics' own figures, the first of the slots ──────────────────────────


def _usage_totals(context: DashboardContext) -> dict[str, dict[str, int]]:
    return context.once("usage", lambda: usage.totals(context.public_ids))


def _usage(kind: str):
    def value(context):
        return sum(counts.get(kind, 0) for counts in _usage_totals(context).values())

    return value


def distinct_authors(context: DashboardContext) -> int:
    """The authors of what anyone may read, each once: by ORCID when the
    credit has one, else by their name as written. An anonymous dataset
    names nobody (DS-3)."""
    from splent_io.splent_feature_dataset.models import (
        Author,
        DataSet,
        DatasetVisibility,
        DSMetaData,
    )

    identity = sa.func.coalesce(
        sa.func.nullif(sa.func.trim(Author.orcid), ""),
        sa.func.lower(sa.func.trim(Author.name)),
    )
    return int(
        db.session.query(sa.func.count(sa.distinct(identity)))
        .join(DSMetaData, Author.ds_meta_data_id == DSMetaData.id)
        .join(DataSet, DataSet.ds_meta_data_id == DSMetaData.id)
        .filter(DataSet.id.in_(context.public_ids or [-1]))
        .filter(DataSet.visibility == DatasetVisibility.PUBLIC.value)
        .filter(
            sa.or_(
                DSMetaData.dataset_anonymous.is_(None), ~DSMetaData.dataset_anonymous
            )
        )
        .scalar()
        or 0
    )


def _most(kind: str):
    """The lineages with the most visitors of ``kind``, every version and
    every source together."""

    def rows(context, limit):
        from splent_io.splent_feature_dataset.models import DataSet

        by_lineage: dict[int, int] = {}
        for dataset_id, count in usage.per_dataset(context.public_ids, kind).items():
            root = context.roots.get(dataset_id, dataset_id)
            by_lineage[root] = by_lineage.get(root, 0) + count
        best = sorted(by_lineage.items(), key=lambda item: (-item[1], -item[0]))
        return [
            (db.session.get(DataSet, root), count)
            for root, count in best[:limit]
            if count
        ]

    return rows


def register_core_slots() -> None:
    """What every hub has, ahead of what the features add."""
    slots.register_kpi(
        "datasets",
        _l("Datasets"),
        lambda context: len(context.shown_ids),
        icon="database",
        home=True,
        order=0,
    )
    slots.register_kpi(
        "versions",
        _l("Versions"),
        lambda context: len(context.public_ids),
        icon="git-branch",
        order=1,
    )
    slots.register_kpi(
        "authors", _l("Authors"), distinct_authors, icon="users", order=2
    )
    slots.register_kpi(
        "views",
        _l("Dataset views"),
        _usage("dataset_view"),
        icon="eye",
        home=True,
        order=3,
    )
    slots.register_kpi(
        "downloads",
        _l("Dataset downloads"),
        _usage("dataset_download"),
        icon="download",
        home=True,
        order=4,
    )
    slots.register_kpi(
        "file_views",
        _l("File views"),
        _usage("hubfile_view"),
        icon="eye",
        home=True,
        order=5,
    )
    slots.register_kpi(
        "file_downloads",
        _l("File downloads"),
        _usage("hubfile_download"),
        icon="download",
        home=True,
        order=6,
    )
    slots.register_top(
        "most_viewed",
        _l("Most viewed datasets"),
        _most(VIEW),
        value_label=_l("Views"),
        icon="eye",
        badge="text-bg-success",
        order=20,
    )
    slots.register_top(
        "most_downloaded",
        _l("Most downloaded datasets"),
        _most(DOWNLOAD),
        value_label=_l("Downloads"),
        icon="download",
        badge="text-bg-warning",
        order=30,
    )


# ── The snapshot ─────────────────────────────────────────────────────────────


class DashboardService:
    """Builds the snapshot both the dashboard and the home card read."""

    def snapshot(self, use_cache: bool = True) -> dict:
        """The hub's figures, from the cache when it holds a fresh copy."""
        client = self._redis() if use_cache else None
        if client is None:
            return self.build()
        cached = self._read(client, CACHE_KEY)
        if cached is not None:
            return cached
        try:
            building = client.set(LOCK_KEY, "1", nx=True, ex=LOCK_TTL)
        except Exception:
            logger.exception("dashboard cache lock failed")
            building = True
        if not building:
            stale = self._read(client, STALE_KEY)
            if stale is not None:
                return stale
        data = self.build()
        try:
            payload = json.dumps(data)
            client.set(CACHE_KEY, payload, ex=CACHE_TTL)
            client.set(STALE_KEY, payload, ex=STALE_TTL)
            client.delete(LOCK_KEY)
        except Exception:
            logger.exception("dashboard cache write failed")
        return data

    def invalidate_cache(self) -> None:
        """Drop the cached snapshot (after an import of usage, say)."""
        client = self._redis()
        if client is not None:
            try:
                client.delete(CACHE_KEY)
            except Exception:
                logger.exception("dashboard cache invalidate failed")

    def build(self) -> dict:
        lineages = Lineages()
        context = lineages.context()
        months = month_labels()
        since = date.fromisoformat(f"{months[0]}-01")

        kpis = {}
        for kpi in slots.kpis():
            value = self._guarded(f"KPI {kpi.key}", lambda: kpi.value(context))
            if value is not None:
                kpis[kpi.key] = value

        tops = {"latest": self._latest(lineages)}
        for top in slots.tops():
            rows = self._guarded(f"top {top.key}", lambda: top.rows(context, TOP_N))
            if rows is not None:
                tops[top.key] = [
                    self._row(lineages.shown_of(dataset) or dataset, value)
                    for dataset, value in rows
                    if dataset is not None
                ]

        sections = {}
        for section in slots.sections():
            data = self._guarded(
                f"section {section.key}", lambda: section.build(context)
            )
            if data is not None:
                sections[section.key] = data

        new_datasets, new_versions = self._published_per_month(lineages, months)
        totals = _usage_totals(context)
        return {
            "version": SNAPSHOT_VERSION,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "kpis": kpis,
            "months": months,
            "series": {
                "datasets": new_datasets,
                "versions": new_versions,
                "views": self._aligned(
                    months, usage.per_month(context.public_ids, VIEW, since)
                ),
                "downloads": self._aligned(
                    months, usage.per_month(context.public_ids, DOWNLOAD, since)
                ),
            },
            "tops": tops,
            "publication_types": self._publication_types(lineages),
            "usage": {source: dict(counts) for source, counts in totals.items()},
            "sources": usage.sources(),
            "sections": sections,
        }

    # ── pieces ───────────────────────────────────────────────────────────

    @staticmethod
    def _guarded(what: str, compute):
        try:
            return compute()
        except Exception:
            logger.exception("The dashboard leaves out %s, which failed", what)
            db.session.rollback()
            return None

    def _latest(self, lineages: Lineages) -> list[dict]:
        newest = sorted(
            lineages.shown.values(), key=lambda d: (_published(d), d.id), reverse=True
        )
        return [
            self._row(d, _published(d).strftime("%d %b %Y")) for d in newest[:TOP_N]
        ]

    @staticmethod
    def _published_per_month(lineages: Lineages, months: list[str]):
        """New lineages and new versions of known lineages, by the month
        their version was published."""
        datasets = dict.fromkeys(months, 0)
        versions = dict.fromkeys(months, 0)
        for history in lineages.lineages.values():
            for position, version in enumerate(history):
                label = _published(version).strftime("%Y-%m")
                counts = datasets if position == 0 else versions
                if label in counts:
                    counts[label] += 1
        return [datasets[m] for m in months], [versions[m] for m in months]

    @staticmethod
    def _aligned(months: list[str], by_month: dict[str, int]) -> list[int]:
        return [int(by_month.get(m, 0)) for m in months]

    @staticmethod
    def _publication_types(lineages: Lineages) -> list[list]:
        counted: dict[str, int] = {}
        for dataset in lineages.shown.values():
            kind = dataset.ds_meta_data.publication_type
            if kind is not None:
                label = kind.name.replace("_", " ").title()
                counted[label] = counted.get(label, 0) + 1
        return [[label, n] for label, n in sorted(counted.items(), key=lambda i: -i[1])]

    @staticmethod
    def _row(dataset, value) -> dict:
        title = dataset.ds_meta_data.title or ""
        if len(title) > TITLE_MAX_LEN:
            title = title[:TITLE_MAX_LEN] + "…"
        try:
            url = dataset.get_uvlhub_doi_path()
        except Exception:
            url = "#"
        return {"title": title, "url": url, "value": value}

    # ── cache ────────────────────────────────────────────────────────────

    @staticmethod
    def _redis():
        """splent_feature_redis's cache, or None: in the tests, and in a
        product without it."""
        config = current_app.config
        url = config.get("REDIS_CACHE_URL")
        if config.get("TESTING") or not url:
            return None
        client = _redis_clients.get(url)
        if client is None:
            try:
                import redis

                client = _redis_clients[url] = redis.Redis.from_url(url)
            except Exception:
                logger.exception("dashboard cache unavailable")
                return None
        return client

    @staticmethod
    def _read(client, key):
        try:
            raw = client.get(key)
            data = json.loads(raw) if raw else None
        except Exception:
            logger.exception("dashboard cache read failed")
            return None
        if not isinstance(data, dict) or data.get("version") != SNAPSHOT_VERSION:
            return None
        return data
