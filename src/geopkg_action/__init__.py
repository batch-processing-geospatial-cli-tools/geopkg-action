"""Helper library behind the ``geopkg-action`` composite GitHub Action.

A composite action is a shell script wearing a YAML costume. Anything that needs
real parsing — enum validation, XML coverage reports, version pinning rules,
markdown table rendering — is miserable and untestable in ``bash``. So the action
delegates those parts to this package, which is plain, dependency-free Python and
is covered directly by the test suite.

The package deliberately has **no third-party runtime dependencies**. The action
installs it into a throwaway virtualenv on the runner, and a zero-dependency
install can never conflict with the versions the user's own project pins.
"""

from geopkg_action.coverage import (
    CoverageError,
    parse_coverage_json,
    parse_coverage_report,
    parse_coverage_xml,
)
from geopkg_action.errors import ActionError, InputError
from geopkg_action.gdal import GdalPlan, resolve_gdal_plan
from geopkg_action.inputs import ActionInputs, parse_inputs
from geopkg_action.summary import SummaryData, render_summary

__all__ = [
    "ActionError",
    "ActionInputs",
    "CoverageError",
    "GdalPlan",
    "InputError",
    "SummaryData",
    "parse_coverage_json",
    "parse_coverage_report",
    "parse_coverage_xml",
    "parse_inputs",
    "render_summary",
    "resolve_gdal_plan",
]

__version__ = "0.1.0"
