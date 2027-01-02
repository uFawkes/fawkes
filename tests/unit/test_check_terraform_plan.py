"""scripts/check-terraform-plan.sh stops a plan that would lose the cluster, a node pool, a vault or backups (#4036)."""

import json
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "check-terraform-plan.sh"
CLUSTER = "Microsoft.ContainerService/managedClusters@2026-09-02-preview"
POOL = "Microsoft.ContainerService/managedClusters/agentPools@2026-09-02-preview"


def _change(address: str, kind: str, actions: list[str], azapi: str = "") -> dict:
    value = {"type": azapi, "password": "do-not-print"}
    change: dict[str, object] = {"actions": actions, "before": value, "after": value}
    if actions == ["create"]:
        change["before"] = None
    if actions == ["delete"]:
        change["after"] = None
    return {"address": address, "type": kind, "change": change}


def _run(*changes: dict, **env: str) -> subprocess.CompletedProcess[str]:
    plan = json.dumps({"format_version": "1.2", "resource_changes": list(changes)})
    path = {"PATH": "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin"}
    return subprocess.run(
        ["bash", str(SCRIPT), "infra/azure"], input=plan, env=path | env, capture_output=True, text=True, check=False
    )


@pytest.mark.parametrize("actions", [["delete"], ["delete", "create"], ["create", "delete"]])
@pytest.mark.parametrize(
    ("address", "kind", "azapi"),
    [
        ("module.aks.azapi_resource.this", "azapi_resource", CLUSTER),
        ('module.aks.module.nodepools["userv6"].azapi_resource.this[0]', "azapi_resource", POOL),
        ("module.backup.azurerm_key_vault.unseal_keys", "azurerm_key_vault", ""),
        ("module.backup.azurerm_recovery_services_vault.aks_backup", "azurerm_recovery_services_vault", ""),
        ("module.backup.azurerm_storage_account.platform_backups", "azurerm_storage_account", ""),
        ("module.resource_group.azurerm_resource_group.main", "azurerm_resource_group", ""),
    ],
    ids=["cluster", "node-pool", "key-vault", "backup-vault", "backups", "resource-group"],
)
def test_losing_a_protected_resource_fails(address: str, kind: str, azapi: str, actions: list[str]) -> None:
    done = _run(_change(address, kind, actions, azapi))
    assert done.returncode == 1
    assert address in done.stdout
    assert "do-not-print" not in done.stdout + done.stderr


def test_an_update_and_an_unprotected_replacement_pass() -> None:
    done = _run(
        _change("module.aks.azapi_resource.this", "azapi_resource", ["update"], CLUSTER),
        _change("azurerm_role_assignment.aks_cluster_admin", "azurerm_role_assignment", ["create", "delete"]),
    )
    assert done.returncode == 0, done.stdout + done.stderr


def test_a_deletion_named_by_the_owner_passes_and_others_still_fail() -> None:
    vault = _change("module.a.azurerm_key_vault.x", "azurerm_key_vault", ["delete"])
    other = _change("module.a.azurerm_key_vault.xy", "azurerm_key_vault", ["delete"])
    assert _run(vault, TF_ALLOW_DELETE="module.a.azurerm_key_vault.x").returncode == 0
    done = _run(vault, other, TF_ALLOW_DELETE="module.a.azurerm_key_vault.x")
    assert done.returncode == 1
    assert "module.a.azurerm_key_vault.xy" in done.stdout


def test_creating_a_cluster_fails_unless_it_is_a_first_install() -> None:
    """A wrong state key plans a second cluster (#3306)."""
    create = _change("module.aks.azapi_resource.this", "azapi_resource", ["create"], CLUSTER)
    assert _run(create).returncode == 1
    assert _run(create, AKS_ALLOW_ADD="true").returncode == 0


@pytest.mark.parametrize("text", ["", "not json", "{}"])
def test_a_plan_that_cannot_be_read_fails(text: str) -> None:
    path = {"PATH": "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin"}
    done = subprocess.run(["bash", str(SCRIPT), "r"], input=text, env=path, capture_output=True, text=True, check=False)
    assert done.returncode == 1
    assert "::error::" in done.stdout
