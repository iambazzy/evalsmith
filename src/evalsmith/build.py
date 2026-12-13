"""Turn a repository and a bug-fix commit into a verified task bundle.

Verification is the whole point. A task is only emitted when:

1. the commit changes both source files and test files,
2. with only the tests applied to the parent commit, at least one test fails,
3. with the reference fix applied as well, those tests pass, and
4. nothing that passed before the fix fails after it.

Tests whose result changes between repeated runs are flagged and excluded.
"""

from __future__ import annotations

import tempfile
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from . import gitops
from .bundle import sha256_text, write_bundle
from .diffsplit import join, partition
from .errors import EvalsmithError, VerificationError
from .flaky import consensus
from .junit import FAIL, PASS
from .models import DEFAULT_TEST_COMMAND, DEFAULT_WEIGHTS, HiddenTests, ReferenceStats, Task
from .runner import RunOutcome, run_tests

Log = Callable[[str], None]


@dataclass(frozen=True)
class BuildResult:
    task: Task
    out_dir: Path
    tests_before: dict[str, str]
    tests_after: dict[str, str]


def _repeat(tree: Path, command: Sequence[str], runs: int, timeout: int, label: str) -> list[dict[str, str]]:
    collected: list[dict[str, str]] = []
    for _ in range(max(1, runs)):
        outcome: RunOutcome = run_tests(tree, command, timeout=timeout)
        if outcome.timed_out:
            raise VerificationError(f"test run timed out after {timeout}s ({label})")
        if not outcome.results:
            raise VerificationError(
                f"the test command produced no results ({label}). Last output:\n{outcome.tail()}"
            )
        collected.append(outcome.results)
    return collected


def build_task(
    repo: str | Path,
    fix: str,
    out_dir: str | Path,
    *,
    brief: str | None = None,
    test_command: Sequence[str] | None = None,
    flaky_runs: int = 3,
    timeout: int = 300,
    extra_test_globs: Sequence[str] = (),
    task_id: str | None = None,
    force: bool = False,
    log: Log = lambda _msg: None,
) -> BuildResult:
    repo = Path(repo).resolve()
    out_dir = Path(out_dir)
    if out_dir.exists() and any(out_dir.iterdir()) and not force:
        raise EvalsmithError(f"{out_dir} already exists and is not empty (use --force to overwrite)")
    command = list(test_command or DEFAULT_TEST_COMMAND)

    fix_sha = gitops.resolve_commit(repo, fix)
    base_sha = gitops.parent_of(repo, fix_sha)
    log(f"fix {fix_sha[:10]}  base {base_sha[:10]}")

    patch = gitops.diff_between(repo, base_sha, fix_sha)
    source_files, test_files = partition(patch, extra_test_globs)
    if not source_files:
        raise VerificationError("the commit changes no source files, only tests")
    if not test_files:
        raise VerificationError("the commit changes no test files, so there is nothing to verify the fix with")
    fix_patch, test_patch = join(source_files), join(test_files)
    log(f"split diff: {len(source_files)} source file(s), {len(test_files)} test file(s)")

    with tempfile.TemporaryDirectory(prefix="evalsmith-build-") as scratch:
        scratch_dir = Path(scratch)
        tree = gitops.clone_at(repo, scratch_dir / "tree", base_sha)
        repo_bundle = scratch_dir / "repo.bundle"
        gitops.make_bundle(tree, repo_bundle)

        gitops.apply_patch(tree, test_patch)
        log(f"running tests on the base commit with only the new tests applied (x{flaky_runs})")
        before_runs = _repeat(tree, command, flaky_runs, timeout, "before the fix")
        before, flaky_before = consensus(before_runs)

        gitops.apply_patch(tree, fix_patch)
        log(f"running tests with the reference fix applied (x{flaky_runs})")
        after_runs = _repeat(tree, command, flaky_runs, timeout, "after the fix")
        after, flaky_after = consensus(after_runs)

        flaky = sorted(set(flaky_before) | set(flaky_after))
        passing_after = [t for t, status in after.items() if status == PASS and t not in flaky]
        fail_to_pass = [t for t in passing_after if before.get(t) != PASS]
        pass_to_pass = [t for t in passing_after if before.get(t) == PASS]
        regressions = [t for t, s in before.items() if s == PASS and after.get(t) == FAIL and t not in flaky]

        if regressions:
            raise VerificationError(
                "the reference fix breaks tests that passed before it: " + ", ".join(sorted(regressions))
            )
        if not fail_to_pass:
            raise VerificationError(
                "no test flips from failing to passing, so the commit does not demonstrate a fix. "
                f"{len(before)} test(s) ran before the fix and {len(after)} after it."
            )

        message = gitops.commit_message(repo, fix_sha)
        task = Task(
            id=task_id or f"{repo.name}-{fix_sha[:8]}",
            brief=(brief or message).strip(),
            repo_name=repo.name,
            base_commit=base_sha,
            fix_commit=fix_sha,
            test_command=command,
            hidden_tests=HiddenTests(sorted(fail_to_pass), sorted(pass_to_pass)),
            flaky_excluded=flaky,
            expected_files=[f.path for f in source_files],
            reference=ReferenceStats(
                files=len(source_files),
                additions=sum(f.additions for f in source_files),
                deletions=sum(f.deletions for f in source_files),
            ),
            test_patch_sha256=sha256_text(test_patch),
            test_globs=list(extra_test_globs),
            rubric=dict(DEFAULT_WEIGHTS),
        )
        write_bundle(out_dir, task, test_patch=test_patch, fix_patch=fix_patch, repo_bundle=repo_bundle)

    log(f"verified: {len(fail_to_pass)} fail-to-pass, {len(pass_to_pass)} pass-to-pass, {len(flaky)} flaky")
    return BuildResult(task=task, out_dir=out_dir, tests_before=before, tests_after=after)
