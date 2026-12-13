from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from evalsmith.cli import main


def test_build_then_grade_round_trip(tmp_path: Path, bugfix_repo, capsys) -> None:  # type: ignore[no-untyped-def]
    repo, fix = bugfix_repo
    out = tmp_path / "task"
    assert main(["build", str(repo), fix, "-o", str(out), "--flaky-runs", "1"]) == 0
    assert "FAIL -> PASS" in capsys.readouterr().out

    patch_file = tmp_path / "agent.patch"
    patch_file.write_text((out / "reference" / "fix.patch").read_text())
    assert main(["grade", str(out), str(patch_file), "--json", "--strict"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["resolved"] is True and payload["score"] == 100.0


def test_strict_grade_exits_nonzero_when_unresolved(tmp_path: Path, bugfix_repo) -> None:  # type: ignore[no-untyped-def]
    repo, fix = bugfix_repo
    out = tmp_path / "task"
    main(["build", str(repo), fix, "-o", str(out), "--flaky-runs", "1"])
    empty = tmp_path / "empty.patch"
    empty.write_text("")
    assert main(["grade", str(out), str(empty), "--strict"]) == 1


def test_verify_passes_on_a_fresh_bundle(tmp_path: Path, bugfix_repo) -> None:  # type: ignore[no-untyped-def]
    repo, fix = bugfix_repo
    out = tmp_path / "task"
    main(["build", str(repo), fix, "-o", str(out), "--flaky-runs", "1"])
    assert main(["verify", str(out)]) == 0


def test_pack_exports_only_agent_visible_files(tmp_path: Path, bugfix_repo) -> None:  # type: ignore[no-untyped-def]
    repo, fix = bugfix_repo
    out = tmp_path / "task"
    main(["build", str(repo), fix, "-o", str(out), "--flaky-runs", "1"])
    packed = tmp_path / "agent"
    assert main(["pack", str(out), "-o", str(packed)]) == 0
    assert sorted(p.name for p in packed.iterdir()) == ["brief.md", "repo.bundle"]


def test_errors_are_reported_without_a_traceback(tmp_path: Path, capsys) -> None:  # type: ignore[no-untyped-def]
    assert main(["show", str(tmp_path)]) == 2
    assert "not a task bundle" in capsys.readouterr().err


def test_bundle_runs_standalone_without_the_package_installed(tmp_path: Path, bugfix_repo) -> None:  # type: ignore[no-untyped-def]
    repo, fix = bugfix_repo
    out = tmp_path / "task"
    main(["build", str(repo), fix, "-o", str(out), "--flaky-runs", "1"])
    proc = subprocess.run(
        [sys.executable, "-I", str(out / "run_task.py"), "verify"],
        capture_output=True,
        text=True,
        cwd=tmp_path,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "RESOLVED" in proc.stdout


def test_demo_runs_end_to_end(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["demo"]) == 0
    out = capsys.readouterr().out
    assert "score 100.0" in out and "UNRESOLVED" in out
