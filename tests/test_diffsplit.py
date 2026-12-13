from __future__ import annotations

import pytest

from evalsmith.diffsplit import drop_paths, is_test_path, join, partition, split_patch

PATCH = """\
diff --git a/src/a.py b/src/a.py
index 111..222 100644
--- a/src/a.py
+++ b/src/a.py
@@ -1,2 +1,3 @@
 keep
-old
+new
+extra
diff --git a/tests/test_a.py b/tests/test_a.py
new file mode 100644
--- /dev/null
+++ b/tests/test_a.py
@@ -0,0 +1 @@
+def test_a(): pass
"""


def test_split_counts_lines_per_file() -> None:
    files = split_patch(PATCH)
    assert [f.path for f in files] == ["src/a.py", "tests/test_a.py"]
    assert (files[0].additions, files[0].deletions) == (2, 1)
    assert (files[1].additions, files[1].deletions) == (1, 0)


def test_header_lines_are_not_counted_as_changes() -> None:
    assert sum(f.lines for f in split_patch(PATCH)) == 4


def test_partition_separates_tests_from_source() -> None:
    source, tests = partition(PATCH)
    assert [f.path for f in source] == ["src/a.py"]
    assert [f.path for f in tests] == ["tests/test_a.py"]


@pytest.mark.parametrize(
    "path",
    [
        "tests/test_x.py",
        "pkg/tests/helpers.py",
        "pkg/test_core.py",
        "pkg/core_test.py",
        "conftest.py",
        "web/app.test.ts",
        "web/app.spec.jsx",
        "svc/handler_test.go",
        "tests/fixtures/data.json",
    ],
)
def test_recognises_test_paths(path: str) -> None:
    assert is_test_path(path)


@pytest.mark.parametrize("path", ["src/core.py", "pkg/contest.py", "docs/testing-notes.md", "latest.py"])
def test_does_not_flag_source_paths(path: str) -> None:
    assert not is_test_path(path)


def test_extra_globs_extend_detection() -> None:
    assert not is_test_path("checks/case_one.py")
    assert is_test_path("checks/case_one.py", ["checks/*.py"])


def test_drop_paths_removes_only_named_files() -> None:
    kept, dropped = drop_paths(PATCH, ["tests/test_a.py"])
    assert dropped == ["tests/test_a.py"]
    assert [f.path for f in split_patch(kept)] == ["src/a.py"]


def test_join_round_trips() -> None:
    assert join(split_patch(PATCH)) == PATCH
