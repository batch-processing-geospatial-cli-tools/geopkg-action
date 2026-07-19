"""Golden-string tests for the step summary markdown."""

from __future__ import annotations

from geopkg_action.summary import SummaryData, render_summary

FULL = SummaryData(
    python_version="3.12.7",
    gdal_mode="apt",
    gdal_version="3.8.4",
    proj_version="9.4.0",
    package_version="0.2.0",
    tests_run=42,
    coverage_percent=93.41,
    min_coverage=85.0,
    lint=True,
    typecheck=True,
    wheel_path="dist/geobbox_example-0.2.0-py3-none-any.whl",
    sdist_path="dist/geobbox_example-0.2.0.tar.gz",
    published_to="pypi",
)

EXPECTED_FULL = """\
## geopkg-action

| Item | Value |
| --- | --- |
| Python | 3.12.7 |
| GDAL source | apt |
| GDAL | 3.8.4 |
| PROJ | 9.4.0 |
| Package version | 0.2.0 |
| Lint (ruff) | ran |
| Type check (mypy) | ran |
| Tests | 42 |
| Coverage | 93.41% (minimum 85.00% — pass) |

### Artifacts

- wheel: `dist/geobbox_example-0.2.0-py3-none-any.whl`
- sdist: `dist/geobbox_example-0.2.0.tar.gz`

Published to **pypi** via trusted publishing.
"""

EXPECTED_MINIMAL = """\
## geopkg-action

| Item | Value |
| --- | --- |
| Python | 3.11.9 |
| GDAL source | none |
| GDAL | — |
| PROJ | — |
| Package version | — |
| Lint (ruff) | skipped |
| Type check (mypy) | skipped |
| Tests | — |
| Coverage | — |
"""


def test_full_summary_matches_the_golden_string():
    assert render_summary(FULL) == EXPECTED_FULL


def test_minimal_summary_uses_dashes_and_omits_optional_sections():
    data = SummaryData(python_version="3.11.9", gdal_mode="none")
    assert render_summary(data) == EXPECTED_MINIMAL


def test_summary_ends_with_exactly_one_newline():
    rendered = render_summary(FULL)
    assert rendered.endswith("\n") and not rendered.endswith("\n\n")


def test_failing_coverage_is_marked_fail():
    data = SummaryData(
        python_version="3.12",
        gdal_mode="wheels",
        coverage_percent=70.0,
        min_coverage=85.0,
    )
    assert "| Coverage | 70.00% (minimum 85.00% — fail) |" in render_summary(data)


def test_coverage_without_a_minimum_shows_only_the_number():
    data = SummaryData(python_version="3.12", gdal_mode="wheels", coverage_percent=70.0)
    assert "| Coverage | 70.00% |" in render_summary(data)


def test_zero_tests_is_rendered_as_zero_not_a_dash():
    data = SummaryData(python_version="3.12", gdal_mode="wheels", tests_run=0)
    assert "| Tests | 0 |" in render_summary(data)


def test_artifacts_section_appears_with_only_a_wheel():
    data = SummaryData(
        python_version="3.12", gdal_mode="wheels", wheel_path="dist/x-1.0-py3.whl"
    )
    rendered = render_summary(data)
    assert "### Artifacts" in rendered
    assert "sdist:" not in rendered
    assert "trusted publishing" not in rendered
