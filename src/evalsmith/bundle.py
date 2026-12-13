"""The on-disk task bundle.

::

    my-task/
      task.json            metadata, hidden test ids, rubric
      brief.md             what the agent is told
      repo.bundle          git history up to the base commit
      hidden/tests.patch   the hidden tests (grader only)
      reference/fix.patch  the reference solution (grader only)
      run_task.py          stdlib-only grader entry point
      vendor/evalsmith/    a copy of this package so the bundle runs anywhere with Python 3.10+
"""

from __future__ import annotations

import hashlib
import json
import shutil
import textwrap
from dataclasses import dataclass
from pathlib import Path

from .errors import BundleError
from .models import Task

TASK_JSON = "task.json"
REPO_BUNDLE = "repo.bundle"
TESTS_PATCH = "hidden/tests.patch"
FIX_PATCH = "reference/fix.patch"
BRIEF = "brief.md"

_RUN_TASK = '''\
#!/usr/bin/env python3
"""Grade a patch against this task without installing anything.

    python run_task.py agent.patch          grade a patch (use - to read stdin)
    python run_task.py verify               check the reference fix still solves the task
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "vendor"))

from evalsmith.cli import main  # noqa: E402

if __name__ == "__main__":
    args = sys.argv[1:]
    if args[:1] == ["verify"]:
        raise SystemExit(main(["verify", str(HERE), *args[1:]]))
    raise SystemExit(main(["grade", str(HERE), *args]))
'''


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class Bundle:
    root: Path
    task: Task
    test_patch: str
    fix_patch: str

    @property
    def repo_bundle(self) -> Path:
        return self.root / REPO_BUNDLE


def render_brief(task: Task) -> str:
    return textwrap.dedent(
        f"""\
        # Task: {task.id}

        {task.brief.strip()}

        ## Setup

        ```
        git clone repo.bundle work && cd work && git checkout {task.base_commit}
        ```

        ## What to deliver

        A unified diff (`git diff` output) that fixes the problem described above.
        Do not edit existing tests. Keep the change focused on the code that is wrong.
        """
    )


def write_bundle(out_dir: Path, task: Task, *, test_patch: str, fix_patch: str, repo_bundle: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "hidden").mkdir(exist_ok=True)
    (out_dir / "reference").mkdir(exist_ok=True)
    (out_dir / TASK_JSON).write_text(json.dumps(task.to_dict(), indent=2) + "\n", encoding="utf-8")
    (out_dir / BRIEF).write_text(render_brief(task), encoding="utf-8")
    (out_dir / TESTS_PATCH).write_text(test_patch, encoding="utf-8")
    (out_dir / FIX_PATCH).write_text(fix_patch, encoding="utf-8")
    shutil.copyfile(repo_bundle, out_dir / REPO_BUNDLE)
    runner = out_dir / "run_task.py"
    runner.write_text(_RUN_TASK, encoding="utf-8")
    runner.chmod(0o755)

    package_dir = Path(__file__).resolve().parent
    vendor = out_dir / "vendor" / "evalsmith"
    if vendor.exists():
        shutil.rmtree(vendor)
    shutil.copytree(package_dir, vendor, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))


def load_bundle(root: str | Path) -> Bundle:
    root = Path(root)
    required = [TASK_JSON, REPO_BUNDLE, TESTS_PATCH, FIX_PATCH]
    missing = [name for name in required if not (root / name).is_file()]
    if missing:
        raise BundleError(f"{root} is not a task bundle (missing: {', '.join(missing)})")
    try:
        task = Task.from_dict(json.loads((root / TASK_JSON).read_text(encoding="utf-8")))
    except (KeyError, TypeError, ValueError) as exc:
        raise BundleError(f"{root / TASK_JSON} is malformed: {exc}") from exc
    test_patch = (root / TESTS_PATCH).read_text(encoding="utf-8")
    if sha256_text(test_patch) != task.test_patch_sha256:
        raise BundleError("hidden/tests.patch does not match the checksum in task.json")
    fix_patch = (root / FIX_PATCH).read_text(encoding="utf-8")
    return Bundle(root=root, task=task, test_patch=test_patch, fix_patch=fix_patch)


def export_agent_package(bundle: Bundle, out_dir: Path) -> list[str]:
    """Copy only what an agent may see: the brief and the repository history."""
    out_dir.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(bundle.root / BRIEF, out_dir / BRIEF)
    shutil.copyfile(bundle.root / REPO_BUNDLE, out_dir / REPO_BUNDLE)
    return [BRIEF, REPO_BUNDLE]
