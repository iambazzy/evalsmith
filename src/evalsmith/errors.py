"""Exception hierarchy. Everything the CLI can report derives from EvalsmithError."""

from __future__ import annotations


class EvalsmithError(Exception):
    """Base class for all expected, user-facing failures."""


class GitError(EvalsmithError):
    """A git command failed."""


class PatchError(EvalsmithError):
    """A patch could not be applied."""


class VerificationError(EvalsmithError):
    """A candidate task failed verification (for example: no test flips from fail to pass)."""


class BundleError(EvalsmithError):
    """A task bundle is missing files, malformed, or has been tampered with."""
