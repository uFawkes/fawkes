#!/usr/bin/env bats
# scripts/cluster-inventory.sh (#3223, task 2 of docs/ai-sdlc/cluster-hygiene/plan.md): a read-only print of the
# cluster facts the team keeps asking for. kubectl is a stub that logs every call; no cluster is reached.

bats_require_minimum_version 1.5.0

setup() {
  SCRIPT="${BATS_TEST_DIRNAME}/../../../scripts/cluster-inventory.sh"
  export LOG="${BATS_TEST_TMPDIR}/kubectl.log"
  mkdir -p "${BATS_TEST_TMPDIR}/bin"
  cat > "${BATS_TEST_TMPDIR}/bin/kubectl" << 'STUB'
#!/usr/bin/env bash
echo "$*" >> "$LOG"
if [[ -n "${FAIL_ON:-}" && "$*" == *"$FAIL_ON"* ]]; then
  echo "Error from server (Forbidden): $FAIL_ON is forbidden" >&2
  exit 1
fi
case "$*" in
  *"config get-contexts"*) [[ "$*" == *" fawkes-dev-aks"* ]] && echo "*  fawkes-dev-aks  fawkes-dev-aks  user" || exit 1 ;;
  *" version"*) printf 'Client Version: v1.34.1\nServer Version: v1.33.3\n' ;;
  *"get nodes"*) printf 'NAME   VERSION   OS-IMAGE   ARCH\naks-system-1   v1.33.3   Ubuntu 22.04   amd64\n' ;;
  *"get namespaces"*) printf 'NAME   ENFORCE   WARN   AUDIT\nfawkes   <none>   restricted   restricted\nstaging   restricted   <none>   <none>\n' ;;
  *"get validatingadmissionpolicies"*) printf 'NAME\ngithub-listener-pipelineruns\n' ;;
  *"get deployments"*) printf 'NAMESPACE   NAME\nkyverno   kyverno-admission-controller\nfawkes   backstage\n' ;;
  *"get pvc"*) printf 'NAMESPACE   NAME   STATUS   OWNER   CREATED\nfawkes   pvc-0a1b   Bound   <none>   2026-12-01T00:00:00Z\n' ;;
  *"get applications"*) printf 'NAME   SYNC   HEALTH\npython-fawkes-path-staging   Synced   Healthy\n' ;;
  *) echo "unexpected kubectl call: $*" >&2; exit 1 ;;
esac
STUB
  chmod +x "${BATS_TEST_TMPDIR}/bin/kubectl"
  export PATH="${BATS_TEST_TMPDIR}/bin:${PATH}"
}

@test "prints the context first, then every section, and exits 0" {
  run "$SCRIPT" fawkes-dev-aks
  [ "$status" -eq 0 ]
  [ "${lines[0]}" = "context: fawkes-dev-aks" ]
  for section in versions nodes "pod security labels" "policy engines" "leftover pvcs" "argo cd applications"; do
    grep -q "^== $section ==" <<< "$output"
  done
  [[ "$output" == *"Server Version: v1.33.3"* ]]
  [[ "$output" == *"kyverno-admission-controller"* ]]
  [[ "$output" == *"python-fawkes-path-staging"* ]]
}

@test "only get, version and config calls are made, each against the given context" {
  run "$SCRIPT" fawkes-dev-aks
  [ "$status" -eq 0 ]
  [ -s "$LOG" ]
  while read -r call; do
    [[ "$call" == *"--context fawkes-dev-aks"* || "$call" == "config get-contexts fawkes-dev-aks" ]]
    verb=$(sed -E 's/--context [^ ]+ ?//' <<< "$call" | awk '{print $1}')
    [[ "$verb" == get || "$verb" == version || "$verb" == config ]]
  done < "$LOG"
}

@test "never reads a Secret" {
  run "$SCRIPT" fawkes-dev-aks
  [ "$(grep -ci 'secret' "$LOG")" -eq 0 ]
}

@test "a section that cannot be read says so, the others still print, and the exit is non-zero" {
  FAIL_ON="get applications" run "$SCRIPT" fawkes-dev-aks
  [ "$status" -eq 1 ]
  grep -q "^== argo cd applications ==" <<< "$output"
  [[ "$output" == *"cannot read argo cd applications"* ]]
  [[ "$output" == *"Forbidden"* ]]
  [[ "$output" == *"aks-system-1"* ]]
}

@test "either half of the policy engines section failing counts as unreadable" {
  for call in "get validatingadmissionpolicies" "get deployments"; do
    FAIL_ON="$call" run "$SCRIPT" fawkes-dev-aks
    [ "$status" -eq 1 ]
    [[ "$output" == *"cannot read policy engines"* ]]
  done
}

@test "an unknown context stops before any cluster call" {
  run "$SCRIPT" no-such-context
  [ "$status" -eq 2 ]
  [ "${lines[0]}" = "context: no-such-context" ]
  [ "$(grep -vc '^config ' "$LOG")" -eq 0 ]
}

@test "no context: usage, exit 64" {
  run "$SCRIPT"
  [ "$status" -eq 64 ]
  [[ "$output" == *"usage"* ]]
}
