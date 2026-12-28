# Plan: scaffolding a Java or Node.js service also onboards it (#3804)

| | |
|---|---|
| Issue | #3804 (follow-up to #2599 and #3738) |
| Primary milestone | 0.5 Self-serve delivery |
| Track | `duet`. Template, skeleton and test work; no cluster access to write the plan. |
| Planned by | Claude Code, Opus 5.5, for Lisa Osborne |
| ready-for-build | **yes**: the owner answered Q1 and Q2 (option 1 each) in Slack on 28 December 2026 |
| Sign-off | @paruff: pending |

## Objective

A service scaffolded from `templates/java-service/` or `templates/nodejs-service/` gets a GitOps repo, an
onboarding PR to the `golden-paths` ApplicationSet and a push webhook, and its pipeline run builds it as Java
or Node.js, the same as a Python service since #2599.

## State on `main`, 28 December 2026

Steps in each `template.yaml`:

| Step | Python | Java | Node.js |
| --- | --- | --- | --- |
| `fetch:template` + `publish:github` (app repo) | Yes | Yes | Yes |
| `fetch:template ./gitops-skeleton` + `publish:github` (`<repo>-gitops`, public, CODEOWNERS for `overlays/prod/`, approvers team) | Yes | No | No |
| `fetch:template ./golden-path-config` + `publish:github:pull-request` (onboarding PR to `uFawkes/fawkes`) | Yes | No | No |
| `github:webhook` (push) | Yes | No | No |
| `catalog:register` | Yes | Yes | Yes |
| `port` form value passed to the skeletons | Yes, default 8000 | No | No |

`templates/python-service/` has `gitops-skeleton/` (base: `deployment.yaml` with Rollout, Services,
ServiceAccount, ServiceMonitor; `analysis.yaml`; `ingress.yaml` from #3803; `overlays/beta` and `overlays/prod`;
`.github/CODEOWNERS`) and `golden-path-config/config.yaml`. Java and Node.js have neither.

**The pipeline side is not language-aware for scaffolded services.** In
`platform/apps/tekton/eventlistener-github-skeleton.yaml`, `github-push-scaffolded-trigger` passes no
`language` parameter, so `golden-path-pipeline.yaml` uses its default, `python`. The admission policy in the
same file allows `language: java` or `language: nodejs` only together with the fixed `java-fawkes-path` and
`nodejs-fawkes-path` repos. So a scaffolded Java or Node.js service would get a webhook, and its push would
start a Python pipeline run.

## Per-language values (read from the live GitOps repos, `main` on 28 December 2026)

| Value | Python skeleton | `java-fawkes-path-gitops` | `nodejs-fawkes-path-gitops` |
| --- | --- | --- | --- |
| Container port | `${{ values.port }}` (8000) | 8080 | 3000 |
| Liveness path | `/health` | `/actuator/health/liveness` | `/health` |
| Readiness path | `/ready` | `/actuator/health/readiness` | `/ready` |
| Metrics path (ServiceMonitor) | `/metrics` | `/actuator/prometheus` | `/metrics` |
| `runAsUser` / `runAsGroup` | 1001 | 1001 / 1001 | 1001 / 1001 |
| Service | port 80, `targetPort: http` | same | same, plus `service-canary.yaml` |
| Extra base files | none | none | `smoke-test-template.yaml` |
| Overlays | `beta`, `prod` | `alpha`, `beta`, `prod` | `alpha`, `beta`, `prod` |

Read from shallow clones of the two public repos; not checked against the running Pods.

## Shared skeleton or a copy per language

Recommendation: **a copy per language**, `templates/java-service/gitops-skeleton/` and
`templates/nodejs-service/gitops-skeleton/`, trimmed the way the Python one was (base plus `overlays/beta`
and `overlays/prod`; no `alpha`, chaos or smoke-test files), with the same `golden-path-config/`.

- Each skeleton mirrors one live GitOps repo, which keeps the per-language test simple: render it and compare
  the values above.
- A shared skeleton would need `fetch:template` to read `../shared/...` from outside the template's
  directory, and probe and metrics paths as template values. Neither is used in this repo today, so it adds an
  unproven Backstage behaviour to the first PR.
- The cost is three near-identical `base/deployment.yaml` files. A later PR can merge them once all three
  have run end to end.

