from __future__ import annotations

from pathlib import Path

from conftest import FIXED

from evalsmith import gitops, grade_patch, load_bundle


def _patch(bundle_root: Path, tmp_path: Path, edits: dict[str, str]) -> str:
    bundle = load_bundle(bundle_root)
    tree = gitops.clone_at(bundle.repo_bundle, tmp_path / "scratch", bundle.task.base_commit)
    for rel, text in edits.items():
        target = tree / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
    gitops.git("add", "-A", cwd=tree)
    return gitops.git("diff", "--cached", "--no-color", cwd=tree).stdout


def test_reference_patch_resolves_with_full_marks(make_bundle) -> None:  # type: ignore[no-untyped-def]
    bundle = load_bundle(make_bundle())
    grade = grade_patch(bundle, bundle.fix_patch)
    assert grade.applied and grade.resolved
    assert grade.score == 100.0


def test_empty_patch_is_unresolved(make_bundle) -> None:  # type: ignore[no-untyped-def]
    grade = grade_patch(load_bundle(make_bundle()), "")
    assert grade.applied and not grade.resolved
    assert grade.failed_tests == ["tests.test_calc::test_add"]
    assert grade.score == 0.0


def test_patch_that_does_not_apply_is_rejected(make_bundle) -> None:  # type: ignore[no-untyped-def]
    bogus = "diff --git a/nope.py b/nope.py\n--- a/nope.py\n+++ b/nope.py\n@@ -1 +1 @@\n-x\n+y\n"
    grade = grade_patch(load_bundle(make_bundle()), bogus)
    assert not grade.applied
    assert "does not apply" in grade.error


def test_wrong_fix_fails_the_hidden_test(make_bundle, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    root = make_bundle()
    wrong = _patch(root, tmp_path, {"src/calc.py": "def add(a, b):\n    return a * b\n"})
    grade = grade_patch(load_bundle(root), wrong)
    assert grade.applied and not grade.resolved
    assert grade.f2p_passed == 0


def test_sprawling_correct_patch_is_resolved_but_scores_lower(make_bundle, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    root = make_bundle()
    patch = _patch(root, tmp_path, {"src/calc.py": FIXED, "scripts/junk.py": "x = 1\n" * 30})
    grade = grade_patch(load_bundle(root), patch)
    assert grade.resolved
    assert 70.0 <= grade.score < 100.0
    assert "scripts/junk.py" in grade.touched_files


def test_agent_cannot_rewrite_the_hidden_tests(make_bundle, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    root = make_bundle()
    cheat = _patch(
        root,
        tmp_path,
        {"tests/test_calc.py": "def test_add():\n    assert True\n\n\ndef test_zero():\n    assert True\n"},
    )
    grade = grade_patch(load_bundle(root), cheat)
    assert grade.ignored_test_edits == ["tests/test_calc.py"]
    assert not grade.resolved


def test_grading_never_modifies_the_bundle(make_bundle) -> None:  # type: ignore[no-untyped-def]
    root = make_bundle()
    before = sorted(p.relative_to(root).as_posix() for p in root.rglob("*") if "__pycache__" not in p.parts)
    bundle = load_bundle(root)
    grade_patch(bundle, bundle.fix_patch)
    after = sorted(p.relative_to(root).as_posix() for p in root.rglob("*") if "__pycache__" not in p.parts)
    assert before == after
