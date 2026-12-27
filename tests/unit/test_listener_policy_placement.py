"""The GitHub listener may place the two build tasks by architecture, and override nothing else (#3506).

`create pipelineruns` is enough to reach any Secret in fawkes, so the policy compares the whole override with one
fixed value. These tests pin that value and the comparison: anything looser needs a security review.
"""

import json
import re
from pathlib import Path

import yaml

LISTENER = Path(__file__).resolve().parents[2] / "platform/apps/tekton/eventlistener-github-skeleton.yaml"


def rules() -> list[str]:
    docs = [d for d in yaml.safe_load_all(LISTENER.read_text()) if d]
    policy = next(d for d in docs if d["kind"] == "ValidatingAdmissionPolicy")
    return [" ".join(v["expression"].split()) for v in policy["spec"]["validations"]]


def placement(arch: str) -> dict:
    return {
        "pipelineTaskName": f"build-{arch}",
        "podTemplate": {
            "nodeSelector": {"kubernetes.io/arch": arch},
            "tolerations": [{"key": "fawkes.io/arch", "operator": "Equal", "value": arch, "effect": "NoSchedule"}],
        },
    }


def test_task_overrides_must_equal_the_architecture_placement() -> None:
    (rule,) = [r for r in rules() if "taskRunSpecs" in r]
    match = re.fullmatch(r"!has\(object\.spec\.taskRunSpecs\) \|\| object\.spec\.taskRunSpecs == (\[.*\])", rule)
    assert match, "compare the whole list, with no other way through"
    literal = match.group(1).replace("dyn(", "").replace(")", "")  # CEL needs dyn() for maps of mixed types
    assert json.loads(literal) == [placement("amd64"), placement("arm64")]


def test_the_account_is_fixed_and_the_run_wide_pod_template_stays_closed() -> None:
    (rule,) = [r for r in rules() if "taskRunTemplate" in r]
    assert "||" not in rule
    assert "!has(object.spec.taskRunTemplate.podTemplate)" in rule
    assert 'object.spec.taskRunTemplate.serviceAccountName == "golden-path-pipeline-sa"' in rule


def test_multi_arch_can_only_be_switched_on() -> None:
    (rule,) = [r for r in rules() if "object.spec.params" in r]
    assert re.findall(r'\(p\.name == "multi-arch" && ([^)]*)\)', rule) == ['p.value == "true"']
    assert rule.count("multi-arch") == 1
