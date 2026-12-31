"""CI builds a cluster from a tagged release, verifies it and destroys it, only inside fawkes-verify-rg (#2353, AC-BETA-03)."""

import os
import re
import subprocess
from pathlib import Path

import yaml

WORKFLOW = Path(__file__).resolve().parents[2] / ".github/workflows/verify-release-cluster.yml"


def load() -> dict:
    return yaml.safe_load(WORKFLOW.read_text())


def triggers() -> dict:
    wf = load()
    return wf.get("on") or wf[True]  # PyYAML reads the bare key `on` as True


def steps() -> list[dict]:
    (only,) = load()["jobs"].values()
    return only["steps"]


def text() -> str:
    return WORKFLOW.read_text()


def test_runs_only_on_demand_with_a_release_tag_input() -> None:
    on = triggers()
    assert set(on) == {"workflow_dispatch"}
    assert "release_tag" in on["workflow_dispatch"]["inputs"]


def test_builds_from_the_release_tag_not_main() -> None:
    assert "inputs.release_tag" in text()


def test_every_resource_group_is_the_verification_group() -> None:
    assert "VERIFY_RG" in text()
    assert "^fawkes-verify" in text(), "the name must be confined to fawkes-verify*"
    for line in text().splitlines():
        if "backend-config" in line or "TF_STATE_" in line or "module.resource_group" in line:
            continue  # the state store is the owner's, not the verification group
        if "resource-group" in line or "resource_group" in line or " -g " in line:
            assert "VERIFY_RG" in line, line


def test_destroy_runs_even_when_verification_fails() -> None:
    destroy = [s for s in steps() if "destroy" in str(s.get("name", "")).lower()]
    assert destroy, "no destroy step"
    assert all(str(s.get("if", "")).startswith("always()") for s in destroy)
    # Nothing to destroy when the login failed, so the destroy steps do not add their own errors.
    assert all("steps.login.outcome == 'success'" in s["if"] for s in destroy)


def test_job_is_bounded_and_logs_dora_timestamps() -> None:
    (only,) = load()["jobs"].values()
    assert "timeout-minutes" in only
    assert "job-start" in text() and "job-finish" in text()
    assert "github.sha" in text()


def test_only_runs_from_main_and_checks_the_tag_shape() -> None:
    (only,) = load()["jobs"].values()
    assert "refs/heads/main" in only["if"]
    assert "^v[0-9]+" in text()


def test_the_owners_resource_group_is_never_destroyed() -> None:
    body = text()
    assert body.index("state rm module.resource_group") < body.index("terraform destroy")
    assert "az group delete" not in body


def test_the_azurerm_pin_follows_the_tags_modules() -> None:
    """The copied example may lag the release it is copied from (v0.3.170); the run builds what the tag's modules need."""
    body = text()
    assert "modules/azure/network/main.tf" in body
    assert "hashicorp/azurerm" in body


def test_the_user_pool_size_is_an_input_defaulting_to_one_node() -> None:
    """spaincentral allows 10 vCPUs; 1 system + 3 user nodes of 4 vCPUs needs 16 (run 51052940985)."""
    inputs = triggers()["workflow_dispatch"]["inputs"]
    assert inputs["user_pool_nodes"]["default"] == "1"
    assert "inputs.user_pool_nodes" in text()
    assert "min_count" in text() and "max_count" in text()


def test_the_user_pool_size_must_be_a_small_number() -> None:
    assert "^[1-9]$" in text()


def test_azure_login_is_refreshed_before_the_destroy_steps() -> None:
    """Run 51058867665: the login assertion lasts 5 minutes and the access token an hour, so a destroy
    that starts 53 minutes in died on `AADSTS700024` after deleting the cluster."""
    names = [str(s.get("name", "")) for s in steps()]
    refresh = names.index("Refresh Azure credentials")
    assert refresh < names.index("Destroy Argo CD") < names.index("Destroy the cluster")
    step = steps()[refresh]
    assert step["uses"].startswith("azure/login@")
    assert "steps.login.outcome == 'success'" in step["if"]


