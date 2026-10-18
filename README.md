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
