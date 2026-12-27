#!/usr/bin/env bats
# scripts/golden-path-preflight.sh: one named line per onboarding grant, no token on the wire
# in an argument (#2981). Images may be private (#2601 option 2): the check is that each environment's
# ghcr-pull ExternalSecret has synced, read with get on ExternalSecrets only. kubectl, gh and curl are
# stubbed; nothing real is reached.

bats_require_minimum_version 1.5.0

setup() {
  SCRIPT="${BATS_TEST_DIRNAME}/../../../scripts/golden-path-preflight.sh"
  export APP="paruff/demo-fawkes-path" GITOPS="paruff/demo-fawkes-path-gitops"
  export TOKEN="the-stub-pat"
  export LOG="${BATS_TEST_TMPDIR}/calls.log"
  mkdir -p "${BATS_TEST_TMPDIR}/bin"

  cat > "${BATS_TEST_TMPDIR}/bin/kubectl" << 'STUB'
#!/usr/bin/env bash
echo "kubectl $*" >> "$LOG"
[[ -n "${KUBECTL_FAIL:-}" ]] && { echo "Unable to connect to the server" >&2; exit 1; }
[[ "$*" == *"get secret tekton-gitops-github-token"* ]] && printf '%s' "$(printf '%s' "$TOKEN" | base64)"
if [[ "$*" == *"get externalsecret ghcr-pull"* ]]; then
  ready="${ES_STAGING:-True}"
  [[ "$*" == *"-n prod "* ]] && ready="${ES_PROD:-True}"
  if [[ "$ready" == missing ]]; then
    echo 'Error from server (NotFound): externalsecrets.external-secrets.io "ghcr-pull" not found' >&2
    exit 1
  fi
  printf '%s' "$ready"
fi
exit 0
STUB

  cat > "${BATS_TEST_TMPDIR}/bin/gh" << 'STUB'
#!/usr/bin/env bash
echo "gh $*" >> "$LOG"
[[ -n "${GH_FAIL:-}" ]] && exit 1
case "$*" in
  *"/hooks"*) printf '%s\n' "${HOOKS:-true}" ;;
  *"/rules/branches/main"*) printf '%s\n' "${REVIEWS:-0}" ;;
  *) echo "unexpected gh call: $*" >&2; exit 1 ;;
esac
STUB

  # The config with the Authorization header arrives on stdin, so the token is never an argument.
  cat > "${BATS_TEST_TMPDIR}/bin/curl" << 'STUB'
#!/usr/bin/env bash
echo "curl $*" >> "$LOG"
case "$*" in
  *ghcr.io/token*) printf '{"token":"ghcr-anon"}'; exit 0 ;;
esac
code=200
case "$*" in
  *"${GITOPS}/pulls"* | *"${GITOPS}/contents"*) code="${GITOPS_CODE:-200}" ;;
  *"${APP}/pulls"* | *"${APP}/contents"*) code="${APP_CODE:-200}" ;;
  *"tags/list"*) code="${TAGS_CODE:-200}" ;;
esac
printf '%s' "$code"
STUB

  chmod +x "${BATS_TEST_TMPDIR}/bin/"*
  export PATH="${BATS_TEST_TMPDIR}/bin:${PATH}"
  export APP GITOPS TOKEN LOG
}

@test "every grant in place: six PASS lines, exit 0, token never leaves stdin" {
  run "$SCRIPT" "$APP" "$GITOPS"
  [ "$status" -eq 0 ]
  grep -qE '^PASS +token-app ' <<< "$output"
  grep -qE '^PASS +token-gitops ' <<< "$output"
  grep -qE '^PASS +pull-secret-staging ' <<< "$output"
  grep -qE '^PASS +pull-secret-prod ' <<< "$output"
  grep -qE '^PASS +webhook ' <<< "$output"
  grep -qE '^PASS +merge-rules ' <<< "$output"
  [[ "$output" == *"read-only proof"* ]]
  [[ "$output" != *"$TOKEN"* ]]
  ! grep -qF -- "$TOKEN" "$LOG"
}

@test "the gitops repo missing from the PAT: exit 1, named on its own line" {
  GITOPS_CODE=403 run "$SCRIPT" "$APP" "$GITOPS"
  [ "$status" -eq 1 ]
  grep -qE '^PASS +token-app ' <<< "$output"
  grep -qE '^FAIL +token-gitops ' <<< "$output"
  [[ "$output" == *"add $GITOPS to the fine-grained token"* ]]
}

@test "a private ghcr package is fine: no image check and no advice to make it public" {
  TAGS_CODE=403 run "$SCRIPT" "$APP" "$GITOPS"
  [ "$status" -eq 0 ]
  [[ "$output" != *"image-public"* ]]
  [[ "$output" != *"Change visibility"* && "$output" != *"Public"* ]]
  [ "$(grep -c 'ghcr.io' "$LOG")" -eq 0 ]
}

@test "a missing pull secret: exit 1, named for its environment, value never read" {
  ES_PROD=missing run "$SCRIPT" "$APP" "$GITOPS"
  [ "$status" -eq 1 ]
  grep -qE '^PASS +pull-secret-staging ' <<< "$output"
  grep -qE '^FAIL +pull-secret-prod ' <<< "$output"
  [[ "$output" == *"prod/ghcr-pull"* ]]
  grep -q 'kubectl -n staging get externalsecret ghcr-pull' "$LOG"
  grep -q 'kubectl -n prod get externalsecret ghcr-pull' "$LOG"
  [ "$(grep -c 'get secret ghcr-pull' "$LOG")" -eq 0 ]
}

@test "a pull secret that has not synced: exit 1" {
  ES_STAGING=False run "$SCRIPT" "$APP" "$GITOPS"
  [ "$status" -eq 1 ]
  grep -qE '^FAIL +pull-secret-staging ' <<< "$output"
}

@test "no push webhook: exit 1" {
  HOOKS=false run "$SCRIPT" "$APP" "$GITOPS"
  [ "$status" -eq 1 ]
  grep -qE '^FAIL +webhook ' <<< "$output"
}

@test "unreachable cluster: exit 2, never 1" {
  KUBECTL_FAIL=1 run "$SCRIPT" "$APP" "$GITOPS"
  [ "$status" -eq 2 ]
  grep -qE '^UNKNOWN +token-app ' <<< "$output"
  grep -qE '^UNKNOWN +token-gitops ' <<< "$output"
  grep -qE '^UNKNOWN +pull-secret-staging ' <<< "$output"
  grep -qE '^UNKNOWN +pull-secret-prod ' <<< "$output"
}
