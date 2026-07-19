"""Command line entry point used by the composite action's shell steps.

Deliberately built on :mod:`argparse` rather than a nicer framework: the action
installs this package into a virtualenv on the runner, and a zero-dependency
install cannot collide with whatever the user's project pins. The commands are
thin — all the logic lives in the sibling modules, which is where the tests
point.

Every command writes its results to the GitHub files (``$GITHUB_ENV``,
``$GITHUB_OUTPUT``, ``$GITHUB_STEP_SUMMARY``) when they are set, and to stdout
otherwise, so the same commands are runnable locally while debugging a workflow.
"""

from __future__ import annotations

import argparse
import os
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path

from geopkg_action.coverage import enforce_threshold, parse_coverage_report
from geopkg_action.errors import ActionError
from geopkg_action.gdal import resolve_gdal_plan
from geopkg_action.inputs import DEFAULTS, ActionInputs, parse_inputs
from geopkg_action.junit import parse_junit_tests
from geopkg_action.summary import SummaryData, render_summary


def _env_key(input_name: str) -> str:
    """Map an action input name to the env var the action sets for it."""
    return "INPUT_" + input_name.replace("-", "_").upper()


def collect_inputs(env: Mapping[str, str]) -> ActionInputs:
    """Read and validate the action's inputs from ``INPUT_*`` environment vars.

    Composite actions do not get ``INPUT_*`` populated for them the way JavaScript
    actions do, so ``action.yml`` sets them explicitly on the step's ``env:``
    block. Reading them back through one function keeps that contract in one
    place.
    """
    raw = {name: env.get(_env_key(name), "") for name in DEFAULTS}
    present = {name: value for name, value in raw.items() if value != ""}
    return parse_inputs(present)


def _write_kv(target: str | None, pairs: Mapping[str, str], label: str) -> None:
    """Append ``key=value`` lines to a GitHub file, or print them if unset."""
    lines = [f"{key}={value}" for key, value in pairs.items()]
    body = "\n".join(lines)
    if target:
        with Path(target).open("a", encoding="utf-8") as handle:
            handle.write(body + "\n")
    else:
        print(f"# {label}")
        print(body)


def _flag(value: bool) -> str:
    return "true" if value else "false"


def cmd_validate_inputs(args: argparse.Namespace, env: Mapping[str, str]) -> int:
    """Validate inputs and export the normalised values plus the GDAL plan."""
    inputs = collect_inputs(env)
    plan = resolve_gdal_plan(inputs.gdal, inputs.gdal_version)

    exported = {
        "GEOPKG_PYTHON_VERSION": inputs.python_version,
        "GEOPKG_INSTALL": inputs.install,
        "GEOPKG_WORKDIR": inputs.working_directory,
        "GEOPKG_EXTRAS_FLAGS": inputs.extras_flags,
        "GEOPKG_TEST_ARGS": inputs.test_args,
        "GEOPKG_MIN_COVERAGE": ""
        if inputs.min_coverage is None
        else f"{inputs.min_coverage:g}",
        "GEOPKG_LINT": _flag(inputs.lint),
        "GEOPKG_TYPECHECK": _flag(inputs.typecheck),
        "GEOPKG_TEST": _flag(inputs.test),
        "GEOPKG_COVERAGE": _flag(inputs.coverage and inputs.test),
        "GEOPKG_BUILD": _flag(inputs.build),
        "GEOPKG_CACHE": _flag(inputs.cache),
        "GEOPKG_PUBLISH": inputs.publish,
        "GEOPKG_PUBLISHES": _flag(inputs.publishes),
        "GEOPKG_GDAL_MODE": plan.mode,
        "GEOPKG_GDAL_PIN": plan.version or "",
        "GEOPKG_GDAL_APT": _flag(plan.needs_apt),
        "GEOPKG_GDAL_CONDA": _flag(plan.needs_conda),
        "GEOPKG_APT_PACKAGES": " ".join(plan.apt_install_args()),
        "GEOPKG_APT_REPOS": " ".join(plan.apt_repositories),
        "GEOPKG_CONDA_PACKAGES": " ".join(plan.conda_install_args()),
        "GEOPKG_GDAL_UNSET": " ".join(plan.unset_env),
        "GEOPKG_USE_UV": _flag(inputs.install == "uv"),
    }
    _write_kv(args.github_env or env.get("GITHUB_ENV"), exported, "GITHUB_ENV")
    # The same values are published as step outputs. `if:` guards read the
    # outputs rather than the env context, because a step output is unambiguously
    # visible to later steps of a composite action on every runner version.
    outputs = {
        key.removeprefix("GEOPKG_").lower().replace("_", "-"): value
        for key, value in exported.items()
    }
    _write_kv(args.github_output or env.get("GITHUB_OUTPUT"), outputs, "GITHUB_OUTPUT")
    print(f"geopkg-action: inputs valid; GDAL mode '{plan.mode}'. {plan.notes}")
    return 0


