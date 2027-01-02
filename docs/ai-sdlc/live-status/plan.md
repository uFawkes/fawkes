# Plan: 0.8 Live status, the heads-up display shows data from non-Fawkes tools (#3178)

| | |
|---|---|
| Issue | #3178 (AC-CP-02) |
| Primary milestone | 0.8 Live status |
| Builds on | 0.7 Heads-up display (#3177): the service page, the Tools card and the VSM page |
| Milestone flag | Roadmap R4 says 0.8 waits for a request from outside the project. The owner posted #3178 as a goal on 2026-12-31; whether that lifts R4 is question 1 below |
| Track | `duet` for research, spec and code; a Cluster sub-issue for tokens, deploy and evidence (task 6) |
| Planned by | Claude Code, Opus 5.5 |
| ready-for-factory | **yes** for tasks 1 and 2 (research and the spec) |
| ready-for-build | **no**: build tasks wait on the approved spec and the owner's answers below |
| Sign-off | @paruff: pending |

## Objective

A service's Backstage page shows live status read from the tools its team already uses: the last build, open
issues, deploy state and alerts. For 0.8 that means one non-Fawkes tool in each of source, planning, CI and
observability, from tool suite 1: GitLab (source and CI), Jira (planning), Jenkins (CI), Datadog (observability)
and PagerDuty (incidents). Read-only tokens come from OpenBao through External Secrets, and no UI is reachable
without sign-in (#2437).

## Tasks

| # | Task | Effort | Executor | Depends on |
|---|---|---|---|---|
| 1 | For each suite 1 tool, record: the read API call for the status the page shows; the narrowest read-only token and its scope; whether a free tier or trial can test it; and any maintained Backstage plugin (name, version, licence, last release, backend or proxy) | M | Claude (Duet) | — |
| 2 | Write `intent.md` and `spec.md` here: the status shown per category, plugin or proxy per tool, the OpenBao path and ExternalSecret per token, what the page shows when a tool is down or a token is missing, and the Jest fixtures | M | Claude (Duet) | 1 |
| 3 | Owner decisions: which tools count for source and CI (GitLab alone covers both), plugin or proxy for each, and who opens and pays for the trial accounts | S | owner | 2 |
| 4 | Token plumbing in this repo: OpenBao paths, `ExternalSecret`s and the Backstage `appConfig` that reads them. Code and render tests only, nothing applied | M | Claude (Duet) | 3 |
| 5 | Status cards in the Backstage app (#3463's image), one per category, with Jest tests over recorded API responses | L | Claude (Duet) | 3, #3177 task 5 |
| 6 | Cluster sub-issue: put the trial tokens in OpenBao, deploy, show one service page with live status from all four categories, and check that it needs sign-in | L | Claude Code (Cluster) | 4, 5, #2437 |

## Acceptance criteria

1. Spec merged and owner-approved, with the tool table from task 1. Test: docs build plus owner approval on the PR.
2. Each status card renders its tool's status from a recorded response, and a clear "not configured" state when the token is missing. Test: Jest in the Backstage app.
3. Every token reaches Backstage only through an `ExternalSecret` from OpenBao, and every token is read-only. Test: a render test over the manifests, plus the scopes listed in the spec.
4. (Cluster sub-issue) One service page shows live status from a source, planning, CI and observability tool, and is unreachable without sign-in. Evidence: a screenshot and the PipelineRun or sync that deployed it, linked on #3178.

## Verification Strategy

Duet part: docs build, the manifest render test and the Jest tests, all without network or real tokens. Criterion 4
needs real trial accounts and the cluster, so it belongs to the Cluster sub-issue and is not claimed here.

## Questions for the owner

1. **Does the goal post start 0.8 now?** Roadmap R4 says 0.8 waits for a request from outside the project.
   (a) *Recommended:* yes, for tasks 1 to 3 only; build waits for the spec and your answers. (b) Keep waiting; this plan stays a draft.
2. **Trial accounts.** Suite 1 needs five free tiers or trials. (a) *Recommended:* you open them under a Fawkes
   address, and tokens go straight into OpenBao, never through a chat or an agent. (b) Start with the tools that
   have a permanent free tier and add the others later.

## Out of scope

Tool suite 2 (after 1.0), DORA from other tools (#3179), and writing to any non-Fawkes tool.

## Progress

- 31 Dec 2026: the owner chose to start 0.8 now for research and the spec, and to open the trial accounts himself, tokens straight into OpenBao (Slack, questions 1 and 2). Task 1 done in [`research.md`](research.md): four tools have a token-reading plugin; Datadog's embeds read no API, so the spec must choose a proxy or another plugin.
- 31 Dec 2026: task 2 drafted in [`intent.md`](intent.md) and [`spec.md`](spec.md). One open decision for the owner: D2, how the Datadog card reads status.
- 1 Jan 2027: the owner chose option 1 for the Datadog card (Slack, question 3): a Backstage proxy to Datadog's monitor API with read-scoped keys and a card of our own, so D2 in the spec is settled. Task 4, first part: optional environment variables in `platform/apps/backstage/backstage-application.yaml`, checked by `tests/unit/test_backstage_live_status_tokens.py`. The `appConfig` that reads them waits for the plugins in the Backstage image (task 5), because config for a plugin that isn't installed has nothing to read it. The owner decided the same day that each tool's `ExternalSecret` is added once its token is in OpenBao, because the nightly AKS smoke run fails on any that has not synced. Adding one also means adding it to `BY_HAND` in `tests/unit/test_openbao_secrets.py` and to `EXPECTED_MISSING_SECRETS` in `verify-release-cluster.yml`.
