# splent_feature_statistics

The `statistics` feature of a [SPLENT](https://splent.io) product line.

A SPLENT feature is a Python package that a product composes with others:
its models, routes, services, templates and hooks are registered when the
product starts. What this feature provides and requires is listed in the
`[tool.splent.contract]` section of `pyproject.toml`, which
`splent feature:contract --write` keeps in sync with the source.

## Use it in a product

```bash
splent feature:add splent_feature_statistics
```

## Menus

statistics registers one entry in the framework's menu registry.

| Key | Section | Order | Icon | Opens | Shown to |
|-----|---------|-------|------|-------|----------|
| `statistics` | `site` | 20 | `bar-chart-2` | `/statistics`, the dashboard | Everyone |

A product hides or reorders it by key in its `[tool.splent.layout.menu]`.
The shell draws it; statistics adds no sidebar hook of its own.

Its label has a Spanish translation in this feature's own catalog,
"Escritorio", the word admin's catalog gives the same "Dashboard". Babel
merges every feature's catalog into one, so a msgid has a single
translation in a product and the two have to agree.

## What it adds to other pages

- The "Hub statistics" card, in the side column of the home page
  (`home.aside`, the slot public's home opens beside its sections).

The dashboard extends `shell('app')`, so a product that points the
application shell at another layout (`SPLENT_SHELL_APP`) moves it with it.
Its icons are feather's, which the application shell brings, and its looks
are Bootstrap 5.2's.

## What it counts, and the corpus exports

Every figure of the dashboard, the home card and the counters counts the
datasets anyone may read: dataset's access policy (`public_clause()`), so
no draft and nothing withdrawn.

`/statistics/export.csv` and `/statistics/export.json` give one row per
file of a public dataset, with its metrics. Every row says the schema it
follows (`schema_version`, `1` today, raised when a column goes or changes
meaning) and carries `dataset_doi` and `relative_path`, the citable key of
a row: the ids beside them are this hub's own. The text cells of the CSV
that a spreadsheet would run as a formula start with an apostrophe.

## Develop

```bash
splent feature:test splent_feature_statistics
splent feature:contract splent_feature_statistics
```

## Release

```bash
splent feature:release splent_feature_statistics --dry-run --bump patch
splent feature:release splent_feature_statistics
```

The first command rehearses the release and changes nothing. The second
publishes it to the git forge and to PyPI, and a PyPI version is permanent.
