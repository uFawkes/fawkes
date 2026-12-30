# Plan: the DORA dashboard reads correctly (#3956)

**Issue:** #3956 | **Related:** #3671, #3229 (AC-BETA-05 needs a screenshot of this dashboard)

## Problem

The band panels sat inside the Rework row, titles were cut off, and a stat with no value was shown on green.

## Change

- Band panels move under their own row header; everything below moves down to make room.
- The five metrics take two rows of three, and so do the six per-service panels.
- Stats whose base threshold colour is green map an empty value to the neutral text colour.

## Tasks

| # | Task | Files | Status |
|---|---|---|---|
| 1 | Layout, mappings and tests | `platform/apps/grafana-dashboards/dora-metrics-dashboard-configmap.yaml`, `tests/unit/test_dora_dashboard_layout.py` | This PR |

## Verification Strategy

- `tests/unit/test_dora_dashboard_layout.py`: no two panels overlap, each row holds its own panels, titles fit their
  width, and no green-based stat lacks a mapping for an empty value. Each was seen to fail first.
- The dashboard rendered in a local Grafana 13.4.0 at 1600px on live `fawkes-dev-aks` data.
- Not verified: the deployed dashboard after Argo CD syncs it.
