"""Thin, typed wrappers around the git CLI. This is the only module that shells out to git."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

from .errors import GitError, PatchError

_ENV = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}


def git(
    *args: str,
    cwd: str | Path | None = None,
    input: str | None = None,
    check: bool = True,
) -> subprocess.CompletedProcess[str]:
    proc = subprocess.run(
        ["git", "-c", "safe.directory=*", *args],
        cwd=cwd,
        input=input,
        text=True,
        encoding="utf-8",
        errors="replace",
        capture_output=True,
        env=_ENV,
    )
    if check and proc.returncode != 0:
        detail = (proc.stderr or proc.stdout).strip()
        raise GitError(f"git {' '.join(args[:2])} failed: {detail}")
    return proc


def resolve_commit(repo: str | Path, rev: str) -> str:
    return git("rev-parse", "--verify", f"{rev}^{{commit}}", cwd=repo).stdout.strip()


def parent_of(repo: str | Path, sha: str) -> str:
    parents = git("rev-list", "--parents", "-n", "1", sha, cwd=repo).stdout.split()[1:]
    if len(parents) != 1:
        raise GitError(
            f"commit {sha[:10]} has {len(parents)} parents; "
            "a fix commit must have exactly one so the task has an unambiguous base"
        )
    return parents[0]


def commit_message(repo: str | Path, sha: str) -> str:
    return git("log", "-1", "--format=%B", sha, cwd=repo).stdout.strip()


def diff_between(repo: str | Path, base: str, head: str) -> str:
    return git("diff", "--binary", "--no-renames", "--no-color", base, head, cwd=repo).stdout


def clone_at(source: str | Path, dest: str | Path, sha: str) -> Path:
    """Clone ``source`` into ``dest`` and check out ``sha`` detached."""
    git("clone", "--quiet", "--no-checkout", str(source), str(dest))
    git("checkout", "--quiet", "--detach", sha, cwd=dest)
    return Path(dest)


def apply_patch(tree: str | Path, patch: str, *, check_only: bool = False) -> None:
    """Apply a unified diff to the working tree. Raises PatchError when it does not apply."""
    if not patch.strip():
        return
    text = patch if patch.endswith("\n") else patch + "\n"
    args = ["apply", "--whitespace=nowarn", "--recount"]
    if check_only:
        args.append("--check")
    proc = git(*args, "-", cwd=tree, input=text, check=False)
    if proc.returncode != 0:
        raise PatchError(proc.stderr.strip() or "patch does not apply")


def make_bundle(tree: str | Path, out: str | Path) -> None:
    """Write a git bundle holding the history reachable from the tree's HEAD."""
    git("branch", "--force", "evalsmith-base", "HEAD", cwd=tree)
    git("bundle", "create", str(out), "evalsmith-base", cwd=tree)
