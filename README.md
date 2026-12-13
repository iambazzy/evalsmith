<p align="center">
  <img src="docs/banner.svg" alt="evalsmith: forge verified coding-eval tasks from real bug fixes" width="100%">
</p>

<p align="center">
  <a href="https://github.com/iambazzy/evalsmith/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/iambazzy/evalsmith/actions/workflows/ci.yml/badge.svg"></a>
  <img alt="Python 3.10+" src="https://img.shields.io/badge/python-3.10%2B-0B4A52?logo=python&logoColor=white">
  <img alt="Zero runtime dependencies" src="https://img.shields.io/badge/runtime%20deps-0-FF6B57">
  <img alt="Typed" src="https://img.shields.io/badge/types-strict-7FD1C0">
  <a href="LICENSE"><img alt="MIT license" src="https://img.shields.io/badge/license-MIT-FFF4E6"></a>
</p>

<h3 align="center">Point it at a repo and the commit that fixed a bug. Get back a coding-eval task that has been <em>proven</em> solvable, plus a grader for any patch a coding agent writes.</h3>

<p align="center">
  <a href="#try-it-in-10-seconds">Try it</a> ·
  <a href="#how-it-works">How it works</a> ·
  <a href="#the-rubric">Rubric</a> ·
  <a href="#cli-reference">CLI</a> ·
  <a href="#use-it-as-a-library">Library</a> ·
  <a href="#faq">FAQ</a>
</p>

---

## Why

Most coding-agent evals are written by hand, and a surprising number are broken: the tests pass before the fix, the reference solution doesn't actually pass, or one flaky test decides every score. Building a **SWE-bench style** task from your own repository history shouldn't take an afternoon, and it shouldn't ship unchecked.

`evalsmith` automates the boring, error-prone part. Every task it emits has already been run:

| It checks that… | …so you never ship |
| --- | --- |
| the commit changes **both** source and tests | a "task" with nothing to verify against |
| the new tests **fail** on the parent commit | a task the agent solves by doing nothing |
| the reference fix makes them **pass** | an unsolvable task |
| nothing that passed before **breaks** after the fix | a task whose reference solution regresses |
| results are **stable across repeated runs** | a task decided by a flaky test |

Then it grades patches the same way, and tells you *how* a patch is good or bad, not only whether the tests went green.

## Try it in 10 seconds

```bash
pip install evalsmith        # or: pip install git+https://github.com/iambazzy/evalsmith
evalsmith demo
```

`demo` builds a throwaway repo with a real bug (`median()` is wrong for even-length lists), forges a task from the fix commit, and grades three candidate patches. This is its actual output:

```text
1. forge a task from the bug-fix commit
   fix 1ac76ef613  base c04bf0f588
   split diff: 1 source file(s), 1 test file(s)
   running tests on the base commit with only the new tests applied (x3)
   running tests with the reference fix applied (x3)
   verified: 1 fail-to-pass, 2 pass-to-pass, 0 flaky
verified  mathx-1ac76ef6
  base commit   c04bf0f588
  fix commit    1ac76ef613
  fail-to-pass  1
  pass-to-pass  2
  flaky (kept out)  0
  reference     1 file(s), +4 -1
    FAIL -> PASS  tests.test_stats::test_median_even

2. grade three candidate patches

   reference solution
   RESOLVED  score 100.0 / 100
     correctness  70.0   focus  15.0   scope  15.0
     patch         5 changed line(s) in 1 file(s)

   correct but sprawling patch
   RESOLVED  score 80.4 / 100
     correctness  70.0   focus   2.9   scope   7.5
     patch         46 changed line(s) in 2 file(s)

   empty patch (agent gave up)
   UNRESOLVED  score 0.0 / 100
       FAIL  tests.test_stats::test_median_even
```

Both the reference and the sprawling patch turn the tests green. Only one of them is a good patch, and the rubric says so.

## How it works

```mermaid
flowchart LR
    A[repo + fix commit] --> B[split diff:<br/>source vs tests]
    B --> C[parent commit<br/>+ tests only]
    C -->|run x N| D{tests fail?}
    D -- no --> X[reject task]
    D -- yes --> E[apply reference fix]
    E -->|run x N| F{tests pass,<br/>nothing regressed?}
    F -- no --> X
    F -- yes --> G[task bundle]
    G --> H[agent writes a patch]
    H --> I[grade: hidden tests<br/>+ rubric]
```

1. **Split.** The fix commit's diff is divided into source changes (the reference solution) and test changes (the hidden tests). Test files are recognised by directory (`tests/`, `__tests__/`, `spec/`), by name (`test_*.py`, `*_test.py`, `*.test.ts`, `*_test.go`, `conftest.py`) or by your own `--test-glob`.
2. **Prove it fails.** The parent commit is cloned, only the tests are applied, and the suite runs `N` times (default 3).
3. **Prove it passes.** The reference fix is applied and the suite runs `N` times again.
4. **Classify.** Tests that go from failing to passing become `fail_to_pass`. Tests that pass in both states become `pass_to_pass`. Tests whose result changes between identical runs are flagged flaky and excluded.
5. **Bundle.** Everything is written to a self-contained directory, including a git bundle of history up to the base commit and a copy of the grader, so it runs on any machine with Python 3.10+ and git.

## The bundle

