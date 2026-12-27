#!/usr/bin/env bats
# validate-plane-portal.sh checks the Secrets Backstage's sign-in reads. Since #3790 that is Dex (oidc):
# backstage-dex-oauth (clientSecret) and backstage-session (AUTH_SESSION_SECRET), not the GitHub OAuth
# Secret, which nothing signs in with until plan task 3b (#3463). Each key is checked without its value.

setup() {
  ROOT="$(cd "${BATS_TEST_DIRNAME}/../../.." && pwd)"
  stub="${BATS_TEST_TMPDIR}/bin"
  mkdir -p "$stub"
  export LOG="${BATS_TEST_TMPDIR}/kubectl.log"
  cat > "$stub/kubectl" << 'STUB'
#!/usr/bin/env bash
echo "kubectl $*" >> "$LOG"
case "$*" in
  *"get nodes"*) echo "${PROVIDER:-k3s://node}" ;;
  *"get secret "*)
    for s in ${SECRETS:-}; do
      if [[ "$*" == *"get secret ${s%%:*} "* ]]; then
        # Only a template that prints "set" may ask; anything else would see the value.
        [[ "$*" == *'}}set{{'* ]] || { echo c2VjcmV0LXZhbHVl; exit 0; }
        [[ "$*" == *"\"${s#*:}\""* ]] && echo set
        exit 0
      fi
    done
    exit 1 ;;
  *) exit 1 ;;
esac
STUB
  printf '#!/usr/bin/env bash\nexit 0\n' > "$stub/curl"
  chmod +x "$stub"/*
  export PATH="$stub:$PATH"
}

BOTH="backstage-dex-oauth:clientSecret backstage-session:AUTH_SESSION_SECRET"

# The script's exit code covers every check, so read this check's line.
signin_line() {
  run bash "$ROOT/scripts/validate-plane-portal.sh" --report "${BATS_TEST_TMPDIR}/report.json"
  line="$(jq -r '.tests[] | select(.name == "Dex Sign-in Config") | .status' "${BATS_TEST_TMPDIR}/report.json")"
}

@test "passes with both Secrets sign-in reads, and never reads a value" {
  SECRETS="$BOTH" signin_line
  [ "$line" = PASS ]
  [[ "$output" != *c2VjcmV0LXZhbHVl* ]]
  [ "$(grep -cE 'get secret (backstage-dex-oauth|backstage-session) ' "$LOG")" -eq 2 ]
  [ "$(grep -E 'get secret (backstage-dex-oauth|backstage-session) ' "$LOG" | grep -vc 'go-template')" -eq 0 ]
}

@test "the GitHub OAuth Secret alone doesn't count" {
  SECRETS="backstage-github-oauth:clientID backstage-github-oauth:clientSecret" signin_line
  [ "$line" = WARN ]
}

@test "on AKS a missing session Secret fails" {
  PROVIDER=azure:///subscriptions/x SECRETS="backstage-dex-oauth:clientSecret" signin_line
  [ "$line" = FAIL ]
  [[ "$output" == *backstage-session* ]]
}

@test "on AKS an empty client secret fails" {
  PROVIDER=azure:///subscriptions/x SECRETS="backstage-dex-oauth:other backstage-session:AUTH_SESSION_SECRET" signin_line
  [ "$line" = FAIL ]
  [[ "$output" == *backstage-dex-oauth/clientSecret* ]]
}
