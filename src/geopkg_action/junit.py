"""Counting executed tests from a pytest JUnit XML report.

Only the total matters for the step summary, but the file has two shapes
depending on pytest version: a ``<testsuites>`` root wrapping one
``<testsuite>``, or a bare ``<testsuite>`` root. Handling both here keeps the
action working across the pytest versions users actually pin.
"""

from __future__ import annotations

from pathlib import Path
from xml.etree import ElementTree

from geopkg_action.errors import ActionError


class JUnitError(ActionError):
    """A JUnit report was missing or unreadable."""


def parse_junit_tests(path: str | Path) -> int:
    """Return the number of tests recorded in a pytest JUnit XML report."""
    report = Path(path)
    if not report.is_file():
        raise JUnitError(f"JUnit report not found at {report}")
    try:
        root = ElementTree.parse(report).getroot()
    except ElementTree.ParseError as exc:
        raise JUnitError(f"JUnit report at {report} is not valid XML: {exc}") from exc

    suites = [root] if root.tag == "testsuite" else list(root.iter("testsuite"))
    if not suites:
        raise JUnitError(f"JUnit report at {report} contains no <testsuite> element")

    total = 0
    for suite in suites:
        raw = suite.get("tests")
        if raw is None:
            continue
        try:
            total += int(raw)
        except ValueError as exc:
            raise JUnitError(
                f"JUnit report at {report} has a non-numeric tests attribute {raw!r}"
            ) from exc
    return total