def test_name_and_region_are_inputs_with_the_current_values_as_defaults() -> None:
    """spaincentral's vCPU quota is 10 and Azure will not raise it through the API; westeurope has room (#2353)."""
    inputs = triggers()["workflow_dispatch"]["inputs"]
    assert inputs["name"]["default"] == "fawkes-verify"
    assert inputs["location"]["default"] == "spaincentral"
    assert "VERIFY_LOCATION" not in load()["env"], "the region comes from the input now"


def test_each_name_has_its_own_state_and_the_default_keeps_the_old_keys() -> None:
    body = text()
    assert "STATE_AKS_KEY" in body and "STATE_ARGOCD_KEY" in body
    assert "key=verify-release-aks.tfstate" not in body
    # The default name gets an empty suffix, so it keeps verify-release-aks.tfstate and the state earlier runs left.
    assert 'if [ "$NAME_INPUT" != "fawkes-verify" ]' in body
    assert "verify-release-aks${suffix}.tfstate" in body


def step(name_part: str) -> dict:
    (found,) = [s for s in steps() if name_part in str(s.get("name", ""))]
    return found


def test_destroy_only_is_a_mode_defaulting_to_verify() -> None:
    mode = triggers()["workflow_dispatch"]["inputs"]["mode"]
    assert mode["type"] == "choice"
    assert mode["options"] == ["verify", "destroy-only"]
    assert mode["default"] == "verify"


def test_destroy_only_skips_everything_that_builds_or_verifies() -> None:
    for part in ("Build the cluster", "Install Argo CD", "Point Argo CD", "Verify every application"):
        assert "inputs.mode != 'destroy-only'" in str(step(part).get("if", "")), part


def test_destroy_only_still_destroys() -> None:
    for part in ("Destroy Argo CD", "Destroy the cluster"):
        assert "inputs.mode" not in str(step(part)["if"]), f"{part} must run in both modes"


def test_a_stale_state_lease_is_cleared_only_in_destroy_only_mode_before_the_destroy() -> None:
    names = [str(s.get("name", "")) for s in steps()]
    clear = step("Clear a stale state lease")
    assert clear["if"].startswith("inputs.mode == 'destroy-only'"), "a normal run must never break a lease"
    assert names.index(clear["name"]) < names.index("Destroy Argo CD")
    run = clear["run"]
    assert "lease break" in run and "STATE_AKS_KEY" in run and "STATE_ARGOCD_KEY" in run
    assert "fawkes-verify" not in run.replace("VERIFY", ""), "keys come from the checked inputs"


def test_the_destroy_steps_use_oidc_without_the_az_cli() -> None:
    # Without a client, tenant and subscription id the providers fall back to the az CLI,
    # whose 5-minute login assertion expires during a long destroy (run 51082349382, AADSTS700024).
    for part in ("Destroy Argo CD", "Destroy the cluster"):
        env = step(part)["env"]
        for key in ("ARM_CLIENT_ID", "ARM_TENANT_ID", "ARM_SUBSCRIPTION_ID"):
            assert key in env, f"{part} lacks {key}"
            assert "secrets." in env[key]


def test_the_cluster_destroy_does_not_drain_node_pools_one_by_one() -> None:
    # Deleting a pool drains it and honours PodDisruptionBudgets: run 51108982722 stuck 30 minutes on
    # kyverno's and failed. The pools go with the cluster, so they leave state before the destroy.
    run = step("Destroy the cluster")["run"]
    assert "module.aks.module.nodepools" in run
    assert run.index("module.aks.module.nodepools") < run.index("terraform destroy")
    assert "state rm" in run[: run.index("terraform destroy")]


def test_a_failed_health_check_prints_why_each_app_is_unhealthy_before_the_destroy() -> None:
    names = [str(s.get("name", "")) for s in steps()]
    diag = step("Explain the unhealthy applications")
    assert names.index("Verify every application is Synced and Healthy") < names.index(diag["name"])
    assert names.index(diag["name"]) < names.index("Refresh Azure credentials"), "the cluster is destroyed after"
    # Only after the check itself fails; never in destroy-only mode, which has no cluster to read.
    assert diag["if"].startswith("failure()") and "steps.verify.outcome == 'failure'" in diag["if"]
    assert step("Verify every application")["id"] == "verify"
    assert diag["timeout-minutes"] <= 10, "diagnostics must not eat the destroy's time"


