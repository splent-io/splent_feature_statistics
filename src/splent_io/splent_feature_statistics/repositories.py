from __future__ import annotations

from datetime import date

import sqlalchemy as sa
from sqlalchemy.dialects.mysql import insert as mysql_insert

from splent_framework.db import db
from splent_framework.repositories.BaseRepository import BaseRepository
from splent_io.splent_feature_dataset.models import (
    Author,
    DataSet,
    DatasetVisibility,
    DSMetaData,
)
from splent_io.splent_feature_statistics.models import (
    DATASET,
    LIVE,
    UsageDaily,
    UsageEvent,
    UsageNote,
    UsageSalt,
)


class DatasetRepository(BaseRepository):
    """dataset's datasets, as the dashboard counts them."""

    def __init__(self):
        super().__init__(DataSet)

    def origins(self) -> dict[int, int | None]:
        """The version each dataset comes from, by its id."""
        return dict(db.session.query(DataSet.id, DataSet.dataset_origin_id).all())

    def listed(self, clause) -> list[DataSet]:
        """Those ``clause`` keeps."""
        return (
            db.session.query(DataSet)
            .join(DSMetaData, DataSet.ds_meta_data_id == DSMetaData.id)
            .filter(clause)
            .all()
        )

    def how_many_authors(self, dataset_ids: list[int]) -> int:
        """The authors some datasets name, each once: by ORCID when the credit
        has one, else by their name as written. An anonymous dataset names
        nobody (DS-3)."""
        identity = sa.func.coalesce(
            sa.func.nullif(sa.func.trim(Author.orcid), ""),
            sa.func.lower(sa.func.trim(Author.name)),
        )
        return int(
            db.session.query(sa.func.count(sa.distinct(identity)))
            .join(DSMetaData, Author.ds_meta_data_id == DSMetaData.id)
            .join(DataSet, DataSet.ds_meta_data_id == DSMetaData.id)
            .filter(DataSet.id.in_(dataset_ids or [-1]))
            .filter(DataSet.visibility == DatasetVisibility.PUBLIC.value)
            .filter(
                sa.or_(
                    DSMetaData.dataset_anonymous.is_(None),
                    ~DSMetaData.dataset_anonymous,
                )
            )
            .scalar()
            or 0
        )


