"""Split a unified diff per file and classify files as tests or source."""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from fnmatch import fnmatch
from pathlib import PurePosixPath

_HEADER = re.compile(r"^diff --git a/(?P<a>.+?) b/(?P<b>.+)$")
_TEST_DIRS = {"test", "tests", "__tests__", "spec", "specs", "testing"}
_TEST_FILE = re.compile(
    r"^(test_.*\.py|.*_test\.py|conftest\.py|.*_test\.go|.*\.(test|spec)\.[cm]?[jt]sx?)$"
)


@dataclass(frozen=True)
class FileDiff:
    path: str
    text: str
    additions: int
    deletions: int

    @property
    def lines(self) -> int:
        return self.additions + self.deletions


def split_patch(patch: str) -> list[FileDiff]:
    blocks: list[list[str]] = []
    for line in patch.splitlines(keepends=True):
        if line.startswith("diff --git "):
            blocks.append([line])
        elif blocks:
            blocks[-1].append(line)

    files: list[FileDiff] = []
    for block in blocks:
        match = _HEADER.match(block[0].rstrip("\r\n"))
        path = match.group("b") if match else block[0].split()[-1]
        additions = deletions = 0
        in_hunk = False
        for line in block[1:]:
            if line.startswith("@@"):
                in_hunk = True
            elif in_hunk and line.startswith("+"):
                additions += 1
            elif in_hunk and line.startswith("-"):
                deletions += 1
        files.append(FileDiff(path, "".join(block), additions, deletions))
    return files


def is_test_path(path: str, extra_globs: Sequence[str] = ()) -> bool:
    parts = PurePosixPath(path).parts
    if any(part in _TEST_DIRS for part in parts[:-1]):
        return True
    if _TEST_FILE.match(parts[-1]):
        return True
    return any(fnmatch(path, glob) for glob in extra_globs)


def partition(
    patch: str, extra_globs: Sequence[str] = ()
) -> tuple[list[FileDiff], list[FileDiff]]:
    """Return ``(source_files, test_files)`` for a patch."""
    source: list[FileDiff] = []
    tests: list[FileDiff] = []
    for file_diff in split_patch(patch):
        (tests if is_test_path(file_diff.path, extra_globs) else source).append(file_diff)
    return source, tests


def join(files: Iterable[FileDiff]) -> str:
    return "".join(f.text if f.text.endswith("\n") else f.text + "\n" for f in files)


def drop_paths(patch: str, paths: Iterable[str]) -> tuple[str, list[str]]:
    """Remove the given files from a patch. Returns the remaining patch and the dropped paths."""
    blocked = set(paths)
    kept: list[FileDiff] = []
    dropped: list[str] = []
    for file_diff in split_patch(patch):
        if file_diff.path in blocked:
            dropped.append(file_diff.path)
        else:
            kept.append(file_diff)
    return join(kept), dropped
