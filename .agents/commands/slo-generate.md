---
description: Generate SLO burn-rate alert rules and Grafana dashboard
agent: medium
argument-hint: "<service> <latency|availability> <target>"
---
Load the `slo-burn-rate-alert` skill and follow it for: $ARGUMENTS

Copy `templates/slo/burn-rate-rules.yaml` instead of working out burn rates by hand. Changes
under `platform/` land by PR and reconcile from Git.
