#!/usr/bin/env bash
# Fails when a Terraform plan would lose something that cannot be rebuilt from Git: the cluster, a node
# pool, a vault, backup storage or their resource group. Also fails when it would create a cluster, because
# a wrong state key does that (#3306). Runs in terraform-plan.yml, before anyone is asked to approve (#4036).
#
# Usage: terraform show -json <plan file> | scripts/check-terraform-plan.sh <root>
#   TF_ALLOW_DELETE  space-separated resource addresses the owner has agreed to lose
#   AKS_ALLOW_ADD    "true" for the first install of a cluster
# Prints addresses only: the JSON holds state values in clear text.
set -euo pipefail

root="${1:?usage: check-terraform-plan.sh <root>}"

# shellcheck disable=SC2016 # $kind and friends are jq's
filter='
  if .format_version == null then error("no format_version") else . end
  | .resource_changes[]?
  | (.change.before.type? // .change.after.type? // "" | tostring | split("@")[0]) as $azapi
  | (if .type == "azapi_resource" then $azapi else .type end) as $kind
  | ($kind | IN("Microsoft.ContainerService/managedClusters", "azurerm_kubernetes_cluster")) as $cluster
  | ($cluster or ($kind | IN(
      "Microsoft.ContainerService/managedClusters/agentPools", "azurerm_kubernetes_cluster_node_pool",
      "azurerm_key_vault", "azurerm_recovery_services_vault", "azurerm_data_protection_backup_vault",
      "azurerm_storage_account", "azurerm_storage_container", "azurerm_resource_group"))) as $protected
  | if $protected and (.change.actions | index("delete")) then "delete \(.address)"
    elif $cluster and .change.actions == ["create"] then "create \(.address)"
    else empty end'

if ! found=$(jq -er "[$filter] | join(\"\n\")" 2> /dev/null); then
  echo "::error::$root: the plan could not be read, so it was not checked. Do not apply it."
  exit 1
fi

bad=0
while read -r action address; do
  [[ -n "$action" ]] || continue
  if [[ "$action" == create ]]; then
    if [[ "${AKS_ALLOW_ADD:-}" == true ]]; then continue; fi
    echo "::error::$root: the plan creates a cluster ($address). If one exists, the state key is wrong. For a first install set the repo variable AKS_ALLOW_ADD=true."
  else
    if [[ " ${TF_ALLOW_DELETE:-} " == *" $address "* ]]; then
      echo "::warning::$root: the plan deletes or replaces $address, allowed by TF_ALLOW_DELETE"
      continue
    fi
    echo "::error::$root: the plan deletes or replaces $address. If that is intended, add the address to the repo variable TF_ALLOW_DELETE, and remove it afterwards."
  fi
  bad=1
done <<< "$found"
exit "$bad"
