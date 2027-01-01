# 0.8 Live status: tool research (task 1 of plan.md, #3178)

Read on 31 December 2026 from npm's registry, each project's docs and each vendor's pricing page. Nothing was
installed or run, and no account was opened. Lines marked *unverified* come from a secondary source or memory
and must be checked before the spec relies on them.

## Plugins

Fawkes' Backstage app (`fawkes-backstage`, #3463) uses the new frontend system (`@backstage/frontend-defaults`).
Every plugin below publishes an `./alpha` export, which by convention is its new-frontend-system entry; none was
tried in the app.

| Tool | Category | Plugin (latest, released, licence) | Backend or proxy | Credential |
| --- | --- | --- | --- | --- |
| GitLab | source, CI | `@immobiliarelabs/backstage-plugin-gitlab` 7.0.3, 2026-06-26, Apache-2.0, with `-backend` 7.0.1, 2026-04-01 | backend | a token in `integrations.gitlab`; Backstage's GitLab integration needs scope `read_api` |
| Jira | planning | `@axis-backstage/plugin-jira-dashboard` 3.0.0 with `-backend` 6.2.0, both 2026-12-21, Apache-2.0; or `@roadiehq/backstage-plugin-jira` 2.17.0, 2026-10-26, Apache-2.0 (proxy) | backend (Axis) or proxy (Roadie) | Axis: the full `Authorization` header, `Basic` (email and API token) or `Bearer` (PAT) |
| Jenkins | CI | `@backstage-community/plugin-jenkins` 0.38.0 with `-backend` 0.35.0, both 2026-12-22, Apache-2.0 | backend | a Jenkins user and its API token (`username`, `apiKey`) |
| Datadog | observability | `@roadiehq/backstage-plugin-datadog` 2.8.0, 2026-09-29, Apache-2.0 | none | none: it embeds shared dashboards and graphs by URL |
| PagerDuty | incidents | `@pagerduty/backstage-plugin` 0.21.1, 2026-11-16, with `-backend` 0.14.0, 2026-07-03, Apache-2.0 | backend | a read-only REST API key, or (recommended by PagerDuty) a scoped OAuth app with `*.read` scopes |

Notes:

- **GitLab:** npm's `latest` tag on the frontend points at 2.1.3; the newest release is 7.0.3. Pin the version, not the tag.
- **Datadog:** the Roadie plugin shows embeds whose share URL is "public to anyone who bears it" (its README), and it reads no Datadog API. That fails AC-CP-02's "live status from that tool's API" and works against #2437. The spec has to choose: a proxy to Datadog's API with an API key and an application key scoped to reads (for example `monitors_read`; *unverified* which scopes the status card needs), or another plugin.
- **Jenkins:** the plugin's docs show a rebuild action. Whether a read-only Jenkins user (Overall/Read and Job/Read) hides it or fails it is *unverified*.
- **PagerDuty:** its plugin docs say the plugin only reads, so a read-only REST key is safe. Scoped OAuth gives narrower reads: `services.read`, `incidents.read`, `oncalls.read`, `escalation_policies.read`, `schedules.read`, `users.read`, `teams.read`, `standards.read`, `analytics.read`.

## Accounts

| Tool | Free option, as read on 31 December 2026 |
| --- | --- |
| GitLab | gitlab.com Free tier (*unverified*: current limits) |
| Jira | Jira Cloud Free, up to 10 users (Atlassian's plans page). API access on Free: not stated there, *unverified* |
| Jenkins | open source, self-hosted, so no account; it needs somewhere to run (the cluster or the NAS runner) |
| Datadog | the $0 Infrastructure plan card was replaced by a contact-sales Basic tier on 28 October 2026; a FAQ still names a free tier of up to 5 Basic hosts with 1-day retention (pricingsaas.com, *unverified* at Datadog). Trial length *unverified* |
| PagerDuty | no free plan on its pricing page; each plan offers a free trial of unstated length |

## What this means for the spec

1. Four of the five tools have a maintained plugin that reads with a token through a Backstage backend. Datadog is the exception and needs a decision (proxy or another plugin).
2. PagerDuty and probably Datadog can only be tested on a trial, so the cluster evidence (task 6) has to be taken inside the trial window, or the owner pays.
3. Each plugin adds backend config, so each token goes to OpenBao and reaches Backstage through an `ExternalSecret`, as the plan says. No token goes in `appConfig` as a literal.

Sources: npm registry metadata for each package; [Backstage GitLab integration](https://backstage.io/docs/next/integrations/gitlab/org); [PagerDuty plugin setup](https://pagerduty.github.io/backstage-plugin-docs/getting-started/pagerduty); [Axis Jira dashboard backend](https://www.npmjs.com/package/@axis-backstage/plugin-jira-dashboard-backend); [Roadie Datadog plugin](https://www.npmjs.com/package/@roadiehq/backstage-plugin-datadog); [Jira Cloud plans](https://support.atlassian.com/jira-cloud-administration/docs/explore-jira-cloud-plans/); [PagerDuty pricing](https://pagerduty.com/pricing); [Datadog plan change](https://pricingsaas.com/companies/datadog/diffs/2026D301).
