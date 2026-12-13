"""evalsmith: forge verified coding-eval tasks from real bug-fix commits."""

from __future__ import annotations

__version__ = "0.1.0"

from .build import BuildResult, build_task
from .bundle import Bundle, load_bundle
from .grade import Grade, grade_patch

__all__ = ["BuildResult", "Bundle", "Grade", "build_task", "grade_patch", "load_bundle", "__version__"]
