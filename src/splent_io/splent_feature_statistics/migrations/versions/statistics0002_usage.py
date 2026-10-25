"""The registry of use takes the place of the counters (DC-7, DC-8, DM-5)

The six counters of ``statistics``, read and written back on every visit,
go: every figure comes from the records now. ``usage_event`` keeps a
visitor a day, ``usage_daily`` the days gone by, the hub's own and the
ones the migration from uvlhub 2.12 carries over (source legacy_v2),
``usage_note`` what the dashboard says of a source, and ``usage_salt`` the
salt of each day not rolled up yet.

The downgrade brings the counters' table back, empty: the release before
this one makes its row on first use and rebuilds it with counters-sync.
It drops the new tables only when they hold nothing, so a downgrade never
takes the use carried over from 2.12 with it; the release before this one
leaves them alone.

Revision ID: statistics0002_usage
Revises: d46494928bf8
Create Date: 2026-10-25 09:00:00
"""

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision = "statistics0002_usage"
down_revision = "d46494928bf8"
branch_labels = None
depends_on = None

USAGE_TABLES = ("usage_event", "usage_daily", "usage_note", "usage_salt")


def _tables():
    return set(sa.inspect(op.get_bind()).get_table_names())


def upgrade():
    present = _tables()
    if "usage_event" not in present:
        op.create_table(
            "usage_event",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("target_type", sa.String(16), nullable=False),
            sa.Column("target_id", sa.Integer(), nullable=False),
            sa.Column("kind", sa.String(16), nullable=False),
            sa.Column("day", sa.Date(), nullable=False),
            sa.Column("visitor_hash", sa.String(64), nullable=False),
            sa.Column("hits", sa.Integer(), nullable=False, server_default="1"),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint(
                "target_type",
                "target_id",
                "kind",
                "day",
                "visitor_hash",
                name="uq_usage_event_visitor",
            ),
        )
        op.create_index("ix_usage_event_day", "usage_event", ["day"])
    if "usage_daily" not in present:
        op.create_table(
            "usage_daily",
            sa.Column("target_type", sa.String(16), nullable=False),
            sa.Column("target_id", sa.Integer(), nullable=False),
            sa.Column("kind", sa.String(16), nullable=False),
            sa.Column("day", sa.Date(), nullable=False),
            sa.Column("source", sa.String(16), nullable=False),
            sa.Column("visitors", sa.Integer(), nullable=False),
            sa.Column("records", sa.Integer(), nullable=False),
            sa.PrimaryKeyConstraint(
                "target_type", "target_id", "kind", "day", "source"
            ),
        )
    if "usage_note" not in present:
        op.create_table(
            "usage_note",
            sa.Column("source", sa.String(16), nullable=False),
            sa.Column("note", sa.Text(), nullable=False),
            sa.Column("until", sa.Date(), nullable=True),
            sa.PrimaryKeyConstraint("source"),
        )
    if "usage_salt" not in present:
        op.create_table(
            "usage_salt",
            sa.Column("day", sa.Date(), nullable=False),
            sa.Column("salt", sa.String(64), nullable=False),
            sa.PrimaryKeyConstraint("day"),
        )
    if "statistics" in present:
        op.drop_table("statistics")


def downgrade():
    present = _tables()
    if "statistics" not in present:
        op.create_table(
            "statistics",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("datasets_counter", sa.Integer(), nullable=True),
            sa.Column("feature_models_counter", sa.Integer(), nullable=True),
            sa.Column("datasets_viewed", sa.Integer(), nullable=True),
            sa.Column("feature_models_viewed", sa.Integer(), nullable=True),
            sa.Column("datasets_downloaded", sa.Integer(), nullable=True),
            sa.Column("feature_models_downloaded", sa.Integer(), nullable=True),
            sa.PrimaryKeyConstraint("id"),
        )
    connection = op.get_bind()
    for table in USAGE_TABLES:
        if table not in present:
            continue
        held = connection.execute(sa.text(f"SELECT COUNT(*) FROM {table}")).scalar()
        if not held:
            op.drop_table(table)
