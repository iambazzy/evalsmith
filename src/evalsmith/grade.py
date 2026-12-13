"""Grade an agent's patch against a task bundle."""

from __future__ import annotations

import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from . import gitops
from .bundle import Bundle
from .diffsplit import drop_paths, is_test_path, split_patch
from .errors import PatchError
from .junit import PASS
from .rubric import Breakdown, score
from .runner import run_tests


@dataclass
class Grade:
    applied: bool
    error: str = ""
    resolved: bool = False
    f2p_passed: int = 0
    f2p_total: int = 0
    p2p_passed: int = 0
    p2p_total: int = 0
    failed_tests: list[str] = field(default_factory=list)
    touched_files: list[str] = field(default_factory=list)
    ignored_test_edits: list[str] = field(default_factory=list)
    agent_lines: int = 0
    timed_out: bool = False
    breakdown: Breakdown | None = None

    @property
    def score(self) -> float:
        return self.breakdown.total if self.breakdown else 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "applied": self.applied,
            "error": self.error,
            "resolved": self.resolved,
            "score": self.score,
            "breakdown": self.breakdown.to_dict() if self.breakdown else None,
            "fail_to_pass": {"passed": self.f2p_passed, "total": self.f2p_total},
            "pass_to_pass": {"passed": self.p2p_passed, "total": self.p2p_total},
            "failed_tests": self.failed_tests,
            "touched_files": self.touched_files,
            "ignored_test_edits": self.ignored_test_edits,
            "patch_lines": self.agent_lines,
            "timed_out": self.timed_out,
        }


def grade_patch(bundle: Bundle, agent_patch: str, *, timeout: int = 300) -> Grade:
    task = bundle.task
    hidden_paths = [f.path for f in split_patch(bundle.test_patch)]
    # The agent may not rewrite the hidden tests; any edit to those files is discarded.
    patch, ignored = drop_paths(agent_patch, hidden_paths)
    agent_files = split_patch(patch)
    touched = [f.path for f in agent_files if not is_test_path(f.path, task.test_globs)]
    agent_lines = sum(f.lines for f in agent_files if f.path in touched)

    with tempfile.TemporaryDirectory(prefix="evalsmith-grade-") as scratch:
        tree = gitops.clone_at(bundle.repo_bundle, Path(scratch) / "tree", task.base_commit)
        try:
            gitops.apply_patch(tree, patch)
        except PatchError as exc:
            return Grade(applied=False, error=f"patch does not apply: {exc}", ignored_test_edits=ignored)
        try:
            gitops.apply_patch(tree, bundle.test_patch)
        except PatchError as exc:
            return Grade(
                applied=False,
                error=f"hidden tests conflict with the patch: {exc}",
                ignored_test_edits=ignored,
            )
        outcome = run_tests(tree, task.test_command, timeout=timeout)

    f2p, p2p = task.hidden_tests.fail_to_pass, task.hidden_tests.pass_to_pass
    f2p_passed = sum(1 for t in f2p if outcome.results.get(t) == PASS)
    p2p_passed = sum(1 for t in p2p if outcome.results.get(t) == PASS)
    failed = [t for t in f2p + p2p if outcome.results.get(t) != PASS]

    breakdown = score(
        weights=task.rubric,
        f2p_passed=f2p_passed,
        f2p_total=len(f2p),
        p2p_passed=p2p_passed,
        p2p_total=len(p2p),
        agent_lines=agent_lines,
        reference_lines=task.reference.lines,
        touched_files=touched,
        expected_files=task.expected_files,
    )
    return Grade(
        applied=True,
        resolved=not failed,
        f2p_passed=f2p_passed,
        f2p_total=len(f2p),
        p2p_passed=p2p_passed,
        p2p_total=len(p2p),
        failed_tests=failed,
        touched_files=touched,
        ignored_test_edits=ignored,
        agent_lines=agent_lines,
        timed_out=outcome.timed_out,
        breakdown=breakdown,
    )
