"""No Metronic left in the feature's own templates, scripts and styles.

uvlhub's previous shell was Metronic, Keenthemes' commercial theme, and the
feature drew with it: keenicons (ki-*), its menu classes, its data-kt-
attributes and its KT* globals. The shell is AdminKit now, which has none of
them, so a leftover draws nothing (a blank icon, an unstyled menu) or calls a
global nobody defines, and its licence lets no product of the line ship it.
`splent check:vendor` looks for the same in a product and the releases it
pins; this guard keeps the working copy clean before there is a release.

It reads templates/, assets/ and the Python modules, which drew the sidebar
entry as markup, leaving out vendor/ (libraries the feature ships as they
come, Chart.js here), the built dist/ and these tests, which name what they
look for.
"""

import re
from pathlib import Path

PACKAGE = Path(__file__).resolve().parents[2]

PATTERNS = {
    "a keenicon": re.compile(r"(?<![\w-])ki-[a-z][\w-]*"),
    "a Metronic data attribute": re.compile(r"\bdata-kt-"),
    "a Metronic global": re.compile(r"\bKT[A-Z]\w*"),
    "a Metronic menu class": re.compile(
        r"(?<![\w-])menu-(?:item|link|title|icon|sub|arrow|bullet|content"
        r"|column|rounded|accordion)\b"
    ),
}

SKIPPED = {"tests", "vendor", "dist", "node_modules", "__pycache__"}
SUFFIXES = {".html", ".js", ".css", ".py"}


def _skipped(path):
    folders = path.relative_to(PACKAGE).parts[:-1]
    return bool(SKIPPED & set(folders)) or any(f.startswith(".") for f in folders)


def own_files():
    return sorted(
        path
        for path in PACKAGE.rglob("*")
        if path.is_file() and path.suffix in SUFFIXES and not _skipped(path)
    )


def test_the_guard_reads_the_feature():
    read = {path.relative_to(PACKAGE).as_posix() for path in own_files()}

    assert "templates/statistics/index.html" in read
    assert "templates/hooks/home_statistics.html" in read
    assert "assets/js/scripts.js" in read
    assert "hooks.py" in read
    assert not any(name.startswith(("assets/vendor/", "assets/dist/")) for name in read)


def test_no_metronic_in_the_feature():
    found = []
    for path in own_files():
        text = path.read_text(encoding="utf-8")
        for what, pattern in PATTERNS.items():
            for match in pattern.finditer(text):
                line = text.count("\n", 0, match.start()) + 1
                found.append(
                    f"{path.relative_to(PACKAGE)}:{line}: {what} ({match.group()})"
                )

    assert not found, "Metronic left:\n" + "\n".join(found)
