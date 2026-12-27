# Plan: pass repoUrl to the template skeletons

Part of Goal 5 of [client-scale-delivery](../client-scale-delivery/plan.md), #2354. The first scaffold run on AKS
failed while rendering: the skeletons call `values.repoUrl | parseRepoUrl` and the fetch step never passed it.

## Approach

Add `repoUrl: ${{ parameters.repoUrl }}` to the `fetch:template` values of the python, nodejs and java templates.

## Verification Strategy

- `pytest tests/unit/test_template_fetch_values.py` (red first, all three).
- After merge: the Backstage scaffolder task for `python-service` renders, publishes a repo and registers it.
- `port` is still not passed by the nodejs and java templates; it only fills docs text, so it is out of scope here.

## Second change: the form refuses a repository the pipeline ignores

`github-push-scaffolded-trigger` starts a run only for `uFawkes/<name>-fawkes-path`, but the forms accepted any owner
and name, so a service could get a repo that never builds.

- `RepoUrlPicker` produces one string, `github.com?owner=<owner>&repo=<name>`. A `pattern` on `repoUrl` with the
  trigger's own rule checks it in the browser and again when a task is created through the API.
- `allowedOwners` fixes the owner field to `uFawkes` ([ADR-046](../../adr/ADR-046-github-org-and-app.md)), and the
  help text says the rule.
- The trigger does not change. The Java and Node.js templates still create no webhook, so their new repos don't build
  until #3804.

### Verification Strategy for the second change

- `pytest tests/unit/test_template_repo_naming.py` (red first, all three forms): the form's rule must equal the
  trigger's pattern, so changing either one alone fails.
- After merge: in Backstage, each form refuses `orders` and accepts `orders-fawkes-path` at the repository step.
