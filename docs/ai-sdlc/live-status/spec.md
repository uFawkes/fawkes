# Spec: live status on the service page (0.8)

**Status:** draft, for the owner's review. Built on [`research.md`](research.md).

## What 0.8 shows

1. **One status card per category** on the 0.7 service page, next to the Tools card: source and CI (GitLab), planning (Jira), CI (Jenkins), observability (Datadog) and incidents (PagerDuty).
2. **What each card shows:**

   | Card | Status |
   | --- | --- |
   | GitLab | the last pipeline on the default branch (state, time) and the count of open merge requests |
   | Jira | open issues for the service's project, by status |
   | Jenkins | the last build of the service's job (result, time) |
   | Datadog | monitors tagged for the service, by state (OK, warn, alert) |
   | PagerDuty | open incidents and who is on call now |

3. **Read only.** Every card reads; none writes. A plugin action that writes (Jenkins rebuild, PagerDuty acknowledge) is hidden or removed.
4. **Opt in per service.** A card appears only when the entity carries that tool's annotation; otherwise the page shows the 0.7 link only.
5. **Fails visibly.** With a missing token or an unreachable tool the card says "not configured" or "unavailable" and the rest of the page still renders.

## Plugins and credentials

| Tool | Plugin | Credential, stored in OpenBao |
| --- | --- | --- |
| GitLab | `@immobiliarelabs/backstage-plugin-gitlab` and `-backend`, pinned (npm's `latest` tag is stale) | a token with scope `read_api` |
| Jira | `@axis-backstage/plugin-jira-dashboard` and `-backend` | an API token for a read-only user, sent as `Basic` |
| Jenkins | `@backstage-community/plugin-jenkins` and `-backend` | a user with Overall/Read and Job/Read only, and its API token |
| Datadog | see D2 | an API key and an application key scoped to reads |
| PagerDuty | `@pagerduty/backstage-plugin` and `-backend` | a scoped OAuth app with `services.read`, `incidents.read`, `oncalls.read`, `escalation_policies.read`, `schedules.read`, `users.read`, `teams.read` |

Each credential has its own OpenBao path and its own `ExternalSecret`, added once its token is stored, because the nightly AKS smoke run fails on any that has not synced (owner, 1 January 2027). They are named by category (`backstage-live-ci` for Jenkins, since the repo's retired-name guard keeps that name out of `platform/`; owner, Slack question 5). Each token reaches Backstage as an environment variable that `appConfig` references. None is written in `appConfig`.

## Decisions

- **D1.** One plugin per tool, from the table above, at a pinned version. All five publish a new-frontend-system entry (`./alpha`); task 5 confirms each one loads.
- **D2. Datadog (owner chose the recommended option, Slack, 1 January 2027, question 3).** The maintained plugin only embeds public share URLs and reads no API, which fails criterion 1 and #2437. *Recommended:* a Backstage proxy route to Datadog's monitor search API with read-scoped keys, and a small monitors card of our own. *Alternative:* another plugin or another observability tool.
- **D3.** PagerDuty uses scoped OAuth, PagerDuty's own recommendation, not a general REST key.
- **D4.** Accounts are opened by the owner under a Fawkes address; tokens go straight into OpenBao and never through chat or an agent (owner, Slack question 2).

## Acceptance criteria

1. **AC-CP-02 (0.8).** For one non-Fawkes tool in each of source, planning, CI and observability, the service page shows live status from that tool's API. Evidence: a screenshot and the sync that deployed it, linked on #3178 (plan task 6).
2. **Cards from fixtures.** Each card renders its status from a recorded API response, and the "not configured" state with no token. Test: Jest in the Backstage app.
3. **Tokens only through OpenBao.** Every credential in the table reaches Backstage through an `ExternalSecret`, and none appears in `appConfig` as a literal. Test: a render test over the manifests.
4. **Read only.** No card offers a write action. Test: Jest asserts the rebuild and acknowledge buttons are absent.
5. **Sign-in.** No page that shows a card is reachable without sign-in (#2437). Evidence: an unauthenticated request redirected to sign-in, in the cluster task.

## Open questions

- D2 above.
- Whether Jira Cloud Free allows API tokens (research marks it unverified), and the current GitLab and Datadog free limits. Checked when the owner opens the accounts.
- Evidence timing: PagerDuty and likely Datadog are trial-only, so task 6 has to run inside the trial window.
