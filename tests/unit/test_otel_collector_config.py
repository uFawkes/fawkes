"""The OpenTelemetry collector's configuration is coherent: every pipeline wires only components that exist.

Replaces the configuration scenarios of tests/bdd/features/opentelemetry-deployment.feature. The config is the Helm
`values` embedded in the Argo CD Application, parsed here. Live checks (DaemonSet ready, health endpoint, exporter
endpoints resolving, deployed config equal to this one) are in tests/smoke/test_otel_collector.py.
"""

import re
from functools import cache
from pathlib import Path

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
APP = REPO_ROOT / "platform/apps/opentelemetry/otel-collector-application.yaml"

PIPELINES = {
    "metrics": (
        ["otlp", "prometheus", "kubeletstats", "hostmetrics"],
        ["memory_limiter", "k8sattributes", "resourcedetection", "transform", "deltatocumulative", "batch"],
        ["prometheusremotewrite"],
    ),
    "logs": (
        ["filelog", "otlp"],
        ["memory_limiter", "attributes/logs", "k8sattributes", "resourcedetection", "transform/logs", "batch/logs"],
        ["otlphttp/loki"],
    ),
    "traces": (
        ["otlp"],
        [
            "memory_limiter",
            "probabilistic_sampler",
            "k8sattributes",
            "resourcedetection",
            "attributes/traces",
            "transform/traces",
            "batch/traces",
        ],
        ["otlp/tempo"],
    ),
}


@cache
def application() -> dict:
    return yaml.safe_load(APP.read_text())


@cache
def values() -> dict:
    return yaml.safe_load(application()["spec"]["source"]["helm"]["values"])


def config() -> dict:
    return values()["config"]


def enabled(section: dict) -> set[str]:
    """The names a chart map leaves on: null removes a chart default."""
    return {name for name, body in section.items() if body is not None}


def test_runs_as_a_daemonset_in_the_monitoring_namespace() -> None:
    assert values()["mode"] == "daemonset"
    assert application()["spec"]["destination"]["namespace"] == "monitoring"


@pytest.mark.parametrize(("name", "wiring"), PIPELINES.items())
def test_pipeline_wiring(name: str, wiring: tuple[list[str], list[str], list[str]]) -> None:
    receivers, processors, exporters = wiring
    pipeline = config()["service"]["pipelines"][name]
    assert (pipeline["receivers"], pipeline["processors"], pipeline["exporters"]) == (receivers, processors, exporters)


def test_only_these_pipelines_exist() -> None:
    assert set(config()["service"]["pipelines"]) == set(PIPELINES)


def test_every_component_a_pipeline_names_is_defined() -> None:
    """A typo in a pipeline would otherwise only show when the collector refuses to start."""
    for name, pipeline in config()["service"]["pipelines"].items():
        for kind in ("receivers", "processors", "exporters"):
            missing = [c for c in pipeline[kind] if c not in enabled(config()[kind])]
            assert not missing, f"{name} pipeline uses undefined {kind}: {missing}"


def test_every_pipeline_starts_with_memory_limiter_and_ends_with_a_batcher() -> None:
    for name, pipeline in config()["service"]["pipelines"].items():
        assert pipeline["processors"][0] == "memory_limiter", name
        assert pipeline["processors"][-1].startswith("batch"), name


def test_extensions_for_health_and_diagnostics_are_enabled() -> None:
    assert {"health_check", "zpages"} <= set(config()["service"]["extensions"])
    assert all(e in config()["extensions"] for e in config()["service"]["extensions"])


@pytest.mark.parametrize("port", [4317, 4318, 13133, 55679])
def test_required_ports_are_exposed(port: int) -> None:
    assert port in {p["servicePort"] for p in values()["ports"].values() if p["enabled"]}


def test_otlp_receiver_listens_for_grpc_and_http() -> None:
    protocols = config()["receivers"]["otlp"]["protocols"]
    assert {"grpc", "http"} <= set(protocols)


def test_exporters_target_the_backends_on_their_documented_paths() -> None:
    exporters = config()["exporters"]
    assert exporters["prometheusremotewrite"]["endpoint"] == (
        "http://prometheus-prometheus.monitoring.svc.cluster.local:9090/api/v1/write"
    )
    assert exporters["otlphttp/loki"]["logs_endpoint"] == "http://loki.logging.svc.cluster.local:3100/otlp/v1/logs"
    assert exporters["otlp/tempo"]["endpoint"] == "tempo.monitoring.svc.cluster.local:4317"


