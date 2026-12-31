# Plan: member journey acceptance scenarios

Nothing tests what a member does: sign in, scaffold, ship, promote. The member journeys in
`tests/acceptance/member_journeys/` write each member-facing release criterion through 1.0 (owner,
2026-12-20: Beta first, then 0.7, 0.8 and 1.0) as scenarios a person can read, then bind their steps
one journey at a time against the dev clusters. Journeys after 1.0 join when their criteria are written.

Sign-in on the dev clusters uses a Dex test login, a dev-only exception to ADR-043 chosen by the
owner (2026-12-20): local Dex users in the `developers`, `approvers` and neither group, with
passwords generated in-cluster and held in OpenBao. Production keeps GitHub only. Dex is not yet
deployed on the LAN k3s (release gate failures since run #14), so it comes first there.

Order: the specification (this change); Dex with test users on the dev clusters (Argo CD
values, needs owner approval); sign-in steps; golden paths, security and DORA steps (read-only,
reuse `tests/smoke` and `scripts/validate-golden-path-*.sh`); self-serve delivery steps (creates
repositories, so it needs a cleanup rule); a nightly workflow on the LAN runner.

## Verification Strategy

- `pytest tests/unit/test_member_journeys.py`: every feature names one criterion and the release
  it ships in, every member-facing criterion from 0.4 to 1.0 has a journey, scenarios are counted,
  and unbound features stay tagged `@wip`.
- Each later slice removes `@wip` from a feature only with step definitions that pass against
  k3s-lan in the nightly report.
- 2026-12-23, #3418 question 3 (owner, option 1): the Grafana steps of `sign_in` run on AKS only for now. On k3s-lan
  they skip, with that reason, until it has a Grafana host with a certificate (#2629). So `sign_in.feature` can lose
  `@wip` only from an AKS run, not from the k3s-lan nightly report.
- 24 Dec 2026: the owner picked option 1 for #3418 question 4. `.github/workflows/member-journeys-aks.yml` runs `test_sign_in.py` against AKS nightly at 05:00 UTC on the LAN runner, with Argo CD and Grafana URLs set and the Dex test passwords read from the `argocd-dex-test-users` Secret and masked (`tests/unit/test_member_journeys_aks_workflow.py`). Not yet run (unverified): the kubeconfig account needs `get` on that one Secret, and the first run shows whether the Grafana steps pass on AKS.
- 25 Dec 2026: the first run (25 Dec 11:59 UTC) stopped at "Check permissions", as expected (nightly issue #3737). The owner decided on #3416 that the verifier may `get` that one Secret. `docs/runbooks/golden-path-verifier/dex-test-users-rbac.yaml` is a Role in `argocd` with `get` on `argocd-dex-test-users` by name, bound to the verifier (`tests/unit/test_verifier_dex_test_users_rbac.py`). The owner applied it by hand to fawkes-dev-aks on 26 Dec (next entry).
- 26 Dec 2026: the owner applied that Role to fawkes-dev-aks, and a manual run (51928895161) read the passwords. All 7 tests then failed on a 404 from `/applications`: Argo CD serves its UI only to a client that sends `Accept: text/html`, and the sign-in helper did not. `argocd_dex.py` now sends it, and the fake Argo CD in `tests/unit/test_journey_argocd_dex.py` answers 404 without it. The steps after sign-in have not run on AKS yet (unverified).
- 26 Dec 2026: with that fix, a manual run on AKS (51931235088) was green: 5 passed, 2 skipped. The Backstage skip is expected (#3463). The DORA dashboard scenario was skipped by mistake, because "I open {front_door}" also matched its step; that step now matches the three front doors by name (`tests/unit/test_journey_sign_in_steps.py`). With that, a manual run on AKS (51934240307) was green: 6 passed, 1 skipped (Backstage, #3463), so the sign-in journey, the DORA dashboard included, passes on AKS.
- 26 Dec 2026: the owner picked option 1 for #3416 question 1: create the verifier account on k3s-lan and apply the same verifier RBAC files there. On AKS the account was made by hand, with no manifest in Git. `docs/runbooks/golden-path-verifier/serviceaccount.yaml` is the account and its token Secret, and the runbook beside it (`README.md`) applies it and the four RBAC files with `--context k3s-lan` on every command and makes its kubeconfig without printing the token (`tests/unit/test_verifier_serviceaccount.py`). Not yet applied (unverified). The k3s-lan journeys workflow comes later; it needs that kubeconfig as the `LAN_GOLDEN_PATH_KUBECONFIG` secret, Dex with the test users and the `argocd-dex-test-users` Secret on k3s-lan, and k3s-lan's Argo CD URL.
- 27 Dec 2026: the Backstage front door no longer skips by design. `tests/acceptance/member_journeys/backstage_dex.py` signs in through `/api/auth/oidc/start`, Dex's local login and `/api/auth/oidc/handler/frame`, reads the result that page carries, then asks `/api/auth/oidc/refresh` who is signed in; the step checks the email and that the ID token's issuer is Dex (`tests/unit/test_journey_backstage_dex.py`, `tests/unit/test_journey_sign_in_steps.py`). Someone Backstage's resolver can't match to a User entity is reported as refused. It skips, with that reason, where `FAWKES_BACKSTAGE_URL` is not set, and `@wip` stays. To run live it needs User entities for the three Dex test users and `FAWKES_BACKSTAGE_URL` set in `member-journeys-aks.yml`.
- 28 Dec 2026: the owner approved running the self-serve journey nightly (#3416). `member-journeys-aks.yml` runs `test_self_serve_delivery.py` after `test_sign_in.py` once the repository variable `JOURNEY_SERVICE` is set; without the `JOURNEY_GITHUB_TOKEN` secret that step is red, not skipped (`tests/unit/test_member_journeys_aks_workflow.py`). Each run makes a real commit and build and opens a production PR nobody merges. Not yet run on AKS (unverified): it waits for the owner to store both values.

## Cleanup of the journey's production PRs (#3416, approved by the owner 2026-12-28)

Each nightly run makes a commit, and the pipeline opens `promote-prod/<sha>` in `beta-check-fawkes-path-gitops`. Nothing
merges or closes it, so the PRs pile up.

**Choice:** a workflow in `beta-check-fawkes-path-gitops`, not in the journey. When a `promote-prod/*` PR opens, it
closes the older open `promote-prod/*` PRs there and deletes their branches, with that repository's own `GITHUB_TOKEN`
(`contents: write`, `pull-requests: write`). The newest PR stays open, so the journey can still check that only an
approver can merge it.

Not chosen: letting the journey close them, because its token would then need write access to pull requests.

| Batch | Change | Done when |
| --- | --- | --- |
| Cleanup 1 | The workflow and a test of its selection logic in `beta-check-fawkes-path-gitops`; actions pinned by SHA | After two promotions, one `promote-prod/*` PR is open |
| Fix 1 | The pipeline plane finds a scaffolded service's run by its `image-name` parameter and takes the lint task from its `language` parameter | The check passes for `beta-check-fawkes-path`, and a journey run gets past the PipelineRun step |
| Fix 2 | The signature check waits, like the other stages, for staging to run the commit, and a failed check prints its output | A journey run passes every delivery step that runs nightly |
| Fix 3 | The merge to production, which a person does, is its own scenario | A journey run reports the promotion PR scenario as PASSED, and only the person's steps as skipped |

**Verification Strategy:** a test over a made-up PR list (two older promotion PRs, the new one, one unrelated PR) fails
first; only the two older ones are selected. Then check the repository after two nightly runs. For Fix 1,
bats tests over a made-up `scaffolded-fawkes-path-*` run fail first; then the check runs against the live cluster for
all four services. For Fix 2, unit tests of
the wait fail first. For Fix 3, a test over the feature file fails first.

## Release journey on a run without personal tokens (#3673, 30 December 2026)

Verify Release Cluster has no person's tokens, so it names the applications that stay unhealthy without them in
`FAWKES_EXPECTED_UNHEALTHY`, and `infra_from_releases` accepts those and no others. Verified by
`tests/unit/test_journey_release_cluster.py`.

The first run of the journey (v0.4.7, 30 December 2026) found `tekton` on `HEAD`: its Application file names the
repository under `uFawkes`, and the ApplicationSet templates pinned only the `paruff` spelling. Both templates now
pin either owner. Verified by `tests/unit/test_release_pinning.py`; the next release's Verify Release Cluster run
is the live check.

Three reads still stayed on `HEAD` under a pin (31 December 2026): `fawkes-networking`, the golden-paths
ApplicationSet's app list, and `openbao-github-oauth`. The bootstrap now copies `fawkesRevision` into the first two,
and `path-based-applications` patches it into the `openbao-secrets` render for the third. Verified by
`tests/unit/test_release_pinning.py`, which builds the bootstrap pinned to a made-up tag.
