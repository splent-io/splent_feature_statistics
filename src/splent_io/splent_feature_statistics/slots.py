"""What the dashboard shows besides the hub's own figures, declared by the
features that know it, so statistics names none of them (DC-7).

statistics counts what every hub has: its datasets, as lineages and as
versions (D15), their authors, and how often they are viewed and
downloaded. The rest belongs to the features that know it, which fill the
dashboard's slots from their init_feature. In uvlhub uvl counts the feature
models, factlabel adds the characterisation of the corpus and its export,
and rating the best and worst rated datasets; a hub of another kind fills
them with its own, or leaves them empty:

    register_kpi(
        "feature_models", "Feature models",
        lambda context: ..., icon="file", home=True, order=40,
    )

- A **KPI** is a number in the row at the top: ``value(context)`` gives
  it, and ``home=True`` puts it on the home page's card too.
- A **top** is a table of datasets: ``rows(context, limit)`` gives
  ``(dataset, value)`` pairs, best first; statistics draws each dataset's
  title and its link.
- A **section** is a block of its own, below the hub's figures:
  ``build(context)`` gives a JSON value, which statistics caches with the
  rest and hands to ``template`` as ``section``. The template may import
  the dashboard's macros, ``statistics/_macros.html`` (kpi, top_table,
  stats_card, breakdown_table and chart).
- An **export** is a table anyone may download as CSV or JSON:
  ``columns()`` names its columns and ``rows()`` yields a dict per row. The
  first one, by order, is the one /statistics/export.csv and
  /statistics/export.json serve; ``?export=<key>`` asks for another.

``context`` (DashboardContext) says which datasets anyone may read now: the
public versions and, of each lineage, the version it shows. What a slot
counts is restricted to them, as statistics' own figures are.

Each is built once per snapshot of the dashboard, which is cached, so a
slot may run a query or two. One that fails is left out and logged, and
the rest of the dashboard stands. Like the other registries, they are
filled from init_feature, once per app, and read while serving.
Registering a key again replaces it.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class DashboardContext:
    """The datasets a figure may count: what anyone may read now."""

    #: Every public version.
    public_ids: list[int] = field(default_factory=list)
    #: Of each lineage with a public version, the version it shows: its
    #: newest public one (D15).
    shown_ids: list[int] = field(default_factory=list)
    #: The first version of each dataset's lineage, by dataset id.
    roots: dict[int, int] = field(default_factory=dict)
    #: What several slots read, computed once per snapshot (once()).
    memo: dict = field(default_factory=dict)

    def once(self, key: str, compute):
        """``compute()``, the first time ``key`` is asked for."""
        if key not in self.memo:
            self.memo[key] = compute()
        return self.memo[key]


@dataclass(frozen=True)
class Kpi:
    key: str
    label: object
    value: object
    icon: str = "hash"
    home: bool = False
    order: int = 100


@dataclass(frozen=True)
class Top:
    key: str
    title: object
    rows: object
    value_label: object = ""
    icon: str = "award"
    badge: str = "text-bg-primary"
    order: int = 100


@dataclass(frozen=True)
class Section:
    key: str
    build: object
    template: str
    order: int = 100


@dataclass(frozen=True)
class Export:
    key: str
    label: object
    columns: object
    rows: object
    filename: str = "export"
    order: int = 100


_kpis: dict[str, Kpi] = {}
_tops: dict[str, Top] = {}
_sections: dict[str, Section] = {}
_exports: dict[str, Export] = {}


def _ordered(registry: dict):
    return sorted(registry.values(), key=lambda item: (item.order, item.key))


def register_kpi(
    key: str, label, value, *, icon: str = "hash", home: bool = False, order=100
) -> None:
    _kpis[key] = Kpi(key, label, value, icon, home, order)


def register_top(
    key: str,
    title,
    rows,
    *,
    value_label="",
    icon: str = "award",
    badge: str = "text-bg-primary",
    order: int = 100,
) -> None:
    _tops[key] = Top(key, title, rows, value_label, icon, badge, order)


def register_section(key: str, build, template: str, *, order: int = 100) -> None:
    _sections[key] = Section(key, build, template, order)


def register_export(
    key: str, label, columns, rows, *, filename: str = "export", order: int = 100
) -> None:
    _exports[key] = Export(key, label, columns, rows, filename, order)


def kpis() -> list[Kpi]:
    return _ordered(_kpis)


def tops() -> list[Top]:
    return _ordered(_tops)


def sections() -> list[Section]:
    return _ordered(_sections)


def exports() -> list[Export]:
    return _ordered(_exports)


def get_kpi(key: str) -> Kpi | None:
    return _kpis.get(key)


def get_top(key: str) -> Top | None:
    return _tops.get(key)


def get_section(key: str) -> Section | None:
    return _sections.get(key)


def get_export(key: str | None = None) -> Export | None:
    """The export ``key`` names, or the first one without a key."""
    if key is None:
        ordered = exports()
        return ordered[0] if ordered else None
    return _exports.get(key)