```text
my-task/
├── task.json              metadata, hidden test ids, rubric weights, checksums
├── brief.md               what the agent is told  ← agent-visible
├── repo.bundle            git history up to the base commit  ← agent-visible
├── hidden/tests.patch     the hidden tests (grader only)
├── reference/fix.patch    the reference solution (grader only)
├── run_task.py            stdlib-only grader entry point
└── vendor/evalsmith/      bundled copy of this package
```

Give an agent only what it may see:

```bash
evalsmith pack my-task -o for-the-agent/     # brief.md + repo.bundle, nothing else
```

Grade whatever it sends back, even on a machine without `evalsmith` installed:

```bash
python my-task/run_task.py agent.patch
```

`hidden/tests.patch` carries a SHA-256 in `task.json`; a bundle whose hidden tests were edited refuses to load.

## The rubric

Passing tests is necessary but not the whole story. A patch is scored out of 100 (weights live in `task.json` and are yours to change):

| Component | Default | What it measures |
| --- | ---: | --- |
| **correctness** | 70 | share of `fail_to_pass` tests passing, scaled by the share of `pass_to_pass` tests still passing |
| **focus** | 15 | how close the patch is in size to the reference fix; sprawling rewrites lose points |
| **scope** | 15 | share of touched source files in the same files or directories as the reference fix |

Focus and scope only count once at least one target test passes, so an empty patch can't earn points for being small. Edits an agent makes to the hidden test files are discarded before grading, so rewriting the tests can't be used to pass them.

## CLI reference

```text
evalsmith build REPO FIX_COMMIT -o OUT   build and verify a task
    --brief TEXT          problem statement (default: the fix commit's message)
    --test-command CMD    must contain {junit}; default: python -m pytest -q --junitxml={junit}
    --flaky-runs N        runs per phase for flake detection (default 3)
    --timeout SECONDS     per test run (default 300)
    --test-glob GLOB      extra glob marking test files (repeatable)
    --id ID               task id (default: <repo>-<sha>)
    --force               overwrite a non-empty output directory

evalsmith grade BUNDLE PATCH             grade a patch (PATCH may be - for stdin)
    --json  --strict      machine-readable output; exit 1 unless resolved
evalsmith verify BUNDLE                  confirm the reference still solves the task
evalsmith show BUNDLE                    summarise a bundle
evalsmith pack BUNDLE -o DIR             export agent-visible files only
evalsmith demo                           end-to-end demo on a throwaway repo
```

Exit codes: `0` success, `1` unresolved under `--strict` or failed `verify`, `2` error.

### Not a Python project?

The default runner is `pytest`, but the contract is just JUnit XML. Any command that writes JUnit to `{junit}` works:

```bash
evalsmith build ./my-service 3f9c2ab -o task \
  --test-command "npx vitest run --reporter=junit --outputFile={junit}" \
  --test-glob "e2e/*.ts"
```

## Use it as a library

```python
from evalsmith import build_task, grade_patch, load_bundle

result = build_task("path/to/repo", "3f9c2ab", "out/task", flaky_runs=3)
print(result.task.hidden_tests.fail_to_pass)

bundle = load_bundle("out/task")
grade = grade_patch(bundle, open("agent.patch").read())
print(grade.resolved, grade.score, grade.breakdown)
```

Drop it into an evaluation harness: build a few hundred tasks from your repo history overnight, run coding agents against them, and compare agents on a number you can trust.

## Project layout

```text
src/evalsmith/
├── gitops.py      the only module that shells out to git
├── diffsplit.py   per-file diff parsing, test/source classification
├── runner.py      runs the test command, reads JUnit results
├── junit.py       JUnit XML → {test_id: status}
├── flaky.py       consensus across repeated runs
├── build.py       the verification pipeline
├── bundle.py      bundle layout, checksums, agent export
├── grade.py       apply a patch, run hidden tests
├── rubric.py      scoring
├── report.py      terminal output (NO_COLOR aware)
├── demo.py        end-to-end demo
└── cli.py         argparse front end
```

Zero runtime dependencies. Strict `mypy`, `ruff`, and a test suite that builds its own throwaway git repositories, so it runs fully offline:

```bash
pip install -e ".[dev]"
pytest
```

## FAQ

**How is this different from SWE-bench?** SWE-bench is a fixed dataset. `evalsmith` is the pipeline that makes tasks like it from *your* repositories, with the fail-to-pass and flake checks built in, plus a rubric beyond pass/fail.

**Can the agent see the hidden tests?** Not if you hand it the output of `evalsmith pack`. The brief and repository history are visible; the tests and the reference solution are not.

**Does it execute untrusted code?** It runs the repository's own test command, and a grade runs the agent's patch, so use a container or VM for untrusted repos and patches. `evalsmith` runs everything in temporary directories it deletes afterwards but is not a sandbox.

**What if the fix commit has no tests?** The build is rejected with a clear message. A task without tests to verify the fix can't be proven solvable.

**What about merge commits?** Rejected: a fix commit must have exactly one parent so the base state is unambiguous. Squash-merge commits work well.

**Is the commit message leaked to the agent?** By default the message is used as the problem statement. Use `--brief` to write your own and keep implementation hints out.

## License

MIT. See [LICENSE](LICENSE).

<p align="center"><sub>Built by <a href="https://github.com/iambazzy">Mohammad Basit</a>.</sub></p>
