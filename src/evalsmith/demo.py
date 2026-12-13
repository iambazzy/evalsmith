"""A self-contained end-to-end demo: build a tiny repo, forge a task from its fix, grade patches."""

from __future__ import annotations

import tempfile
from collections.abc import Callable
from pathlib import Path

from . import gitops
from .build import build_task
from .bundle import load_bundle
from .grade import grade_patch
from .report import bold, dim, render_build, render_grade

_STATS_BUGGY = '''\
def mean(values):
    return sum(values) / len(values)


def median(values):
    ordered = sorted(values)
    return ordered[len(ordered) // 2]
'''

_STATS_FIXED = '''\
def mean(values):
    return sum(values) / len(values)


def median(values):
    ordered = sorted(values)
    middle = len(ordered) // 2
    if len(ordered) % 2 == 0:
        return (ordered[middle - 1] + ordered[middle]) / 2
    return ordered[middle]
'''

_TESTS_BEFORE = '''\
from mathx.stats import mean, median


def test_mean():
    assert mean([1, 2, 3]) == 2


def test_median_odd():
    assert median([3, 1, 2]) == 2
'''

_TESTS_AFTER = _TESTS_BEFORE + '''

def test_median_even():
    assert median([1, 2, 3, 4]) == 2.5
'''


def _write(root: Path, rel: str, text: str) -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _commit(root: Path, message: str) -> str:
    gitops.git("add", "-A", cwd=root)
    gitops.git(
        "-c", "user.name=Demo", "-c", "user.email=demo@example.com", "commit", "-q", "-m", message, cwd=root
    )
    return gitops.git("rev-parse", "HEAD", cwd=root).stdout.strip()


def create_demo_repo(root: Path) -> str:
    """Create a two-commit repo whose second commit fixes ``median``. Returns the fix SHA."""
    root.mkdir(parents=True, exist_ok=True)
    gitops.git("init", "-q", "-b", "main", cwd=root)
    _write(root, "src/mathx/__init__.py", "")
    _write(root, "src/mathx/stats.py", _STATS_BUGGY)
    _write(root, "tests/test_stats.py", _TESTS_BEFORE)
    _commit(root, "Add mathx.stats")
    _write(root, "src/mathx/stats.py", _STATS_FIXED)
    _write(root, "tests/test_stats.py", _TESTS_AFTER)
    return _commit(
        root,
        "Fix median() for even-length input\n\n"
        "median([1, 2, 3, 4]) returns 3 instead of 2.5: it always picks the upper middle\n"
        "element. Even-length inputs should average the two middle values.",
    )


def _patch_from_edits(source: Path, base: str, scratch: Path, edits: dict[str, str]) -> str:
    tree = gitops.clone_at(source, scratch, base)
    for rel, text in edits.items():
        _write(tree, rel, text)
    gitops.git("add", "-A", cwd=tree)
    return gitops.git("diff", "--cached", "--no-color", cwd=tree).stdout


def run_demo(emit: Callable[[str], None] = print, keep: bool = False) -> int:
    with tempfile.TemporaryDirectory(prefix="evalsmith-demo-") as scratch:
        root = Path(scratch)
        repo = root / "mathx"
        fix_sha = create_demo_repo(repo)

        emit(bold("1. forge a task from the bug-fix commit"))
        result = build_task(repo, fix_sha, root / "task", log=lambda m: emit(dim(f"   {m}")))
        emit(render_build(result))
        bundle = load_bundle(result.out_dir)

        base = bundle.task.base_commit
        sloppy = _patch_from_edits(
            repo,
            base,
            root / "scratch-sloppy",
            {
                "src/mathx/stats.py": _STATS_FIXED.replace("def mean", "# rewritten\ndef mean"),
                "scripts/notes.py": "# scratch notes\n" * 40,
            },
        )
        candidates = [
            ("reference solution", bundle.fix_patch),
            ("correct but sprawling patch", sloppy),
            ("empty patch (agent gave up)", ""),
        ]
        emit("")
        emit(bold("2. grade three candidate patches"))
        for label, patch in candidates:
            emit(f"\n   {bold(label)}")
            emit("\n".join("   " + line for line in render_grade(grade_patch(bundle, patch)).splitlines()))
        if keep:
            emit(dim(f"\n   task bundle kept at {result.out_dir}"))
    return 0
