---
description: Store a hand-supplied secret in OpenBao
agent: fast
argument-hint: "<namespace> <name> <key>"
---
Help the user store a secret: $ARGUMENTS

Secrets live in OpenBao, and External Secrets Operator creates the Kubernetes Secrets
(AGENTS.md §5). No sealed-secrets controller is deployed.

Give the user `scripts/put-secret.sh <namespace> <name> <key>=-` to run themselves. It reads
the value from stdin, so the value stays out of shell history and out of this conversation.
It writes to the cluster the current context points at, so name that cluster and have the
command check it first.
