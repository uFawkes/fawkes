# Plan: one table of Terraform roots, and CI applies the Azure cluster

**Issue:** #4036 | **Milestone:** 0.6 Install from releases (AC-BETA-03) | **Source:** implicit state
machines audit of 2026-12-31, finding 1 | **Checked against:** `main` at `1d74e4663`; no cluster was reached

## Objective

One file says where each Terraform root keeps its state, whether CI plans it and who applies it, and
a test fails when the repo disagrees. `infra/azure`, which makes the cluster, is then applied by CI.

## What is true today

| Root | State key | CI plans it | Applied by |
| --- | --- | --- | --- |
| `infra/azure` | `azure/terraform.tfstate` | pull requests only | a person |
| `infra/azure-argocd` | `azure/infra-azure-argocd.tfstate` | on `main`, self-hosted runner | CI, self-hosted |
| `infra/aws` | not configured (KL-01) | no: `TF_STATE_BUCKET` is unset | nobody |
| `infra/aws/bootstrap` | local, no backend | no, and nothing says so | a person, once |
| `infra/terraform/argocd` | local, one workspace per cluster | no | `ignite.sh` |

- These facts are `if` branches in `terraform-plan.yml`, `terraform-apply.yml` and
  `scripts/lib/terraform.sh`. `test_the_root_lists_match_the_repository` guards part of the first.
- **CI would write AWS state to the wrong key.** The repo variable `TF_STATE_KEY_PREFIX` is `azure`,
  so CI builds `azure/infra-aws.tfstate`; `infra/aws/backend.hcl.example` says `aws/terraform.tfstate`.
  The same kind of mismatch made CI plan a second Azure cluster in #3306.
- **The hosted apply job cannot find its plan file.** It enters `infra/<root>` and opens
  `../tfplans/<root>.tfplan`, one level short. Only AWS uses that job today, so it has never run.
- **`infra/azure` takes two things from whoever runs it.** The caller's public IP
  (`data.http.my_ip`) is allowed on the API server, Key Vault and backup storage. The caller's identity
  (`azurerm_client_config`) becomes cluster admin. A CI apply would hand both to the runner.
- `local_file.kubeconfig` is missing from every fresh checkout, so a CI plan is never empty.

## Decisions

| ID | Question | Answer | Who |
| --- | --- | --- | --- |
| D1 | Who applies `infra/azure`? | CI, with the admin group and allowed IPs passed as inputs | Owner, 2026-12-31 |
| D2 | Where does the table live? | `infra/roots.json`: bash (`jq`), the workflows and Python can all read it | Proposed |
| D3 | Do the workflows read it? | Not in batch 1, which only tests them against it. They read it in batch 2 | Proposed |
| D4 | Are the inputs required? | Yes, with no fallback to the caller. `ignite.sh` fills them in when they are unset, so a new cluster still needs no extra step | Proposed |
| D5 | Where are the dev values kept? | GitHub secrets, and `sensitive` variables: the repo and its logs are public | Proposed |
| D6 | Which runner? | GitHub-hosted, in the existing `terraform-apply` job and its approval. `infra/azure` calls only Azure's management API, and pull requests already plan it there. If batch 5 shows otherwise, use the self-hosted runner | Proposed |
| D7 | How does the plan file reach the apply job? | Through a private container in the state storage account, not a workflow artifact, because a plan file holds state values | Proposed |

Merging this plan accepts D2 to D7.

## Batches

One PR each, tests first.

