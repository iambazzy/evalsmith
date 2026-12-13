from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

from evalsmith import gitops


def write(root: Path, rel: str, text: str) -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def commit(root: Path, message: str) -> str:
    gitops.git("add", "-A", cwd=root)
    gitops.git("-c", "user.name=T", "-c", "user.email=t@example.com", "commit", "-q", "-m", message, cwd=root)
    return gitops.git("rev-parse", "HEAD", cwd=root).stdout.strip()


def init_repo(root: Path) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    gitops.git("init", "-q", "-b", "main", cwd=root)
    return root


BUGGY = "def add(a, b):\n    return a - b\n"
FIXED = "def add(a, b):\n    return a + b\n"
TESTS_BEFORE = "from calc import add\n\n\ndef test_zero():\n    assert add(0, 0) == 0\n"
TESTS_AFTER = TESTS_BEFORE + "\n\ndef test_add():\n    assert add(2, 3) == 5\n"


@pytest.fixture
def bugfix_repo(tmp_path: Path) -> tuple[Path, str]:
    """A repo with one buggy commit and one commit that fixes it and adds a regression test."""
    repo = init_repo(tmp_path / "calc-repo")
    write(repo, "src/calc.py", BUGGY)
    write(repo, "tests/test_calc.py", TESTS_BEFORE)
    commit(repo, "initial")
    write(repo, "src/calc.py", FIXED)
    write(repo, "tests/test_calc.py", TESTS_AFTER)
    fix = commit(repo, "Fix add(): it subtracted\n\nadd(2, 3) returned -1.")
    return repo, fix


@pytest.fixture
def make_bundle(tmp_path: Path, bugfix_repo: tuple[Path, str]) -> Callable[..., Path]:
    from evalsmith import build_task

    def _make(**kwargs: object) -> Path:
        repo, fix = bugfix_repo
        out = tmp_path / "bundle"
        build_task(repo, fix, out, flaky_runs=2, **kwargs)  # type: ignore[arg-type]
        return out

    return _make
