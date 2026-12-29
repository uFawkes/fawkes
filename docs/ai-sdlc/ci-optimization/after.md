# CI optimization: before and after

For [#3677](https://github.com/uFawkes/fawkes/issues/3677). Measured on 2026-12-28 at 20:45 UTC.

## Method

As in [`baseline.md`](baseline.md): runner minutes are job durations
(`started_at` to `completed_at`) added up, with skipped jobs left out and no
rounding up to whole minutes. Each change gets two windows of the same length,
one ending and one starting at its merge.

The windows are short. They run from 46 to 70 hours, against the 30 days of the
baseline and the two weeks #3677 asks for. Pushes to `main` per window are
counted from `git log --first-parent`, so each figure can also be read per push.
The 14-day figures scale each window up to 14 days. They are estimates, not
measurements.

## Results

| Plan item | Change (merge) | Window | Pushes to `main` | Runs that used minutes | Runner min | Per 14 days | Example runs |
|---|---|---|--:|--:|--:|--:|---|
| 1 | Terraform Checks on `main` only when Terraform changes ([#3752](https://github.com/uFawkes/fawkes/pull/3752), 25 Dec 22:27) | before: 23 Dec 00:27 to 25 Dec 22:27 | 191 | 193 push runs | 630.1 | ~3,020 | [51857305329](https://github.com/uFawkes/fawkes/actions/runs/51857305329), [51854393339](https://github.com/uFawkes/fawkes/actions/runs/51854393339) |
| | | after: 25 Dec 22:27 to 28 Dec 20:27 | 109 | 4 push runs | 11.9 | ~60 | [52100506159](https://github.com/uFawkes/fawkes/actions/runs/52100506159), [52091630578](https://github.com/uFawkes/fawkes/actions/runs/52091630578) |
| 11 | Python Service Coverage only when its inputs change ([#3753](https://github.com/uFawkes/fawkes/pull/3753), 25 Dec 22:27) | before, push | 191 | 65 of 146 | 92.9 | ~450 | [51857305694](https://github.com/uFawkes/fawkes/actions/runs/51857305694), [51844318724](https://github.com/uFawkes/fawkes/actions/runs/51844318724) |
| | | after, push | 109 | 4 of 99 | 4.7 | ~20 | [52303821181](https://github.com/uFawkes/fawkes/actions/runs/52303821181), [52266823889](https://github.com/uFawkes/fawkes/actions/runs/52266823889) |
| | | before, PR | – | 160 of 299 | 310.4 | ~1,490 | [51855926518](https://github.com/uFawkes/fawkes/actions/runs/51855926518), [51854593880](https://github.com/uFawkes/fawkes/actions/runs/51854593880) |
| | | after, PR | – | 15 of 134 | 27.6 | ~130 | [52317092810](https://github.com/uFawkes/fawkes/actions/runs/52317092810), [52280010896](https://github.com/uFawkes/fawkes/actions/runs/52280010896) |
| 12 | Pre-commit Validation not on pushes to `main` ([#3806](https://github.com/uFawkes/fawkes/pull/3806), 26 Dec 22:55) | before: 25 Dec 01:10 to 26 Dec 22:55 | 61 | 61 push runs | 114.0 | ~830 | [52009740940](https://github.com/uFawkes/fawkes/actions/runs/52009740940), [52009709574](https://github.com/uFawkes/fawkes/actions/runs/52009709574) |
| | | after: 26 Dec 22:55 to 28 Dec 20:40 | 69 | 0 push runs | 0 | 0 | none ran, as intended |

Per push to `main`:
- **Terraform Checks:** 3.30 minutes before, 0.11 after.
- **Pre-commit Validation:** 1.87 minutes before, 0 after.

Python Service Coverage on PRs fell from 1.04 to 0.21 minutes per Code Quality
PR run. The after window had fewer PR runs (134 against 299), so read that row
per run, not as a total.

Together, items 1, 11 and 12 come to about 5,800 minutes per 14 days before and
about 210 after. #3677 estimated about 3,950 for the three. The before window for
items 1 and 11 had 191 pushes to `main` in 70 hours, a busy stretch, so the
saving grows and shrinks with how busy `main` is.

## Too new to compare

These merged on 28 December, hours before this measurement:

| Plan item | Change (merge) | What there is so far |
|---|---|---|
| 3 | IDP E2E on `main` only when its paths change ([#3863](https://github.com/uFawkes/fawkes/pull/3863), 13:22) | The skip works: pushes `d42eb890` and `df3a8bac` started no run, and the merge push ran ([52303877727](https://github.com/uFawkes/fawkes/actions/runs/52303877727)). Too few hours for minutes |
| 13 | Detect Bootstrap Drift not on push ([#3868](https://github.com/uFawkes/fawkes/pull/3868), 13:23) | It saves a few runs a week. Measure after two weeks |
| 14 | Older PR runs cancelled ([#3871](https://github.com/uFawkes/fawkes/pull/3871), 18:48) | One cancelled run so far ([52319188928](https://github.com/uFawkes/fawkes/actions/runs/52319188928)) |

Measure all six again two weeks after the last merge, on or after 11 January
2027, as #3677 asks.
