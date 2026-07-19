"""Rendering the GitHub step summary.

``$GITHUB_STEP_SUMMARY`` is the one place a CI run can tell you what it actually
did without making you open the log. For a geospatial job the questions are
always the same: which Python, which GDAL, which PROJ, did the tests run, what
was the coverage. Building that table in shell means quoting markdown pipes
inside a heredoc inside YAML; building it here means it can be asserted against
a golden string.
"""

from __future__ import annotations

from dataclasses import dataclass

#: Printed when a value could not be determined — e.g. GDAL version in a job
#: that never installed GDAL. An explicit dash beats an empty cell.
UNKNOWN = "—"


@dataclass(frozen=True, slots=True)
class SummaryData:
    """Everything the summary table shows.

    Every field is optional because the action's steps are individually
    skippable: a lint-only run has no test count and no coverage, and the summary
    must still render.
    """

    python_version: str
    gdal_mode: str
    gdal_version: str | None = None
    proj_version: str | None = None
    package_version: str | None = None
    tests_run: int | None = None
    coverage_percent: float | None = None
    min_coverage: float | None = None
    lint: bool = False
    typecheck: bool = False
    wheel_path: str | None = None
    sdist_path: str | None = None
    published_to: str | None = None


def _cell(value: object) -> str:
    if value is None or value == "":
        return UNKNOWN
    return str(value)


def _status(ran: bool) -> str:
    return "ran" if ran else "skipped"


def render_summary(data: SummaryData) -> str:
    """Render the summary as GitHub-flavoured markdown.

    Returns a string ending in a single newline, ready to append to
    ``$GITHUB_STEP_SUMMARY``.
    """
    lines: list[str] = ["## geopkg-action", ""]
    lines.append("| Item | Value |")
    lines.append("| --- | --- |")
    lines.append(f"| Python | {_cell(data.python_version)} |")
    lines.append(f"| GDAL source | {_cell(data.gdal_mode)} |")
    lines.append(f"| GDAL | {_cell(data.gdal_version)} |")
    lines.append(f"| PROJ | {_cell(data.proj_version)} |")
    lines.append(f"| Package version | {_cell(data.package_version)} |")
    lines.append(f"| Lint (ruff) | {_status(data.lint)} |")
    lines.append(f"| Type check (mypy) | {_status(data.typecheck)} |")
    lines.append(f"| Tests | {_cell(data.tests_run)} |")
    lines.append(f"| Coverage | {_coverage_cell(data)} |")

    if data.wheel_path or data.sdist_path:
        lines.append("")
        lines.append("### Artifacts")
        lines.append("")
        if data.wheel_path:
            lines.append(f"- wheel: `{data.wheel_path}`")
        if data.sdist_path:
            lines.append(f"- sdist: `{data.sdist_path}`")

    if data.published_to:
        lines.append("")
        lines.append(f"Published to **{data.published_to}** via trusted publishing.")

    return "\n".join(lines) + "\n"


def _coverage_cell(data: SummaryData) -> str:
    if data.coverage_percent is None:
        return UNKNOWN
    text = f"{data.coverage_percent:.2f}%"
    if data.min_coverage is not None:
        mark = "pass" if data.coverage_percent + 1e-9 >= data.min_coverage else "fail"
        text += f" (minimum {data.min_coverage:.2f}% — {mark})"
    return text
