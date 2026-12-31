# Plan: the DORA dashboard reads correctly (#3956)

**Issue:** #3956, #3958 | **Related:** #3671, #3229 (AC-BETA-05 needs a screenshot of this dashboard)

## Problem

The band panels sat inside the Rework row, titles were cut off, and a stat with no value was shown on green.

## Change

- Band panels move under their own row header; everything below moves down to make room.
- The five metrics take two rows of three, and so do the six per-service panels.
- Stats whose base threshold colour is green map an empty value to the neutral text colour.
- The two change failure rate time series fix their axis at 0% to 100% (#3958). Unbounded, Grafana 13.4.0 ran it
  to 10000% when every value was 0. A rate is a ratio from 0 to 1, so nothing is cut off.

## Tasks

| # | Task | Files | Status |
|---|---|---|---|
| 1 | Layout, mappings and tests | `platform/apps/grafana-dashboards/dora-metrics-dashboard-configmap.yaml`, `tests/unit/test_dora_dashboard_layout.py` | #3957 |
| 2 | Rate axes within 0% to 100% (#3958) | `platform/apps/grafana-dashboards/dora-metrics-dashboard-configmap.yaml`, `tests/unit/test_dora_dashboard_layout.py` | This PR |

## Verification Strategy

- `tests/unit/test_dora_dashboard_layout.py`: no two panels overlap, each row holds its own panels, titles fit their
  width, and no green-based stat lacks a mapping for an empty value. Each was seen to fail first.
- `test_rate_axes_stay_between_0_and_100_percent`: every `percentunit` time series has `min` 0 and `max` 1 (#3958).
  Seen to fail first on both change failure rate panels.
- The dashboard rendered in a local Grafana 13.4.0 at 1600px on live `fawkes-dev-aks` data.
- Not verified: the deployed dashboard after Argo CD syncs it; the #3958 axes have not been rendered in Grafana.
