# Scaffold a service and take it to staging, by hand

The Python template creates the app repo, the gitops repo, the push webhook and the onboarding PR, and
registers the catalog entry (`templates/python-service/template.yaml`). What is left by hand is merging
the onboarding PR (step 3) and giving the pipeline access to the new repos (step 4). Learned from #2354.
Checked against the repo on 2026-12-27 (#2601); the steps marked **not proven live** have not been run
since the move to `uFawkes` and private images.

Replace `<name>` with the service name. The repo must be `uFawkes/<name>-fawkes-path`: lower-case
letters, digits and single dashes. The template's form allows only that (`pattern` and `allowedOwners`
in `templates/defaults/parameters/repo-config.yaml`), and the pipeline's trigger matches only
`^uFawkes/[a-z0-9]+(-[a-z0-9]+)*-fawkes-path$` (`github-push-scaffolded-trigger` in
`platform/apps/tekton/eventlistener-github-skeleton.yaml`). A repo under any other owner never starts a run.

## 1. Scaffold

Backstage → Create → Python Microservice, repo `uFawkes/<name>-fawkes-path`. The app repo is public,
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
  -d '{"type":"url","target":"https://github.com/uFawkes/<name>-fawkes-path/blob/main/catalog-info.yaml"}'
```

API scaffolds skip form defaults; send `port` (8000) explicitly if you do not use the form.

## 2. Check the gitops repo (automatic)

The template publishes `uFawkes/<name>-fawkes-path-gitops` (`publish-gitops` step) from
`templates/python-service/gitops-skeleton/`: a canary Rollout with its Services, ServiceAccount,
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
`golden-path/<name>-fawkes-path`, adding `platform/apps/golden-paths/<name>-fawkes-path/config.yaml`
with `repoURL: https://github.com/uFawkes/<name>-fawkes-path-gitops.git`
(`templates/python-service/golden-path-config/config.yaml`). A person reviews and merges it. The
`golden-paths` ApplicationSet then generates two Applications, `<name>-fawkes-path-staging` (overlay
`overlays/beta`, namespace `staging`) and `<name>-fawkes-path-prod` (overlay `overlays/prod`, namespace
`prod`) (`platform/bootstrap/golden-paths-applicationset.yaml`). For a service scaffolded before #2599,
add the file by hand: copy the python one and set `name`, `repoURL` and `targetRevision: main`.

## 4. Let the pipeline reach the repos

- Add `uFawkes/<name>-fawkes-path` and `uFawkes/<name>-fawkes-path-gitops` to the repository access of
  the fine-grained token stored in Secret `fawkes/tekton-gitops-github-token` (Contents and Pull requests
  write). The promote step merges the staging bump with `gh pr merge --squash`, no `--admin`, and only
  opens the production PR (`platform/apps/tekton/golden-path-pipeline.yaml`).
- Leave the ghcr package private (#2601, option 2). The pipeline pushes `ghcr.io/paruff/<name>-fawkes-path`
  (lower-case under `paruff`: the `image_name` overlay of the scaffolded trigger), and each environment
  pulls it with its `ghcr-pull` Secret. The gitops overlays name that Secret in `imagePullSecrets`, and it
  is synced from OpenBao keys `staging/ghcr-pull` and `prod/ghcr-pull`
  (`platform/apps/openbao-secrets/externalsecrets.yaml`). That read token must be able to read the new
  package (**not proven live** for a newly scaffolded service).

Check all of it before the first run:

```bash
scripts/golden-path-preflight.sh uFawkes/<name>-fawkes-path uFawkes/<name>-fawkes-path-gitops
```

Exit 0 means every grant is in place: the token reads both repos, the `ghcr-pull` ExternalSecret has
synced in `staging` and `prod`, the push webhook posts to `/tekton-webhook`, and `main`'s review rule is
reported. Exit 1 names the failing check and its fix; exit 2 means a check could not run
(`scripts/golden-path-preflight.sh`).

## 5. Run and verify

```bash
scripts/watch-pipelinerun.sh <run-name> --context <ctx>    # run with run_in_background
kubectl --context <ctx> -n argocd get app <name>-fawkes-path-staging <name>-fawkes-path-prod
scripts/validate-golden-path-devportal.sh --repo uFawkes/<name>-fawkes-path
```

Staging syncs after the pipeline's staging bump; production waits for an approver to merge the
pipeline's production PR on the gitops repo. A failed task is explained in the `tekton-pipeline-debug`
skill (scaffolded-service failures table).