def cmd_gdal_plan(args: argparse.Namespace, env: Mapping[str, str]) -> int:
    """Print the resolved GDAL plan; useful when debugging a workflow locally."""
    plan = resolve_gdal_plan(args.mode, args.version)
    print(f"mode: {plan.mode}")
    print(f"apt packages: {' '.join(plan.apt_install_args()) or '-'}")
    print(f"apt repositories: {' '.join(plan.apt_repositories) or '-'}")
    print(f"conda packages: {' '.join(plan.conda_install_args()) or '-'}")
    print(f"export: {' '.join(plan.export_env) or '-'}")
    print(f"unset: {' '.join(plan.unset_env) or '-'}")
    print(f"notes: {plan.notes}")
    return 0


def cmd_coverage_gate(args: argparse.Namespace, env: Mapping[str, str]) -> int:
    """Parse the coverage report, publish the percentage, enforce the minimum."""
    percent = parse_coverage_report(args.report)
    minimum = None
    raw_min = args.min if args.min is not None else env.get("GEOPKG_MIN_COVERAGE", "")
    if isinstance(raw_min, str) and raw_min.strip():
        minimum = float(raw_min)
    elif isinstance(raw_min, float):
        minimum = raw_min

    _write_kv(
        args.github_output or env.get("GITHUB_OUTPUT"),
        {"coverage-percent": f"{percent:.2f}"},
        "GITHUB_OUTPUT",
    )
    print(f"coverage: {percent:.2f}%")
    enforce_threshold(percent, minimum)
    return 0


def cmd_dist_info(args: argparse.Namespace, env: Mapping[str, str]) -> int:
    """Publish the built wheel/sdist paths and the project version as outputs."""
    dist = Path(args.dist_dir)
    if not dist.is_dir():
        raise ActionError(
            f"build directory {dist} does not exist; did 'python -m build' run?"
        )
    wheels = sorted(dist.glob("*.whl"))
    sdists = sorted(dist.glob("*.tar.gz"))
    if not wheels and not sdists:
        raise ActionError(f"no wheel or sdist found in {dist}")

    version = ""
    if wheels:
        # PEP 427 file name:
        # {distribution}-{version}(-{build})?-{python}-{abi}-{platform}.whl
        version = wheels[0].name.split("-")[1]
    elif sdists:
        version = sdists[0].name.removesuffix(".tar.gz").rsplit("-", 1)[-1]

    _write_kv(
        args.github_output or env.get("GITHUB_OUTPUT"),
        {
            "wheel-path": str(wheels[0]) if wheels else "",
            "sdist-path": str(sdists[0]) if sdists else "",
            "version": version,
        },
        "GITHUB_OUTPUT",
    )
    print(f"built version {version or 'unknown'} in {dist}")
    return 0


