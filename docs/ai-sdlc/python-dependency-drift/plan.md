# Plan: weekly check that Python dependency resolution has not drifted (#1496)

Traces to ADR-034 ("add weekly CI job to verify `pip install` resolves identically") and #1496, which is beside
Beta, not gating it ([client-scale-delivery](../client-scale-delivery/plan.md#existing-issues)). The owner approved
it, with its workflow edit, on 2026-12-30. `==` pins fix direct dependencies only: a clean install a week later can
pull a newer transitive one (anyio, starlette) with no change in Git.

## Approach

- No lock files are committed: one per service would be about 20 more files and hundreds of lines. The expected
  resolution is the one a file had when it was last changed and reviewed:
  `uv pip compile --exclude-newer <the file's last commit, or of a file it includes with -r>`.
- Today's resolution is a real install into a clean venv (`uv venv`, `uv pip install -r`, `uv pip freeze`).
- Any package that moved, appeared or went fails that file's job with one annotation naming each package and the
  fix: pin it with `==` in that file, or bump it on purpose in a reviewed change. A file that no longer resolves or
  installs fails too (exit 2).
- `.github/workflows/python-dependency-check.yml` runs Mondays at 05:17 UTC and by hand, one matrix job per
  `services/*/requirements.txt` and `extensions/*/services/*/requirements.txt`, on the interpreter
  `service-python-tests.yml` uses (3.11 for data-quality, 3.13 otherwise). Not on pull requests: drift comes from new
  uploads to PyPI, not from a change here.
- Not done: opening an issue on drift (the issue's task 3). Its acceptance criteria ask for a CI failure with
  actionable output, which this gives.

Files: the workflow, `scripts/check-dependency-drift.py`, `tests/unit/test_dependency_drift.py` and this plan.

## Verification Strategy

- `tests/unit/test_dependency_drift.py` was red first (the script did not exist), then green: 10 passed. Its
  resolver is faked, so it needs no network. A drifted fixture (anyio 4.6.2 then 4.7.0, a package new, one gone)
  exits 1 and names each package; the matching fixture exits 0; a file that does not resolve exits 2.
- With the drift branch changed to report success, the drifted test fails, so the test does catch drift.
- A real run on two service files on 2026-12-31 exited 1: `fawkes-telemetry-engine` (last changed 2026-11-27)
  has seven moved packages, among them anyio 4.16.0 to 4.17.0 and starlette 1.10.0 to 1.11.2. Expect the first
  weekly run to be red for most files until those packages are pinned.
- After merge: a `workflow_dispatch` run of Python Dependency Drift shows one job per requirements file, each
  either green or red with the annotation above.
