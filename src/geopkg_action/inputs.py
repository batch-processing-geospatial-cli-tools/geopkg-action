"""Parsing and validation of the action's inputs.

GitHub Actions hands every input to a composite action as a *string* — there are
no booleans, no enums and no numbers. ``if: inputs.lint`` is true for the string
``"false"``, which is one of the great foot-guns of the platform. This module
turns those strings into a typed :class:`ActionInputs` once, up front, and fails
the job immediately with a readable message rather than half-way through a
20-minute matrix.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Final

from geopkg_action.errors import InputError

GDAL_MODES: Final = ("none", "wheels", "apt", "conda-forge")
INSTALLERS: Final = ("uv", "pip")
PUBLISH_TARGETS: Final = ("none", "testpypi", "pypi")

#: Strings GitHub's own toolkit treats as boolean. Anything else is a mistake and
#: is rejected rather than silently coerced to ``False``.
_TRUE: Final = frozenset({"true", "yes", "on", "1"})
_FALSE: Final = frozenset({"false", "no", "off", "0", ""})

DEFAULTS: Final[dict[str, str]] = {
    "python-version": "3.12",
    "gdal": "wheels",
    "gdal-version": "",
    "install": "uv",
    "extras": "",
    "lint": "true",
    "typecheck": "true",
    "test": "true",
    "test-args": "",
    "coverage": "true",
    "min-coverage": "",
    "build": "true",
    "publish": "none",
    "working-directory": ".",
    "cache": "true",
}


def _as_bool(name: str, raw: str) -> bool:
    """Convert a GitHub input string to a bool, rejecting typos loudly."""
    value = raw.strip().lower()
    if value in _TRUE:
        return True
    if value in _FALSE:
        return False
    raise InputError(
        f"input '{name}' must be a boolean (true/false), got {raw!r}. "
        "Note that YAML quoting matters: use lint: false, not lint: 'False'."
    )


def _as_enum(name: str, raw: str, allowed: tuple[str, ...]) -> str:
    value = raw.strip().lower()
    if value not in allowed:
        raise InputError(
            f"input '{name}' must be one of {', '.join(allowed)}; got {raw!r}"
        )
    return value


def _as_optional_percent(name: str, raw: str) -> float | None:
    """Parse a coverage threshold, which may be empty (meaning "no gate")."""
    value = raw.strip()
    if not value:
        return None
    try:
        number = float(value)
    except ValueError:
        raise InputError(
            f"input '{name}' must be a number between 0 and 100; got {raw!r}"
        ) from None
    if not 0.0 <= number <= 100.0:
        raise InputError(f"input '{name}' must be between 0 and 100; got {number:g}")
    return number


def _split_extras(raw: str) -> tuple[str, ...]:
    """Split ``extras`` on commas or whitespace, so both YAML habits work."""
    return tuple(part for part in raw.replace(",", " ").split() if part)


@dataclass(frozen=True, slots=True)
class ActionInputs:
    """The action's inputs, validated and typed.

    Constructed only through :func:`parse_inputs`; the field defaults mirror the
    defaults declared in ``action.yml`` so the two cannot drift apart silently.
    """

    python_version: str = "3.12"
    gdal: str = "wheels"
    gdal_version: str | None = None
    install: str = "uv"
    extras: tuple[str, ...] = field(default_factory=tuple)
    lint: bool = True
    typecheck: bool = True
    test: bool = True
    test_args: str = ""
    coverage: bool = True
    min_coverage: float | None = None
    build: bool = True
    publish: str = "none"
    working_directory: str = "."
    cache: bool = True

    @property
    def extras_flags(self) -> str:
        """The extras rendered as installer flags for the chosen installer.

        ``uv sync`` wants ``--extra name`` per extra; ``pip install`` wants them
        bundled into the requirement specifier. Doing this in Python keeps the
        shell step down to a single unquoted expansion.
        """
        if not self.extras:
            return ""
        if self.install == "uv":
            return " ".join(f"--extra {extra}" for extra in self.extras)
        return "[" + ",".join(self.extras) + "]"

    @property
    def publishes(self) -> bool:
        """Whether a publish step should run at all."""
        return self.publish != "none"


def parse_inputs(raw: Mapping[str, str]) -> ActionInputs:
    """Validate a mapping of raw action inputs.

    Unknown keys are ignored (GitHub adds its own), missing keys fall back to the
    documented defaults, and every value is checked. Raises :class:`InputError`
    with an actionable message on the first problem found.
    """
    values = {**DEFAULTS, **{k: v for k, v in raw.items() if k in DEFAULTS}}

    python_version = values["python-version"].strip()
    if not python_version:
        raise InputError("input 'python-version' must not be empty")

    gdal = _as_enum("gdal", values["gdal"], GDAL_MODES)
    gdal_version = values["gdal-version"].strip() or None
    if gdal_version and gdal in {"none", "wheels"}:
        raise InputError(
            f"input 'gdal-version' is only meaningful with gdal: apt or "
            f"gdal: conda-forge, but gdal is set to {gdal!r}. Wheel-provided "
            "GDAL is pinned by pinning rasterio/pyogrio instead."
        )

    working_directory = values["working-directory"].strip() or "."

    return ActionInputs(
        python_version=python_version,
        gdal=gdal,
        gdal_version=gdal_version,
        install=_as_enum("install", values["install"], INSTALLERS),
        extras=_split_extras(values["extras"]),
        lint=_as_bool("lint", values["lint"]),
        typecheck=_as_bool("typecheck", values["typecheck"]),
        test=_as_bool("test", values["test"]),
        test_args=values["test-args"].strip(),
        coverage=_as_bool("coverage", values["coverage"]),
        min_coverage=_as_optional_percent("min-coverage", values["min-coverage"]),
        build=_as_bool("build", values["build"]),
        publish=_as_enum("publish", values["publish"], PUBLISH_TARGETS),
        working_directory=working_directory,
        cache=_as_bool("cache", values["cache"]),
    )
