"""Resolving how GDAL/PROJ should be provisioned on the runner.

Four modes, and the difference between them is the single biggest source of
broken geospatial CI:

``none``
    The job does not touch raster or vector I/O at all. Nothing is installed.

``wheels``
    The default, and the right answer for most projects. ``rasterio``, ``pyogrio``
    and ``pyproj`` ship manylinux wheels with GDAL and PROJ *statically vendored
    inside the wheel*. There is no system GDAL and there must not be one: setting
    ``GDAL_DATA`` or ``PROJ_LIB`` to a system directory in this mode points the
    vendored library at data files from a different GDAL version, and you get
    ``ERROR 4: Unable to open EPSG support file gcs.csv`` or silently wrong
    reprojections. So in wheels mode the correct action is to unset those
    variables, not to set them.

``apt``
    Needed when you build the ``GDAL`` Python bindings from source, or shell out
    to ``gdalwarp``/``ogr2ogr``. Here the variables *are* required, and the order
    matters: ``libgdal-dev`` must be installed before ``pip install GDAL==...``,
    the version passed to pip must be exactly ``gdal-config --version``, and
    ``PROJ_LIB`` must point at the PROJ data directory belonging to the same
    installation. Ubuntu's default archive carries one GDAL per release, so a
    pinned ``gdal-version`` needs the UbuntuGIS PPA.

``conda-forge``
    The escape hatch when you need a specific GDAL that Ubuntu does not ship.
    conda-forge builds GDAL, PROJ and the Python bindings against each other, so
    the environment is self-consistent and no manual variable export is needed.

See the site's notes on
`Managing GDAL and PROJ Environment Variables Across Shells
<https://www.batch-processing.com/cli-architecture-design-patterns/environment-variable-sync/managing-gdal-and-proj-env-vars-across-shells/>`_
for why the wheels-mode "unset it" rule is not an oversight.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Final

from geopkg_action.errors import InputError

#: Packages apt must provide for a source build of the GDAL Python bindings.
#: These are the ones a ``gdal-version`` pin applies to.
APT_PACKAGES: Final = ("gdal-bin", "libgdal-dev")

#: Installed alongside, never pinned. ``proj-data`` carries ``proj.db`` and is
#: only a *Recommends* of libproj, so a ``--no-install-recommends`` install
#: leaves PROJ_LIB pointing at a directory that does not exist. Its version
#: tracks PROJ, not GDAL, so pinning it to ``gdal-version`` would be wrong.
APT_SUPPORT_PACKAGES: Final = ("proj-bin", "proj-data")

#: The PPA that carries GDAL versions other than the one in the Ubuntu archive.
UBUNTUGIS_PPA: Final = "ppa:ubuntugis/ubuntugis-unstable"


@dataclass(frozen=True, slots=True)
class GdalPlan:
    """A fully resolved provisioning plan for one ``gdal`` mode.

    The action's shell steps read these fields instead of re-deriving them, so
    the branching logic lives in tested Python rather than in nested ``if`` blocks
    inside YAML.
    """

    mode: str
    apt_packages: tuple[str, ...] = ()
    apt_support_packages: tuple[str, ...] = ()
    apt_repositories: tuple[str, ...] = ()
    conda_packages: tuple[str, ...] = ()
    #: Variables to export to ``$GITHUB_ENV``. Values that must be discovered on
    #: the runner (``gdal-config --version``) are left as the sentinel below.
    export_env: tuple[str, ...] = ()
    #: Variables that must be *removed* from the environment, see module docstring.
    unset_env: tuple[str, ...] = ()
    notes: str = ""
    version: str | None = None
    extra_apt_env: dict[str, str] = field(default_factory=dict)

    @property
    def needs_apt(self) -> bool:
        """Whether the apt provisioning step should run."""
        return self.mode == "apt"

    @property
    def needs_conda(self) -> bool:
        """Whether the conda-forge provisioning step should run."""
        return self.mode == "conda-forge"

    def apt_install_args(self) -> tuple[str, ...]:
        """The exact package specifiers to hand to ``apt-get install``.

        A pinned version becomes ``libgdal-dev=3.8.4*`` — the trailing glob is
        deliberate, because Ubuntu package versions carry a build suffix
        (``3.8.4+dfsg-1build2``) that nobody wants to write in their workflow.
        """
        if not self.needs_apt:
            return ()
        if self.version is None:
            pinned = self.apt_packages
        else:
            pinned = tuple(f"{package}={self.version}*" for package in self.apt_packages)
        return pinned + self.apt_support_packages

    def conda_install_args(self) -> tuple[str, ...]:
        """The package specifiers for ``conda install -c conda-forge``."""
        if not self.needs_conda:
            return ()
        if self.version is None:
            return self.conda_packages
        return tuple(f"{package}={self.version}" for package in self.conda_packages)


def resolve_gdal_plan(mode: str, version: str | None = None) -> GdalPlan:
    """Build the :class:`GdalPlan` for ``mode``, optionally pinned to ``version``.

    Raises :class:`InputError` for an unknown mode, or for a version pin in a mode
    that cannot honour one.
    """
    normalised = mode.strip().lower()
    pin = (version or "").strip() or None

    if normalised == "none":
        _reject_pin(normalised, pin)
        return GdalPlan(
            mode="none",
            notes="No GDAL/PROJ provisioning requested.",
        )

    if normalised == "wheels":
        _reject_pin(normalised, pin)
        return GdalPlan(
            mode="wheels",
            unset_env=("GDAL_DATA", "PROJ_LIB", "PROJ_DATA", "GDAL_CONFIG"),
            notes=(
                "GDAL and PROJ come from the rasterio/pyogrio/pyproj manylinux "
                "wheels. Inherited GDAL_DATA/PROJ_LIB values are cleared so the "
                "vendored libraries use their own bundled data files."
            ),
        )

    if normalised == "apt":
        return GdalPlan(
            mode="apt",
            apt_packages=APT_PACKAGES,
            apt_support_packages=APT_SUPPORT_PACKAGES,
            apt_repositories=(UBUNTUGIS_PPA,) if pin else (),
            export_env=("GDAL_CONFIG", "GDAL_VERSION", "GDAL_DATA", "PROJ_LIB"),
            version=pin,
            notes=(
                "System GDAL from apt. GDAL_CONFIG, GDAL_VERSION, GDAL_DATA and "
                "PROJ_LIB are exported to $GITHUB_ENV from gdal-config and "
                "pkg-config so later steps (and any source build of the GDAL "
                "Python bindings) agree on one installation."
            ),
            extra_apt_env={
                # Needed so `pip install GDAL==$GDAL_VERSION` finds gdal headers.
                "CPLUS_INCLUDE_PATH": "/usr/include/gdal",
                "C_INCLUDE_PATH": "/usr/include/gdal",
            },
        )

    if normalised == "conda-forge":
        return GdalPlan(
            mode="conda-forge",
            conda_packages=("gdal", "proj"),
            version=pin,
            notes=(
                "GDAL, PROJ and the Python bindings all come from conda-forge, "
                "built against each other. No manual environment export is "
                "needed — activating the environment is enough."
            ),
        )

    raise InputError(
        f"unknown gdal mode {mode!r}; expected one of none, wheels, apt, conda-forge"
    )


def _reject_pin(mode: str, pin: str | None) -> None:
    if pin is not None:
        raise InputError(
            f"gdal-version={pin!r} cannot be honoured in gdal mode {mode!r}; "
            "pin rasterio/pyogrio in your project instead, or switch to "
            "gdal: apt or gdal: conda-forge"
        )
