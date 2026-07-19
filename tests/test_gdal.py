"""GDAL provisioning plan resolution."""

from __future__ import annotations

import pytest

from geopkg_action.errors import InputError
from geopkg_action.gdal import (
    APT_PACKAGES,
    APT_SUPPORT_PACKAGES,
    UBUNTUGIS_PPA,
    resolve_gdal_plan,
)


def test_none_mode_installs_nothing():
    plan = resolve_gdal_plan("none")
    assert plan.mode == "none"
    assert plan.apt_install_args() == ()
    assert plan.conda_install_args() == ()
    assert plan.unset_env == ()
    assert not plan.needs_apt and not plan.needs_conda


def test_wheels_mode_clears_inherited_data_paths():
    plan = resolve_gdal_plan("wheels")
    assert plan.mode == "wheels"
    assert plan.apt_install_args() == ()
    # The whole point: wheels mode must *clear* these, never set them.
    assert "GDAL_DATA" in plan.unset_env
    assert "PROJ_LIB" in plan.unset_env
    assert plan.export_env == ()


def test_apt_mode_installs_the_dev_headers_and_exports_the_env():
    plan = resolve_gdal_plan("apt")
    assert plan.needs_apt
    assert plan.apt_install_args() == APT_PACKAGES + APT_SUPPORT_PACKAGES
    assert plan.apt_repositories == ()
    assert set(plan.export_env) == {
        "GDAL_CONFIG",
        "GDAL_VERSION",
        "GDAL_DATA",
        "PROJ_LIB",
    }
    assert plan.extra_apt_env["CPLUS_INCLUDE_PATH"] == "/usr/include/gdal"


def test_apt_mode_with_a_pin_adds_the_ppa_and_globs_the_build_suffix():
    plan = resolve_gdal_plan("apt", "3.8.4")
    assert plan.apt_repositories == (UBUNTUGIS_PPA,)
    # The pin applies only to the GDAL packages: proj-data tracks PROJ.
    assert plan.apt_install_args() == (
        "gdal-bin=3.8.4*",
        "libgdal-dev=3.8.4*",
        *APT_SUPPORT_PACKAGES,
    )


def test_conda_mode_pins_without_a_glob():
    assert resolve_gdal_plan("conda-forge").conda_install_args() == ("gdal", "proj")
    plan = resolve_gdal_plan("conda-forge", "3.9.2")
    assert plan.needs_conda
    assert plan.conda_install_args() == ("gdal=3.9.2", "proj=3.9.2")
    assert plan.apt_install_args() == ()


@pytest.mark.parametrize("mode", ["none", "wheels"])
def test_pinning_a_version_without_a_system_gdal_is_an_error(mode):
    with pytest.raises(InputError) as excinfo:
        resolve_gdal_plan(mode, "3.8.4")
    assert "gdal-version" in str(excinfo.value)


def test_mode_is_normalised_and_unknown_modes_are_rejected():
    assert resolve_gdal_plan("  APT ").mode == "apt"
    with pytest.raises(InputError) as excinfo:
        resolve_gdal_plan("homebrew")
    assert "homebrew" in str(excinfo.value)


def test_empty_version_string_counts_as_no_pin():
    assert resolve_gdal_plan("apt", "   ").version is None
    assert resolve_gdal_plan("wheels", "").mode == "wheels"


def test_every_mode_carries_an_explanatory_note():
    for mode in ("none", "wheels", "apt", "conda-forge"):
        assert resolve_gdal_plan(mode).notes
