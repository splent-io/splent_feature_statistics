"""The registry of use against the database (DC-8, DM-5): what it records,
what it leaves out, the days it rolls up, and the figures it reads back."""

from datetime import date, timedelta
from unittest.mock import patch

import sqlalchemy as sa
from flask_login import login_user

from splent_framework.db import db
from splent_io.splent_feature_statistics import usage
from splent_io.splent_feature_statistics.models import (
    DATASET,
    DOWNLOAD,
    LEGACY_V2,
    LIVE,
    VIEW,
    UsageDaily,
    UsageEvent,
    UsageSalt,
)


def _fresh():
    """End the session's transaction, so it reads what the registry wrote
    through a connection of its own (MariaDB reads a transaction's first
    snapshot until it ends)."""
    db.session.commit()


def _events():
    _fresh()
    return [
        (e.target_type, e.target_id, e.kind, e.hits)
        for e in db.session.execute(sa.select(UsageEvent)).scalars()
    ]


def test_a_visitor_counts_once_a_day_with_its_hits(
    clean_database, make_user, make_dataset, visit
):
    dataset = make_dataset(make_user())

    with visit():
        assert usage.record(DATASET, dataset.id, VIEW, dataset) is True
    with visit():
        usage.record(DATASET, dataset.id, VIEW, dataset)
    with visit(environ_base={"REMOTE_ADDR": "10.0.0.2"}):
        usage.record(DATASET, dataset.id, VIEW, dataset)

    assert sorted(_events()) == [
        (DATASET, dataset.id, VIEW, 1),
        (DATASET, dataset.id, VIEW, 2),
    ]


def test_an_account_is_one_visitor_wherever_it_signs_in_from(
    clean_database, make_user, make_dataset, visit
):
    ada = make_user()
    dataset = make_dataset(make_user("owner@example.com"))

    for address in ("10.0.0.1", "10.0.0.2"):
        with visit(environ_base={"REMOTE_ADDR": address}):
            login_user(ada)
            usage.record(DATASET, dataset.id, DOWNLOAD, dataset)

    assert _events() == [(DATASET, dataset.id, DOWNLOAD, 2)]


def test_drafts_owners_and_robots_are_not_counted(
    clean_database, make_user, make_dataset, visit
):
    owner = make_user()
    published = make_dataset(owner)
    draft = make_dataset(owner, doi=None)

    with visit():
        assert usage.record(DATASET, draft.id, VIEW, draft) is False
    with visit():
        login_user(owner)
        assert usage.record(DATASET, published.id, VIEW, published) is False
    with visit(agent="Mozilla/5.0 (compatible; bingbot/2.0)"):
        assert usage.record(DATASET, published.id, VIEW, published) is False
    assert usage.record(DATASET, published.id, VIEW, published) is False  # no request

    assert _events() == []


def test_the_first_event_of_a_day_rolls_the_days_before_up(
    clean_database, make_user, make_dataset, visit
):
    """The raw events live a day: the days before are rolled up into their
    figures, and go with their salts, with nothing running at night."""
    dataset = make_dataset(make_user())
    yesterday = usage.today() - timedelta(days=1)

    with patch.object(usage, "today", return_value=yesterday):
        for address in ("10.0.0.1", "10.0.0.2", "10.0.0.1"):
            with visit(environ_base={"REMOTE_ADDR": address}):
                usage.record(DATASET, dataset.id, VIEW, dataset)
    with visit():
        usage.record(DATASET, dataset.id, VIEW, dataset)

    _fresh()
    daily = db.session.execute(sa.select(UsageDaily)).scalars().all()
    assert [(d.day, d.source, d.visitors, d.records) for d in daily] == [
        (yesterday, LIVE, 2, 3)
    ]
    assert [e[3] for e in _events()] == [1]  # today's alone
    salts = db.session.execute(sa.select(UsageSalt.day)).scalars().all()
    assert salts == [usage.today()]


def test_the_figures_read_the_days_rolled_up_and_the_ones_that_are_not(
    clean_database, make_user, make_dataset, visit
):
    user = make_user()
    dataset = make_dataset(user)
    draft = make_dataset(user, doi=None)
    db.session.add_all(
        [
            # What the migration carries over from uvlhub 2.12 (DM-5).
            UsageDaily(
                target_type=DATASET,
                target_id=dataset.id,
                kind=VIEW,
                day=date(2025, 1, 10),
                source=LEGACY_V2,
                visitors=5,
                records=9,
            ),
            # A dataset nobody may read now counts for nothing.
            UsageDaily(
                target_type=DATASET,
                target_id=draft.id,
                kind=VIEW,
                day=date(2025, 1, 10),
                source=LEGACY_V2,
                visitors=50,
                records=50,
            ),
        ]
    )
    db.session.commit()
    with visit():
        usage.record(DATASET, dataset.id, VIEW, dataset)
    _fresh()

    assert usage.totals([dataset.id]) == {
        LEGACY_V2: {"dataset_view": 5},
        LIVE: {"dataset_view": 1},
    }
    assert usage.per_dataset([dataset.id], VIEW) == {dataset.id: 6}
    months = usage.per_month([dataset.id], VIEW, date(2025, 1, 1))
    assert months["2025-01"] == 5 and sum(months.values()) == 6


def test_a_source_carried_over_says_its_days_and_its_note(
    clean_database, make_user, make_dataset
):
    dataset = make_dataset(make_user())
    db.session.add(
        UsageDaily(
            target_type=DATASET,
            target_id=dataset.id,
            kind=DOWNLOAD,
            day=date(2024, 6, 1),
            source=LEGACY_V2,
            visitors=1,
            records=1,
        )
    )
    db.session.commit()

    usage.set_note(
        LEGACY_V2, "Use before 1 December 2026 comes from 2.12.", date(2026, 11, 30)
    )

    assert usage.sources() == [
        {
            "source": LEGACY_V2,
            "first_day": "2024-06-01",
            "last_day": "2026-11-30",
            "note": "Use before 1 December 2026 comes from 2.12.",
        }
    ]
    usage.set_note(LEGACY_V2, None)
    assert usage.sources()[0]["note"] is None


def test_the_signals_of_dataset_and_hubfile_are_recorded(
    test_client, make_user, make_dataset, make_hubfile
):
    """dataset and hubfile announce visits and downloads; the dashboard's
    registry records them, and no counter is written back."""
    from conftest import BROWSER  # noqa: E402 - the tests' own helper

    with test_client.application.app_context():
        dataset = make_dataset(make_user())
        with patch("splent_io.splent_feature_hubfile.tasks.run_task"):
            hubfile_id = make_hubfile(dataset).id
        dataset_id = dataset.id

    headers = {"User-Agent": BROWSER}
    test_client.get("/doi/10.1234/test1/", headers=headers)
    test_client.get(f"/hubfiles/download/{hubfile_id}", headers=headers)

    with test_client.application.app_context():
        assert sorted(_events()) == [
            (DATASET, dataset_id, VIEW, 1),
            ("hubfile", hubfile_id, DOWNLOAD, 1),
        ]
