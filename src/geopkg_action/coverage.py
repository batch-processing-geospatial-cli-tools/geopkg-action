"""Reading a coverage percentage out of a report and enforcing a threshold.

``pytest --cov-fail-under`` exists, but it can only fail the job — it cannot hand
the number back to the workflow. Since the action exposes ``coverage-percent`` as
an output *and* wants it in the step summary, it parses the report itself.

Both formats coverage.py can emit are supported, because projects already have
one or the other wired into their ``pyproject.toml`` and forcing a change would
be rude.
"""

from __future__ import annotations

import json
from pathlib import Path
from xml.etree import ElementTree

from geopkg_action.errors import ActionError


class CoverageError(ActionError):
    """A coverage report was missing, unreadable, or lacked a total."""


def parse_coverage_xml(path: str | Path) -> float:
    """Return the total statement coverage percentage from a Cobertura XML file.

    coverage.py writes ``line-rate`` on the root ``<coverage>`` element as a
    fraction in ``[0, 1]``; this returns it as a percentage rounded to two
    decimals so the value is stable in step summaries and golden tests.
    """
    report = Path(path)
    if not report.is_file():
        raise CoverageError(
            f"coverage report not found at {report}. Did the test step actually "
            "run with --cov, and does coverage's xml output path match?"
        )
    try:
        root = ElementTree.parse(report).getroot()
    except ElementTree.ParseError as exc:
        raise CoverageError(
            f"coverage report at {report} is not valid XML: {exc}"
        ) from exc

    rate = root.get("line-rate")
    if rate is None:
        raise CoverageError(
            f"coverage report at {report} has no line-rate attribute; "
            "it does not look like a Cobertura report written by coverage.py"
        )
    try:
        fraction = float(rate)
    except ValueError as exc:
        raise CoverageError(
            f"coverage report at {report} has a non-numeric line-rate {rate!r}"
        ) from exc
    return round(fraction * 100.0, 2)


def parse_coverage_json(path: str | Path) -> float:
    """Return the total statement coverage percentage from ``coverage json``."""
    report = Path(path)
    if not report.is_file():
        raise CoverageError(f"coverage report not found at {report}")
    try:
        payload = json.loads(report.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise CoverageError(
            f"coverage report at {report} is not valid JSON: {exc}"
        ) from exc

    try:
        percent = payload["totals"]["percent_covered"]
    except (KeyError, TypeError) as exc:
        raise CoverageError(
            f"coverage report at {report} has no totals.percent_covered key"
        ) from exc
    if not isinstance(percent, (int, float)):
        raise CoverageError(
            f"coverage report at {report} has a non-numeric percent_covered"
        )
    return round(float(percent), 2)


def parse_coverage_report(path: str | Path) -> float:
    """Parse either report format, chosen by file extension."""
    report = Path(path)
    if report.suffix.lower() == ".json":
        return parse_coverage_json(report)
    return parse_coverage_xml(report)


def enforce_threshold(percent: float, minimum: float | None) -> None:
    """Raise :class:`CoverageError` when ``percent`` is below ``minimum``.

    A ``None`` minimum means the user asked for a coverage *number* but not a
    coverage *gate*, which is a legitimate setup while a project is climbing
    towards a target.
    """
    if minimum is None:
        return
    if percent + 1e-9 < minimum:
        raise CoverageError(
            f"coverage {percent:.2f}% is below the required minimum {minimum:.2f}%"
        )
