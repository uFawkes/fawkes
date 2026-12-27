#!/usr/bin/env bats
# scripts/validate-at-e3-002.sh calls space-metrics with the Python in its own image, because the image has
# no curl (#2965). The pod reads SPACE_METRICS_TOKEN from its own environment, so the token is never printed
# and never in an argument. kubectl is stubbed: it answers like a running service, a stopped one (no running
# pod) or one that doesn't answer, and fails any exec that asks for curl, as the real image does.

bats_require_minimum_version 1.5.0

setup() {
  SCRIPT="${BATS_TEST_DIRNAME}/../../../scripts/validate-at-e3-002.sh"
  export LOG="${BATS_TEST_TMPDIR}/kubectl.log"
  # A token in the runner's environment must not reach kubectl or the output either.
  export SPACE_METRICS_TOKEN="tok-must-not-leak"
  mkdir -p "${BATS_TEST_TMPDIR}/bin"
  cat > "${BATS_TEST_TMPDIR}/bin/kubectl" << 'STUB'
#!/usr/bin/env bash
printf 'kubectl' >> "$LOG"
printf ' %q' "$@" >> "$LOG"
echo >> "$LOG"
a="$*"
case "$a" in
  *" exec "*curl* | exec*curl*) echo 'exec: "curl": executable file not found in $PATH' >&2; exit 127 ;;
  *" exec "* | exec*)
    [[ -n "${STOPPED:-}" || -n "${DOWN:-}" ]] && { echo 000; exit 0; }
    # Arguments after the script: METHOD PATH [BODY]
    path="" prev=""
    for arg in "$@"; do
      [[ "$prev" == GET || "$prev" == POST ]] && path="$arg"
      prev="$arg"
    done
    case "$path" in
      /metrics) printf '200\nspace_nps_score 1\nspace_deployment_frequency 1\nspace_commits_total 1\nspace_review_time_hours 1\nspace_flow_state_days 1\nspace_devex_health_score 1\n' ;;
      /api/v1/surveys/pulse/submit | /api/v1/friction/log) printf '200\n{"status":"success"}\n' ;;
      *) printf '200\n{"ok":true}\n' ;;
    esac ;;
  *"get pods"*jsonpath*) [[ -z "${STOPPED:-}" ]] && printf 'pod-1' ;;
  *"get pods"*) [[ -z "${STOPPED:-}" ]] && echo "pod-1 1/1 Running 0 1m" ;;
  *jsonpath*replicas* | *jsonpath*readyReplicas*) echo 1 ;;
  *aggregation-threshold*) echo 5 ;;
  *" logs "* | logs*) ;;
esac
exit 0
STUB
  chmod +x "${BATS_TEST_TMPDIR}/bin/kubectl"
  export PATH="${BATS_TEST_TMPDIR}/bin:${PATH}"
}

@test "a running service passes, every call goes through the image's Python, and no curl is asked for" {
  run "$SCRIPT" fawkes
  [ "$status" -eq 0 ]
  [ "$(grep -c ' exec ' "$LOG")" -gt 0 ]
  [ "$(grep ' exec ' "$LOG" | grep -c curl)" -eq 0 ]
  [ "$(grep ' exec ' "$LOG" | grep -vc ' python ')" -eq 0 ]
}

@test "the token is never printed, never in an argument, and its Secret is never read" {
  run "$SCRIPT" fawkes
  [[ "$output" != *tok-must-not-leak* ]]
  [ "$(grep -c tok-must-not-leak "$LOG")" -eq 0 ]
  [ "$(grep -c 'get secret space-metrics-secrets' "$LOG")" -eq 0 ]
  # The two write routes are called with the token the pod reads from its own environment.
  [ "$(grep -cE 'POST /api/v1/(surveys/pulse/submit|friction/log)' "$LOG")" -eq 2 ]
}

@test "a stopped service fails the checks" {
  STOPPED=1 run "$SCRIPT" fawkes
  [ "$status" -eq 1 ]
  [[ "$output" == *"No running pod found for API testing"* ]]
  [[ "$output" == *"No running pods found"* ]]
}

@test "a service that doesn't answer fails the checks" {
  DOWN=1 run "$SCRIPT" fawkes
  [ "$status" -eq 1 ]
  [[ "$output" == *"Health endpoint not responding"* ]]
  [[ "$output" == *"Pulse survey submission not working"* ]]
}