@pytest.mark.parametrize(("app", "namespace"), [("loki", "logging"), ("tempo", "monitoring")])
def test_exporter_namespaces_match_where_the_backend_is_deployed(app: str, namespace: str) -> None:
    backend = yaml.safe_load((REPO_ROOT / f"platform/apps/{app}/{app}-application.yaml").read_text())
    assert backend["spec"]["destination"]["namespace"] == namespace


def test_loki_and_tempo_exporters_retry_and_queue_rather_than_drop() -> None:
    for name in ("otlphttp/loki", "otlp/tempo"):
        assert config()["exporters"][name]["retry_on_failure"]["enabled"] is True
        assert config()["exporters"][name]["sending_queue"]["enabled"] is True


def test_prometheus_receiver_scrapes_only_annotated_pods() -> None:
    scrape = config()["receivers"]["prometheus"]["config"]["scrape_configs"][0]
    assert [sd["role"] for sd in scrape["kubernetes_sd_configs"]] == ["pod"]
    keep = scrape["relabel_configs"][0]
    assert keep["action"] == "keep" and keep["source_labels"] == [
        "__meta_kubernetes_pod_annotation_prometheus_io_scrape"
    ]
    labels = {r["target_label"] for r in scrape["relabel_configs"] if "target_label" in r}
    assert {"namespace", "pod_name", "app", "service_name"} <= labels  # Kubernetes metadata on every series


def test_k8sattributes_extracts_the_identity_and_label_metadata() -> None:
    extract = config()["processors"]["k8sattributes"]["extract"]
    assert {"k8s.namespace.name", "k8s.pod.name", "k8s.container.name"} <= set(extract["metadata"])
    assert {"app", "service_name", "component", "version"} <= {label["tag_name"] for label in extract["labels"]}


def test_collector_can_read_the_kubernetes_api_it_enriches_from() -> None:
    assert values()["serviceAccount"]["create"] is True
    verbs = {tuple(r["verbs"]) for r in values()["clusterRole"]["rules"] if "pods" in r.get("resources", [])}
    assert verbs == {("get", "list", "watch")}  # read-only


def test_collector_has_requests_and_limits() -> None:
    assert {"requests", "limits"} <= values()["resources"].keys()


def test_memory_limiter_acts_before_the_container_is_killed() -> None:
    container_mib = int(values()["resources"]["limits"]["memory"].removesuffix("Mi"))
    assert config()["processors"]["memory_limiter"]["limit_mib"] < container_mib


# A pipeline Fawkes doesn't run sends one delta of 1 per deploy (#3179), and prometheusremotewrite drops delta sums.
# deltatocumulative turns them into counters, but forgets a series after max_stale (default 5m): deploys further
# apart than that would each restart at 1, and increase() over them would stay 0. Keep a series for the 30-day DORA
# window, and bound how many it tracks.
def test_deploy_events_stay_counters_for_the_dora_window() -> None:
    processor = config()["processors"]["deltatocumulative"]
    stale = processor["max_stale"]
    assert stale.endswith("h") and int(stale.removesuffix("h")) >= 30 * 24
    assert 0 < processor["max_streams"] <= 100_000


# Each collector pod keeps its own counter, told apart by host.name (resourcedetection, override false, exported as
# host_name). A sender that set host.name itself would make two pods write one series with different values.
def test_collector_pods_name_their_own_counters() -> None:
    detection = config()["processors"]["resourcedetection"]
    assert "system" in detection["detectors"]
    assert detection["override"] is False
    assert config()["exporters"]["prometheusremotewrite"]["resource_to_telemetry_conversion"]["enabled"] is True


def pod_scrape_job() -> dict:
    jobs = config()["receivers"]["prometheus"]["config"]["scrape_configs"]
    return next(job for job in jobs if job["job_name"] == "kubernetes-pods")


def test_each_agent_scrapes_only_the_pods_on_its_own_node() -> None:
    """The collector is a DaemonSet: without this every agent scrapes every pod, one copy per node (#3899)."""
    assert pod_scrape_job()["kubernetes_sd_configs"] == [
        {"role": "pod", "selectors": [{"role": "pod", "field": "spec.nodeName=${env:K8S_NODE_NAME}"}]}
    ]
    assert "K8S_NODE_NAME" in [env["name"] for env in values()["extraEnvs"]]


