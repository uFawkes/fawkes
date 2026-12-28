# Scaffold a service and take it to staging, by hand

The Python, Java and Node.js templates each create the app repo, the gitops repo, the push webhook and
the onboarding PR, and register the catalog entry (`templates/python-service/template.yaml`,
`templates/java-service/template.yaml`, `templates/nodejs-service/template.yaml`). What is left by hand
is merging the onboarding PR (step 3) and giving the pipeline access to the new repos (step 4). Learned
from #2354. Checked against the repo on 2026-12-28 (#3804); the steps marked **not proven live** have not
been run since the move to `uFawkes` and private images, and no Java or Node.js service has been
scaffolded live yet.

## What each template does for you

| | Python | Java | Node.js |
|---|---|---|---|
| Repo name | `uFawkes/<name>-fawkes-path` | `uFawkes/<name>-java-fawkes-path` | `uFawkes/<name>-nodejs-fawkes-path` |
| Name length limit on the form | none | 52 characters (`maxLength: 82` on the repo URL) | none |
| Port | form field, default 8000 | fixed at 8080 | fixed at 3000 |
| App repo, gitops repo, webhook, onboarding PR, catalog entry | automatic | automatic | automatic |
| Pipeline language | Python (`github-push-scaffolded-trigger`) | Java, from the name suffix (`github-push-scaffolded-language-trigger`) | Node.js, from the name suffix (same trigger) |
| Merge the onboarding PR, grant the pipeline token | by hand | by hand | by hand |

Replace `<name>` with the service name, and `<repo>` with the whole repo name from the table. Use
lower-case letters, digits and single dashes. The forms allow only that (`pattern` and `allowedOwners`
in `templates/defaults/parameters/repo-config.yaml` for Python, and in each template's own `repoUrl`
field for Java and Node.js). The pipeline starts only for `^uFawkes/[a-z0-9]+(-[a-z0-9]+)*-fawkes-path$`:
`github-push-scaffolded-trigger` takes the names that don't end in `-java-fawkes-path` or
`-nodejs-fawkes-path`, and `github-push-scaffolded-language-trigger` takes those and passes the language
(`platform/apps/tekton/eventlistener-github-skeleton.yaml`). A repo under any other owner never starts a
run. Python and Node.js names have no length limit yet; keep `<repo>` to 52 characters, or Argo CD
can't sync objects such as `<repo>-canary` (63-character limit).

## 1. Scaffold

Backstage → Create → the Python, Java or Node.js template, repo `uFawkes/<repo>`. The app repo is public,
because the pipeline clones it anonymously (`publish` step, `repoVisibility: public`). The run's last step,
`register`, adds `catalog-info.yaml` to the catalog.

If the run ends `failed` at `register`, the repo, webhook and skeleton already exist; register the entry
yourself (**not proven live** since sign-in moved to Dex, #3790, so it may no longer fail):

```bash
# token stays in the shell; never echo it
TOKEN=$(kubectl --context <ctx> -n fawkes get secret backstage-scaffolder-token -o jsonpath='{.data.token}' | base64 -d)
kubectl --context <ctx> -n fawkes port-forward svc/backstage 7007:7007 &
curl -sS -X POST localhost:7007/api/catalog/locations -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{"type":"url","target":"https://github.com/uFawkes/<repo>/blob/main/catalog-info.yaml"}'
```

API scaffolds skip form defaults; for Python, send `port` (8000) explicitly if you do not use the form. Java and Node.js have no port value.

## 2. Check the gitops repo (automatic)

The template publishes `uFawkes/<repo>-gitops` (`publish-gitops` step) from its own
`gitops-skeleton/` (`templates/python-service/`, `java-service/` or `nodejs-service/`): a canary Rollout with its Services, ServiceAccount,
ServiceMonitor and AnalysisTemplates, `overlays/beta` and `overlays/prod`, and a `.github/CODEOWNERS`
that gives `overlays/prod/` to `@uFawkes/approvers` (#3053). It is public, because Argo CD has no
repository credentials. Check that the repo exists, and that the `approvers` team has write access on it:
`publish:github` logs and skips a team grant it cannot make, and without write access an approver's
review does not count (**not proven live**).

For a service scaffolded before #2599, create it by hand: copy `uFawkes/python-fawkes-path-gitops`,
replace `python-fawkes-path` with `<name>-fawkes-path` throughout (the image name must match
`base/deployment.yaml`), and push it.

## 3. Review and merge the onboarding PR (automatic PR, manual merge)

The template opens a PR on `uFawkes/fawkes` (`golden-path-pr` step), branch
`golden-path/<repo>`, adding `platform/apps/golden-paths/<repo>/config.yaml`
with `repoURL: https://github.com/uFawkes/<repo>-gitops.git`
(the template's `golden-path-config/config.yaml`). A person reviews and merges it. The
`golden-paths` ApplicationSet then generates two Applications, `<repo>-staging` (overlay
`overlays/beta`, namespace `staging`) and `<repo>-prod` (overlay `overlays/prod`, namespace
`prod`) (`platform/bootstrap/golden-paths-applicationset.yaml`). For a service scaffolded before #2599,
add the file by hand: copy the python one and set `name`, `repoURL` and `targetRevision: main`.

## 4. Let the pipeline reach the repos

- Add `uFawkes/<repo>` and `uFawkes/<repo>-gitops` to the repository access of
  the fine-grained token stored in Secret `fawkes/tekton-gitops-github-token` (Contents and Pull requests
  write). The promote step merges the staging bump with `gh pr merge --squash`, no `--admin`, and only
  opens the production PR (`platform/apps/tekton/golden-path-pipeline.yaml`).
- Leave the ghcr package private (#2601, option 2). The pipeline pushes `ghcr.io/paruff/<repo>`
  (lower-case under `paruff`: the `image_name` overlay of the scaffolded trigger), and each environment
  pulls it with its `ghcr-pull` Secret. The gitops overlays name that Secret in `imagePullSecrets`, and it
  is synced from OpenBao keys `staging/ghcr-pull` and `prod/ghcr-pull`
  (`platform/apps/openbao-secrets/externalsecrets.yaml`). That read token must be able to read the new
  package (**not proven live** for a newly scaffolded service).

Check all of it before the first run:

```bash
scripts/golden-path-preflight.sh uFawkes/<repo> uFawkes/<repo>-gitops
```

Exit 0 means every grant is in place: the token reads both repos, the `ghcr-pull` ExternalSecret has
synced in `staging` and `prod`, the push webhook posts to `/tekton-webhook`, and `main`'s review rule is
reported. Exit 1 names the failing check and its fix; exit 2 means a check could not run
(`scripts/golden-path-preflight.sh`).

## 5. Run and verify

```bash
scripts/watch-pipelinerun.sh <run-name> --context <ctx>    # run with run_in_background
kubectl --context <ctx> -n argocd get app <repo>-staging <repo>-prod
scripts/validate-golden-path-devportal.sh --repo uFawkes/<repo>
```

Staging syncs after the pipeline's staging bump; production waits for an approver to merge the
pipeline's production PR on the gitops repo. A failed task is explained in the `tekton-pipeline-debug`
skill (scaffolded-service failures table).
