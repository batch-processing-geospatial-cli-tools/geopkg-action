"""Coverage report parsing and threshold enforcement."""

from __future__ import annotations

import json

import pytest

from geopkg_action.coverage import (
    CoverageError,
    enforce_threshold,
    parse_coverage_json,
    parse_coverage_report,
    parse_coverage_xml,
)

COBERTURA = """<?xml version="1.0" ?>
<coverage version="7.6.1" line-rate="{rate}" branch-rate="0.8">
  <packages/>
</coverage>
"""


def write_xml(tmp_path, rate="0.9341"):
    path = tmp_path / "coverage.xml"
    path.write_text(COBERTURA.format(rate=rate), encoding="utf-8")
    return path


def test_parses_a_well_formed_cobertura_report(tmp_path):
    assert parse_coverage_xml(write_xml(tmp_path)) == pytest.approx(93.41)


def test_full_coverage_reports_one_hundred(tmp_path):
    assert parse_coverage_xml(write_xml(tmp_path, "1")) == pytest.approx(100.0)


def test_missing_report_names_the_path_and_the_likely_cause(tmp_path):
    with pytest.raises(CoverageError) as excinfo:
        parse_coverage_xml(tmp_path / "absent.xml")
    message = str(excinfo.value)
    assert "absent.xml" in message
    assert "--cov" in message


def test_malformed_xml_is_reported_as_such(tmp_path):
    path = tmp_path / "coverage.xml"
    path.write_text("<coverage line-rate='0.5'", encoding="utf-8")
    with pytest.raises(CoverageError, match="not valid XML"):
        parse_coverage_xml(path)


def test_xml_without_a_line_rate_is_rejected(tmp_path):
    path = tmp_path / "coverage.xml"
    path.write_text("<coverage version='7'/>", encoding="utf-8")
    with pytest.raises(CoverageError, match="no line-rate"):
        parse_coverage_xml(path)


def test_non_numeric_line_rate_is_rejected(tmp_path):
    path = tmp_path / "coverage.xml"
    path.write_text("<coverage line-rate='lots'/>", encoding="utf-8")
    with pytest.raises(CoverageError, match="non-numeric"):
        parse_coverage_xml(path)


def test_parses_a_coverage_json_report(tmp_path):
    path = tmp_path / "coverage.json"
    path.write_text(json.dumps({"totals": {"percent_covered": 88.888}}), encoding="utf-8")
    assert parse_coverage_json(path) == pytest.approx(88.89)


def test_malformed_json_is_reported(tmp_path):
    path = tmp_path / "coverage.json"
    path.write_text("{oops", encoding="utf-8")
    with pytest.raises(CoverageError, match="not valid JSON"):
        parse_coverage_json(path)


def test_json_without_totals_is_rejected(tmp_path):
    path = tmp_path / "coverage.json"
    path.write_text(json.dumps({"files": {}}), encoding="utf-8")
    with pytest.raises(CoverageError, match="percent_covered"):
        parse_coverage_json(path)


def test_json_with_a_non_numeric_total_is_rejected(tmp_path):
    path = tmp_path / "coverage.json"
    path.write_text(json.dumps({"totals": {"percent_covered": "n/a"}}), encoding="utf-8")
    with pytest.raises(CoverageError, match="non-numeric"):
        parse_coverage_json(path)


def test_missing_json_report_is_reported(tmp_path):
    with pytest.raises(CoverageError, match="not found"):
        parse_coverage_json(tmp_path / "nope.json")


def test_report_dispatch_follows_the_extension(tmp_path):
    xml = write_xml(tmp_path)
    assert parse_coverage_report(xml) == pytest.approx(93.41)
    js = tmp_path / "coverage.JSON"
    js.write_text(json.dumps({"totals": {"percent_covered": 50}}), encoding="utf-8")
    assert parse_coverage_report(js) == pytest.approx(50.0)


def test_threshold_passes_when_met_exactly():
    enforce_threshold(85.0, 85.0)


def test_threshold_is_a_no_op_without_a_minimum():
    enforce_threshold(1.0, None)


def test_threshold_failure_quotes_both_numbers():
    with pytest.raises(CoverageError) as excinfo:
        enforce_threshold(72.5, 85.0)
    message = str(excinfo.value)
    assert "72.50" in message and "85.00" in message