def cmd_summary(args: argparse.Namespace, env: Mapping[str, str]) -> int:
    """Render the step summary table and append it to ``$GITHUB_STEP_SUMMARY``."""
    tests: int | None = None
    if args.junit and Path(args.junit).is_file():
        tests = parse_junit_tests(args.junit)

    coverage_percent: float | None = None
    if args.coverage_percent and args.coverage_percent.strip():
        coverage_percent = float(args.coverage_percent)

    minimum: float | None = None
    raw_min = args.min_coverage or env.get("GEOPKG_MIN_COVERAGE", "")
    if raw_min.strip():
        minimum = float(raw_min)

    data = SummaryData(
        python_version=args.python_version,
        gdal_mode=args.gdal_mode,
        gdal_version=args.gdal_version or None,
        proj_version=args.proj_version or None,
        package_version=args.package_version or None,
        tests_run=tests,
        coverage_percent=coverage_percent,
        min_coverage=minimum,
        lint=args.lint == "true",
        typecheck=args.typecheck == "true",
        wheel_path=args.wheel_path or None,
        sdist_path=args.sdist_path or None,
        published_to=(args.published_to or None) if args.published_to != "none" else None,
    )
    markdown = render_summary(data)
    target = args.github_step_summary or env.get("GITHUB_STEP_SUMMARY")
    if target:
        with Path(target).open("a", encoding="utf-8") as handle:
            handle.write(markdown)
    else:
        print(markdown, end="")
    return 0


def build_parser() -> argparse.ArgumentParser:
    """Construct the argument parser for every subcommand."""
    parser = argparse.ArgumentParser(
        prog="geopkg-action",
        description="Helper commands for the geopkg-action composite GitHub Action.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    validate = sub.add_parser(
        "validate-inputs", help="validate INPUT_* env vars and export normalised values"
    )
    validate.add_argument("--github-env", default=None)
    validate.add_argument("--github-output", default=None)
    validate.set_defaults(func=cmd_validate_inputs)

    plan = sub.add_parser("gdal-plan", help="show the provisioning plan for a gdal mode")
    plan.add_argument("mode")
    plan.add_argument("--version", default=None)
    plan.set_defaults(func=cmd_gdal_plan)

    gate = sub.add_parser("coverage-gate", help="parse a coverage report and gate on it")
    gate.add_argument("--report", required=True)
    gate.add_argument("--min", default=None)
    gate.add_argument("--github-output", default=None)
    gate.set_defaults(func=cmd_coverage_gate)

    dist = sub.add_parser("dist-info", help="publish wheel/sdist paths and version")
    dist.add_argument("--dist-dir", default="dist")
    dist.add_argument("--github-output", default=None)
    dist.set_defaults(func=cmd_dist_info)

    summary = sub.add_parser("summary", help="render the GitHub step summary")
    summary.add_argument("--python-version", default="")
    summary.add_argument("--gdal-mode", default="none")
    summary.add_argument("--gdal-version", default="")
    summary.add_argument("--proj-version", default="")
    summary.add_argument("--package-version", default="")
    summary.add_argument("--junit", default="")
    summary.add_argument("--coverage-percent", default="")
    summary.add_argument("--min-coverage", default="")
    summary.add_argument("--lint", default="false")
    summary.add_argument("--typecheck", default="false")
    summary.add_argument("--wheel-path", default="")
    summary.add_argument("--sdist-path", default="")
    summary.add_argument("--published-to", default="none")
    summary.add_argument("--github-step-summary", default=None)
    summary.set_defaults(func=cmd_summary)

    return parser


def main(argv: Sequence[str] | None = None, env: Mapping[str, str] | None = None) -> int:
    """Run a subcommand, turning known failures into exit code 1 with a message.

    Unexpected exceptions are deliberately *not* swallowed — a traceback in the
    log is more useful than a polite message when the failure is a bug here.
    """
    parser = build_parser()
    args = parser.parse_args(argv)
    environment = os.environ if env is None else env
    try:
        return int(args.func(args, environment))
    except ActionError as exc:
        print(f"::error::geopkg-action: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
