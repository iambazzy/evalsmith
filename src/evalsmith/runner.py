"""Run a test command inside a working tree and collect per-test results."""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from .errors import EvalsmithError
from .junit import parse_junit


@dataclass(frozen=True)
class RunOutcome:
    results: dict[str, str]
    returncode: int
    output: str
    timed_out: bool = False

    def tail(self, lines: int = 25) -> str:
        return "\n".join(self.output.strip().splitlines()[-lines:])


def expand_command(command: Sequence[str], junit_path: str | Path) -> list[str]:
    if not any("{junit}" in part for part in command):
        raise EvalsmithError(
            "the test command must contain a {junit} placeholder so results can be read back, "
            'for example: python -m pytest --junitxml={junit}'
        )
    expanded = [part.replace("{junit}", str(junit_path)) for part in command]
    if expanded and expanded[0] == "python":
        expanded[0] = sys.executable
    return expanded


def _environment(tree: Path) -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if k != "PYTEST_ADDOPTS"}
    paths = [str(tree)]
    if (tree / "src").is_dir():
        paths.append(str(tree / "src"))
    if env.get("PYTHONPATH"):
        paths.append(env["PYTHONPATH"])
    env["PYTHONPATH"] = os.pathsep.join(paths)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    return env


def run_tests(tree: str | Path, command: Sequence[str], *, timeout: int = 300) -> RunOutcome:
    tree = Path(tree)
    with tempfile.TemporaryDirectory(prefix="evalsmith-junit-") as scratch:
        junit_path = Path(scratch) / "junit.xml"
        argv = expand_command(command, junit_path)
        try:
            proc = subprocess.run(
                argv,
                cwd=tree,
                env=_environment(tree),
                capture_output=True,
                text=True,
                errors="replace",
                timeout=timeout,
            )
        except subprocess.TimeoutExpired as exc:
            partial = exc.stdout if isinstance(exc.stdout, str) else ""
            return RunOutcome({}, -1, partial, timed_out=True)
        results: dict[str, str] = {}
        if junit_path.exists():
            results = parse_junit(junit_path.read_text(encoding="utf-8", errors="replace"))
        return RunOutcome(results, proc.returncode, proc.stdout + proc.stderr)