class UsageRepository(BaseRepository):
    """The registry of use. What writes it takes the connection to write
    through: a visit has a transaction of its own, not the request's."""

    def __init__(self):
        super().__init__(UsageDaily)

    # ── Writing ──────────────────────────────────────────────────────────

    def add_salt(self, connection, day: date, salt: str) -> bool:
        """Make ``salt`` that of ``day``, unless it has one. Answers whether
        it did."""
        made = connection.execute(
            sa.insert(UsageSalt).prefix_with("IGNORE").values(day=day, salt=salt)
        ).rowcount
        return bool(made)

    def salt_of(self, connection, day: date) -> str:
        return connection.execute(
            sa.select(UsageSalt.salt).where(UsageSalt.day == day)
        ).scalar_one()

    def add_visit(self, connection, **visit) -> None:
        """Add the visitor's row of the day, or a hit to the one it has."""
        connection.execute(
            mysql_insert(UsageEvent.__table__)
            .values(**visit, hits=1)
            .on_duplicate_key_update(hits=UsageEvent.__table__.c.hits + 1)
        )

    def roll_up(self, connection, before: date) -> int:
        """Add the events of the days before ``before`` to the daily figures.
        Answers how many days of a target there were."""
        daily = UsageDaily.__table__
        return connection.execute(
            sa.text(
                f"INSERT INTO {daily.name} "
                "(target_type, target_id, kind, day, source, visitors, records) "
                "SELECT target_type, target_id, kind, day, :source, COUNT(*), "
                "SUM(hits) FROM usage_event WHERE day < :before "
                "GROUP BY target_type, target_id, kind, day "
                "ON DUPLICATE KEY UPDATE "
                f"visitors = {daily.name}.visitors + VALUES(visitors), "
                f"records = {daily.name}.records + VALUES(records)"
            ),
            {"source": LIVE, "before": before},
        ).rowcount

    def delete_events(self, connection, before: date) -> None:
        """Delete the events of the days before ``before``, and their salts."""
        connection.execute(sa.delete(UsageEvent).where(UsageEvent.day < before))
        connection.execute(sa.delete(UsageSalt).where(UsageSalt.day < before))

    # ── Reading ──────────────────────────────────────────────────────────

    def by_source(self, target_type: str, public_ids: list[int]) -> list[tuple]:
        """``(source, kind, visitors)`` of the targets of a type."""
        query = self._of_public(target_type, public_ids)
        if query is None:
            return []
        counted = query.subquery()
        return db.session.execute(
            sa.select(
                counted.c.source, counted.c.kind, sa.func.sum(counted.c.visitors)
            ).group_by(counted.c.source, counted.c.kind)
        ).all()

    def by_month(self, public_ids: list[int], kind: str, since: date) -> list[tuple]:
        """``("YYYY-MM", visitors)`` of the datasets."""
        counted = self._of_public(DATASET, public_ids).subquery()
        month = sa.func.date_format(counted.c.day, "%Y-%m")
        return db.session.execute(
            sa.select(month, sa.func.sum(counted.c.visitors))
            .where(counted.c.kind == kind, counted.c.day >= since)
            .group_by(month)
        ).all()

    def by_dataset(self, public_ids: list[int], kind: str) -> list[tuple]:
        """``(dataset's id, visitors)``."""
        counted = self._of_public(DATASET, public_ids).subquery()
        return db.session.execute(
            sa.select(counted.c.dataset_id, sa.func.sum(counted.c.visitors))
            .where(counted.c.kind == kind)
            .group_by(counted.c.dataset_id)
        ).all()

    def spans(self) -> list[tuple]:
        """``(source, first day, last day)`` of those not this hub's own."""
        return db.session.execute(
            sa.select(
                UsageDaily.source,
                sa.func.min(UsageDaily.day),
                sa.func.max(UsageDaily.day),
            )
            .where(UsageDaily.source != LIVE)
            .group_by(UsageDaily.source)
        ).all()

    def _of_public(self, target_type: str, public_ids: list[int]):
        """The visits of ``target_type`` whose dataset is one of ``public_ids``,
        and the dataset each one counts for. None for the files of a product
        without hubfile."""
        rows = self._visits()
        if target_type == DATASET:
            dataset_id = rows.c.target_id
            query = sa.select(rows, dataset_id.label("dataset_id"))
        else:
            hubfiles = db.metadata.tables.get("hubfiles")
            if hubfiles is None:
                return None
            dataset_id = hubfiles.c.dataset_id
            query = sa.select(rows, dataset_id.label("dataset_id")).join(
                hubfiles, hubfiles.c.id == rows.c.target_id
            )
        return query.where(
            rows.c.target_type == target_type, dataset_id.in_(public_ids or [-1])
        )

    @staticmethod
    def _visits():
        """Every visitor a day as rows (source, target_type, target_id, kind,
        day, visitors, records): the days rolled up, and the events of the
        days that are not, which are this hub's own."""
        daily = sa.select(
            UsageDaily.source,
            UsageDaily.target_type,
            UsageDaily.target_id,
            UsageDaily.kind,
            UsageDaily.day,
            UsageDaily.visitors,
            UsageDaily.records,
        )
        live = sa.select(
            sa.literal(LIVE).label("source"),
            UsageEvent.target_type,
            UsageEvent.target_id,
            UsageEvent.kind,
            UsageEvent.day,
            sa.literal(1).label("visitors"),
            UsageEvent.hits.label("records"),
        )
        return sa.union_all(daily, live).subquery("visits")


class UsageNoteRepository(BaseRepository):
    def __init__(self):
        super().__init__(UsageNote)

    def by_source(self) -> dict[str, UsageNote]:
        return {note.source: note for note in UsageNote.query.all()}
