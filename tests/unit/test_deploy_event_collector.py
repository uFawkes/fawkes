"""The collector behind the public deploy event endpoint isn't root and can reach nothing it doesn't need (#4064).

Other teams' CI/CD tools will send to it from the internet, so it runs apart from the root collector on every node.
Plan: docs/ai-sdlc/deploy-event-collector/plan.md.
"""

import re
from functools import cache
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
DIR = "platform/apps/opentelemetry"
NAME = "deploy-event-collector"


@cache
def application(file: str = f"{NAME}-application.yaml") -> dict:
    return yaml.safe_load((ROOT / DIR / file).read_text())


@cache
def values() -> dict:
    return yaml.safe_load(application()["spec"]["source"]["helm"]["values"])


def config() -> dict:
    return values()["config"]


def enabled(section: dict) -> set[str]:
    """The names a chart map leaves on: null removes a chart default."""
    return {name for name, body in section.items() if body is not None}


def test_argocd_installs_it() -> None:
    """The ApplicationSet installs only the files it lists."""
    assert application()["metadata"]["name"] == NAME
    assert application()["spec"]["destination"]["namespace"] == "monitoring"
    listed = (ROOT / "platform/bootstrap/platform-applicationset.yaml").read_text()
    assert f'- path: "{DIR}/{NAME}-application.yaml"' in listed


def test_it_runs_the_same_chart_and_image_as_the_node_collector() -> None:
    node = application("otel-collector-application.yaml")["spec"]["source"]
    own = application()["spec"]["source"]
    assert [own[k] for k in ("repoURL", "chart", "targetRevision")] == [
        node[k] for k in ("repoURL", "chart", "targetRevision")
    ]
    assert values()["image"] == {"repository": "otel/opentelemetry-collector-contrib"}  # the chart picks the tag


def test_it_is_one_ordinary_pod() -> None:
    assert (values()["mode"], values()["replicaCount"]) == ("deployment", 1)
    assert {"requests", "limits"} <= values()["resources"].keys()


def test_it_is_not_root_and_cannot_write_to_its_image() -> None:
    pod, container = values()["podSecurityContext"], values()["securityContext"]
    assert pod["runAsNonRoot"] is True and pod["runAsUser"] > 0 and pod["runAsGroup"] > 0
    assert pod["seccompProfile"] == {"type": "RuntimeDefault"}
    assert container["readOnlyRootFilesystem"] is True and container["allowPrivilegeEscalation"] is False
    assert container["capabilities"] == {"drop": ["ALL"]}


def test_it_mounts_only_the_token() -> None:
    (volume,) = values()["extraVolumes"]
    assert volume == {"name": "ingest-token", "secret": {"secretName": "otel-ingest-token", "optional": True}}
    (mount,) = values()["extraVolumeMounts"]
    assert mount["name"] == "ingest-token" and mount["readOnly"] is True
    assert "subPath" not in mount  # a subPath mount never sees a rotated token


def test_it_has_no_kubernetes_api_access() -> None:
    """Presets and clusterRole would each add permissions."""
    assert values()["serviceAccount"]["automountServiceAccountToken"] is False
    assert not values().get("clusterRole", {}).get("create")
    assert not values().get("presets")
    assert not values().get("hostNetwork") and not values().get("extraManifests")


def test_it_runs_only_the_deploy_event_pipeline() -> None:
    """The chart's own receivers and pipelines are on unless set to null, and they need no token."""
    chart_defaults = {"receivers": {"otlp", "jaeger", "zipkin", "prometheus"}, "exporters": {"debug"}}
    for kind, names in chart_defaults.items():
        assert names <= config()[kind].keys() and not names & enabled(config()[kind]), kind
    pipelines = config()["service"]["pipelines"]
    assert {"logs", "metrics", "traces"} <= pipelines.keys()
    assert enabled(pipelines) == {"metrics/cdevents"}
    assert pipelines["metrics/cdevents"] == {
        "receivers": ["otlp/external"],
        "processors": ["memory_limiter", "filter/cdevents", "resource/external", "deltatocumulative", "batch"],
        "exporters": ["prometheusremotewrite"],
    }


def test_every_component_it_names_is_defined() -> None:
    service = config()["service"]
    for kind in ("receivers", "processors", "exporters"):
        assert set(service["pipelines"]["metrics/cdevents"][kind]) == enabled(config()[kind]), kind
    assert set(service["extensions"]) == enabled(config()["extensions"]) == {"health_check", "bearertokenauth/external"}


