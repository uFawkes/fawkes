# Plan: name the missing onboarding grants before the first pipeline run (#2981)

Onboarding a scaffolded service failed three times inside a PipelineRun: the Tekton PAT had no
access to the gitops repo, the ghcr package was private, and `main` required a review the trigger
could not give itself. Each showed up only after a run started.

`scripts/golden-path-preflight.sh <app-repo> <gitops-repo>` now names all of it up front. One line
per check, `PASS`, `FAIL` or `UNKNOWN`, with the place to fix it:

| Check | How | Fails when |
| --- | --- | --- |
| `token-app`, `token-gitops` | `GET /repos/<repo>/pulls` and `/contents` with the cluster's token | Any answer but 200 |
| `pull-secret-staging`, `pull-secret-prod` | `kubectl -n <env> get externalsecret ghcr-pull`, its `Ready` condition (#2601 option 2: images may stay private) | Not `True`, or no such ExternalSecret; `UNKNOWN` when the cluster can't be read |
| `webhook` | `gh api repos/<app>/hooks` | No active `push` hook ending in `/tekton-webhook` |
| `merge-rules` | `gh api repos/<app>/rules/branches/main` | Never; it reports whether a review is required |

Exit 0 when all pass, 1 when one fails, 2 when none fails but one is `UNKNOWN` (no cluster, no `gh`
login). The token is read once from Secret `fawkes/tekton-gitops-github-token` and handed to `curl`
through `--config -`, so it is never an argument and never printed. The token checks prove read
access only and say so in their own output. The script is read-only throughout.

`gh` does its own `--jq` filtering, so the script needs no `jq`. The bats stub answers with the
already-filtered value, which means the test covers the decision, not the filter expression.

## Verification Strategy

```bash
bats tests/bats/unit/test_golden_path_preflight.bats
pre-commit run shellcheck --files scripts/golden-path-preflight.sh
```

- Red first: the bats file with the script absent → all five tests fail with code 127
  (`Command not found`).
- With the first draft of the script: tests 1–4 failed on their own assertions; the spacing in
  `%-7s` output (`PASS    token-app`) did not match a single-space glob. The assertions now match
  each status and name with `grep -qE '^PASS +token-app '`.
- After the fix: `1..5`, all `ok` — every grant in place (exit 0, no token in the output or in any
  recorded argument), a 403 on the gitops token (exit 1, `FAIL token-gitops`), a private package
  (exit 1), no webhook (exit 1), an unreachable cluster (exit 2, two `UNKNOWN` lines).
- The bats file stubs `kubectl`, `gh` and `curl`; no cluster, Secret or real API was reached.
  shellcheck and shfmt (pre-commit's pinned hooks) pass.

## Private images (#2601, option 2)

The owner decided on #2601 that golden-path images stay private and each environment pulls them with its
`ghcr-pull` Secret, synced from OpenBao (`platform/apps/openbao-secrets/externalsecrets.yaml`). So the
`image-public` check and its advice to make the package public are gone. In their place, one line per
environment reads the `ghcr-pull` ExternalSecret's `Ready` condition in `staging` and `prod`. It needs `get`
on ExternalSecrets only and never reads the Secret or its value.

- Red first: with the new bats cases and the old script, 5 of 7 failed. Now 7 of 7 pass: all in place (exit 0),
  a private package (no image line, no "make it public", no call to ghcr.io), a missing prod ExternalSecret
  (exit 1, `FAIL pull-secret-prod`, names `prod/ghcr-pull`, and only `get externalsecret` was called), one not
  synced (exit 1), and an unreachable cluster (exit 2, `UNKNOWN` for both).
