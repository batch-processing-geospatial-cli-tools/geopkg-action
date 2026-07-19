"""Error types shared by the helper modules.

Every failure the action can hit is either "the user wrote something wrong in
their workflow YAML" (:class:`InputError`) or "the run itself failed"
(:class:`ActionError`). Keeping the distinction lets the CLI print a message that
tells the reader *which YAML line to edit*, which is the only thing that matters
when you are staring at a red job on a runner you cannot ssh into.
"""

from __future__ import annotations


class ActionError(Exception):
    """Base class for every error raised by this package."""


class InputError(ActionError):
    """An action input was missing, malformed, or outside its allowed set.

    Raised with a message naming the input, the offending value and the allowed
    values, because the GitHub log is the only debugging surface available.
    """
