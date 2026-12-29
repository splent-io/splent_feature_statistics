import csv
import io
import json

from splent_framework.dates import utcnow
from flask import Response, abort, render_template, request, stream_with_context

from splent_io.splent_feature_statistics import slots, statistics_bp
from splent_io.splent_feature_statistics.services import DashboardService


def _labelled(registered, values: dict):
    """(slot, value) of each slot the snapshot holds a value for, in the
    slots' order."""
    return [(slot, values[slot.key]) for slot in registered if slot.key in values]


@statistics_bp.route("/statistics", methods=["GET"])
def index():
    snapshot = DashboardService().snapshot()
    return render_template(
        "statistics/index.html",
        snapshot=snapshot,
        dashboard_kpis=_labelled(slots.kpis(), snapshot["kpis"]),
        dashboard_tops=_labelled(slots.tops(), snapshot["tops"]),
        dashboard_sections=_labelled(slots.sections(), snapshot["sections"]),
        dashboard_exports=slots.exports(),
    )


# ─────────────────────────────────────────────────────────────────────────────
# Reproducibility exports
#
# A table anyone may download, one row per item, as a feature registers it
# (slots.register_export): factlabel's metrics of the corpus, one row per
# UVL model. /statistics/export.csv and /statistics/export.json are the
# addresses the export always had (CO-1), and serve the first export; ?export=<key>
# asks for another. A hub with none answers 404.
# ─────────────────────────────────────────────────────────────────────────────


# A cell that starts with one of these is a formula to a spreadsheet, which
# runs it when the CSV is opened: a dataset title such as
# =HYPERLINK("http://…") would. The cell gets a leading apostrophe, which
# spreadsheets show as text (UV-12).
_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def _csv_cell(value):
    if isinstance(value, str) and value.startswith(_FORMULA_PREFIXES):
        return "'" + value
    return value


def _export_or_404():
    export = slots.get_export(request.args.get("export") or None)
    if export is None:
        abort(404)
    return export


def _filename(export, extension: str) -> str:
    return f"{export.filename}-{utcnow().strftime('%Y%m%d')}.{extension}"


@statistics_bp.route("/statistics/export.csv", methods=["GET"])
def export_csv():
    export = _export_or_404()
    columns = export.columns()

    def generate():
        buf = io.StringIO()
        writer = csv.DictWriter(buf, fieldnames=columns)
        writer.writeheader()
        yield buf.getvalue()
        buf.seek(0)
        buf.truncate(0)

        for row in export.rows():
            writer.writerow({key: _csv_cell(value) for key, value in row.items()})
            yield buf.getvalue()
            buf.seek(0)
            buf.truncate(0)

    return Response(
        stream_with_context(generate()),
        mimetype="text/csv",
        headers={
            "Content-Disposition": f'attachment; filename="{_filename(export, "csv")}"'
        },
    )


@statistics_bp.route("/statistics/export.json", methods=["GET"])
def export_json():
    export = _export_or_404()

    def generate():
        yield "["
        first = True
        for row in export.rows():
            prefix = "" if first else ","
            yield prefix + json.dumps(row, default=str)
            first = False
        yield "]"

    return Response(
        stream_with_context(generate()),
        mimetype="application/json",
        headers={
            "Content-Disposition": f'attachment; filename="{_filename(export, "json")}"'
        },
    )
