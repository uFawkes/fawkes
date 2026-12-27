# Plan: space-metrics write routes require a token

`POST /api/v1/friction/log` and `POST /api/v1/surveys/pulse/submit` require `Authorization: Bearer <token>`: 401 for a
missing or wrong token, 503 when the service has none. The read routes are unchanged.

- `store-secrets.sh` generates the token into OpenBao; an ExternalSecret creates `fawkes/space-metrics-secrets`.
- The survey service, the only caller in the repo, reads the same Secret and sends the token.
- The smoke script and `validate-at-e3-002.sh` send it too.

## Rollout, in this order

1. Merge. The new pods wait for the Secret while the old ones keep serving.
2. Run `scripts/store-secrets.sh` against each cluster. It keeps every existing value and adds the new one.
3. Build the image from the merge commit and pin its tag in `platform/apps/space-metrics/deployment.yaml`.

## Verification Strategy

- Red: with only the setting added, 16 space-metrics cases got 200 instead of 401 or 503, and the survey client sent no
  header.
- Green: space-metrics `69 passed`, survey unit tests `26 passed`, `test_store_secrets.bats` 8 of 8.
- `scripts/smoke-service-image.sh space-metrics <image>` passes on an image built from this branch, against Postgres.
- After rollout: a `POST` without a token to each route answers 401.
- Image `70dcb58a` (amd64, built from the #2961 merge commit) passes `scripts/smoke-service-image.sh space-metrics`.

## AT-E3-002 without curl (#2965)

The space-metrics and devex-survey-automation images have no curl, so every `kubectl exec ... curl` in
`scripts/validate-at-e3-002.sh` failed. Each call now runs the image's own Python (`python -c`, stdlib `urllib`; the
images' HEALTHCHECKs already use `python -c`). For the two write routes it sends the token the pod holds in
`SPACE_METRICS_TOKEN`, so the token is never printed, never an argument and its Secret is never read. No image changes.

The script also never got past its first check: `((CHECKS_PASSED++))` returns 1 when the counter is 0, and `set -e`
ended the run there. The counters now use `$((x + 1))`.

- Red first: `tests/bats/unit/test_validate_at_e3_002.bats` (stub kubectl that refuses `curl`, like the image) failed
  4 of 4 on the old script; 4 of 4 pass now: a running service passes with every call through Python and none through
  curl; no token in the output or any kubectl argument; a stopped service (no running pod) fails; a service that
  doesn't answer fails.
- Still needed: one live run against the cluster's space-metrics.
