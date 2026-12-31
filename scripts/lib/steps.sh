#!/usr/bin/env bash
# =============================================================================
# File: scripts/lib/steps.sh
# Purpose: The ignite run as one ordered table of steps, and the loop that reads it
# =============================================================================

set -euo pipefail

# name|phase|dry-run|command, in the order the steps run.
#   phase    cluster: left out by --only-apps and --skip-cluster.
#            apps:    not reached with --only-cluster.
#   dry-run  plan: the step runs and handles DRY_RUN itself.
#            skip: the step needs a real cluster, so a dry run leaves it out.
# The name is the step's key in .ignite-state.json: renaming one forgets that it was done.
IGNITE_STEPS=(
  "provision_cluster|cluster|plan|provision_cluster"
  "validate_cluster|apps|skip|validate_cluster"
  # Generated credentials must exist before Argo CD syncs the apps that read them.
  "bootstrap_secrets|apps|skip|${ROOT_DIR}/scripts/bootstrap-secrets.sh"
  "maybe_cleanup_argocd_cluster_resources|apps|plan|maybe_cleanup_argocd_cluster_resources"
  "deploy_argocd|apps|plan|deploy_argocd"
  "ensure_argocd_workloads|apps|skip|ensure_argocd_workloads"
  "wait_for_argocd_endpoints|apps|skip|wait_for_argocd_endpoints"
  "seed_applications|apps|skip|seed_applications"
  # OpenBao is running now; External Secrets turns what this stores into Secrets.
  "store_secrets|apps|skip|${ROOT_DIR}/scripts/store-secrets.sh"
)

# run_phase <cluster|apps>: run that phase's steps in table order.
run_phase() {
  local row name phase dry cmd
  for row in "${IGNITE_STEPS[@]}"; do
    IFS='|' read -r name phase dry cmd <<< "$row"
    [[ "$phase" == "$1" ]] || continue
    if [[ ${DRY_RUN:-0} -eq 1 && "$dry" == skip ]]; then
      echo "[DRY-RUN] Skipping step '$name'"
      continue
    fi
    run_step "$name" "$cmd"
  done
}
