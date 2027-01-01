#!/usr/bin/env bats
# The nightly canary (#3057): push one empty commit, make every plane assert that SHA, then report the
# canary's sync and run time so the dora:* rules can subtract them. gh, kubectl, the planes and the
# metrics sender are stubbed.

bats_require_minimum_version 1.5.0

setup() {
  ROOT="$(cd "${BATS_TEST_DIRNAME}/../../.." && pwd)"
  SCRIPT="${ROOT}/scripts/golden-path-canary.sh"
  export WORK="${BATS_TEST_TMPDIR}"
  mkdir -p "${WORK}/bin" "${WORK}/planes"
  cat > "${WORK}/bin/gh" << 'STUB'
#!/usr/bin/env bash
printf '%s %s\n' "${GH_TOKEN:-none}" "$*" >> "$WORK/gh.log"
case "$*" in
  *"-X PATCH"*) [ -z "${PUSH_FAILS:-}" ] ;;
  *"-X POST"*) echo "abcdef1234567890abcdef1234567890abcdef12" ;;
  *git/ref/heads/main*) echo "1111111111111111111111111111111111111111" ;;
  *git/commits/*) echo "2222222222222222222222222222222222222222" ;;
esac
STUB
  cat > "${WORK}/bin/kubectl" << 'STUB'
#!/usr/bin/env bash
case "$*" in
  *port-forward*) exec sleep 30 ;;
  *"get pipelinerun"*)
    echo '{"items":[{"status":{"startTime":"2026-01-01T00:00:00Z","completionTime":"2026-01-01T00:03:20Z","results":[{"name":"image-tag","value":"abcdef1"}]}}]}' ;;
esac
STUB
  local plane
  for plane in pipeline gitops security dora; do
    cat > "${WORK}/planes/validate-golden-path-${plane}.sh" << STUB
#!/usr/bin/env bash
echo "${plane} \$* \${GH_TOKEN:-none}" >> "\$WORK/planes.log"
[ "\${FAIL_PLANE:-}" != "${plane}" ]
STUB
  done
  cat > "${WORK}/sender" << 'STUB'
#!/usr/bin/env bash
echo "$*" >> "$WORK/sender.log"
STUB
  chmod +x "${WORK}"/bin/* "${WORK}"/planes/* "${WORK}/sender"
  export PATH="${WORK}/bin:${PATH}"
  export CANARY_PLANE_DIR="${WORK}/planes" CANARY_SENDER="${WORK}/sender"
  export CANARY_GITHUB_TOKEN=push-token GH_TOKEN=read-token # pragma: allowlist secret
  export CANARY_TIMEOUT=0 CANARY_INTERVAL=0 CANARY_PORT_WAIT=0
}

@test "every plane is asked for the commit that was pushed, in delivery order" {
  run bash "$SCRIPT"
  [ "$status" -eq 0 ]
  [[ "$output" == *"canary commit: abcdef1234567890abcdef1234567890abcdef12"* ]]
  [ "$(cut -d' ' -f1 "${WORK}/planes.log" | tr '\n' ' ')" = "pipeline gitops security dora " ]
  [ "$(grep -c -- '--expect-sha abcdef1234567890abcdef1234567890abcdef12 read-token' "${WORK}/planes.log")" -eq 4 ]
}

@test "the commit is empty, marked as a canary, and only the push uses the write token" {
  run bash "$SCRIPT"
  grep -- '-X POST repos/uFawkes/python-fawkes-path/git/commits' "${WORK}/gh.log" | grep -q '^push-token '
  grep -q 'tree=2222222222222222222222222222222222222222' "${WORK}/gh.log"
  grep -q 'Fawkes-Canary: true' "${WORK}/gh.log"
  grep -q -- '-X PATCH repos/uFawkes/python-fawkes-path/git/refs/heads/main' "${WORK}/gh.log"
}

@test "the canary's sync and run time are reported for the DORA rules to subtract" {
  run bash "$SCRIPT"
  grep -q -- '--app python-fawkes-path-staging --pipeline python-fawkes-path-pipeline --duration 200 ' "${WORK}/sender.log"
}

@test "a commit staging never ran is red, later planes are not waited for, and nothing is subtracted" {
  FAIL_PLANE=gitops run bash "$SCRIPT"
  [ "$status" -eq 1 ]
  [[ "$output" == *"gitops plane never passed"* ]]
  run ! grep -q '^security' "${WORK}/planes.log"
  [ ! -e "${WORK}/sender.log" ]
}

@test "a failure after the sync is red and the sync is still subtracted" {
  FAIL_PLANE=dora run bash "$SCRIPT"
  [ "$status" -eq 1 ]
  [ -s "${WORK}/sender.log" ]
}

@test "a refused push is red and no plane runs" {
  PUSH_FAILS=1 run bash "$SCRIPT"
  [ "$status" -ne 0 ]
  [ ! -e "${WORK}/planes.log" ]
}

@test "without the write token nothing is pushed and the run is red" {
  CANARY_GITHUB_TOKEN="" run bash "$SCRIPT"
  [ "$status" -ne 0 ]
  [[ "$output" == *"CANARY_GITHUB_TOKEN"* ]]
  [ ! -e "${WORK}/gh.log" ]
}

# 31 December 2026 and 1 January 2027: 11 and 14.5 minutes, mostly set by when Argo CD next polls the GitOps repo.
@test "the default wait uses the workflow step's time and ends before GitHub stops the step" {
  local wait step
  wait=$(sed -n 's/^TIMEOUT="${CANARY_TIMEOUT:-\([0-9]*\)}"$/\1/p' "$SCRIPT")
  step=$(sed -n '/Follow a canary commit/,/run:/s/^ *timeout-minutes: \([0-9]*\)$/\1/p' \
    "${ROOT}/.github/workflows/golden-path-verification.yml")
  [ -n "$wait" ] && [ -n "$step" ]
  [ "$wait" -ge $((step * 60 - 60)) ]
  [ "$wait" -le $((step * 60 - 30)) ]
}
