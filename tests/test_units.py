from __future__ import annotations

import pytest

from evalsmith.errors import EvalsmithError
from evalsmith.flaky import consensus
from evalsmith.junit import parse_junit
from evalsmith.models import DEFAULT_WEIGHTS
from evalsmith.rubric import score
from evalsmith.runner import expand_command

JUNIT = """\
<testsuites><testsuite>
  <testcase classname="tests.test_a" name="test_ok"/>
  <testcase classname="tests.test_a" name="test_bad"><failure message="x"/></testcase>
  <testcase classname="tests.test_a" name="test_err"><error message="x"/></testcase>
  <testcase classname="tests.test_a" name="test_skip"><skipped/></testcase>
</testsuite></testsuites>
"""


def test_parse_junit_maps_statuses() -> None:
    assert parse_junit(JUNIT) == {
        "tests.test_a::test_ok": "pass",
        "tests.test_a::test_bad": "fail",
        "tests.test_a::test_err": "fail",
        "tests.test_a::test_skip": "skip",
    }


def test_consensus_flags_tests_that_change_between_runs() -> None:
    stable, flaky = consensus([{"a": "pass", "b": "pass"}, {"a": "pass", "b": "fail"}])
    assert stable == {"a": "pass"}
    assert flaky == ["b"]


def test_consensus_treats_a_test_missing_in_one_run_as_flaky() -> None:
    _, flaky = consensus([{"a": "pass"}, {}])
    assert flaky == ["a"]


def test_expand_command_requires_junit_placeholder() -> None:
    with pytest.raises(EvalsmithError, match="junit"):
        expand_command(["pytest", "-q"], "/tmp/x.xml")


def test_expand_command_substitutes_path() -> None:
    assert expand_command(["pytest", "--junitxml={junit}"], "/tmp/x.xml")[-1] == "--junitxml=/tmp/x.xml"


def _score(**overrides: object):  # type: ignore[no-untyped-def]
    base = dict(
        weights=DEFAULT_WEIGHTS,
        f2p_passed=1,
        f2p_total=1,
        p2p_passed=2,
        p2p_total=2,
        agent_lines=5,
        reference_lines=5,
        touched_files=["src/a.py"],
        expected_files=["src/a.py"],
    )
    base.update(overrides)
    return score(**base)  # type: ignore[arg-type]


def test_perfect_patch_scores_100() -> None:
    assert _score().total == 100.0


def test_regression_costs_correctness() -> None:
    assert _score(p2p_passed=1).correctness == 35.0


def test_empty_patch_earns_nothing() -> None:
    result = _score(f2p_passed=0, agent_lines=0, touched_files=[])
    assert result.total == 0.0


def test_unrelated_small_patch_cannot_collect_focus_or_scope() -> None:
    result = _score(f2p_passed=0, agent_lines=1, touched_files=["elsewhere.py"])
    assert result.focus == 0.0 and result.scope == 0.0


def test_touching_files_outside_the_expected_area_lowers_scope() -> None:
    assert _score(touched_files=["src/a.py", "other/b.py"]).scope == 7.5


def test_a_sibling_file_in_the_same_directory_is_in_scope() -> None:
    assert _score(touched_files=["src/helper.py"]).scope == 15.0
