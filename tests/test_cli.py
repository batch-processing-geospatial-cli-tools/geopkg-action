"""The command line surface the composite action's shell steps call."""

from __future__ import annotations

import pytest

from geopkg_action.cli import collect_inputs, main


def read_pairs(path):
    """Parse a GitHub key=value file back into a dict."""
    return dict(
        line.split("=", 1)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line
    )


def test_collect_inputs_reads_the_input_env_convention():
    env = {"INPUT_GDAL": "apt", "INPUT_GDAL_VERSION": "3.8.4", "INPUT_LINT": "false"}
    parsed = collect_inputs(env)
    assert parsed.gdal == "apt"
    assert parsed.gdal_version == "3.8.4"
    assert parsed.lint is False
    # Absent variables fall back to the documented defaults.
    assert parsed.python_version == "3.12"


def test_validate_inputs_writes_env_and_outputs(tmp_path, capsys):
    env_file = tmp_path / "env"
    out_file = tmp_path / "out"
    code = main(
        [
            "validate-inputs",
            "--github-env",
            str(env_file),
            "--github-output",
            str(out_file),
        ],
        env={"INPUT_GDAL": "apt", "INPUT_EXTRAS": "dev", "INPUT_MIN_COVERAGE": "85"},
    )
    assert code == 0
    exported = read_pairs(env_file)
    assert exported["GEOPKG_GDAL_MODE"] == "apt"
    assert exported["GEOPKG_GDAL_APT"] == "true"
    assert exported["GEOPKG_APT_PACKAGES"] == "gdal-bin libgdal-dev proj-bin proj-data"
    assert exported["GEOPKG_EXTRAS_FLAGS"] == "--extra dev"
    assert exported["GEOPKG_MIN_COVERAGE"] == "85"
    outputs = read_pairs(out_file)
    assert outputs["gdal-mode"] == "apt"
    assert outputs["lint"] == "true"
    assert outputs["use-uv"] == "true"
    assert "inputs valid" in capsys.readouterr().out


def test_validate_inputs_disables_coverage_when_tests_are_off(tmp_path):
    env_file = tmp_path / "env"
    main(
        [
            "validate-inputs",
            "--github-env",
            str(env_file),
            "--github-output",
            str(env_file),
        ],
        env={"INPUT_TEST": "false"},
    )
    exported = read_pairs(env_file)
    assert exported["GEOPKG_TEST"] == "false"
    assert exported["GEOPKG_COVERAGE"] == "false"


def test_validate_inputs_fails_loudly_on_a_bad_value(tmp_path, capsys):
    code = main(["validate-inputs"], env={"INPUT_PUBLISH": "gemfury"})
    assert code == 1
    assert "::error::" in capsys.readouterr().err


def test_validate_inputs_prints_when_no_github_env_is_set(capsys):
    assert main(["validate-inputs"], env={}) == 0
    out = capsys.readouterr().out
    assert "# GITHUB_ENV" in out
    assert "GEOPKG_GDAL_MODE=wheels" in out


def test_gdal_plan_command_describes_the_mode(capsys):
    assert main(["gdal-plan", "apt", "--version", "3.8.4"], env={}) == 0
    out = capsys.readouterr().out
    assert "libgdal-dev=3.8.4*" in out
    assert "ubuntugis" in out


def test_gdal_plan_command_rejects_a_bad_mode(capsys):
    assert main(["gdal-plan", "brew"], env={}) == 1
    assert "unknown gdal mode" in capsys.readouterr().err


def write_coverage(tmp_path, rate):
    path = tmp_path / "coverage.xml"
    path.write_text(f"<coverage line-rate='{rate}'/>", encoding="utf-8")
    return path


def test_coverage_gate_publishes_the_percentage(tmp_path, capsys):
    out_file = tmp_path / "out"
    code = main(
        [
            "coverage-gate",
            "--report",
            str(write_coverage(tmp_path, "0.9")),
            "--github-output",
            str(out_file),
        ],
        env={},
    )
    assert code == 0
    assert read_pairs(out_file)["coverage-percent"] == "90.00"
    assert "coverage: 90.00%" in capsys.readouterr().out


