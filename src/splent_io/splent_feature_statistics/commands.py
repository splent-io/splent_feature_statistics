"""CLI commands contributed by splent_feature_statistics: the registry of
use (usage.py).

Exposed under the ``feature:statistics`` group::

    splent feature:statistics usage-rollup
    splent feature:statistics usage-note legacy_v2 "Use before …" --until 2026-11-30
    splent feature:statistics usage-note legacy_v2 --clear
"""

from datetime import date

import click


@click.command(
    "usage-rollup",
    help=(
        "Roll the days of use that are over up into their daily figures, and "
        "delete their raw events and salts. The first visit of a day does it "
        "too, so this is for a hub nobody visited today."
    ),
)
def usage_rollup():
    from splent_io.splent_feature_statistics import usage
    from splent_io.splent_feature_statistics.services import DashboardService

    rolled = usage.rollup()
    DashboardService().invalidate_cache()
    if rolled:
        from splent_io.splent_feature_statistics.search_fields import refresh_search

        refresh_search()
    click.echo(click.style(f"Rolled up {rolled} days of use.", fg="green"))


@click.command(
    "usage-note",
    help=(
        "Set what the dashboard says next to the figures of SOURCE (legacy_v2, "
        "the use carried over from uvlhub 2.12), and until which day they go."
    ),
)
@click.argument("source")
@click.argument("note", required=False)
@click.option("--until", "until", default=None, help="The last day, YYYY-MM-DD.")
@click.option("--clear", is_flag=True, default=False, help="Remove the note.")
def usage_note(source, note, until, clear):
    from splent_io.splent_feature_statistics import usage
    from splent_io.splent_feature_statistics.services import DashboardService

    if not clear and not note:
        raise click.UsageError("Give the NOTE, or --clear.")
    try:
        last = date.fromisoformat(until) if until else None
    except ValueError as exc:
        raise click.BadParameter("YYYY-MM-DD", param_hint="--until") from exc
    usage.set_note(source, None if clear else note, last)
    DashboardService().invalidate_cache()
    click.echo(
        click.style(
            f"The note of {source} is {'gone' if clear else 'set'}.", fg="green"
        )
    )


cli_commands = [usage_rollup, usage_note]
