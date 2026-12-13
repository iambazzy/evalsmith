"""Flaky-test detection: run the same suite several times and keep only stable results."""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from .junit import MISSING


def consensus(runs: Sequence[Mapping[str, str]]) -> tuple[dict[str, str], list[str]]:
    """Merge repeated runs.

    Returns ``(stable, flaky)``. ``stable`` maps each test that behaved identically in every run
    to its status. ``flaky`` lists the ids whose status differed between runs.
    """
    ids: set[str] = set()
    for run in runs:
        ids.update(run)
    stable: dict[str, str] = {}
    flaky: list[str] = []
    for test_id in sorted(ids):
        seen = {run.get(test_id, MISSING) for run in runs}
        if len(seen) == 1:
            stable[test_id] = seen.pop()
        else:
            flaky.append(test_id)
    return stable, flaky