## Questions for the owner

Answered by @paruff in Slack on 28 December 2026, 12:55 UTC: option 1 for both.

**Q1. How does a scaffolded service's pipeline run learn its language?** This needs a change under
`platform/apps/tekton/`.
- Option 1: the scaffolded trigger reads the language from the repo name: the templates require names ending
  in `-java-fawkes-path` or `-nodejs-fawkes-path` (Python keeps `-fawkes-path`), and the admission policy
  allows `language` for scaffolded runs when it matches that suffix.
- Option 2: the trigger looks up the language from a file in the app repo (for example `catalog-info.yaml`'s
  `spec.type` or a tag), which the interceptor would have to fetch.
- Decision: **1** (owner, 28 December 2026). It keeps the interceptor a CEL check on the push payload, and the policy can verify
  the pair without a network call. It changes the name rule for new Java and Node.js services only.

**Q2. Does the Java and Node.js form ask for a port?**
- Option 1: no; the skeleton fixes 8080 (Java) and 3000 (Node.js), as the live services use.
- Option 2: yes; add `port` with those defaults, as the Python form has.
- Decision: **1** (owner, 28 December 2026). The app skeletons listen on those ports, so a different value would break the probes.

## Tasks

| # | Task | Effort | Executor | Depends on |
|---|---|---|---|---|
| 1 | This plan; the owner answers Q1 and Q2 (done: option 1 each) | S | owner | — |
| 2 | Java: failing tests, then `gitops-skeleton/`, `golden-path-config/` and the four steps in `templates/java-service/template.yaml` (2a #3876 and 2b #3879 merged; 2c in review: #3882, with the `-java-fawkes-path` name rule and a 52-character repo name limit, `test_java_template_opens_golden_path_pr.py`) | M | Claude (Duet) | 1 |
| 3 | Node.js: the same for `templates/nodejs-service/` | M | Claude (Duet) | 1 |
| 4 | Pipeline: the Q1 change to the scaffolded trigger and the admission policy, with its tests (in review: `test_scaffolded_language.py`) | M | Claude (Duet), owner reviews `platform/` | 1 |
| 5 | Runbook: `docs/runbooks/scaffold-a-service-by-hand.md` says which steps are automatic for each language (in review: a per-language table, the name suffixes, ports and the Java name limit) | S | Claude (Duet) | 2, 3 |
| 6 | Live: scaffold one Java and one Node.js service; each reaches staging and gets its hostname and certificate | M | owner or Cluster session | 2, 3, 4 |

One PR per task; each stays under 5 files (plus this plan) and 400 lines.

Task 2 does not fit one PR (the Python skeleton alone is 8 files and about 500 lines), so it goes in three:
2a `gitops-skeleton/base/` (`deployment.yaml`, `ingress.yaml`, `kustomization.yaml`) and its test; 2b
`base/analysis.yaml`, `overlays/beta`, `overlays/prod` and `.github/CODEOWNERS`, with the overlay builds
added to the test; 2c `golden-path-config/` and the four steps in `template.yaml`, with the onboarding PR
test. Task 3 is split the same way.

## Verification Strategy

- Tasks 2 and 3: for each language, a unit test like `tests/unit/test_python_template_creates_gitops_repo.py`
  renders the skeleton with fixed values and builds `overlays/beta` and `overlays/prod` with
  `kubectl kustomize`; it checks the container port, the three probe and metrics paths and the user from the
  table above, and that `base/ingress.yaml` is there. A second test like
  `test_python_template_opens_golden_path_pr.py` checks the onboarding PR step has no merge input, and that
  the gitops repo step keeps `requireCodeOwnerReviews` and the approvers team. Each test is seen failing first.
- Task 4: unit tests on the trigger's CEL filter and overlays and on the admission policy: a scaffolded Java
  name gets `language: java`, a Python name gets none, and a mismatched pair is refused.
  The policy rule was also run through `cel-python` locally (not in CI): a Python name asking for `java`, a
  Java name asking for `nodejs` or `python`, and a Java name with no language are refused; the fixed repos still pass.
- Task 6: a live scaffold per language, with the PipelineRun, the Argo CD sync to staging and the
  certificate linked on #3804. Not claimed until then.
