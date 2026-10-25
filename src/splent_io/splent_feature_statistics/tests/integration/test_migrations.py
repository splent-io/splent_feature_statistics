"""statistics0002_usage against the real database: from the counters of
0.4.0 to the registry of use, and back. The test database is built from
this release's models, so each test first puts it in the shape it starts
from."""

import importlib.util
from pathlib import Path

import sqlalchemy as sa
from alembic.operations import Operations
from alembic.runtime.migration import MigrationContext

from splent_framework.db import db
from splent_io import splent_feature_statistics

VERSIONS = Path(splent_feature_statistics.__file__).parent / "migrations" / "versions"
USAGE_TABLES = {"usage_event", "usage_daily", "usage_note", "usage_salt"}


def _script(filename):
    spec = importlib.util.spec_from_file_location(filename[:-3], VERSIONS / filename)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


REVISION = _script("statistics0002_usage.py")
FIRST = _script("d46494928bf8_splent_feature_statistics.py")


def _run(step):
    with db.engine.begin() as connection:
        with Operations.context(MigrationContext.configure(connection)):
            step()


def _execute(sql):
    with db.engine.begin() as connection:
        return connection.execute(sa.text(sql))


def _tables():
    return set(sa.inspect(db.engine).get_table_names())


def _the_shape_of_0_4_0():
    """The counters' table, with its row, and none of the usage tables."""
    for table in USAGE_TABLES:
        _execute(f"DROP TABLE IF EXISTS {table}")
    _run(FIRST.upgrade)
    _execute(
        "INSERT INTO statistics (datasets_counter, datasets_viewed) VALUES (3, 12)"
    )


def test_it_follows_the_first_revision():
    assert (REVISION.revision, REVISION.down_revision) == (
        "statistics0002_usage",
        "d46494928bf8",
    )


def test_the_counters_give_way_to_the_registry_of_use(test_client):
    with test_client.application.app_context():
        _the_shape_of_0_4_0()

        _run(REVISION.upgrade)

        tables = _tables()
        assert USAGE_TABLES <= tables and "statistics" not in tables
        unique = {
            u["name"]: u["column_names"]
            for u in sa.inspect(db.engine).get_unique_constraints("usage_event")
        }
        assert unique["uq_usage_event_visitor"] == [
            "target_type",
            "target_id",
            "kind",
            "day",
            "visitor_hash",
        ]
        primary = sa.inspect(db.engine).get_pk_constraint("usage_daily")
        assert primary["constrained_columns"] == [
            "target_type",
            "target_id",
            "kind",
            "day",
            "source",
        ]


def test_the_upgrade_on_a_database_that_has_the_tables_changes_nothing(test_client):
    with test_client.application.app_context():
        _execute("INSERT INTO usage_note (source, note) VALUES ('legacy_v2', 'kept')")

        _run(REVISION.upgrade)

        assert _execute("SELECT note FROM usage_note").scalar() == "kept"


def test_the_downgrade_brings_the_counters_back_and_keeps_the_use_carried_over(
    test_client,
):
    """The use of 2.12 has no other copy: a downgrade leaves the tables that
    hold any, and drops the empty ones."""
    with test_client.application.app_context():
        _execute(
            "INSERT INTO usage_daily (target_type, target_id, kind, day, source, "
            "visitors, records) VALUES ('dataset', 1, 'view', '2025-01-10', "
            "'legacy_v2', 5, 9)"
        )

        _run(REVISION.downgrade)

        tables = _tables()
        assert "statistics" in tables
        assert "usage_daily" in tables
        assert not {"usage_event", "usage_note", "usage_salt"} & tables
        assert _execute("SELECT SUM(visitors) FROM usage_daily").scalar() == 5


def test_up_and_down_and_up_again(test_client):
    with test_client.application.app_context():
        _the_shape_of_0_4_0()

        _run(REVISION.upgrade)
        _run(REVISION.downgrade)
        assert "statistics" in _tables() and not USAGE_TABLES & _tables()
        _run(REVISION.upgrade)

        assert USAGE_TABLES <= _tables() and "statistics" not in _tables()
