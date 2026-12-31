"""One table of cloud providers, which the flags, the schema and infra/ agree with (#4039)."""

import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TABLE = ROOT / "scripts/lib/providers.tsv"
SCHEMA = ROOT / "schemas/fawkes-config.v1alpha1.schema.json"
COLUMNS = ["provider", "terraform_root", "cli", "cluster"]

# Accepted differences between the flags and the schema, each with its reason.
FLAGS_ONLY = {"local": "a laptop cluster that ignite.sh starts; a fawkes-config file never describes one"}
SCHEMA_ONLY = {"none": "an existing cluster that Fawkes does not provision, so ignite.sh has nothing to run for it"}


def rows() -> list[dict[str, str]]:
    lines = [line for line in TABLE.read_text().splitlines() if line.strip() and not line.startswith("#")]
    table = [dict(zip(COLUMNS, line.split("\t"), strict=True)) for line in lines]
    assert table, "the provider table is empty"
    return table


def names() -> set[str]:
    return {row["provider"] for row in rows()}


def schema_providers() -> set[str]:
    schema = json.loads(SCHEMA.read_text())
    return set(schema["properties"]["cloud"]["properties"]["provider"]["enum"])


def bash(script: str) -> subprocess.CompletedProcess[str]:
    lib = ROOT / "scripts/lib"
    return subprocess.run(
        ["bash", "-c", f"source {lib}/common.sh; source {lib}/flags.sh; {script}"],
        capture_output=True,
        text=True,
        check=False,
        env={
            "PATH": "/usr/bin:/bin",
            "PROVIDER": "",
            "ENV": "",
            "ONLY_CLUSTER": "0",
            "ONLY_APPS": "0",
            "SKIP_CLUSTER": "0",
        },
    )


def test_every_row_has_all_columns_and_no_repeats() -> None:
    table = rows()
    assert len(names()) == len(table)
    for row in table:
        assert all(row[c].strip() for c in COLUMNS), row


def test_every_terraform_root_exists() -> None:
    for row in rows():
        if row["terraform_root"] != "-":
            assert (ROOT / row["terraform_root"] / "main.tf").is_file(), row


def test_only_local_has_no_terraform_root_or_cli() -> None:
    assert {r["provider"] for r in rows() if r["terraform_root"] == "-"} == {"local"}
    assert {r["provider"] for r in rows() if r["cli"] == "-"} == {"local"}


def test_flags_accept_exactly_the_table() -> None:
    assert bash("provider_names").stdout.split() == [row["provider"] for row in rows()]
    for name in names():
        assert bash(f"parse_flags --provider {name} dev").returncode == 0, name
    assert bash("parse_flags --provider gcp dev").returncode != 0


def test_flags_and_schema_differ_only_for_stated_reasons() -> None:
    assert names() - schema_providers() == set(FLAGS_ONLY)
    assert schema_providers() - names() == set(SCHEMA_ONLY)


def test_prereqs_names_each_providers_cli() -> None:
    prereqs = (ROOT / "scripts/lib/prereqs.sh").read_text()
    for row in rows():
        if row["cli"] != "-":
            assert f"{row['provider']}) tools+=({row['cli']}) ;;" in prereqs, row


def test_gcp_is_rejected_at_the_flag_check_until_infra_gcp_exists() -> None:
    assert not (ROOT / "infra/gcp").exists()
    result = bash("parse_flags --provider gcp dev")
    assert result.returncode != 0
    assert "Unknown provider 'gcp'. Expected one of: local, aws, azure." in result.stderr


def test_usage_lists_the_providers_from_the_table() -> None:
    out = bash("usage").stdout
    assert "--provider local|aws|azure]" in out
    assert "gcp" not in out