| # | Change | Files | Needs |
| --- | --- | --- | --- |
| 1 | `infra/roots.json` with the five roots above. Each row: path, backend, state key, who plans, who applies, reason. Tests compare it with the directories, the backends and both workflows | `infra/roots.json`, `tests/unit/test_terraform_roots.py` (runs the workflow steps with `terraform` stubbed), KL-01 | — |
| 2 | Root selection and state keys in both workflows come from the table. The AWS key and the plan-file path are fixed here, which turns two expected failures in batch 1's tests into passes. A `watches` field lists other paths that feed a root | `terraform-plan.yml`, `terraform-apply.yml`, `infra/roots.json`, the three Terraform workflow test files | 1; owner's yes for workflow edits |
| 3 | `infra/azure` takes `allowed_ips` and `cluster_admin_group_id`. The IP lookup and caller identity go. The kubeconfig file becomes optional. `ignite.sh` fills in unset inputs | `infra/azure/main.tf`, `variables.tf`, `tests/`, `scripts/lib/providers/azure.sh`, its bats test, and both workflows, which pass the two secrets to the plan step | The secrets from 4; owner's yes for the workflow edits (given 2027-01-01) |
| 4 | Owner setup, below | none | — |
| 5 | CI plans and applies `infra/azure` on `main`. The table row changes. `scripts/check-terraform-plan.sh` fails a plan that deletes or replaces the cluster, a node pool, a vault, backup storage or their resource group, or creates a second cluster, before approval. Plan files go through the state account (D7). The plan job drops setup-terraform's wrapper, which hid exit code 2, so no change ever reached the apply job | both workflows, `infra/roots.json`, the guard, tests | 2, 3; owner's yes (given 2027-01-02). The role from 4 is needed for batch 6 |
| 6 | Two PRs. 6a says in the README that CI applies this root; merging it starts the first CI apply on `fawkes-dev-aks`. 6b, after that apply, updates KL-01, KL-04 and #3087 and removes the unused `http` provider from `versions.tf` and the lock file (live state refers to it until then) | `infra/azure/README.md`, then docs and `infra/azure/versions.tf` | 5; the role from 4; owner approves the run |

**Batch 3 must not lock anyone out.** The admin role assignment is replaced when its principal changes,
so it uses `create_before_destroy`, and the owner confirms group membership before the first apply.
Until batch 6 a hand apply still works: the caller passes the same two values.

### Owner setup (batch 4)

1. Create an Entra group for cluster admins, or name one, and add yourself.
2. Add repo secrets `AKS_ADMIN_GROUP_ID` (its object ID) and `AKS_ALLOWED_IPS` (a JSON list of
   addresses, starting with the LAN's).
3. Check that the CI identity can create role assignments and write to the resource group. Its current
   roles were not checked.

## Acceptance criteria

1. Adding a root directory, removing a backend or changing a state key without editing the table fails
   a unit test.
2. Neither workflow names a root path or a state key for the hosted jobs outside the table.
3. `terraform test` in `infra/azure`: the same inputs give the same plan whoever runs it, and a missing
   input fails with its variable's name.
4. A fixture plan that replaces the cluster fails the guard; one that changes a tag passes.
5. A push to `main` that changes `infra/azure` waits for approval, applies, and the next plan shows no
   changes.
6. After that apply, a member of the admin group can reach the cluster from an allowed address.

## Verification Strategy

| Criterion | How |
| --- | --- |
| 1, 2, 4 | `pytest tests/unit/test_terraform_roots.py tests/unit/test_terraform_apply_*.py`, each test seen to fail first |
| 3 | `terraform test` with mock providers; bats for the values `ignite.sh` fills in |
| Batch 3 is safe | A plan against the live state with today's values: only the admin assignment and the kubeconfig file change. Nothing is applied |
| 5 | Links to the apply run and to the empty plan after it, on #4036 |
| 6 | `kubectl auth can-i '*' '*'` by the owner, pasted on #4036 |

## Risks

| Risk | Handling |
| --- | --- |
| The LAN address changes and the cluster refuses it | Update the secret and approve an apply. It uses Azure's API, which the allowed list does not cover |
| A wrong state key plans a second cluster (#3306) | Keys come only from the table, and batch 5's guard also fails a plan that creates a cluster unless it is a first install |
| Someone applies by hand after batch 6 with other values | The next CI plan shows the difference. The README says CI applies this root |

## Not in this plan

- Building a cluster from tagged releases for an adopter (#2353). It uses batch 3's inputs.
- Configuring AWS state (#1569) and `ignite.sh --provider aws` (#2413).
- One table of cloud providers (#4039).
