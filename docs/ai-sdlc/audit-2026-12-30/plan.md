# Plan: audit findings, 2026-12-30

Spec: [spec.md](spec.md)

| Batch | Findings | Change |
| ----- | -------- | ------ |
| 1 | 4, 5 | smart-alerting: record expiry, process before answering |
| 2 | 1, 2 | smart-alerting: atomic groups, save routing results, claim before sending |
| 3 | 6, 7 | experimentation: winner's effect size, one assignment per user |
| 4 | 8, 9 | discovery-metrics validation time; analytics real data only, 501 where there is no source |

Batch 3 adds a unique constraint. `create_all` does not alter an existing table, and
experimentation is deferred (not deployed), so no migration is written.

## Verification Strategy

Each fix starts with a test that fails on `main` for the reported reason. Each PR
runs the whole test suite of the service it touches. Batch 1 and 2 use an in-memory
Redis; no live cluster check is claimed.
