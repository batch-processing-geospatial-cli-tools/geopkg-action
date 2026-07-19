"""JUnit report parsing."""

from __future__ import annotations

import pytest

from geopkg_action.junit import JUnitError, parse_junit_tests


def test_reads_the_wrapped_testsuites_shape(tmp_path):
    path = tmp_path / "junit.xml"
    path.write_text(
        '<testsuites><testsuite name="pytest" tests="17" failures="0"/></testsuites>',
        encoding="utf-8",
    )
    assert parse_junit_tests(path) == 17


def test_reads_a_bare_testsuite_root(tmp_path):
    path = tmp_path / "junit.xml"
    path.write_text('<testsuite name="pytest" tests="5"/>', encoding="utf-8")
    assert parse_junit_tests(path) == 5


def test_sums_multiple_suites(tmp_path):
    path = tmp_path / "junit.xml"
    path.write_text(
        '<testsuites><testsuite tests="3"/><testsuite tests="4"/></testsuites>',
        encoding="utf-8",
    )
    assert parse_junit_tests(path) == 7


def test_missing_file_is_reported(tmp_path):
    with pytest.raises(JUnitError, match="not found"):
        parse_junit_tests(tmp_path / "junit.xml")


def test_malformed_xml_is_reported(tmp_path):
    path = tmp_path / "junit.xml"
    path.write_text("<testsuite", encoding="utf-8")
    with pytest.raises(JUnitError, match="not valid XML"):
        parse_junit_tests(path)


def test_report_without_a_suite_is_reported(tmp_path):
    path = tmp_path / "junit.xml"
    path.write_text("<testsuites/>", encoding="utf-8")
    with pytest.raises(JUnitError, match="no <testsuite>"):
        parse_junit_tests(path)


def test_non_numeric_count_is_reported(tmp_path):
    path = tmp_path / "junit.xml"
    path.write_text('<testsuite tests="many"/>', encoding="utf-8")
    with pytest.raises(JUnitError, match="non-numeric"):
        parse_junit_tests(path)


def test_suite_without_a_count_contributes_nothing(tmp_path):
    path = tmp_path / "junit.xml"
    path.write_text(
        '<testsuites><testsuite/><testsuite tests="2"/></testsuites>', encoding="utf-8"
    )
    assert parse_junit_tests(path) == 2
