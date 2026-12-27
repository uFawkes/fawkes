# Plan: the python skeleton passes its own lint (#2354)

PipelineRun scaffolded-fawkes-path-rf9z5 failed in `lint-and-test`: the pipeline's `ruff check .`
and `ruff format --check .` flagged `tests/bdd/steps/health_steps.py` (import order, line length).
A scaffolded service must pass the golden path untouched, so the skeleton is fixed at the source.

## Verification Strategy

- `tests/unit/test_python_skeleton_lint.py` runs `ruff check` and `ruff format --check` with `--isolated` on a copy of the skeleton: red before, green after.
- `pytest tests/unit` on the rendered skeleton passes (6 tests), so lint was the only failure in that task.
- Live: the next PipelineRun passes `lint-and-test`.

## Scaffold smoke script (#2602, first slice, no workflow)

`scripts/scaffold-smoke.sh` renders the skeleton into a temporary folder with the form's values and a
realistic 26-character name, then runs the lint and test commands of the `lint-and-test` task in
`platform/apps/tekton/golden-path-pipeline.yaml` in a fresh virtualenv. It creates no repository and
pushes nothing. The scheduled workflow, the build step and the cleanup in #2602 are later slices.

A first run failed `ruff format --check .` for names over 22 characters; the skeleton was fixed
for names up to 63 characters before this slice (Phil's choice, 2602 question 1).

### Verification Strategy

- `tests/unit/test_scaffold_smoke.py` fails if the script's `lint()` or `unit_tests()` commands differ
  from the task's steps: red before the script existed (4 failed, 1 passed), green after (5 passed).
- A skeleton copy with a lint error makes the script fail; an unknown placeholder stops the render.
- One real run of the script passes lint and the 6 unit tests; its output is in the PR.
