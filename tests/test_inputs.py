"""Input parsing and validation."""

from __future__ import annotations

import pytest

from geopkg_action.errors import InputError
from geopkg_action.inputs import DEFAULTS, parse_inputs


def test_defaults_round_trip():
    parsed = parse_inputs({})
    assert parsed.python_version == "3.12"
    assert parsed.gdal == "wheels"
    assert parsed.install == "uv"
    assert parsed.lint and parsed.typecheck and parsed.test and parsed.coverage
    assert parsed.build is True
    assert parsed.publish == "none"
    assert parsed.publishes is False
    assert parsed.min_coverage is None
    assert parsed.extras == ()
    assert parsed.working_directory == "."


def test_defaults_mapping_matches_dataclass():
    """DEFAULTS is the contract with action.yml; it must parse cleanly."""
    assert parse_inputs(DEFAULTS) == parse_inputs({})


@pytest.mark.parametrize("raw", ["true", "TRUE", "yes", "on", "1"])
def test_truthy_booleans(raw):
    assert parse_inputs({"lint": raw}).lint is True


@pytest.mark.parametrize("raw", ["false", "FALSE", "no", "off", "0", ""])
def test_falsy_booleans(raw):
    assert parse_inputs({"lint": raw}).lint is False


def test_bad_boolean_is_rejected_with_a_useful_message():
    with pytest.raises(InputError) as excinfo:
        parse_inputs({"typecheck": "maybe"})
    message = str(excinfo.value)
    assert "typecheck" in message
    assert "'maybe'" in message


@pytest.mark.parametrize(
    ("name", "value"),
    [("gdal", "apt-get"), ("install", "poetry"), ("publish", "gemfury")],
)
def test_bad_enum_values_are_rejected(name, value):
    with pytest.raises(InputError) as excinfo:
        parse_inputs({name: value})
    assert name in str(excinfo.value)


@pytest.mark.parametrize("raw", ["ninety", "-1", "101", "1e999"])
def test_bad_min_coverage_is_rejected(raw):
    with pytest.raises(InputError) as excinfo:
        parse_inputs({"min-coverage": raw})
    assert "min-coverage" in str(excinfo.value)


def test_min_coverage_accepts_a_percentage():
    assert parse_inputs({"min-coverage": "85.5"}).min_coverage == pytest.approx(85.5)


def test_empty_python_version_is_rejected():
    with pytest.raises(InputError):
        parse_inputs({"python-version": "   "})


def test_gdal_version_requires_a_system_gdal_mode():
    with pytest.raises(InputError) as excinfo:
        parse_inputs({"gdal": "wheels", "gdal-version": "3.8.4"})
    assert "gdal-version" in str(excinfo.value)
    assert parse_inputs({"gdal": "apt", "gdal-version": "3.8.4"}).gdal_version == "3.8.4"


@pytest.mark.parametrize("raw", ["dev,test", "dev test", " dev , test "])
def test_extras_split_on_commas_or_whitespace(raw):
    assert parse_inputs({"extras": raw}).extras == ("dev", "test")


def test_extras_flags_are_installer_specific():
    uv = parse_inputs({"extras": "dev,test", "install": "uv"})
    assert uv.extras_flags == "--extra dev --extra test"
    pip = parse_inputs({"extras": "dev,test", "install": "pip"})
    assert pip.extras_flags == "[dev,test]"
    assert parse_inputs({"install": "pip"}).extras_flags == ""


def test_publishes_reflects_the_target():
    assert parse_inputs({"publish": "testpypi"}).publishes is True
    assert parse_inputs({"publish": "pypi"}).publish == "pypi"


def test_unknown_keys_are_ignored():
    assert parse_inputs({"totally-unknown": "x"}) == parse_inputs({})


def test_blank_working_directory_falls_back_to_repo_root():
    assert parse_inputs({"working-directory": "  "}).working_directory == "."
