"""Rubric scoring for an agent's patch.

Three components, weighted by ``task.rubric`` (defaults 70 / 15 / 15):

* **correctness**: share of ``fail_to_pass`` tests now passing, scaled by the share of
  ``pass_to_pass`` tests still passing (regressions cost points).
* **focus**: how close the patch is in size to the reference fix. Bigger patches lose points.
* **scope**: share of touched source files that live in files or directories the reference fix
  also touched.

Focus and scope only count once at least one target test passes, so an empty or unrelated patch
cannot collect points for being small.
"""

from __future__ import annotations

from collections.abc import Collection, Mapping
from dataclasses import dataclass
from pathlib import PurePosixPath

_SLACK = 5  # lines of free slack so tiny reference patches do not punish a tidy extra line


@dataclass(frozen=True)
class Breakdown:
    correctness: float
    focus: float
    scope: float

    @property
    def total(self) -> float:
        return round(self.correctness + self.focus + self.scope, 1)

    def to_dict(self) -> dict[str, float]:
        return {
            "correctness": round(self.correctness, 1),
            "focus": round(self.focus, 1),
            "scope": round(self.scope, 1),
            "total": self.total,
        }


def _dirs(paths: Collection[str]) -> set[str]:
    return {str(PurePosixPath(p).parent) for p in paths}


def score(
    *,
    weights: Mapping[str, float],
    f2p_passed: int,
    f2p_total: int,
    p2p_passed: int,
    p2p_total: int,
    agent_lines: int,
    reference_lines: int,
    touched_files: Collection[str],
    expected_files: Collection[str],
) -> Breakdown:
    f2p_fraction = f2p_passed / f2p_total if f2p_total else 0.0
    p2p_fraction = p2p_passed / p2p_total if p2p_total else 1.0
    correctness = weights["correctness"] * f2p_fraction * p2p_fraction

    if agent_lines <= 0:
        size_ratio = 0.0
    else:
        size_ratio = min(1.0, (reference_lines + _SLACK) / (agent_lines + _SLACK))
    focus = weights["focus"] * size_ratio * f2p_fraction

    if touched_files:
        expected = set(expected_files)
        expected_dirs = _dirs(expected)
        in_scope = [
            f for f in touched_files if f in expected or str(PurePosixPath(f).parent) in expected_dirs
        ]
        scope_fraction = len(in_scope) / len(touched_files)
    else:
        scope_fraction = 0.0
    scope = weights["scope"] * scope_fraction * f2p_fraction

    return Breakdown(correctness, focus, scope)