def test_the_diagnostics_cover_apps_pods_events_and_storage() -> None:
    run = step("Explain the unhealthy applications")["run"]
    for needle in (
        "get applications",
        "operationState",
        "get events",
        "describe pod",
        "logs",
        "get pvc",
        "externalsecret",
    ):
        assert needle in run, f"missing {needle}"
    assert "${{" not in run, "values reach run: through env:, not interpolation"
    assert "KUBECONFIG" in text()


# The owner's answer to #3418 question 1 (option 1): the infra_from_releases journey runs on the cluster this
# workflow built, after the Synced and Healthy check and before the destroy. Its tests come from the workflow's own
# commit, because an older release tag predates them.
def test_the_release_journey_runs_on_the_built_cluster_before_the_destroy() -> None:
    names = [str(s.get("name", "")) for s in steps()]
    journey = step("Run the infra_from_releases journey")
    assert names.index("Verify every application is Synced and Healthy") < names.index(journey["name"])
    assert names.index(journey["name"]) < names.index("Refresh Azure credentials")
    assert "inputs.mode != 'destroy-only'" in journey["if"]
    assert journey["env"]["FAWKES_RELEASE_TAG"] == "${{ inputs.release_tag }}"
    assert "member_journeys/test_infra_from_releases.py" in journey["run"]
    assert "${{" not in journey["run"], "values reach run: through env:, not interpolation"
    assert journey["timeout-minutes"] <= 15, "the journey must not eat the destroy's time"


def test_the_journey_tests_come_from_the_workflows_commit_with_pinned_tools() -> None:
    checkout = step("Check out the member journeys")
    assert checkout["uses"].startswith("actions/checkout@")
    assert checkout["with"]["ref"] == "${{ github.sha }}"
    assert checkout["with"]["path"] == "journeys"
    assert checkout["with"]["persist-credentials"] is False
    assert "inputs.mode != 'destroy-only'" in checkout["if"]
    installs = [w for w in step("Run the infra_from_releases journey")["run"].split() if "==" in w]
    assert {w.split("==")[0] for w in installs} >= {"pytest", "pytest-bdd"}


# G8 (#3673), owner's answer on #1805: option (a). The workflow runs the secret bootstrap with generated values and
# names the apps that need a person's tokens as expected-unhealthy (run 51131814108 had neither).
ROOT = WORKFLOW.parents[2]
NEEDS_HUMAN_TOKENS = {"backstage", "dora-metrics", "openbao-secrets"}


def test_the_secret_bootstrap_runs_around_the_argo_cd_bootstrap() -> None:
    names = [str(s.get("name", "")) for s in steps()]
    unseal = step("Create OpenBao's unseal key")
    store = step("Store the platform's secrets")
    assert names.index("Install Argo CD from the release") < names.index(unseal["name"])
    assert names.index(unseal["name"]) < names.index("Point Argo CD at the release"), "OpenBao needs it to start"
    assert names.index("Point Argo CD at the release") < names.index(store["name"]), "Argo CD creates OpenBao"
    assert names.index(store["name"]) < names.index("Verify every application is Synced and Healthy")
    assert "scripts/bootstrap-secrets.sh" in unseal["run"]
    assert "scripts/store-secrets.sh" in store["run"]
    for found in (unseal, store):
        assert "inputs.mode != 'destroy-only'" in found["if"]
        assert found["timeout-minutes"] <= 25, "it must not eat the destroy's time"
    assert "steps.secrets.outcome == 'failure'" in step("Explain the unhealthy applications")["if"]


def test_only_the_apps_that_need_a_persons_token_are_expected_unhealthy() -> None:
    assert set(load()["env"]["EXPECTED_UNHEALTHY_APPS"].split()) == NEEDS_HUMAN_TOKENS