def test_coverage_gate_fails_below_the_threshold(tmp_path, capsys):
    code = main(
        [
            "coverage-gate",
            "--report",
            str(write_coverage(tmp_path, "0.5")),
            "--min",
            "85",
        ],
        env={},
    )
    assert code == 1
    assert "below the required minimum" in capsys.readouterr().err


def test_coverage_gate_reads_the_threshold_from_the_environment(tmp_path):
    code = main(
        ["coverage-gate", "--report", str(write_coverage(tmp_path, "0.5"))],
        env={"GEOPKG_MIN_COVERAGE": "85"},
    )
    assert code == 1


def test_coverage_gate_without_a_threshold_only_reports(tmp_path):
    code = main(
        ["coverage-gate", "--report", str(write_coverage(tmp_path, "0.1"))],
        env={"GEOPKG_MIN_COVERAGE": ""},
    )
    assert code == 0


def test_dist_info_extracts_the_version_from_the_wheel_name(tmp_path, capsys):
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "geobbox_example-0.2.0-py3-none-any.whl").write_bytes(b"")
    (dist / "geobbox_example-0.2.0.tar.gz").write_bytes(b"")
    out_file = tmp_path / "out"
    code = main(
        ["dist-info", "--dist-dir", str(dist), "--github-output", str(out_file)], env={}
    )
    assert code == 0
    outputs = read_pairs(out_file)
    assert outputs["version"] == "0.2.0"
    assert outputs["wheel-path"].endswith(".whl")
    assert outputs["sdist-path"].endswith(".tar.gz")
    assert "built version 0.2.0" in capsys.readouterr().out


def test_dist_info_handles_an_sdist_only_build(tmp_path):
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "geobbox_example-1.4.2.tar.gz").write_bytes(b"")
    out_file = tmp_path / "out"
    main(["dist-info", "--dist-dir", str(dist), "--github-output", str(out_file)], env={})
    outputs = read_pairs(out_file)
    assert outputs["version"] == "1.4.2"
    assert outputs["wheel-path"] == ""


@pytest.mark.parametrize("create", [False, True])
def test_dist_info_fails_on_a_missing_or_empty_dist(tmp_path, capsys, create):
    dist = tmp_path / "dist"
    if create:
        dist.mkdir()
    assert main(["dist-info", "--dist-dir", str(dist)], env={}) == 1
    assert "::error::" in capsys.readouterr().err


def test_summary_command_writes_the_step_summary(tmp_path):
    junit = tmp_path / "junit.xml"
    junit.write_text('<testsuite tests="12"/>', encoding="utf-8")
    target = tmp_path / "summary.md"
    code = main(
        [
            "summary",
            "--python-version",
            "3.12.7",
            "--gdal-mode",
            "wheels",
            "--junit",
            str(junit),
            "--coverage-percent",
            "91.5",
            "--lint",
            "true",
            "--github-step-summary",
            str(target),
        ],
        env={"GEOPKG_MIN_COVERAGE": "85"},
    )
    assert code == 0
    body = target.read_text(encoding="utf-8")
    assert "| Tests | 12 |" in body
    assert "91.50% (minimum 85.00% — pass)" in body
    assert "| Lint (ruff) | ran |" in body
    assert "| Type check (mypy) | skipped |" in body


def test_summary_command_tolerates_a_lint_only_run(capsys):
    assert (
        main(["summary", "--python-version", "3.11", "--gdal-mode", "none"], env={}) == 0
    )
    out = capsys.readouterr().out
    assert "| Tests | — |" in out
    assert "| Coverage | — |" in out


def test_summary_command_omits_a_none_publish_target(tmp_path):
    target = tmp_path / "summary.md"
    main(
        [
            "summary",
            "--python-version",
            "3.12",
            "--gdal-mode",
            "wheels",
            "--published-to",
            "none",
            "--github-step-summary",
            str(target),
        ],
        env={},
    )
    assert "trusted publishing" not in target.read_text(encoding="utf-8")


def test_a_missing_subcommand_is_an_argparse_error():
    with pytest.raises(SystemExit):
        main([], env={})