def test_pod_scrape_leaves_service_monitored_namespaces_alone() -> None:
    """Prometheus scrapes these namespaces through ServiceMonitors; a copy from here doubles their series (#3899)."""
    dropped = [
        re.compile(rule["regex"])
        for rule in pod_scrape_job()["relabel_configs"]
        if rule.get("action") == "drop" and rule["source_labels"] == ["__meta_kubernetes_namespace"]
    ]

    def is_dropped(namespace: str) -> bool:
        return any(regex.fullmatch(namespace) for regex in dropped)

    assert is_dropped("staging") and is_dropped("prod") and is_dropped("fawkes")
    assert not is_dropped("monitoring"), "a pod elsewhere with no ServiceMonitor must still be collected"


def test_the_node_collector_takes_nothing_from_outside_the_cluster() -> None:
    """It runs as root and reads every pod's logs; deploy-event-collector serves the public endpoint (#4064)."""
    assert not values().get("ingress", {}).get("enabled")
    assert {p["containerPort"] for p in values()["ports"].values() if p["enabled"]} == {4317, 4318, 8888, 13133, 55679}
    assert enabled(config()["receivers"]) == {"otlp", "filelog", "prometheus", "kubeletstats", "hostmetrics"}
    assert not [e for e in config()["extensions"] if e.startswith("bearertokenauth")]
    assert "otel-ingest-token" not in str(values()["extraVolumes"])


def test_it_defines_no_component_it_does_not_use() -> None:
    """A leftover receiver or processor is one line in a pipeline away from being live again."""
    pipelines = config()["service"]["pipelines"].values()
    for kind in ("receivers", "processors"):
        unused = enabled(config()[kind]) - {name for p in pipelines for name in p[kind]}
        assert not unused, f"{kind}: {unused}"


# The chart turns these on unless told not to (#4071). This file's values are merged over the chart's, so the test
# can only see a default that the values name: each one must be named here, and off.
CHART_JAEGER_ZIPKIN_PORTS = {"jaeger-compact": 6831, "jaeger-thrift": 14268, "jaeger-grpc": 14250, "zipkin": 9411}


def test_the_chart_default_jaeger_and_zipkin_ports_are_off() -> None:
    """Nothing in Fawkes sends Jaeger or Zipkin; the chart would still open each port on the pod, node and Service."""
    ports = values()["ports"]
    left_on = [name for name in CHART_JAEGER_ZIPKIN_PORTS if ports.get(name, {}).get("enabled") is not False]
    assert not left_on, f"chart default ports not turned off: {left_on}"
    open_ports = {p["containerPort"] for p in ports.values() if p["enabled"]}
    assert not open_ports & set(CHART_JAEGER_ZIPKIN_PORTS.values())


def test_the_chart_default_jaeger_and_zipkin_receivers_are_removed() -> None:
    """Defined but in no pipeline, they don't run; set to null, they aren't there to be wired back in by mistake."""
    receivers = config()["receivers"]
    left_on = [name for name in ("jaeger", "zipkin") if name not in receivers or receivers[name] is not None]
    assert not left_on, f"chart default receivers not set to null: {left_on}"
    for name, pipeline in config()["service"]["pipelines"].items():
        assert not {"jaeger", "zipkin"} & set(pipeline["receivers"]), name


@pytest.mark.parametrize(("name", "port"), [("otlp", 4317), ("otlp-http", 4318)])
def test_otlp_ports_are_on_the_service_but_not_claimed_on_the_node(name: str, port: int) -> None:
    """Senders use the Service name (gRPC 4317: the golden path templates; HTTP 4318: the CDEvents check and the
    golden path canary, through a port-forward to the Service). None sends to the node's address, so the chart's
    default hostPort is removed."""
    otlp = values()["ports"][name]
    assert (otlp["enabled"], otlp["containerPort"], otlp["servicePort"]) == (True, port, port)
    assert "hostPort" in otlp and otlp["hostPort"] is None, "null removes the chart's default hostPort"


def test_no_port_is_claimed_on_the_node() -> None:
    assert not [name for name, p in values()["ports"].items() if p.get("hostPort")]
