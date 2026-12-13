"""Human-readable terminal output. Colour is used only on a TTY and respects NO_COLOR."""

from __future__ import annotations

import os
import sys

from .build import BuildResult
from .grade import Grade
from .models import Task


def _color_enabled() -> bool:
    return sys.stdout.isatty() and "NO_COLOR" not in os.environ


def _paint(text: str, code: str) -> str:
    return f"\033[{code}m{text}\033[0m" if _color_enabled() else text


def ok(text: str) -> str:
    return _paint(text, "32")


def bad(text: str) -> str:
    return _paint(text, "31")


def dim(text: str) -> str:
    return _paint(text, "2")


def bold(text: str) -> str:
    return _paint(text, "1")


def render_task(task: Task) -> str:
    hidden = task.hidden_tests
    lines = [
        f"{bold(task.id)}",
        f"  base commit   {task.base_commit[:10]}",
        f"  fix commit    {task.fix_commit[:10]}",
        f"  fail-to-pass  {len(hidden.fail_to_pass)}",
        f"  pass-to-pass  {len(hidden.pass_to_pass)}",
        f"  flaky (kept out)  {len(task.flaky_excluded)}",
        f"  reference     {task.reference.files} file(s), +{task.reference.additions} -{task.reference.deletions}",
    ]
    for test_id in hidden.fail_to_pass:
        lines.append(f"    {ok('FAIL -> PASS')}  {test_id}")
    for test_id in task.flaky_excluded:
        lines.append(f"    {bad('FLAKY')}        {test_id}")
    return "\n".join(lines)


def render_build(result: BuildResult) -> str:
    return f"{ok('verified')}  {render_task(result.task)}\n  written to    {result.out_dir}"


def render_grade(grade: Grade) -> str:
    if not grade.applied:
        return f"{bad('REJECTED')}  {grade.error}"
    status = ok("RESOLVED") if grade.resolved else bad("UNRESOLVED")
    b = grade.breakdown
    assert b is not None
    lines = [
        f"{status}  score {bold(f'{grade.score:.1f}')} / 100",
        f"  fail-to-pass  {grade.f2p_passed}/{grade.f2p_total}",
        f"  pass-to-pass  {grade.p2p_passed}/{grade.p2p_total}",
        f"  correctness {b.correctness:5.1f}   focus {b.focus:5.1f}   scope {b.scope:5.1f}",
        f"  patch         {grade.agent_lines} changed line(s) in {len(grade.touched_files)} file(s)",
    ]
    for test_id in grade.failed_tests:
        lines.append(f"    {bad('FAIL')}  {test_id}")
    for path in grade.ignored_test_edits:
        lines.append(f"    {dim('ignored edit to hidden test file')}  {path}")
    if grade.timed_out:
        lines.append(f"  {bad('the test run timed out')}")
    return "\n".join(lines)