def test_the_expected_secrets_are_exactly_those_no_script_generates() -> None:
    """A tolerated app must not hide a generated secret that failed, so ExternalSecrets are listed one by one."""
    store = (ROOT / "scripts/store-secrets.sh").read_text()
    generated = {f"{ns}/{name}" for ns, name in (ln.split()[1:3] for ln in store.splitlines() if ln[:6] == "store ")}
    human = set()
    for path in ("externalsecrets.yaml", "openbao-backup.yaml"):
        for doc in yaml.safe_load_all((ROOT / "platform/apps/openbao-secrets" / path).read_text()):
            if not doc or doc.get("kind") != "ExternalSecret":
                continue
            spec = doc["spec"]
            keys = {d["extract"]["key"] for d in spec.get("dataFrom", [])}
            keys |= {d["remoteRef"]["key"] for d in spec.get("data", [])}
            if not keys <= generated:
                human.add(f"{doc['metadata']['namespace']}/{doc['metadata']['name']}")
    assert set(load()["env"]["EXPECTED_MISSING_SECRETS"].split()) == human


def run_step(name_part: str, tmp_path: Path, kubectl: str, **env: str) -> subprocess.CompletedProcess[str]:
    """Run a step's script as written, against a stand-in kubectl."""
    stub = tmp_path / "bin" / "kubectl"
    stub.parent.mkdir(exist_ok=True)
    stub.write_text(f"#!/usr/bin/env bash\n{kubectl}\n")
    stub.chmod(0o755)
    env = {**load()["env"], "PATH": f"{stub.parent}:{os.environ['PATH']}", "RUNNER_TEMP": str(tmp_path), **env}
    return subprocess.run(
        ["bash", "-c", step(name_part)["run"]],
        check=False,
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )


def verify(tmp_path: Path, apps: str, secrets: str) -> subprocess.CompletedProcess[str]:
    kubectl = f"""case "$*" in
  *jsonpath*externalsecret* | *externalsecret*jsonpath*) printf '%b' '{secrets}' ;;
  *jsonpath*) printf '%b' '{apps}' ;;
  *) printf '%b' '{apps}' ;;
esac"""
    return run_step("Verify every application", tmp_path, kubectl, RELEASE_TAG="v0.4.5", APPS_TIMEOUT_MINUTES="0")


def test_verify_passes_when_only_the_expected_apps_and_secrets_are_not_ready(tmp_path: Path) -> None:
    result = verify(
        tmp_path,
        "grafana Synced Healthy\\nbackstage Synced Degraded\\n",
        "fawkes/unleash-secret True\\nfawkes/dora-metrics-github-token False\\n",
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "backstage" in result.stdout.split("verified:")[1], "name what was tolerated"


def test_verify_fails_on_any_other_unhealthy_app(tmp_path: Path) -> None:
    result = verify(tmp_path, "grafana Synced Degraded\\n", "fawkes/unleash-secret True\\n")
    assert result.returncode == 1
    assert "grafana" in result.stdout.split("::error::")[1]


def test_verify_fails_on_a_generated_secret_that_did_not_sync(tmp_path: Path) -> None:
    result = verify(tmp_path, "backstage Synced Degraded\\n", "fawkes/db-backstage-credentials False\\n")
    assert result.returncode == 1
    assert "fawkes/db-backstage-credentials" in result.stdout


def test_verify_fails_when_the_secrets_cannot_be_read(tmp_path: Path) -> None:
    kubectl = """case "$*" in
  *externalsecret*) exit 1 ;;
  *) printf 'grafana Synced Healthy\\n' ;;
esac"""
    result = run_step("Verify every application", tmp_path, kubectl, RELEASE_TAG="v0.4.5", APPS_TIMEOUT_MINUTES="0")
    assert result.returncode == 1


def test_everything_the_bootstrap_reads_from_fawkes_is_pinned_to_the_tag(tmp_path: Path) -> None:
    """The journey after the check refuses an app on HEAD, and fawkes-networking was one."""
    result = run_step("Point Argo CD at the release", tmp_path, "exit 0", RELEASE_TAG="v0.4.5")
    assert result.returncode == 0, result.stdout + result.stderr
    applied = yaml.safe_load((tmp_path / "bootstrap/kustomization.yaml").read_text())["resources"]
    for manifest in (tmp_path / "bootstrap" / name for name in applied):
        unpinned = [ln for ln in manifest.read_text().splitlines() if re.match(r"[\s-]*\w*[rR]evision: HEAD", ln)]
        assert not unpinned, f"{manifest.name}: {unpinned}"
