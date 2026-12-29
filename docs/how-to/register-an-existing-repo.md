# Register a repo Fawkes didn't create

Give a service that Fawkes didn't scaffold its own page in the developer portal, with links to every tool your team
uses for it. It takes about ten minutes and needs no token: the page shows links, not data from the tools (#3177).

## Before you start

- The repo is on GitHub, and the portal's GitHub integration can read it. Repos on other Git hosts can't be
  registered yet (#3079).
- You can sign in to the portal.

## Steps

1. Copy `templates/register-existing-repo/catalog-info.yaml` in the Fawkes repo
   to the root of your repo as `catalog-info.yaml`.
2. Change every value marked `CHANGE`: the service name, description, the repo URL in
   `backstage.io/source-location`, your team as `owner`, and each link's `url`.
3. Keep a link for each tool your team uses, and delete the others. Keep at least five link types, so the page
   meets the 0.7 goal of links in five categories.
4. Commit the file to the default branch.
5. In the portal, open **Create**, then **Register Existing Component**, and paste the file's URL, for example
   `https://github.com/example-org/example-service/blob/main/catalog-info.yaml`. Select **Analyze**, then **Import**.
6. Open the new component's page and check that every link opens the right tool.

If the portal shows no **Register Existing Component** button, ask a platform maintainer to add the file's URL under
`catalog.locations` in `platform/apps/backstage/backstage-application.yaml`.

**Unverified:** these steps were written from the portal's configuration, not tried on a cluster. The cluster task
in `docs/ai-sdlc/heads-up-display/plan.md` (task 6) is where a non-maintainer runs them and records the time.

## Link types

Each link's `type` is its category from the roadmap's tool table, so the page can group the links.

| `type` | Category | Examples |
|---|---|---|
| `source-control` | Source control | GitHub, GitLab, Bitbucket, Azure Repos |
| `container-registry` | Container registry | GHCR, Harbor, Docker Hub, ECR, ACR, Artifactory |
| `planning` | Planning | Jira, GitHub Issues or Projects, Linear, Azure Boards |
| `ci` | CI | GitHub Actions, GitLab CI, Jenkins, Azure Pipelines, CircleCI, Tekton |
| `cd` | CD | Argo CD, Flux, Spinnaker, Octopus |
| `observability` | Observability | Prometheus and Grafana, Datadog, New Relic, Dynatrace, Splunk |
| `on-call` | Incidents and on-call | PagerDuty, Opsgenie, incident.io, Grafana OnCall |
| `code-quality` | Code quality and security | SonarQube, Snyk, Trivy, Dependabot |

`tests/unit/test_register_existing_repo.py` checks that the template's links use only these types and cover at
least five.
