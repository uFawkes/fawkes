# Plan: golden-path images for amd64 and arm64

Step 6 of [the arm64 plan](../aks-arm64/plan.md), for uFawkes/fawkes#3506. The owner decided on 2026-12-26 to build
golden-path images for both architectures. Until that works, the amd64 nodes cannot be removed (step 7), and that is
where the saving is.

## What was tested first

On 2026-12-27, on an arm64 Mac with a throwaway registry:

- The pinned Paketo builder and run image list both architectures. Our Python, Node.js and Java apps each built natively
  for arm64 with the pipeline's own settings, in about 2.5 minutes, and answered their health endpoint.
- `crane index append` joined each arm64 image with the published amd64 one, and filled in both platforms.
- The arm64 images passed the pipeline's Trivy gate, with its accepted-findings list.
- `cosign sign --recursive`, with the pipeline's other flags, signed the index and both images, and all three verified.

Building and joining were then tested inside Tekton (step 1). Not tested: Kyverno admitting a Pod from a signed index.

## Design

1. **One build per architecture, each on a node of that architecture.** Buildpacks builds only for the node it runs on.
2. **Each build clones the source itself**, at the full commit SHA `fetch-source` checked out, into an `emptyDir`. The
   pipeline's source volume attaches to one node, and Tekton keeps every task that mounts it on that node, so a build
   that used it could not run elsewhere. Each build checks `uname -m` first and fails at once on the wrong node.
3. **An index task joins the two by digest**, not by tag, and pushes the short-SHA tag that is promoted today. It writes
   the index digest where the single build writes its digest now, so promotion does not change.
4. **Scan both, describe both, sign all.** Trivy reads one platform of an index unless told otherwise, so it runs once
   per image in the index, and either can stop the pipeline. Each image gets its own SBOM attestation. Signing is recursive.
5. **Behind a `multi-arch` parameter, off by default.** Off keeps today's single build, for clusters with one
   architecture, where the other build would wait for a node until it timed out. It is also the way back.

**Placement needs a security change.** Tekton sets a task's node only through `taskRunSpecs` on the PipelineRun. The
admission policy `github-listener-pipelineruns` refuses those, because pod overrides could mount Secrets. It
allows one fixed value: the two build tasks, each with a node selector on `kubernetes.io/arch` and a toleration for
`fawkes.io/arch`. Service accounts, volumes and every other override stay refused.

That toleration covers the arm64 pool now and the amd64 build pool after step 7, so the pipeline does not change again
when the pools swap.

## Steps

Each PR is one step, under 400 lines, and edits this file's row.

| # | Step | Gate |
|---|------|------|
| 1 | Let `buildpacks-build` clone its own source, and add an `image-index` Task. The pipeline does not use either yet; its builds still read the source workspace. | Failing tests first (`tests/unit/test_multi_arch_build_tasks.py`); a hand-started run on AKS on 2026-12-27 published a two-platform index under a test tag, and the image answered its health check on both architectures (`k3s-lan`'s arm64 host was out of disk). Added 2026-12-31: `image-index` waits and retries its registry calls (5, 10, 20 s), after GHCR answered `MANIFEST_UNKNOWN` for an image pushed seconds before |
| 2 | Make scan, SBOM and signing handle an index as well as a single image. Read the index again when the registry is not ready, and limit a build's memory. | Failing tests first (`tests/unit/test_pipeline_handles_an_index.py`); after the merge, a single-image run still passes for one language |
| 3a | The narrow exception to the admission policy: one fixed placement for the two builds, and `multi-arch=true`. | **Human security review**; `tests/unit/test_listener_policy_placement.py` pins the rule; on a real API server the placement is allowed and every other override is refused |
| 3b | Add the `multi-arch` parameter and both builds to the pipeline, off by default. | Failing tests first; a hand-started Node.js run publishes both platforms on AKS |
| 3c | Turn it on for Node.js: the parameter and the placement in its trigger template. Needs 3a and 3b merged. A cluster that runs this trigger needs a node of each architecture. | `tests/unit/test_eventlistener_languages.py`; a server-side dry run on AKS admits the run; after the merge, a push to the Node.js repo publishes both platforms on AKS |
| 4 | Turn it on for Python and Java. Merge after 3c has published both platforms. | `tests/unit/test_eventlistener_languages.py`; a server-side dry run on AKS admits both runs; after the merge, `golden-path-verification` green for all three languages |
| 5 | Turn it on for scaffolded services: their two trigger templates. The skeleton pipelines under `templates/` are not changed, because no trigger starts them (owner decision, 2026-12-28). Merge after 4. | `tests/unit/test_eventlistener_languages.py`; a server-side dry run on AKS admits both runs; after the merge, a push to one scaffolded service publishes both platforms |
| 5b | Make it a per-cluster setting: `cluster.architectures` in `fawkes.config.yaml`, rendered into the trigger templates. One architecture means a single build. | `tests/unit/test_render_config.py`; this deployment renders the committed files byte for byte |
| 6 | Remove the amd64 pins from the three GitOps repos and the template GitOps skeletons. The skeletons go first, in their own PR (owner decision, 2026-12-28): a new service's first image comes from the step 5 triggers, so it is two-platform from the start. All three languages carried the pin, not only Python. | Skeletons: `tests/unit/test_gitops_skeletons_not_pinned_to_arch.py`, red first; step 5 has published both platforms for one scaffolded push. GitOps repos: staging **and production** both run a two-platform tag; one service runs on both architectures |

**Do not remove a pin before production has a two-platform tag.** Production pins its own image tag in `overlays/prod`
and shares the node selector in `base/`. On 2026-12-27 all three production tags were older, amd64-only images. Without
the pin, one could land on `k3s-lan`'s arm64 node, or on an arm64 node after step 7, and fail to start.

## Risks

- **The policy exception is too wide.** `create pipelineruns` is enough to reach Secrets in `fawkes`, so step 3 tests
  that a service account, a volume, another task name and another label are each refused.
- **Slower or stuck runs.** Two builds run side by side, so a run should take about as long as now when both nodes
  have room. After step 7 the amd64 pool starts from zero, which adds the time a node takes to join.
- **One architecture fails.** Nothing is promoted unless both build and pass the scan.
- **Rollback past the switch.** An older tag is amd64 only. After step 6, restore the pin with the rollback.
- **More registry entries.** Each build adds two untagged images and their signatures.

## Verification Strategy

- Unit tests, red first, for each step: the Task contracts, the pipeline wiring with `multi-arch` on and off, and the
  policy's allowed and refused cases.
- Step 1: `crane manifest` on the test tag lists `linux/amd64` and `linux/arm64`, and the image runs on both of
  `k3s-lan`'s architectures.
- Step 3: `cosign verify` passes for the index and both images; Kyverno admits a staging Pod from the index and still
  refuses an unsigned one; the two build Pods ran on nodes of different architectures.
- Step 4: a `golden-path-verification` run, linked on #3506.
- Step 6: staging and production Pods are Ready, with at least one service on both architectures.
