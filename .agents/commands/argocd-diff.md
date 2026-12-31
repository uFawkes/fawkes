---
description: Diff ArgoCD Application live state vs Git
agent: medium
---
Diff an ArgoCD Application's live cluster state against the Git manifest.

## Usage

```
/argocd-diff <app-name> [--namespace <ns>] [--grpc-web]
```

## Parameters

- `app-name` — ArgoCD Application name (required)
- `--namespace` — namespace of the Application resource, passed to `argocd app diff
  --app-namespace` (default: `argocd`, where every Fawkes Application lives)
- `--grpc-web` — Use grpc-web for ArgoCD API (always on; accepted for compatibility)

## Examples

```
/argocd-diff my-app
/argocd-diff payment-api --namespace argocd
```

## Implementation

`argocd app diff` exits 1 when the live state differs from Git.

```bash
#!/bin/bash
set -euo pipefail

usage() {
    echo "Usage: /argocd-diff <app-name> [--namespace <ns>] [--grpc-web]" >&2
    exit 1
}

APP_NAME=""
NAMESPACE="argocd"
while [[ $# -gt 0 ]]; do
    case "$1" in
        --namespace)
            [[ $# -ge 2 ]] || usage
            NAMESPACE="$2"
            shift 2
            ;;
        --grpc-web) shift ;;
        -*) usage ;;
        *)
            [[ -z "$APP_NAME" ]] || usage
            APP_NAME="$1"
            shift
            ;;
    esac
done
[[ -n "$APP_NAME" ]] || usage

# Use argocd CLI if available, otherwise use argocd-mcp
if command -v argocd >/dev/null 2>&1; then
    argocd app diff "$APP_NAME" --app-namespace "$NAMESPACE" --grpc-web
else
    # Use argocd-mcp via OpenCode's MCP
    # The agent will call the MCP tool
    echo "Using argocd-mcp to diff $APP_NAME in namespace $NAMESPACE"
fi
```

## Expected Output

```diff
- live cluster
+ git manifest
```
