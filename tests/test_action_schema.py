"""Structural tests for ``action.yml``, the README, and the workflows.

These are the tests that stop the three copies of the truth — the action
metadata, the Python defaults in :mod:`geopkg_action.inputs`, and the README
tables — from drifting apart. Documentation drift in a GitHub Action is not a
cosmetic problem: the README is the only interface most users ever read.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pytest
import yaml

from geopkg_action.inputs import DEFAULTS

REPO_ROOT = Path(__file__).resolve().parents[1]
ACTION_PATH = REPO_ROOT / "action.yml"
README_PATH = REPO_ROOT / "README.md"
WORKFLOWS = REPO_ROOT / ".github" / "workflows"

INPUT_REFERENCE = re.compile(r"\$\{\{\s*inputs\.([a-zA-Z0-9_-]+)\s*\}\}")
STEP_REFERENCE = re.compile(r"\$\{\{\s*steps\.([a-zA-Z0-9_-]+)\.outputs\.")


@pytest.fixture(scope="module")
def action() -> dict[str, Any]:
    return yaml.safe_load(ACTION_PATH.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def action_text() -> str:
    return ACTION_PATH.read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def readme() -> str:
    return README_PATH.read_text(encoding="utf-8")


def test_action_is_a_valid_composite_action(action):
    assert action["name"] == "geopkg-action"
    assert action["description"].strip()
    assert action["runs"]["using"] == "composite"
    assert isinstance(action["runs"]["steps"], list)
    assert action["runs"]["steps"]


def test_every_step_has_a_name(action):
    for step in action["runs"]["steps"]:
        assert step.get("name"), f"unnamed step: {step}"


def test_every_run_step_declares_shell_bash(action):
    """Composite actions reject a `run` step without an explicit shell."""
    for step in action["runs"]["steps"]:
        if "run" in step:
            assert step.get("shell") == "bash", f"{step['name']} is missing shell: bash"


def test_every_uses_step_is_pinned_to_a_tag(action):
    for step in action["runs"]["steps"]:
        if "uses" in step:
            assert "@" in step["uses"], f"{step['name']} does not pin a version"


def test_declared_inputs_match_the_python_defaults(action):
    declared = action["inputs"]
    assert set(declared) == set(DEFAULTS)
    for name, spec in declared.items():
        assert str(spec.get("default", "")) == DEFAULTS[name], (
            f"default for '{name}' differs between action.yml and inputs.py"
        )


def test_every_input_has_a_description(action):
    for name, spec in action["inputs"].items():
        assert spec.get("description", "").strip(), f"input '{name}' has no description"


def test_referenced_inputs_are_declared(action, action_text):
    referenced = set(INPUT_REFERENCE.findall(action_text))
    undeclared = referenced - set(action["inputs"])
    assert not undeclared, f"steps reference undeclared inputs: {sorted(undeclared)}"


def test_every_declared_input_is_actually_used(action, action_text):
    referenced = set(INPUT_REFERENCE.findall(action_text))
    unused = set(action["inputs"]) - referenced
    assert not unused, f"declared but never used: {sorted(unused)}"


def test_outputs_are_declared_and_wired_to_real_steps(action, action_text):
    outputs = action["outputs"]
    assert set(outputs) == {"wheel-path", "sdist-path", "coverage-percent", "version"}
    step_ids = {step["id"] for step in action["runs"]["steps"] if "id" in step}
    for name, spec in outputs.items():
        assert spec.get("description", "").strip(), f"output '{name}' has no description"
        referenced = STEP_REFERENCE.findall(spec["value"])
        assert referenced, f"output '{name}' is not wired to a step"
        for step_id in referenced:
            assert step_id in step_ids, (
                f"output '{name}' points at unknown step {step_id}"
            )


def test_optional_stages_are_guarded_by_an_if(action):
    """A `false` input must genuinely skip its step, not run it silently."""
    guarded = {
        "Lint with ruff",
        "Type-check with mypy",
        "Run tests",
        "Check the coverage threshold",
        "Build the wheel and sdist",
        "Collect distribution metadata",
        "Upload the distributions",
        "Publish to TestPyPI",
        "Publish to PyPI",
        "Provision GDAL and PROJ from apt",
        "Provision GDAL and PROJ from conda-forge",
    }
    for step in action["runs"]["steps"]:
        if step["name"] in guarded:
            assert step.get("if"), f"{step['name']} runs unconditionally"
            guarded.discard(step["name"])
    assert not guarded, f"expected steps are missing from action.yml: {sorted(guarded)}"


def test_the_checkout_guard_is_the_first_step(action):
    first = action["runs"]["steps"][0]
    assert "checked out" in first["name"].lower()
    assert "actions/checkout" in first["run"]


def test_readme_documents_every_input(action, readme):
    for name in action["inputs"]:
        assert f"`{name}`" in readme, f"input '{name}' is missing from the README"


def test_readme_documents_every_output(action, readme):
    for name in action["outputs"]:
        assert f"`{name}`" in readme, f"output '{name}' is missing from the README"


def test_readme_uses_markdown_links_not_bare_urls(readme):
    """A bare URL in prose is a link the reader cannot skim past."""
    prose = re.sub(r"```.*?```", "", readme, flags=re.DOTALL)
    prose = re.sub(r"\]\([^)]*\)", "]()", prose)
    prose = re.sub(r"<img[^>]*>", "", prose)
    assert not re.search(r"(?<!\()https?://", prose), "README contains a bare URL"


@pytest.mark.parametrize("workflow", ["ci.yml", "self-test.yml"])
def test_workflows_run_on_the_build_branch(workflow):
    """CI that does not run on `build` means merging blind."""
    data = yaml.safe_load((WORKFLOWS / workflow).read_text(encoding="utf-8"))
    # PyYAML parses the bare key `on` as the boolean True.
    triggers = data.get("on", data.get(True))
    assert "build" in triggers["push"]["branches"]
    assert "main" in triggers["push"]["branches"]


MATRIX_REFERENCE = re.compile(r"\$\{\{\s*matrix\.([a-zA-Z0-9_-]+)\s*\}\}")


def test_self_test_workflow_consumes_the_local_action():
    """The self-test must exercise the action itself, in both GDAL modes."""
    data = yaml.safe_load((WORKFLOWS / "self-test.yml").read_text(encoding="utf-8"))
    modes: set[str] = set()
    used_local = False
    for job in data["jobs"].values():
        matrix = job.get("strategy", {}).get("matrix", {})
        for step in job["steps"]:
            if step.get("uses") != "./":
                continue
            used_local = True
            gdal = str(step.get("with", {}).get("gdal", ""))
            reference = MATRIX_REFERENCE.fullmatch(gdal.strip())
            if reference:
                modes.update(str(value) for value in matrix[reference.group(1)])
            else:
                modes.add(gdal)
    assert used_local, "self-test.yml never uses the action from the checked-out repo"
    assert {"wheels", "apt"} <= modes, f"self-test does not cover apt and wheels: {modes}"
