"""The registry of use (DC-8, DM-5).

Six counters in a row, read, incremented and written back on every visit
and rebuilt from the records by hand when they drifted, are gone. Here the
figures come from the records themselves, and the records are a
visitor a day, never a request:

- ``usage_event``: one row per target, kind, day and visitor, the visitor a
  hash with a salt of that day only (``usage_salt``), so nobody can follow
  a visitor from one day to the next, nor tell who it was once the day's
  salt is gone. ``hits`` counts the requests behind it.
- ``usage_daily``: the days gone by, as how many visitors and how many
  requests each target had, by ``source``: ``live`` for what this hub
  recorded, ``legacy_v2`` for the daily aggregates a migration from an
  older hub carried over (DM-5), with no raw record behind them. A day's
  events are rolled up into it, and go with their salt, once the day is
  over.
- ``usage_note``: what the dashboard says next to the figures of a source
  that is not this hub's own, such as how the older hub counted and why
  its figures read lower here, and until which day it covers.

A target is a dataset or a file (``target_type``, ``target_id``); the kinds
are ``view`` and ``download``. Neither a draft, nor its owner's own visits,
nor a robot are recorded, and no cookie is set.
"""

from splent_framework.db import db

#: The source of what this hub records itself.
LIVE = "live"
#: The source of the daily aggregates a migration carried over (DM-5).
LEGACY_V2 = "legacy_v2"

VIEW = "view"
DOWNLOAD = "download"
DATASET = "dataset"
HUBFILE = "hubfile"


class UsageEvent(db.Model):
    # Kept by the feature itself: not in the admin panel's generic screens.
    __admin_internal__ = True

    __tablename__ = "usage_event"

    id = db.Column(db.Integer, primary_key=True)
    target_type = db.Column(db.String(16), nullable=False)
    target_id = db.Column(db.Integer, nullable=False)
    kind = db.Column(db.String(16), nullable=False)
    day = db.Column(db.Date, nullable=False, index=True)
    visitor_hash = db.Column(db.String(64), nullable=False)
    hits = db.Column(db.Integer, nullable=False, default=1, server_default="1")

    __table_args__ = (
        db.UniqueConstraint(
            "target_type",
            "target_id",
            "kind",
            "day",
            "visitor_hash",
            name="uq_usage_event_visitor",
        ),
    )


class UsageDaily(db.Model):
    # Kept by the feature itself: not in the admin panel's generic screens.
    __admin_internal__ = True

    __tablename__ = "usage_daily"

    target_type = db.Column(db.String(16), primary_key=True)
    target_id = db.Column(db.Integer, primary_key=True)
    kind = db.Column(db.String(16), primary_key=True)
    day = db.Column(db.Date, primary_key=True)
    source = db.Column(db.String(16), primary_key=True, default=LIVE)
    visitors = db.Column(db.Integer, nullable=False)
    records = db.Column(db.Integer, nullable=False)


class UsageNote(db.Model):
    # Kept by the feature itself: not in the admin panel's generic screens.
    __admin_internal__ = True

    __tablename__ = "usage_note"

    source = db.Column(db.String(16), primary_key=True)
    note = db.Column(db.Text, nullable=False)
    # The last day the source's figures cover.
    until = db.Column(db.Date)


class UsageSalt(db.Model):
    # Kept by the feature itself: not in the admin panel's generic screens.
    __admin_internal__ = True

    __tablename__ = "usage_salt"

    day = db.Column(db.Date, primary_key=True)
    salt = db.Column(db.String(64), nullable=False)
