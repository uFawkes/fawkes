"""The places in this repo that define the developer and approver roles agree (#4040).

Read-only: this checks the copies, it changes no RBAC. The copies are Argo CD's policy.csv on AKS and on the LAN
cluster, Argo CD's Dex (GitHub teams and static test users), Grafana's role_attribute_path, Backstage's
catalog/org.yaml and the test-user roles in scripts/store-secrets.sh. CODEOWNERS on overlays/prod/ lives in each
GitOps repo, so it is not read here.

Accepted differences:
- The LAN cluster has no GitHub connector in Dex, so its policy.csv maps only the test users, not the uFawkes teams.
- fawkes-test-outsider is a Dex user with no role anywhere: Argo CD, Grafana and Backstage must refuse it.
- Grafana has no approver or developer role of its own: approvers get Editor, developers get Viewer.
"""

import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
AKS = ROOT / "infra/azure-argocd/values-aks.yaml"
LAN = ROOT / "infra/terraform/argocd/values-lan.yaml"
GRAFANA = ROOT / "platform/apps/prometheus/prometheus-application.yaml"
ORG = ROOT / "catalog/org.yaml"
STORE_SECRETS = ROOT / "scripts/store-secrets.sh"

ROLES = {"developer", "approver"}
TEAMS = {"developer": "uFawkes:developers", "approver": "uFawkes:approvers"}
TEST_USERS = {"developer": "fawkes-test-developer@fawkes.test", "approver": "fawkes-test-approver@fawkes.test"}
OUTSIDER = "fawkes-test-outsider@fawkes.test"
GRAFANA_ROLE = {"approver": "Editor", "developer": "Viewer"}


def argocd_configs(path: Path) -> dict:
    """The `configs` block of the Argo CD chart values, wherever the file nests it."""
    doc = yaml.safe_load(path.read_text())
    stack = [doc]
    while stack:
        node = stack.pop()
        if isinstance(node, dict):
            if "rbac" in node and "cm" in node:
                return node
            stack.extend(node.values())
        elif isinstance(node, list):
            stack.extend(node)
    raise AssertionError(f"no Argo CD configs block in {path}")


def group_bindings(path: Path) -> dict[str, str]:
    """subject -> role for every `g,` line of policy.csv that names a subject (not a role-to-role line)."""
    csv = argocd_configs(path)["rbac"]["policy.csv"]
    bindings = {}
    for line in csv.splitlines():
        parts = [p.strip() for p in line.split(",")]
        if parts[0] == "g" and not parts[1].startswith("role:"):
            bindings[parts[1]] = parts[2].removeprefix("role:")
    return bindings


def dex(path: Path) -> dict:
    return yaml.safe_load(argocd_configs(path)["cm"]["dex.config"])


def test_policy_roles_are_developer_and_approver() -> None:
    for path in (AKS, LAN):
        assert set(group_bindings(path).values()) == ROLES, path


def test_aks_maps_the_teams_and_the_test_users() -> None:
    expected = {TEAMS[r]: r for r in ROLES} | {TEST_USERS[r]: r for r in ROLES}
    assert group_bindings(AKS) == expected


def test_lan_maps_only_the_test_users_because_it_has_no_github_sign_in() -> None:
    assert group_bindings(LAN) == {TEST_USERS[r]: r for r in ROLES}
    assert not any(c["type"] == "github" for c in dex(LAN).get("connectors", []))


def test_aks_dex_admits_exactly_the_mapped_teams() -> None:
    (github,) = [c for c in dex(AKS)["connectors"] if c["type"] == "github"]
    (org,) = github["config"]["orgs"]
    teams = {f"{org['name']}:{t}" for t in org["teams"]}
    assert teams == set(TEAMS.values())


def test_dex_test_users_are_the_two_roles_and_the_outsider() -> None:
    for path in (AKS, LAN):
        emails = {u["email"] for u in dex(path)["staticPasswords"]}
        assert emails == set(TEST_USERS.values()) | {OUTSIDER}, path


def test_store_secrets_makes_a_password_for_each_dex_test_user() -> None:
    (loop,) = re.findall(r"for role in ([a-z ]+); do", STORE_SECRETS.read_text())
    assert set(loop.split()) == ROLES | {"outsider"}


def test_grafana_gives_each_team_and_test_user_its_role() -> None:
    (path,) = re.findall(r'role_attribute_path: "(.*)"', GRAFANA.read_text())
    clauses = dict(re.findall(r"(contains\(groups\[\*\] \|\| '', '[^']+'\)|email == '[^']+') && '(\w+)'", path))
    expected = {}
    for role in ROLES:
        expected[f"contains(groups[*] || '', '{TEAMS[role]}')"] = GRAFANA_ROLE[role]
        expected[f"email == '{TEST_USERS[role]}'"] = GRAFANA_ROLE[role]
    assert clauses == expected
    assert OUTSIDER not in path


def test_backstage_groups_and_test_users_match() -> None:
    entities = [d for d in yaml.safe_load_all(ORG.read_text()) if d]
    groups = {e["metadata"]["name"] for e in entities if e["kind"] == "Group"}
    assert {TEAMS[r].split(":")[1] for r in ROLES} <= groups
    users = {e["metadata"]["name"]: set(e["spec"]["memberOf"]) for e in entities if e["kind"] == "User"}
    for role in ROLES:
        assert users[TEST_USERS[role].split("@")[0]] == {TEAMS[role].split(":")[1]}
    assert OUTSIDER.split("@")[0] not in users
