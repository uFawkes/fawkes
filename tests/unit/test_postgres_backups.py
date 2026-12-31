"""The shared Postgres cluster backs up through the Barman Cloud Plugin (#3486, task 2, last part).

WAL goes to ObjectStore db-shared-backups continuously, and a ScheduledBackup takes a base backup nightly. Each
cluster makes that ObjectStore itself (scripts/create-backup-store.sh). A cluster that names a store it does not have
gets no database at all (#3975), so both are in platform/apps/postgresql-backups, which a cluster chooses.
"""

import re
import subprocess
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
PG = ROOT / "platform" / "apps" / "postgresql"
BACKUPS = ROOT / "platform" / "apps" / "postgresql-backups"
PLUGIN = "barman-cloud.cloudnative-pg.io"
STORE = "db-shared-backups"


def docs(path: Path) -> list[dict]:
    return [d for d in yaml.safe_load_all(path.read_text()) if d]


def test_the_shared_cluster_archives_wal_to_its_store() -> None:
    cluster = next(d for d in rendered("platform/apps/postgresql-backups") if d["kind"] == "Cluster")
    assert cluster["spec"]["plugins"] == [
        {"name": PLUGIN, "isWALArchiver": True, "parameters": {"barmanObjectName": STORE}}
    ]
    assert "backup" not in cluster["spec"], "the built-in object-store backup is removed in CloudNativePG 1.32"


def test_a_base_backup_runs_nightly_through_the_plugin() -> None:
    (scheduled,) = docs(BACKUPS / "db-shared-dev-scheduledbackup.yaml")
    assert scheduled["apiVersion"] == "postgresql.cnpg.io/v1"
    assert scheduled["kind"] == "ScheduledBackup"
    spec = scheduled["spec"]
    assert spec["cluster"] == {"name": "db-shared-dev"}
    assert spec["method"] == "plugin"
    assert spec["pluginConfiguration"] == {"name": PLUGIN}
    seconds, minute, hour, *rest = spec["schedule"].split()
    assert len(rest) == 3 and rest == ["*", "*", "*"], "CloudNativePG schedules have six fields, seconds first"
    assert spec["backupOwnerReference"] == "self"


def test_the_scheduled_backup_is_synced_with_the_cluster() -> None:
    kustomization = yaml.safe_load((BACKUPS / "kustomization.yaml").read_text())
    assert "db-shared-dev-scheduledbackup.yaml" in kustomization["resources"]


def test_the_restore_check_and_the_store_script_name_the_same_store() -> None:
    assert f'default="{STORE}"' in (ROOT / "scripts" / "check-postgres-restore.py").read_text()


def rendered(folder: str) -> list[dict]:
    result = subprocess.run(["kubectl", "kustomize", str(ROOT / folder)], capture_output=True, text=True, check=False)
    assert result.returncode == 0, result.stderr
    return [d for d in yaml.safe_load_all(result.stdout) if d]


def test_the_backups_folder_renders_the_cluster_with_its_plugin_and_nightly_backup() -> None:
    by_kind = {d["kind"]: d for d in rendered("platform/apps/postgresql-backups")}
    assert [p["name"] for p in by_kind["Cluster"]["spec"]["plugins"]] == [PLUGIN]
    assert by_kind["Cluster"]["metadata"]["name"] == "db-shared-dev"
    assert by_kind["ScheduledBackup"]["spec"]["cluster"] == {"name": "db-shared-dev"}


def path_appset() -> dict:
    return yaml.safe_load((ROOT / "platform" / "bootstrap" / "path-based-applications.yaml").read_text())


def source_path(tmp_path: Path, name: str, path: str, backups: str) -> str:
    """The ApplicationSet's path template, run by Helm: both use Go templates, with the same if, and, eq."""
    template = path_appset()["spec"]["template"]["spec"]["source"]["path"]
    (tmp_path / "templates").mkdir(exist_ok=True)
    (tmp_path / "Chart.yaml").write_text("apiVersion: v2\nname: probe\nversion: 0.0.1\n")
    # Inside `with`, `.` is the generator's parameters, as it is for the ApplicationSet.
    body = "{{- with .Values.params }}\nout: " + template + "\n{{- end }}\n"
    (tmp_path / "templates" / "probe.yaml").write_text(body)
    params = {"metadata": {"name": name}, "spec": {"source": {"path": path}}, "postgresBackups": backups}
    (tmp_path / "params.yaml").write_text(yaml.safe_dump({"params": params}))
    result = subprocess.run(
        ["helm", "template", str(tmp_path), "-f", str(tmp_path / "params.yaml")],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    return yaml.safe_load(result.stdout)["out"]


def test_clusters_that_follow_git_keep_their_backups() -> None:
    (matrix,) = path_appset()["spec"]["generators"]
    (element,) = matrix["matrix"]["generators"][0]["list"]["elements"]
    assert element["postgresBackups"] == "true"


@pytest.mark.parametrize(
    ("name", "path", "backups", "expected"),
    [
        ("postgresql", "platform/apps/postgresql", "true", "platform/apps/postgresql-backups"),
        ("postgresql", "platform/apps/postgresql", "false", "platform/apps/postgresql"),
        ("tekton", "platform/apps/tekton", "true", "platform/apps/tekton"),
    ],
)
def test_the_switch_picks_the_folder_of_the_postgresql_app_only(
    tmp_path: Path, name: str, path: str, backups: str, expected: str
) -> None:
    assert source_path(tmp_path, name, path, backups) == expected


def test_a_cluster_without_a_backup_store_gets_a_database_that_needs_none() -> None:
    documents = rendered("platform/apps/postgresql")
    cluster = next(d for d in documents if d["kind"] == "Cluster")
    assert "plugins" not in cluster["spec"]
    assert "ScheduledBackup" not in {d["kind"] for d in documents}


def test_the_release_check_turns_backups_off_for_its_fresh_cluster() -> None:
    workflow = yaml.safe_load((ROOT / ".github" / "workflows" / "verify-release-cluster.yml").read_text())
    (script,) = [
        step["run"]
        for job in workflow["jobs"].values()
        for step in job["steps"]
        if step.get("name") == "Point Argo CD at the release"
    ]
    bootstrap = (ROOT / "platform" / "bootstrap" / "path-based-applications.yaml").read_text()
    # The script's sed edit of the switch, applied in Python: GNU and BSD sed disagree on -i.
    edit = r"""sed -i -E 's/(postgresBackups[^/]*)/([^/]*)/' "\$BOOT/path-based-applications\.yaml\""""
    for pattern, replacement in re.findall(edit, script):
        bootstrap = re.sub(pattern, replacement, bootstrap)
    (matrix,) = yaml.safe_load(bootstrap)["spec"]["generators"]
    (element,) = matrix["matrix"]["generators"][0]["list"]["elements"]
    assert element["postgresBackups"] == "false"


def test_the_adopter_install_turns_backups_off() -> None:
    runbook = (ROOT / "docs" / "runbooks" / "adopter-install-aks.md").read_text()
    blocks = [yaml.safe_load(b) for b in re.findall(r"```yaml\n(.*?)```", runbook, re.DOTALL) if "fawkesRevision" in b]
    assert any(element.get("postgresBackups") == "false" for block in blocks for element in block)
