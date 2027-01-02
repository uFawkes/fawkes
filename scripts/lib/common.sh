#!/usr/bin/env bash
# =============================================================================
# File: scripts/lib/common.sh
# Purpose: Common utilities - error handling, logging, state management
# =============================================================================

set -euo pipefail

# Color codes for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Logging functions
info() {
  echo -e "${BLUE}ℹ${NC} $*"
}

success() {
  echo -e "${GREEN}✅${NC} $*"
}

warn() {
  echo -e "${YELLOW}⚠️${NC} $*"
}

error() {
  echo -e "${RED}❌${NC} $*" >&2
}

error_exit() {
  echo "[ERROR] $1" >&2
  exit "${2:-1}"
}

debug() {
  if [[ "${VERBOSE:-0}" == "1" ]]; then
    echo -e "${BLUE}[DEBUG]${NC} $*"
  fi
}

# Export all functions so they're available in subshells
export -f info
export -f success
export -f warn
export -f error
export -f error_exit
export -f debug

# State tracking for --resume functionality
context_id() {
  local env_part="${ENV:-unknown}"
  local prov_part="${PROVIDER:-none}"
  local name_part="${CLUSTER_NAME:-}"
  local reg_part="${REGION:-}"
  local loc_part="${LOCATION:-}"
  if [[ -z "$name_part" ]]; then
    name_part="$(kubectl config current-context 2> /dev/null || echo unknown)"
  fi
  local key="${env_part}:${prov_part}:${name_part}:${reg_part}:${loc_part}"
  echo "${key// /_}"
}

state_setup() {
  if [[ ! -f "$STATE_FILE" ]]; then
    echo '{}' > "$STATE_FILE"
  fi
  local tmp
  tmp=$(mktemp -t ignite-state-XXXX.json)
  jq '(.runs //= {})' "$STATE_FILE" > "$tmp" && mv "$tmp" "$STATE_FILE"
}

state_clear_context() {
  local ctx="$1"
  local tmp
  tmp=$(mktemp -t ignite-state-XXXX.json)
  jq --arg ctx "$ctx" '(.runs[$ctx]) = null | del(.runs[$ctx])' "$STATE_FILE" > "$tmp" && mv "$tmp" "$STATE_FILE"
}

state_is_done() {
  local step="$1" ctx="$CONTEXT_ID"
  jq -e --arg ctx "$ctx" --arg step "$step" '.runs[$ctx].steps[$step].status == "done"' "$STATE_FILE" > /dev/null 2>&1
}

state_mark_done() {
  local step="$1" ctx="$CONTEXT_ID" ts
  ts=$(date -u +%FT%TZ)
  local tmp
  tmp=$(mktemp -t ignite-state-XXXX.json)
  jq --arg ctx "$ctx" --arg step "$step" --arg ts "$ts" '
    .runs[$ctx] //= {steps:{}} | .runs[$ctx].steps //= {} | .runs[$ctx].steps[$step] = {status:"done", ts:$ts}
  ' "$STATE_FILE" > "$tmp" && mv "$tmp" "$STATE_FILE"
}

# Forget every run on a provider: once its cluster is destroyed, none of their steps is done.
# A run's key is env:provider:name:region:location (context_id).
state_clear_provider() {
  local tmp
  tmp=$(mktemp -t ignite-state-XXXX.json)
  jq --arg p "$1" '.runs |= with_entries(select((.key | split(":")[1]) != $p))' "$STATE_FILE" > "$tmp" && mv "$tmp" "$STATE_FILE"
}

# Forget every recorded run. Cleanup names no provider or cluster, only the kubectl context, so it
# cannot tell which run was on that cluster (#4035). A missing state file stays missing.
state_clear_all() {
  [[ -f "${STATE_FILE:-}" ]] || return 0
  local tmp
  tmp=$(mktemp -t ignite-state-XXXX.json)
  jq '.runs = {}' "$STATE_FILE" > "$tmp" && mv "$tmp" "$STATE_FILE"
}

# --resume skips only the done steps before the first step that runs. Once a step has run, what
# the later steps left behind may be gone (a cluster made again has no Argo CD), so they run too.
STEP_HAS_RUN="${STEP_HAS_RUN:-0}"

run_step() {
  local step_name="$1"
  shift
  local fn="$1"
  shift || true
  if [[ ${RESUME:-0} -eq 1 && $STEP_HAS_RUN -eq 0 ]] && state_is_done "$step_name"; then
    echo "⏭️  Skipping step '$step_name' (resume)"
    return 0
  fi
  STEP_HAS_RUN=1
  "$fn" "$@"
  local rc=$?
  if [[ $rc -ne 0 ]]; then
    return $rc
  fi
  if [[ ${DRY_RUN:-0} -eq 0 ]]; then
    state_mark_done "$step_name"
  else
    echo "[DRY-RUN] Not marking step '$step_name' as done"
  fi
}

# Cleanup deletes whole namespaces (fawkes holds the database), so name the cluster first.
confirm_and_cleanup() {
  local context typed=""
  context=$(kubectl config current-context) || error_exit "No current kubectl context"
  echo "⚠️  Cleanup deletes the argocd and fawkes namespaces and the Argo CD CRDs on context '$context'."
  if [[ ${DRY_RUN:-0} -eq 1 ]]; then
    echo "[DRY-RUN] Nothing deleted"
    return 0
  fi
  read -r -p "Type the context name to continue: " typed || true
  [[ "$typed" == "$context" ]] || error_exit "Context name not confirmed; nothing deleted"
  cleanup_resources
  # Argo CD and the fawkes namespace are gone, so a later --resume must not skip their steps.
  state_clear_all
}

# Cleanup resources
cleanup_resources() {
  echo "🧹 Cleaning up ArgoCD and Fawkes namespaces..."
  kubectl delete namespace argocd --wait --ignore-not-found || true
  kubectl delete namespace fawkes --wait --ignore-not-found || true

  echo "🧹 Cleaning up Argo CD cluster-scoped resources (may be absent)..."
  local CRDS
  CRDS=$(kubectl get crd -o name 2> /dev/null | grep -E 'argoproj.io' || true)
  if [[ -n "$CRDS" ]]; then
    echo "$CRDS" | xargs kubectl delete --wait --ignore-not-found || true
  fi
  local CROLES
  CROLES=$(kubectl get clusterrole -o name 2> /dev/null | grep -E '^clusterrole/argocd' || true)
  if [[ -n "$CROLES" ]]; then
    echo "$CROLES" | xargs kubectl delete --wait --ignore-not-found || true
  fi
  local CRBINDINGS
  CRBINDINGS=$(kubectl get clusterrolebinding -o name 2> /dev/null | grep -E '^clusterrolebinding/argocd' || true)
  if [[ -n "$CRBINDINGS" ]]; then
    echo "$CRBINDINGS" | xargs kubectl delete --wait --ignore-not-found || true
  fi
  echo "✅ Cleanup complete."
}
