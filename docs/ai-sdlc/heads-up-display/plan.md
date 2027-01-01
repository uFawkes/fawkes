# Plan: 0.7 Heads-up display, one pane of glass with value stream mapping (#3177)

> **Fable is unavailable and excluded.** No step assumes it. Planned under Goal 2 (#3253).

| | |
|---|---|
| Issue | #3177 (AC-CP-01, AC-CP-05) |
| Primary milestone | 0.7 Heads-up display |
| Secondary milestones | 0.8 Live status (#3178 reuses the page) |
| Milestone flag | `milestone-forward`, blocked by 0.6 Install from releases; also needs #3076's ADR |
| Track | `duet`. No cluster access needed: Backstage page and docs; evidence is a non-maintainer screenshot, not cluster state (Goal 1). |
| Track escalation | **Partial mismatch, raised on #3177.** AC-CP-05 needs the VSM service running; its manifests sit in `platform/apps-deferred/vsm-service/`. Deploying it, and showing the page in the live portal, is Cluster-track work. This plan covers the Duet part and proposes a Cluster sub-issue for the deploy. |
| Planned by | Claude Code, Opus 5.5: decomposition, drafting, format check and approval recommendation |
| ready-for-factory | **yes** for tasks 1 to 3 (research and the 0.7 spec) |
| ready-for-build | **no**: build tasks wait on the approved 0.7 spec, #3076's ADR and the VSM placement decision |
| Sign-off | @paruff: pending |

## Objective

Every service has one Backstage page that links to its repo, pipeline, board, image, dashboards and on-call in the tools the team already uses, and shows its value stream from work item to production with time per stage and flow metrics (lead time, cycle time, WIP, throughput). Nothing is installed in those tools and no credentials are needed for 0.7.

## Tasks

| # | Task | Effort | Executor | Depends on |
|---|---|---|---|---|
| 1 | For each category in `docs/ai-sdlc/release-roadmap/plan.md`'s tool table, record whether a maintained Backstage plugin or standard annotation exists (name, version, licence, last release) | M | Claude Sonnet (Duet) | — |
| 2 | Write `intent.md` and `spec.md` here: the page, the five-category minimum, VSM stages and metrics, data sources available in 0.7 (GitHub issues/PRs, Tekton, Argo CD) | M | Claude Opus (Duet) | 1 |
| 3 | Decide with the owner: VSM as a module of the DevEx service (path-to-Beta D3) or its own deployment for 0.7 | S | owner | 2 |
| 4 | Annotations and links: a catalog template change plus a doc for registering a repo Fawkes didn't create | M | Claude Sonnet (Duet) | 2, #3076 |
| 5 | VSM page in Backstage reading the VSM API (code and unit tests only). Two PRs: the `services/vsm` contract first, then the page | L | Claude Sonnet (Duet) | 3 |
| 6 | Cluster sub-issue: deploy VSM and the page to AKS, non-maintainer walkthrough and screenshot | L | Claude Code Sonnet (Cluster, staging) | 4, 5 |

### Build slices for tasks 5 and 6 (1 Jan 2027)

One PR each. "Ask first" rows are opened as drafts and wait for the owner's yes.

| # | Slice | Check | Depends on |
|---|---|---|---|
| 5a | VSM moves into `services/fawkes-devex-service/app/vsm/` with its migrations, mounted at `/vsm` (owner decision D2). `services/vsm/` keeps its docs, stage config and widget for a clean-up PR | `tests/vsm/test_mounted.py` failed first; the 37 moved tests pass with only import lines changed; `scripts/smoke-service-image.sh fawkes-devex-service` passes on real PostgreSQL | none |
| 5b | Collector, readers and rules: GitHub issues and pull requests, Tekton PipelineRuns and Argo CD sync history become one dated path through the six stages per change. No database | Unit tests, then a read-only run against `fawkes-dev-aks` compared with a hand count | none |
| 5c | Collector, writer: stores those paths in the VSM database, safe to repeat; cycle time starts at the first commit, so it differs from lead time | Unit tests; a repeat run adds nothing | 5a, 5b |
| 5d | Tools card and value stream page in `uFawkes/fawkes-backstage` | Jest from a fixture, then the browser tests on the built image | none |
| 5e | Deploy to AKS: the DevEx service, the collector's CronJob and its read-only RBAC, the Argo CD `Application`, and the portal's route to the VSM API. **Ask first** | `kubectl kustomize`, `kubeconform`, then the live page | 5a, 5c, 5d, an image release |
| 5f | Typed links in the golden-path templates and reference services, so services Fawkes did create show five categories too. **Ask first** (catalog descriptors) | Unit test over the rendered skeletons | none |

## Acceptance criteria

1. Spec merged, owner-approved, with the plugin table from task 1. Test: docs build plus owner approval on the PR.
2. A rendered catalog entity for a non-Fawkes repo carries links in at least five categories. Test: a unit test over the template output counts the link categories.
3. The VSM page component renders stages and the four flow metrics from a fixture. Test: a Jest test in the Backstage plugin.
4. (Cluster sub-issue) A non-maintainer registers a repo in under 10 minutes; screenshot linked on #3177.

## Verification Strategy

Duet part: docs build, the template unit test and the Jest test, all dry runs. Criterion 4 belongs to the Cluster sub-issue and is not claimed here.

## Factory spec block

- **Spec.** Objective and tasks above. Scenario: a team using Jira, Jenkins and Datadog registers its repo and sees one page linking all three, plus a value stream built from GitHub and Argo CD data. Out of scope: live status from other tools (0.8), DORA from other tools (1.0); no release waits on adopter engagement (roadmap R4).
- **Acceptance criteria.** 1 to 3 here; 4 in the Cluster sub-issue.
- **Queue entry.** Tasks 1 and 2: Project #7 "Ready for agent", label `claude-code`, P2. The rest: "Needs human", Gate "Decision" until the spec is approved.
- **Worker constraint.** One PR per task, each under 400 lines; tasks 4 and 5 may need two PRs each (`Depends on #N`).
- **Automated checks.** pre-commit, `ci-commit-lint.yml`, pr-size, artifact-chain (code PRs edit this plan's task row), Backstage plugin tests. A worker could lower the five-category threshold in the test; the reviewer checks the number against AC-CP-01.
- **Merge gate.** Human reviewer (@paruff); no self-merge; never auto-merge.
- **Out-of-scope guard.** No `platform/` or Argo CD `Application` edits (those belong to the Cluster sub-issue, with owner approval), no catalog descriptor changes without asking, no `.github/`, no agent settings.

## Progress

- 22 Dec 2026: tasks 1 and 2 done in [`intent.md`](intent.md) and [`spec.md`](spec.md). The plugin table shows almost every plugin needs credentials, so the spec proposes links only for 0.7 (D1). Three questions for the owner are in the spec.
- 23 Dec 2026: the owner answered the spec's three questions in Slack: links only for 0.7, build the Tools card and VSM page in #3463's image, keep six VSM stages. Recorded in [`spec.md`](spec.md); the build waits for #3463.
- 29 Dec 2026: the owner agreed to start tasks 4 and 5 on #3463's image without waiting for #3463 to close (Slack, question 4). Task 4: `templates/register-existing-repo/catalog-info.yaml` and `docs/how-to/register-an-existing-repo.md`, checked by `tests/unit/test_register_existing_repo.py` (spec AC 2). The steps are unverified until task 6 runs them on the cluster.
- 30 Dec 2026: the owner chose to extend the VSM API before building the page (Slack, question 5). The first task 5 PR changes `services/vsm`: the spec's six default stages, a `component` on work items, and `/api/v1/metrics?component=` returning lead time and average hours per stage. Checked by `services/vsm/tests/unit/test_value_stream_contract.py`. Stage names in `config/stages.yaml` and the Focalboard column map still use the older names.
- 1 Jan 2027: slice 5e, last PR (approved by the owner): the Argo CD `Application` `devex-service`, its line in the bootstrap list, the portal's read-only `/vsm` route, and spec criterion 4 reworded to match. Checked by `tests/unit/test_devex_service_application.py`. Merge it once the image exists and the collector is in. A new Application also needs one bootstrap apply by hand on AKS.
- 1 Jan 2027: the owner approved slice 5e (deploy) and slice 5f (typed links). Slice 5e, first PR: `platform/apps/devex-service/` holds the VSM API, the collector's CronJob and its read-only roles, checked by `tests/unit/test_devex_service_deploy.py` and `kubeconform`. Argo CD doesn't read it until the last 5e PR registers it, and its image tag is `unbuilt` until the build workflow's first run.
- 1 Jan 2027: slice 5e, portal image. Backstage release 1.58.0-2 adds the Tools card and the Value stream tab. Its digest's signature was checked against the portal repo's `cosign.pub`.
- 1 Jan 2027: slice 5f, approved by the owner. The Python, Java and Node.js templates give each new service typed links in five categories, all in its own GitHub repos, so no deployment's address is written in. Checked by `tests/unit/test_template_tool_links.py`. The three reference services get the same links in their own repos.
- 1 Jan 2027: slice 5b in two PRs, the stage rules and then the readers (over 400 lines together), in `services/fawkes-devex-service/app/vsm/collector/`. A change enters a stage when that stage's event happens. Without a linked issue its path starts at Commit, with no invented work-item time. Changes deployed before Argo CD's kept history are left out, because their dates are unknown. Run with the readers against `fawkes-dev-aks`, read-only, it found 13 changes in four services; three dates checked by hand in git and Argo CD match. The readers are `collector/sources.py`, checked by `tests/vsm/test_value_stream_sources.py`; a failed or cut-off read raises instead of looking like no changes. The writer (`collector/store.py`, run as `python -m app.vsm.collector`, checked by `tests/vsm/test_value_stream_store.py`) saves each change once, by an external ID, so a repeat run adds nothing.
- 1 Jan 2027: slice 5e, build workflow (approved by the owner): `.github/workflows/devex-service-ci.yml` calls the shared golden path, which gains a `build-context` input because the monolith's Dockerfile also copies `services/common` (ADR-039). Checked by `tests/unit/test_devex_service_build.py` and `actionlint`. Merge it after the manifests, whose image tag it sets.
- 1 Jan 2027: slice 5e, image base. The first published image had 61 fixable high or critical findings, all in Debian's packages, so the publish scan would fail. It now builds on Alpine like the other services. Checked by `tests/unit/test_devex_service_image_base.py`, a local Trivy scan and `scripts/smoke-service-image.sh`.
- 1 Jan 2027: clean-up after slice 5a. `services/vsm/` is gone: its README, stage and transition rules and scripts had no users, and the service itself runs from `services/fawkes-devex-service/app/vsm/`. The owner chose to keep the Focalboard widget and guide, now in `services/fawkes-devex-service/focalboard/`; both need the new stage names before use. Checked by `tests/unit/test_removed_services.py`.
