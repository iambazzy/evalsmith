from __future__ import annotations

from pathlib import Path

import pytest
from conftest import FIXED, TESTS_AFTER, TESTS_BEFORE, commit, init_repo, write

from evalsmith import build_task, load_bundle
from evalsmith.errors import BundleError, EvalsmithError, VerificationError


def test_build_verifies_fail_to_pass_and_pass_to_pass(make_bundle) -> None:  # type: ignore[no-untyped-def]
    bundle = load_bundle(make_bundle())
    hidden = bundle.task.hidden_tests
    assert hidden.fail_to_pass == ["tests.test_calc::test_add"]
    assert hidden.pass_to_pass == ["tests.test_calc::test_zero"]
    assert bundle.task.expected_files == ["src/calc.py"]
    assert bundle.task.reference.lines == 2
    assert "Fix add()" in bundle.task.brief


def test_bundle_layout_separates_hidden_files(make_bundle) -> None:  # type: ignore[no-untyped-def]
    root = make_bundle()
    for name in ("task.json", "brief.md", "repo.bundle", "run_task.py", "hidden/tests.patch", "reference/fix.patch"):
        assert (root / name).is_file(), name
    assert (root / "vendor" / "evalsmith" / "cli.py").is_file()
    assert "test_add" not in (root / "brief.md").read_text()


def test_custom_brief_overrides_commit_message(make_bundle) -> None:  # type: ignore[no-untyped-def]
    assert load_bundle(make_bundle(brief="add() gives wrong answers")).task.brief == "add() gives wrong answers"


def test_refuses_commit_without_test_changes(tmp_path: Path) -> None:
    repo = init_repo(tmp_path / "r")
    write(repo, "src/calc.py", "def add(a, b):\n    return a - b\n")
    write(repo, "tests/test_calc.py", TESTS_BEFORE)
    commit(repo, "initial")
    write(repo, "src/calc.py", FIXED)
    fix = commit(repo, "fix without tests")
    with pytest.raises(VerificationError, match="no test files"):
        build_task(repo, fix, tmp_path / "out", flaky_runs=1)


def test_refuses_fix_that_does_not_flip_any_test(tmp_path: Path) -> None:
    repo = init_repo(tmp_path / "r")
    write(repo, "src/calc.py", FIXED)
    write(repo, "tests/test_calc.py", TESTS_BEFORE)
    commit(repo, "initial")
    write(repo, "src/calc.py", FIXED + "\n# comment\n")
    write(repo, "tests/test_calc.py", TESTS_AFTER)
    fix = commit(repo, "tests that already passed")
    with pytest.raises(VerificationError, match="no test flips"):
        build_task(repo, fix, tmp_path / "out", flaky_runs=1)


def test_refuses_fix_that_breaks_a_passing_test(tmp_path: Path) -> None:
    repo = init_repo(tmp_path / "r")
    write(repo, "src/calc.py", "def add(a, b):\n    return a - b\n")
    write(repo, "tests/test_calc.py", TESTS_BEFORE)
    commit(repo, "initial")
    write(repo, "src/calc.py", "def add(a, b):\n    return a + b + 1\n")
    write(repo, "tests/test_calc.py", TESTS_BEFORE + "\n\ndef test_one():\n    assert add(0, 0) == 1\n")
    fix = commit(repo, "breaks test_zero")
    with pytest.raises(VerificationError, match="breaks tests"):
        build_task(repo, fix, tmp_path / "out", flaky_runs=1)


def test_refuses_to_overwrite_without_force(tmp_path: Path, bugfix_repo, make_bundle) -> None:  # type: ignore[no-untyped-def]
    root = make_bundle()
    repo, fix = bugfix_repo
    with pytest.raises(EvalsmithError, match="not empty"):
        build_task(repo, fix, root, flaky_runs=1)
    build_task(repo, fix, root, flaky_runs=1, force=True)


def test_flaky_tests_are_detected_and_excluded(tmp_path: Path) -> None:
    flaky_test = (
        "from pathlib import Path\n\n\ndef test_flaky():\n"
        "    state = Path(__file__).with_name('.state')\n"
        "    ran_before = state.exists()\n"
        "    if ran_before:\n        state.unlink()\n    else:\n        state.write_text('x')\n"
        "    assert ran_before\n"
    )
    repo = init_repo(tmp_path / "r")
    write(repo, "src/calc.py", "def add(a, b):\n    return a - b\n")
    write(repo, "tests/test_calc.py", TESTS_BEFORE)
    write(repo, "tests/test_flaky.py", flaky_test)
    commit(repo, "initial")
    write(repo, "src/calc.py", FIXED)
    write(repo, "tests/test_calc.py", TESTS_AFTER)
    fix = commit(repo, "fix add")
    result = build_task(repo, fix, tmp_path / "out", flaky_runs=2)
    assert result.task.flaky_excluded == ["tests.test_flaky::test_flaky"]
    assert "tests.test_flaky::test_flaky" not in result.task.hidden_tests.pass_to_pass
    assert result.task.hidden_tests.fail_to_pass == ["tests.test_calc::test_add"]


def test_tampered_hidden_tests_are_rejected(make_bundle) -> None:  # type: ignore[no-untyped-def]
    root = make_bundle()
    patch = root / "hidden" / "tests.patch"
    patch.write_text(patch.read_text() + "\n# edited\n")
    with pytest.raises(BundleError, match="checksum"):
        load_bundle(root)


def test_custom_test_command(tmp_path: Path, bugfix_repo) -> None:  # type: ignore[no-untyped-def]
    repo, fix = bugfix_repo
    result = build_task(
        repo,
        fix,
        tmp_path / "out",
        flaky_runs=1,
        test_command=["python", "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests", "--junitxml={junit}"],
    )
    assert result.task.hidden_tests.fail_to_pass == ["tests.test_calc::test_add"]
