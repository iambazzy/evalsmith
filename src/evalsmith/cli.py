"""Command line interface: build, grade, verify, show, pack, demo."""

from __future__ import annotations

import argparse
import json
import shlex
import sys
from collections.abc import Sequence
from pathlib import Path

from . import __version__
from .build import build_task
from .bundle import export_agent_package, load_bundle
from .errors import EvalsmithError
from .grade import grade_patch
from .report import dim, render_build, render_grade, render_task


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="evalsmith",
        description="Forge verified coding-eval tasks from real bug-fix commits, and grade agent patches.",
    )
    parser.add_argument("--version", action="version", version=f"evalsmith {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    build = sub.add_parser("build", help="build and verify a task from a repo and a fix commit")
    build.add_argument("repo", help="path to a local git repository")
    build.add_argument("fix_commit", help="the commit (or ref) that fixes the bug")
    build.add_argument("-o", "--out", required=True, help="output directory for the bundle")
    build.add_argument("--brief", help="problem statement shown to the agent (default: the commit message)")
    build.add_argument(
        "--test-command",
        help="test command; must contain {junit}. Default: python -m pytest -q --junitxml={junit}",
    )
    build.add_argument("--flaky-runs", type=int, default=3, help="runs per phase for flake detection (default 3)")
    build.add_argument("--timeout", type=int, default=300, help="seconds per test run (default 300)")
    build.add_argument("--test-glob", action="append", default=[], help="extra glob marking test files")
    build.add_argument("--id", dest="task_id", help="task id (default: <repo>-<sha>)")
    build.add_argument("--force", action="store_true", help="overwrite a non-empty output directory")
    build.add_argument("--json", action="store_true", help="print the task as JSON")

    grade = sub.add_parser("grade", help="grade a patch against a task bundle")
    grade.add_argument("bundle")
    grade.add_argument("patch", help="path to a unified diff, or - for stdin")
    grade.add_argument("--timeout", type=int, default=300)
    grade.add_argument("--json", action="store_true")
    grade.add_argument("--strict", action="store_true", help="exit 1 unless the patch resolves the task")

    verify = sub.add_parser("verify", help="check the reference fix still solves a bundle")
    verify.add_argument("bundle")
    verify.add_argument("--timeout", type=int, default=300)

    show = sub.add_parser("show", help="summarise a bundle")
    show.add_argument("bundle")
    show.add_argument("--json", action="store_true")

    pack = sub.add_parser("pack", help="export the agent-visible files only (no hidden tests, no solution)")
    pack.add_argument("bundle")
    pack.add_argument("-o", "--out", required=True)

    demo = sub.add_parser("demo", help="run an end-to-end demo on a throwaway repository")
    demo.add_argument("--keep", action="store_true")
    return parser


def _read_patch(source: str) -> str:
    if source == "-":
        return sys.stdin.read()
    path = Path(source)
    if not path.is_file():
        raise EvalsmithError(f"patch file not found: {source}")
    return path.read_text(encoding="utf-8", errors="replace")


def _run(args: argparse.Namespace) -> int:
    if args.command == "build":
        result = build_task(
            args.repo,
            args.fix_commit,
            args.out,
            brief=args.brief,
            test_command=shlex.split(args.test_command) if args.test_command else None,
            flaky_runs=args.flaky_runs,
            timeout=args.timeout,
            extra_test_globs=args.test_glob,
            task_id=args.task_id,
            force=args.force,
            log=lambda msg: print(dim(msg), file=sys.stderr),
        )
        print(json.dumps(result.task.to_dict(), indent=2) if args.json else render_build(result))
        return 0

    if args.command == "grade":
        grade = grade_patch(load_bundle(args.bundle), _read_patch(args.patch), timeout=args.timeout)
        print(json.dumps(grade.to_dict(), indent=2) if args.json else render_grade(grade))
        return 1 if args.strict and not grade.resolved else 0

    if args.command == "verify":
        bundle = load_bundle(args.bundle)
        grade = grade_patch(bundle, bundle.fix_patch, timeout=args.timeout)
        print(render_grade(grade))
        return 0 if grade.resolved else 1

    if args.command == "show":
        bundle = load_bundle(args.bundle)
        print(json.dumps(bundle.task.to_dict(), indent=2) if args.json else render_task(bundle.task))
        return 0

    if args.command == "pack":
        written = export_agent_package(load_bundle(args.bundle), Path(args.out))
        print(f"wrote {', '.join(written)} to {args.out}")
        return 0

    if args.command == "demo":
        from .demo import run_demo

        return run_demo(keep=args.keep)

    raise EvalsmithError(f"unknown command {args.command}")


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        return _run(args)
    except EvalsmithError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