def test_only_the_event_and_metrics_ports_are_open() -> None:
    """The chart opens the OTLP, Jaeger and Zipkin ports unless told not to."""
    ports = values()["ports"]
    assert {"otlp", "otlp-http", "jaeger-compact", "jaeger-thrift", "jaeger-grpc", "zipkin"} <= ports.keys()
    assert {name: p["containerPort"] for name, p in ports.items() if p["enabled"]} == {
        "otlp-external": 4319,
        "metrics": 8888,
    }
    assert not any("hostPort" in p for p in ports.values())


def test_the_receiver_is_http_only_and_needs_the_token() -> None:
    protocols = config()["receivers"]["otlp/external"]["protocols"]
    assert set(protocols) == {"http"}
    http = protocols["http"]
    assert http["endpoint"] == "0.0.0.0:4319"
    assert http["auth"] == {"authenticator": "bearertokenauth/external"}
    assert http["max_request_body_size"] <= 64 * 1024


def test_a_missing_token_means_401_not_a_crash() -> None:
    auth = config()["extensions"]["bearertokenauth/external"]
    assert auth["retry_on_failure"]["enabled"] is True and not auth.get("wait_for_token_file")
    assert auth["filename"] == f"{values()['extraVolumeMounts'][0]['mountPath']}/token"
    assert "token" not in auth, "the token must come from the file"


def test_it_accepts_only_deploy_event_metrics() -> None:
    drop = config()["processors"]["filter/cdevents"]
    assert drop["error_mode"] == "propagate"  # an error must not let a metric through
    (rule,) = drop["metrics"]["metric"]
    match = re.fullmatch(r'not IsMatch\(name, "(.+)"\)', rule)
    assert match, rule
    allowed = re.compile(match.group(1).replace("\\\\", "\\"))
    assert allowed.search("cdevents.service.deployed") and allowed.search("cdevents.change.lead_time")
    for other in ("up", "argocd_app_sync_total", "x.cdevents.service.deployed", "cdevents.service.deployed.x"):
        assert not allowed.search(other), other


def test_a_sender_cannot_choose_the_host_label() -> None:
    (action,) = config()["processors"]["resource/external"]["attributes"]
    assert action == {"key": "host.name", "value": "${env:K8S_NODE_NAME}", "action": "upsert"}
    (env,) = values()["extraEnvs"]
    assert env == {"name": "K8S_NODE_NAME", "valueFrom": {"fieldRef": {"fieldPath": "spec.nodeName"}}}


def test_deploy_events_stay_counters_for_the_dora_window() -> None:
    """deltatocumulative forgets a series after max_stale; the DORA window is 30 days (#3179)."""
    processor = config()["processors"]["deltatocumulative"]
    stale = processor["max_stale"]
    assert stale.endswith("h") and int(stale.removesuffix("h")) >= 30 * 24
    assert 0 < processor["max_streams"] <= 100_000


def test_it_writes_to_prometheus_within_its_memory() -> None:
    exporter = config()["exporters"]["prometheusremotewrite"]
    assert exporter["endpoint"] == "http://prometheus-prometheus.monitoring.svc.cluster.local:9090/api/v1/write"
    assert exporter["resource_to_telemetry_conversion"]["enabled"] is True
    limit = int(values()["resources"]["limits"]["memory"].removesuffix("Mi"))
    assert config()["processors"]["memory_limiter"]["limit_mib"] < limit  # act before the container is killed


def test_the_ingress_exposes_only_the_event_receiver() -> None:
    ingress = values()["ingress"]
    assert ingress["enabled"] is True and not ingress.get("additionalIngresses")
    (host,) = ingress["hosts"]
    assert host == {
        "host": "otlp.platform.ufawkes.dev",  # senders have this address in their CI
        "paths": [{"path": "/v1/metrics", "pathType": "Exact", "port": 4319}],
    }
    # Its own Secret: otel-ingest-tls belongs to the Certificate that goes with the node collector's old ingress.
    assert ingress["tls"] == [{"secretName": "deploy-event-tls", "hosts": [host["host"]]}]
    notes = {k.removeprefix("nginx.ingress.kubernetes.io/"): v for k, v in ingress["annotations"].items()}
    assert notes["cert-manager.io/cluster-issuer"] == "letsencrypt-prod"
    assert notes["ssl-redirect"] == "true"
    assert int(notes["limit-rpm"]) <= 60 and int(notes["limit-connections"]) <= 5
    assert notes["proxy-body-size"] == "64k"
