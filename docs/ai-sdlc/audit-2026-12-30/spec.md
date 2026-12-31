# Spec: audit findings, 2026-12-30

Intent: [intent.md](intent.md)

## Acceptance criteria

- smart-alerting answers 503, not success, when it could not process a batch.
- Every `alert:<id>` record has an expiry, and acknowledge or resolve keeps it.
- Concurrent writes to one alert group lose no alerts, and a group holds no duplicates.
- A routed or suppressed result is saved, and an alert is sent once per status.
- Experiment advice quotes the winner's own improvement; a user gets one variant.
- Removing a validation date clears the time-to-validation figure.
- The analytics dashboard reports no invented numbers.

## Decisions

- Ingest processes before it answers. A queue would add a component for one service.
