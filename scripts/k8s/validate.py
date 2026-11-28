"""Render all variants and validate references without requiring a cluster."""

import argparse
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def json_objects(stream):
    decoder = json.JSONDecoder()
    objects = []
    while stream.strip():
        value, end = decoder.raw_decode(stream.lstrip())
        objects.append(value)
        stream = stream.lstrip()[end:]
    return objects


def validate_variant(folder, expected_replicas, expected_revision, kubeconform):
    rendered = subprocess.run(
        ["kubectl", "kustomize", str(ROOT / folder)],
        capture_output=True,
        text=True,
        check=True,
        timeout=30,
    ).stdout
    converted = subprocess.run(
        ["kubectl", "patch", "--local", "-f", "-", "--type=merge", "-p", "{}", "-o", "json"],
        input=rendered,
        capture_output=True,
        text=True,
        check=True,
        timeout=30,
    ).stdout
    objects = json_objects(converted)
    inventory = {(item["kind"], item["metadata"]["name"]): item for item in objects}
    assert len(inventory) == len(objects), "Duplicate object kind/name"
    deployments = [o for o in objects if o["kind"] in {"Deployment", "StatefulSet"}]
    for workload in deployments:
        spec = workload["spec"]
        template = spec["template"]
        labels = template["metadata"]["labels"]
        assert all(labels.get(k) == v for k, v in spec["selector"]["matchLabels"].items())
        for container in template["spec"]["containers"]:
            for source in container.get("envFrom", []):
                kind = "ConfigMap" if "configMapRef" in source else "Secret"
                reference = source.get("configMapRef", source.get("secretRef"))["name"]
                assert (kind, reference) in inventory, (kind, reference)
            for env in container.get("env", []):
                secret = env.get("valueFrom", {}).get("secretKeyRef")
                if secret:
                    item = inventory[("Secret", secret["name"])]
                    assert secret["key"] in item["data"], secret
        for volume in template["spec"].get("volumes", []):
            if "configMap" in volume:
                assert ("ConfigMap", volume["configMap"]["name"]) in inventory
    for service in [o for o in objects if o["kind"] == "Service"]:
        selector = service["spec"]["selector"]
        matches = [
            w
            for w in deployments
            if all(
                w["spec"]["template"]["metadata"]["labels"].get(k) == v for k, v in selector.items()
            )
        ]
        assert matches, f"Service {service['metadata']['name']} selects no workload"
        for port in service["spec"]["ports"]:
            target = port.get("targetPort", port["port"])
            for workload in matches:
                ports = [
                    p
                    for c in workload["spec"]["template"]["spec"]["containers"]
                    for p in c.get("ports", [])
                ]
                assert any(
                    p.get("name") == target
                    if isinstance(target, str)
                    else p["containerPort"] == target
                    for p in ports
                ), (service["metadata"]["name"], target)
    ingress = inventory[("Ingress", "shortener")]
    assert ("IngressClass", ingress["spec"]["ingressClassName"]) in inventory
    backend = ingress["spec"]["rules"][0]["http"]["paths"][0]["backend"]["service"]
    service = inventory[("Service", backend["name"])]
    assert any(p["name"] == backend["port"]["name"] for p in service["spec"]["ports"])
    api = inventory[("Deployment", "shortener")]
    assert api["spec"]["replicas"] == expected_replicas
    assert api["spec"]["template"]["metadata"]["annotations"]["sis3/revision"] == expected_revision
    postgres = inventory[("StatefulSet", "postgres")]
    assert inventory[("Service", postgres["spec"]["serviceName"])]["spec"]["clusterIP"] == "None"
    assert postgres["spec"]["volumeClaimTemplates"][0]["metadata"]["name"] == "data"
    result = {"variant": folder, "objects": len(objects), "references": "pass"}
    if kubeconform:
        checked = subprocess.run(
            [
                kubeconform,
                "-strict",
                "-summary",
                "-output",
                "json",
                "-kubernetes-version",
                "1.34.3",
                "-",
            ],
            input=rendered,
            capture_output=True,
            text=True,
            check=True,
            timeout=120,
        )
        result["schema"] = json.loads(checked.stdout)["summary"]
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--kubeconform", help="Optional path to kubeconform for strict schema checks"
    )
    args = parser.parse_args()
    assert (ROOT / "sql/001_schema.sql").read_bytes() == (ROOT / "k8s/base/schema.sql").read_bytes()
    results = [
        validate_variant(".", 3, "v1", args.kubeconform),
        validate_variant("k8s/overlays/scale-5", 5, "v1", args.kubeconform),
        validate_variant("k8s/overlays/rollout-v2", 3, "v2", args.kubeconform),
    ]
    report = {
        "result": "pass",
        "variants": results,
        "scope": "Offline render, references and schemas; not a running cluster test",
    }
    target = ROOT / "docs/evidence/manifests.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
