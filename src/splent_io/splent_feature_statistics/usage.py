"""Recording use, and reading it back (DC-8, DM-5). The tables are in
models.py.

dataset and hubfile announce a visit or a download with a signal and know
nothing of this (signals.py). record() turns the announcement into one row
per target, kind, day and visitor:

- nothing is recorded outside a request, for a dataset anyone may not read
  (a draft, a withdrawn one), for its owner, nor for a robot: an agent that
  names itself as one, as COUNTER's list does, or names nothing;
- the visitor is the account, else the address and the agent of the
  browser, hashed with the day's salt: a visitor is the same visitor all
  day long, and nobody can link two days nor undo the hash once the salt
  goes;
- a second visit of the day adds a hit to the visitor's row: the insert
  meets the unique key and counts, with no read before the write.

The first event of a day rolls the days before it up into usage_daily and
deletes their events and their salts, so the raw records live a day at
most, and nothing has to run at night. `splent feature:statistics
usage-rollup` does the same by hand.

The figures read the days rolled up, of every source, and the events of
the days that are not, so they are right before any roll-up.
"""

from __future__ import annotations

import hashlib
import hmac
import logging
import re
import secrets
from datetime import date, datetime, timezone

import sqlalchemy as sa
from sqlalchemy.dialects.mysql import insert as mysql_insert

from splent_framework.db import db
from splent_io.splent_feature_statistics.models import (
    DATASET,
    HUBFILE,
    LIVE,
    UsageDaily,
    UsageEvent,
    UsageNote,
    UsageSalt,
)

logger = logging.getLogger(__name__)

#: Agents that name themselves as robots or as tools, after COUNTER's list
#: of robots and crawlers. An agent that names nothing counts as one.
ROBOTS = re.compile(
    r"bot|crawl|spider|slurp|archiv|transcoder|scrap|fetch|preview|monitor|"
    r"uptime|check|lighthouse|headless|phantom|curl|wget|httpie|"
    r"python-requests|python-urllib|aiohttp|httpx|go-http-client|okhttp|"
    r"java/|libwww|perl|ruby|apache-httpclient|facebookexternalhit|"
    r"embedly|quora link|whatsapp|skypeuripreview",
    re.IGNORECASE,
)


def today() -> date:
    return datetime.now(timezone.utc).date()


def is_robot(agent: str | None) -> bool:
    return not (agent or "").strip() or bool(ROBOTS.search(agent))


def _visitor(user, request) -> str:
    if user is not None and getattr(user, "is_authenticated", False):
        return f"u:{user.id}"
    agent = request.headers.get("User-Agent", "")
    return f"a:{request.remote_addr}|{agent}"


def _salt(connection, day: date) -> tuple[str, bool]:
    """The salt of ``day``, and whether this call made it: the first event
    of a day makes it, and only that one rolls the days before up."""
    made = connection.execute(
        sa.insert(UsageSalt)
        .prefix_with("IGNORE")
        .values(day=day, salt=secrets.token_hex(32))
    ).rowcount
    salt = connection.execute(
        sa.select(UsageSalt.salt).where(UsageSalt.day == day)
    ).scalar_one()
    return salt, bool(made)


def visitor_hash(salt: str, visitor: str) -> str:
    return hmac.new(salt.encode(), visitor.encode(), hashlib.sha256).hexdigest()


def record(target_type: str, target_id: int, kind: str, dataset) -> bool:
    """Record a visit or a download of ``target_type`` ``target_id``, of
    ``dataset`` (the target itself, or the file's dataset). Answers whether
    it counted. Best effort: whatever goes wrong is logged, never raised,
    and the caller's transaction is not touched (the event goes through a
    connection of its own)."""
    from flask import has_request_context, request
    from flask_login import current_user

    from splent_io.splent_feature_dataset.access import DatasetAccessPolicy

    if not has_request_context() or dataset is None:
        return False
    if not DatasetAccessPolicy.is_public(dataset):
        return False
    try:
        user = current_user._get_current_object()
    except Exception:  # a product with no accounts has no login manager
        user = None
    if user is not None and getattr(user, "is_authenticated", False):
        if dataset.user_id == user.id:
            return False
    if is_robot(request.headers.get("User-Agent")):
        return False

    day = today()
    try:
        with db.engine.begin() as connection:
            salt, first_of_the_day = _salt(connection, day)
            connection.execute(
                mysql_insert(UsageEvent.__table__)
                .values(
                    target_type=target_type,
                    target_id=target_id,
                    kind=kind,
                    day=day,
                    visitor_hash=visitor_hash(salt, _visitor(user, request)),
                    hits=1,
                )
                .on_duplicate_key_update(hits=UsageEvent.__table__.c.hits + 1)
            )
        if first_of_the_day:
            rollup(before=day)
        return True
    except Exception as exc:  # the visit stands without its count
        logger.warning("Usage of %s %s not recorded: %s", target_type, target_id, exc)
        return False


