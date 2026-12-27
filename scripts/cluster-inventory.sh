#!/usr/bin/env bash
# scripts/cluster-inventory.sh — print the cluster facts the team keeps asking for (#3223, task 2 of
# docs/ai-sdlc/cluster-hygiene/plan.md): versions, nodes, Pod Security labels, policy engines, leftover PVCs and
# Argo CD application status. Read-only: only kubectl get, version and config, never a Secret.
# Usage: scripts/cluster-inventory.sh <kube-context>
# Exit: 0 every section read, 1 a section could not be read (it says so), 2 no such context, 64 usage.
set -euo pipefail

[[ $# -eq 1 ]] || {
  echo "usage: $0 <kube-context>" >&2
  exit 64
}
CONTEXT="$1"
echo "context: $CONTEXT"

if ! kubectl config get-contexts "$CONTEXT" > /dev/null 2>&1; then
  echo "no context $CONTEXT in this kubeconfig — fix: kubectl config get-contexts" >&2
  exit 2
fi

failed=0
section() { # <title> <kubectl args...>: print the title, then the output or why it could not be read
  local title="$1" out
  shift
  echo
  echo "== $title =="
  if out=$(kubectl --context "$CONTEXT" "$@" 2>&1); then
    echo "$out"
  else
    echo "cannot read $title: $(head -n 1 <<< "$out")"
    failed=$((failed + 1))
  fi
}

section versions version
section nodes get nodes \
  -o custom-columns='NAME:.metadata.name,VERSION:.status.nodeInfo.kubeletVersion,OS-IMAGE:.status.nodeInfo.osImage,ARCH:.status.nodeInfo.architecture'
section "pod security labels" get namespaces \
  -o custom-columns='NAME:.metadata.name,ENFORCE:.metadata.labels.pod-security\.kubernetes\.io/enforce,WARN:.metadata.labels.pod-security\.kubernetes\.io/warn,AUDIT:.metadata.labels.pod-security\.kubernetes\.io/audit'
# Built-in admission policies, then any Kyverno or Gatekeeper controller. Their own CRDs may not exist, so the
# controllers are found by Deployment name.
engines() {
  kubectl --context "$CONTEXT" get validatingadmissionpolicies -o custom-columns='VALIDATING-ADMISSION-POLICY:.metadata.name' || return 1
  kubectl --context "$CONTEXT" get deployments -A -o custom-columns='NAMESPACE:.metadata.namespace,CONTROLLER:.metadata.name' \
    | awk 'NR == 1 || tolower($2) ~ /kyverno|gatekeeper/'
}
echo
echo "== policy engines =="
if ! out=$(engines 2>&1); then
  echo "cannot read policy engines: $(grep -m1 -i 'error' <<< "$out" || head -n 1 <<< "$out")"
  failed=$((failed + 1))
else
  echo "$out"
fi
# Every PVC with its owner: one with no owner outlives whatever made it (item 3 of the plan).
section "leftover pvcs" get pvc -A \
  -o custom-columns='NAMESPACE:.metadata.namespace,NAME:.metadata.name,STATUS:.status.phase,OWNER:.metadata.ownerReferences[0].kind,CREATED:.metadata.creationTimestamp'
section "argo cd applications" get applications.argoproj.io -n argocd \
  -o custom-columns='NAME:.metadata.name,SYNC:.status.sync.status,HEALTH:.status.health.status'

echo
if ((failed > 0)); then
  echo "$failed section(s) could not be read: see 'cannot read' above"
  exit 1
fi
echo "every section read"
