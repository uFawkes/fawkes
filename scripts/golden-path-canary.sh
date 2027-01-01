#!/usr/bin/env bash
# Follow one canary commit through the golden path (#3057, docs/ai-sdlc/nightly-canary/design.md).
#
# Pushes an empty commit to the service's main branch, waits until each plane passes for that commit
# (pipeline, gitops, security, dora), and reports the canary's sync and run time so the dora:* rules can
# subtract them. Red if the commit cannot be followed all the way.
#
# Environment:
#   CANARY_GITHUB_TOKEN  may push to CANARY_REPO (contents: write). Used for the push only.
#   GH_TOKEN             what the planes read GitHub with
#   CANARY_REPO          default uFawkes/python-fawkes-path
#   CANARY_TIMEOUT       seconds for all four planes together (default 990: the workflow step stops at 1020)
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="${CANARY_REPO:-uFawkes/python-fawkes-path}"
SERVICE="${REPO##*/}"
TIMEOUT="${CANARY_TIMEOUT:-990}"
INTERVAL="${CANARY_INTERVAL:-30}"
PLANE_DIR="${CANARY_PLANE_DIR:-${SCRIPT_DIR}}"
SENDER="${CANARY_SENDER:-${SCRIPT_DIR}/send-canary-metrics.py}"
TEKTON_NAMESPACE="${TEKTON_NAMESPACE:-fawkes}"
OTEL_PORT=14318

if [ -z "${CANARY_GITHUB_TOKEN:-}" ]; then
  echo "::error::CANARY_GITHUB_TOKEN is not set: it needs contents: write on ${REPO}" >&2
  exit 1
fi

# An empty commit: the same tree as main's head. GitHub sends the push webhook as for any commit.
# set -e does not reach into $(push_canary), so each call returns for itself.
push_canary() {
  local head tree sha
  head=$(GH_TOKEN="$CANARY_GITHUB_TOKEN" gh api "repos/${REPO}/git/ref/heads/main" --jq .object.sha) || return 1
  tree=$(GH_TOKEN="$CANARY_GITHUB_TOKEN" gh api "repos/${REPO}/git/commits/${head}" --jq .tree.sha) || return 1
  sha=$(GH_TOKEN="$CANARY_GITHUB_TOKEN" gh api -X POST "repos/${REPO}/git/commits" \
    -f "message=chore(canary): nightly verification $(date -u +%Y-%m-%dT%H:%M:%SZ)

Fawkes-Canary: true" \
    -f "tree=${tree}" -f "parents[]=${head}" --jq .sha) || return 1
  # No force: if main moved since it was read, GitHub refuses and the run is red.
  GH_TOKEN="$CANARY_GITHUB_TOKEN" gh api -X PATCH "repos/${REPO}/git/refs/heads/main" -f "sha=${sha}" > /dev/null || return 1
  echo "$sha"
}

# Retry one plane for the canary commit until it passes or the shared deadline is reached. The attempts'
# reports go to a scratch directory, so retries are not counted in the suite report.
wait_for_plane() {
  local plane="$1" sha="$2" deadline="$3" output
  while true; do
    if output=$(REPORT_DIR="$SCRATCH" GOLDEN_PATH_SERVICE="$SERVICE" \
      bash "${PLANE_DIR}/validate-golden-path-${plane}.sh" --expect-sha "$sha" 2>&1); then
      echo "PASS: ${plane} plane, ${sha:0:7}"
      return 0
    fi
    if [ $((SECONDS + INTERVAL)) -ge "$deadline" ]; then
      echo "$output"
      echo "::error::${plane} plane never passed for ${sha:0:7}"
      return 1
    fi
    sleep "$INTERVAL"
  done
}

report_canary() {
  local sha="$1" duration pf rc=0
  duration=$(kubectl get pipelinerun -n "$TEKTON_NAMESPACE" -o json \
    | jq -r --arg sha "${sha:0:7}" '[.items[]
        | select(any(.status.results[]?; .name == "image-tag" and ((.value // "")[0:7]) == $sha))
        | (.status.completionTime | fromdateiso8601) - (.status.startTime | fromdateiso8601)] | last // empty')
  if [ -z "$duration" ]; then
    echo "::error::no PipelineRun with a run time for ${sha:0:7}; the canary stays in the DORA numbers" >&2
    return 1
  fi
  kubectl -n monitoring port-forward svc/otel-collector-opentelemetry-collector "${OTEL_PORT}:4318" \
    > "${SCRATCH}/port-forward.log" 2>&1 &
  pf=$!
  sleep "${CANARY_PORT_WAIT:-5}"
  "$SENDER" --app "${SERVICE}-staging" --pipeline "${SERVICE}-pipeline" --duration "$duration" \
    --endpoint "http://127.0.0.1:${OTEL_PORT}" || rc=$?
  kill "$pf" 2> /dev/null || true
  if [ "$rc" != 0 ]; then
    cat "${SCRATCH}/port-forward.log" >&2
    echo "::error::the canary's metrics were not sent; it stays in the DORA numbers" >&2
  fi
  return "$rc"
}

SCRATCH=$(mktemp -d)
trap 'rm -rf "$SCRATCH"' EXIT

sha=$(push_canary) || {
  echo "::error::could not push the canary commit to ${REPO}" >&2
  exit 1
}
echo "canary commit: ${sha}"
deadline=$((SECONDS + TIMEOUT))
rc=0
# Each plane needs the one before it, so the first that fails ends the run. Security reads the live image,
# which is the canary's only once the gitops plane has passed.
wait_for_plane pipeline "$sha" "$deadline"
wait_for_plane gitops "$sha" "$deadline"
report_canary "$sha" || rc=1
wait_for_plane security "$sha" "$deadline"
wait_for_plane dora "$sha" "$deadline"
exit "$rc"
