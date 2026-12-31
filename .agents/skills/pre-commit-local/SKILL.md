---
name: pre-commit-local
description: Run only the pre-commit layers that match staged files before committing, auto-fix, and block the commit on failure
license: MIT
compatibility: opencode
when_to_use:
- about to commit and want to validate locally first
- checking which lint layers apply to staged files
when_not_to_use:
- debugging a failing CI pre-commit job (find the root cause first)
- editing the pre-commit configuration itself
inputs:
  staged_files:
    type: list[path]
    description: output of git diff --cached --name-only
outputs:
  lint_result:
    type: string
    description: pass or the failing layer and hook
escalation: If a layer still fails after auto-fix, stop and report the hook and file; never commit with --no-verify
---

# Pre-commit Local Validation — Fawkes

`git commit` runs the pre-commit-stage hooks on the staged files, and `git push` runs the
pre-push ones. Run them by hand first to see a failure before the commit does.

**Never run hooks with `--all-files` or `--files` while the tree holds unstaged edits.** The
fixers among them (trailing-whitespace, end-of-file-fixer, mixed-line-ending, insert-license,
markdownlint) then rewrite every file they match in place, someone else's uncommitted work
included. Without either flag, pre-commit stashes the unstaged edits first and
puts them back afterwards, so only staged content is checked and fixed.

## Layer mapping

The CI workflow (`.github/workflows/pre-commit.yml`) runs four layers on the files a PR
changes. Each hook has its own `files` pattern in `.pre-commit-config.yaml`, so a run on the
staged files skips every hook that matches none of them; there is no need to pick layers by
hand.

| Layer | Hooks (CI job `Pre-commit · <layer>`) |
| ----- | ------------------------------------- |
| Base | `check-yaml`, `check-json`, `check-added-large-files`, `check-merge-conflict`, `detect-private-key`, `trailing-whitespace`, `end-of-file-fixer`, `mixed-line-ending`, `markdownlint`, `insert-license`, `gitleaks`, `requirements-pin-check`, `actionlint`, `check-github-workflows`, `check-dependabot`, `shift-left-parity`, `unit-tests` (pre-push), `semgrep` (pre-push) |
| Language | `ruff`, `ruff-format`, `shellcheck`, `mypy`, `golangci-lint` |
| Tool | `yamllint`, `terraform_fmt`, `terraform_tflint` |
| Platform | `kubeval` (pre-push), `kustomize-validate`, `backstage-catalog-validate`, `argocd-validate` (pre-push), `helm-lint`, `check-k8s-secrets`, `mkdocs-validate` (pre-push), `promtool-test-rules` (pre-push) |

## Process

1. List the staged files: `git diff --cached --name-only`.
2. Run the pre-commit-stage hooks on them with `pre-commit run`, or one hook with
   `pre-commit run <hook-id>`.
3. If a fixer changed a file, read the change (`git diff <path>`) and re-stage it by explicit
   path. ruff, ruff-format and shfmt only report; `scripts/fix.sh` applies their fixes to the
   files the branch changes. Then run step 2 again until it passes.
4. After the commit and before pushing, run the pre-push hooks on what the branch changes, as
   CI does.

## Commands

```bash
# Step 1-2: staged files only; unstaged edits are stashed during the run
git diff --cached --name-only
pre-commit run
pre-commit run <hook-id>

# Step 3: re-stage by explicit path; `git add -u` or `-A` would take someone else's edits
git diff <path>
git add <path> <path>

# Step 4: what CI runs, on the files the branch changes
pre-commit run --from-ref origin/main --to-ref HEAD
pre-commit run --hook-stage pre-push --from-ref origin/main --to-ref HEAD
```

## The make targets

`make lint` (`make validate`) and `make lint-base`, `lint-lang`, `lint-tool`, `lint-platform`
run every hook with `--all-files`. Use them only on a clean tree (`git status --porcelain`
prints nothing). They are not CI parity: CI runs on the changed files and its layers hold other
hooks, and `make lint-lang` asks for a `flake8` hook that `.pre-commit-config.yaml` does not
have, so it stops there.