def rollup(before: date | None = None) -> int:
    """Roll the events of the days before ``before`` (today) up into
    usage_daily, as the hub's own (LIVE), and delete them with their salts.
    Answers how many days of a target it rolled up."""
    before = before or today()
    daily = UsageDaily.__table__
    with db.engine.begin() as connection:
        rolled = connection.execute(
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
        connection.execute(sa.delete(UsageEvent).where(UsageEvent.day < before))
        connection.execute(sa.delete(UsageSalt).where(UsageSalt.day < before))
    return rolled


def set_note(source: str, note: str | None, until: date | None = None) -> None:
    """What the dashboard says next to ``source``'s figures, or nothing
    with no ``note``."""
    existing = db.session.get(UsageNote, source)
    if not note:
        if existing is not None:
            db.session.delete(existing)
    elif existing is None:
        db.session.add(UsageNote(source=source, note=note, until=until))
    else:
        existing.note, existing.until = note, until
    db.session.commit()


# ── Reading ──────────────────────────────────────────────────────────────


def _hubfiles():
    """hubfile's table, when the product has it: the files' dataset."""
    return db.metadata.tables.get("hubfiles")


def visits():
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


def _of_public(rows, target_type: str, public_ids: list[int]):
    """The visits of ``target_type`` whose dataset anyone may read now,
    and the dataset each one counts for."""
    if target_type == DATASET:
        dataset_id = rows.c.target_id
        query = sa.select(rows, dataset_id.label("dataset_id"))
    else:
        hubfiles = _hubfiles()
        if hubfiles is None:
            return None
        query = sa.select(rows, hubfiles.c.dataset_id.label("dataset_id")).join(
            hubfiles, hubfiles.c.id == rows.c.target_id
        )
        dataset_id = hubfiles.c.dataset_id
    return query.where(
        rows.c.target_type == target_type, dataset_id.in_(public_ids or [-1])
    )


def totals(public_ids: list[int]) -> dict[str, dict[str, int]]:
    """Visitors by source and by "<target>_<kind>" (dataset_view,
    hubfile_download...), of what anyone may read now."""
    found: dict[str, dict[str, int]] = {}
    for target_type in (DATASET, HUBFILE):
        query = _of_public(visits(), target_type, public_ids)
        if query is None:
            continue
        counted = query.subquery()
        for source, kind, visitors in db.session.execute(
            sa.select(
                counted.c.source, counted.c.kind, sa.func.sum(counted.c.visitors)
            ).group_by(counted.c.source, counted.c.kind)
        ):
            found.setdefault(source, {})[f"{target_type}_{kind}"] = int(visitors or 0)
    return found


def per_month(public_ids: list[int], kind: str, since: date) -> dict[str, int]:
    """Dataset visitors of ``kind`` by month ("YYYY-MM") since ``since``,
    every source together."""
    counted = _of_public(visits(), DATASET, public_ids).subquery()
    month = sa.func.date_format(counted.c.day, "%Y-%m")
    rows = db.session.execute(
        sa.select(month, sa.func.sum(counted.c.visitors))
        .where(counted.c.kind == kind, counted.c.day >= since)
        .group_by(month)
    )
    return {label: int(count or 0) for label, count in rows}


def per_dataset(public_ids: list[int], kind: str) -> dict[int, int]:
    """Dataset visitors of ``kind`` by dataset, every source together."""
    counted = _of_public(visits(), DATASET, public_ids).subquery()
    rows = db.session.execute(
        sa.select(counted.c.dataset_id, sa.func.sum(counted.c.visitors))
        .where(counted.c.kind == kind)
        .group_by(counted.c.dataset_id)
    )
    return {int(dataset_id): int(count or 0) for dataset_id, count in rows}


def sources() -> list[dict]:
    """The sources other than this hub's own: their days and their note."""
    spans = {
        source: (first, last)
        for source, first, last in db.session.execute(
            sa.select(
                UsageDaily.source,
                sa.func.min(UsageDaily.day),
                sa.func.max(UsageDaily.day),
            )
            .where(UsageDaily.source != LIVE)
            .group_by(UsageDaily.source)
        )
    }
    notes = {note.source: note for note in UsageNote.query.all()}
    found = []
    for source in sorted(set(spans) | {s for s in notes if s != LIVE}):
        first, last = spans.get(source, (None, None))
        note = notes.get(source)
        found.append(
            {
                "source": source,
                "first_day": first.isoformat() if first else None,
                "last_day": (
                    (note.until if note and note.until else last).isoformat()
                    if (note and note.until) or last
                    else None
                ),
                "note": note.note if note else None,
            }
        )
    return found
