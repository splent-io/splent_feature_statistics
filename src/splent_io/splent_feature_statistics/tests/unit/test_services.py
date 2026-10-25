"""Unit tests for the dashboard's arithmetic and registries: the months of
its series, its numbers, its slots, and how the registry of use tells a
robot and hashes a visitor."""

from datetime import date

from splent_io.splent_feature_statistics import format_thousands, slots
from splent_io.splent_feature_statistics.services import month_labels
from splent_io.splent_feature_statistics.usage import is_robot, visitor_hash


def test_the_series_have_twelve_months_the_current_one_last():
    """DC-7: twelve months, not the thirteen a window of 365 days drew."""
    labels = month_labels(date(2026, 3, 15))

    assert len(labels) == 12
    assert labels[0] == "2025-04" and labels[-1] == "2026-03"


def test_format_thousands():
    assert format_thousands(1234567) == "1 234 567"
    assert format_thousands(1.666) == "1.67"
    assert format_thousands(2.0) == "2"
    assert format_thousands("n/a") == "n/a"


def test_the_slots_come_in_their_order_and_a_key_again_replaces(monkeypatch):
    for name in ("_kpis", "_tops", "_sections", "_exports"):
        monkeypatch.setattr(slots, name, {})

    slots.register_kpi("b", "B", lambda c: 1, order=2)
    slots.register_kpi("a", "A", lambda c: 1, order=1)
    slots.register_kpi("b", "B again", lambda c: 2, order=0)
    slots.register_export("second", "Second", list, list, order=2)
    slots.register_export("first", "First", list, list, order=1)

    assert [kpi.label for kpi in slots.kpis()] == ["B again", "A"]
    assert slots.get_export().key == "first"
    assert slots.get_export("second").label == "Second"
    assert slots.get_export("third") is None


def test_the_context_computes_what_several_slots_read_once():
    context = slots.DashboardContext()
    calls = []

    assert context.once("totals", lambda: calls.append(1) or 7) == 7
    assert context.once("totals", lambda: calls.append(1) or 8) == 7
    assert calls == [1]


def test_robots_and_agents_that_name_nothing_are_not_visitors():
    assert is_robot("Mozilla/5.0 (compatible; Googlebot/2.1)")
    assert is_robot("curl/8.5.0")
    assert is_robot("python-requests/2.32")
    assert is_robot("")
    assert is_robot(None)
    assert not is_robot("Mozilla/5.0 (X11; Linux x86_64) Firefox/131.0")


def test_a_visitor_is_a_hash_of_the_days_salt():
    one = visitor_hash("salt-of-monday", "a:10.0.0.1|Firefox")

    assert one == visitor_hash("salt-of-monday", "a:10.0.0.1|Firefox")
    assert one != visitor_hash("salt-of-tuesday", "a:10.0.0.1|Firefox")
    assert "10.0.0.1" not in one and len(one) == 64
