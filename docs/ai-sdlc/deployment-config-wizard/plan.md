# Plan: a command that writes fawkes.config.yaml (#3080)

Part of the deployment configuration work (#3076, [ADR-045](../../adr/ADR-045-deployment-config-in-adopter-repo.md),
[design note](../deployment-config/design.md)). ADR-045's implementation list names this "Guided command that writes
the file", and the owner's goal (2026-12-30) asks for a command, so it is a CLI, not a Backstage form.

## What it does

`scripts/configure.py` asks the deployment's choices: name and environment, base domain and issuer, cloud
(`azure`, `aws`, `none`) and region, Git host (`github`, the only kind `v1alpha1` allows) and organisation,
registry, and SaaS, self-hosted or disabled per service (with the URL and the OpenBao path of its token for SaaS).
Answers come one per prompt on stdin or from a YAML file (`--answers`), so it can be scripted.

- It writes the existing `v1alpha1` schema with no change: the Git host's secret paths are the ones the
  platform's ExternalSecrets already read, and the secret store is this platform's OpenBao.
- It checks the file with `scripts/validate-config.py` before writing; an invalid one is not written.
- Same answers, same bytes: a second run prints `unchanged`. Other answers replace an existing file only with
  `--force`.
- It never asks for a secret value, and an answers file with a key that is not a question is refused. It prints a
  `put-secret.sh` line (value from stdin) for each secret path the config names that `store-secrets.sh` does not
  generate, then the next step (render).
- It does not deploy or touch a cluster.

`docs/runbooks/adopter-install-aks.md` starts with it (step 0); its later steps take `deployment.name` and
`cloud.region` from the file.

Not in this PR: example configs and the adopter how-to (#3081), GitLab (#3079), rendering into an adopter's own
repo (the renderer still writes this repo's `platform/` tree, #3078).

## Verification Strategy

```bash
pytest tests/unit/test_configure_wizard.py
```

- Red first: the six tests failed with `scripts/configure.py` missing (6 failed).
- Then all six pass: scripted answers give a config that `validate-config.py` accepts; stdin answers give the same
  bytes as the answers file; a rerun with the same answers leaves the file's bytes and mtime unchanged; other
  answers are refused without `--force`; an invalid domain writes nothing and the error names `domain.base`; a
  planted token in the answers file is refused and never echoed, the file holds only OpenBao paths, and the output
  names `put-secret.sh` for the token but not for the generated webhook secret.
- The tests need `check-jsonschema` (in `requirements-dev.txt`) and skip without it, like the validator's.
- The runbook's step 0 was not followed on a real subscription; #2353 records the first full run.
