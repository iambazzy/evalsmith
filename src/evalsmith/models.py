"""Plain data model for a task. Serialises to and from task.json."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

SCHEMA_VERSION = 1

#: ``{junit}`` is replaced with the path of the JUnit XML file the runner reads results from.
DEFAULT_TEST_COMMAND: list[str] = [
    "python",
    "-m",
    "pytest",
    "-q",
    "-p",
    "no:cacheprovider",
    "--junitxml={junit}",
]

DEFAULT_WEIGHTS: dict[str, float] = {"correctness": 70.0, "focus": 15.0, "scope": 15.0}


@dataclass
class HiddenTests:
    """Test ids the grader checks. They are never shown to the agent."""

    fail_to_pass: list[str]
    pass_to_pass: list[str]


@dataclass
class ReferenceStats:
    files: int
    additions: int
    deletions: int

    @property
    def lines(self) -> int:
        return self.additions + self.deletions


@dataclass
class Task:
    id: str
    brief: str
    repo_name: str
    base_commit: str
    fix_commit: str
    test_command: list[str]
    hidden_tests: HiddenTests
    flaky_excluded: list[str]
    expected_files: list[str]
    reference: ReferenceStats
    test_patch_sha256: str
    test_globs: list[str] = field(default_factory=list)
    rubric: dict[str, float] = field(default_factory=lambda: dict(DEFAULT_WEIGHTS))
    schema_version: int = SCHEMA_VERSION

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Task:
        return cls(
            id=data["id"],
            brief=data["brief"],
            repo_name=data["repo_name"],
            base_commit=data["base_commit"],
            fix_commit=data["fix_commit"],
            test_command=list(data["test_command"]),
            hidden_tests=HiddenTests(**data["hidden_tests"]),
            flaky_excluded=list(data.get("flaky_excluded", [])),
            expected_files=list(data["expected_files"]),
            reference=ReferenceStats(**data["reference"]),
            test_patch_sha256=data["test_patch_sha256"],
            test_globs=list(data.get("test_globs", [])),
            rubric={k: float(v) for k, v in data.get("rubric", DEFAULT_WEIGHTS).items()},
            schema_version=int(data.get("schema_version", SCHEMA_VERSION)),
        )
