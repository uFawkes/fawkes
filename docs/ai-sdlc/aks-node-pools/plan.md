# Plan: AKS node pool sizes and a Spot pool

Traces to the Beta cluster work (paruff/fawkes#2353). The dev cluster is
rebuilt, so the new sizes take effect at the next rebuild; nothing is migrated.

Needs first: the quota in [`infra/azure/README.md`](../../../infra/azure/README.md#quota-these-sizes-need),
and the same values in the local `terraform.tfvars`, which overrides the defaults.

## Verification Strategy

- `terraform test` in `infra/azure` (`tests/node_pools.tftest.hcl`): sizes, the
  opt-in Spot pool, its taint and label, and subnet room for every node.
- `terraform plan` on empty state with the example values: three pools as intended.
- After a rebuild on AKS: every node is `Ready` and allows 50 pods; a pod with
  the Spot toleration and node selector brings a Spot node up from zero, and the
  node is removed after the pod goes.

## Turning the Spot pool on for fawkes-dev-aks (#3507, step 2)

`fawkes-dev.auto.tfvars` asks for at most one `Standard_D2ps_v6` Spot node, scaled from zero.

- **2 vCPUs**, because the Spot limit in westeurope is 3. Once it is raised to 12, use `Standard_D4ps_v6` and up to 3
  nodes. AKS cannot resize a pool, so that change replaces this one.
- **arm64**, to match where the regular pools are going (#3506). Only workloads with arm64 images may tolerate the Spot
  taint. Golden-path builds do not tolerate it, so they stay on the amd64 nodes.
- **No workload moves yet.** Choosing which may be evicted is step 3 of #3507. OpenBao, the databases, Prometheus and
  anything else with a volume stay on regular nodes.

Verification: `terraform test` was red without the values and is green with them; `terraform plan` shows only the pool
added. After the apply, a pod that selects Spot brings the node up from zero, the collector is Ready on it and its logs
are in Loki (which also closes #2511), and the node goes away after the pod does.
