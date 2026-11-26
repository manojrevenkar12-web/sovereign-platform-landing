"""Render: turn a spec and the preflight findings into Helm values, Terraform variables and the customer's action list.

Rendered findings are solved here, on our side. Customer findings come back as runbook steps with an owner.
"""
from __future__ import annotations

from landing import settings as settings_mod
from landing.preflight import Finding

PROFILE_RESOURCES = {
    "small": {"replicas": 1, "cpu": "1", "memory": "2Gi", "limit": "3Gi"},
    "medium": {"replicas": 2, "cpu": "2", "memory": "4Gi", "limit": "6Gi"},
    "large": {"replicas": 3, "cpu": "4", "memory": "8Gi", "limit": "12Gi"},
}
GPU_TYPES = {"eks": "g5.2xlarge", "gke": "g2-standard-8", "aks": "Standard_NC4as_T4_v3", "stackit": "n2.14d.g1", "onprem": "", "kind": ""}


def values(spec: dict, findings: list[Finding], snapshot: dict | None = None, cfg: dict | None = None) -> dict:
    cfg = cfg or settings_mod.load()
    r = cfg["render"]
    codes = {f.code for f in findings if f.severity == "blocker"}
    prof = PROFILE_RESOURCES[spec.get("profile", "medium")]
    registry = spec["registryMirror"] if spec.get("airgapped") else r["image"]["registry"]
    v: dict = {
        "image": {"registry": registry, "repository": r["image"]["repository"], "tag": r["image"]["tag"], "pullPolicy": "IfNotPresent"},
        "replicaCount": prof["replicas"],
        "resources": {"requests": {"cpu": prof["cpu"], "memory": prof["memory"]}, "limits": {"memory": prof["limit"]}},
        "oidc": {"issuer": spec["identity"].get("issuer", ""), "groupsClaim": spec["identity"].get("groupsClaim", "groups")},
        "ingress": {"enabled": spec.get("target") != "kind", "className": "", "host": spec["domain"]},
        "proxy": {"enabled": False},
        "caBundle": {"enabled": False},
        "networkPolicy": {"enabled": True},
        "secrets": {"mode": "kubernetes"},
        "storage": {"className": "", "size": "20Gi"},
        "uploads": {"enabled": bool(spec.get("needsRwx")), "className": "", "size": "50Gi"},
        "gpu": {"count": int(spec.get("gpus", 0))},
        "podSecurity": {"profile": "restricted"},
    }
    if "egress_proxy_required" in codes and spec.get("proxy"):
        v["proxy"] = {"enabled": True, "http": spec["proxy"], "https": spec["proxy"], "noProxy": ",".join(r["noProxy"] + [spec["domain"]])}
    if "private_ca_untrusted" in codes:
        v["caBundle"] = {"enabled": True, "configMapName": "customer-ca-bundle", "key": "ca.crt"}
    if "external_secrets_required" in codes:
        v["secrets"] = {"mode": "external", "storeKind": "ClusterSecretStore", "storeName": spec.get("secretStore", "customer-vault")}
    if snapshot and "no_default_storageclass" in codes:
        rwo = [s["name"] for s in snapshot.get("storageClasses") or [] if "ReadWriteOnce" in s.get("accessModes", [])]
        if rwo:
            v["storage"]["className"] = rwo[0]
    if snapshot and spec.get("needsRwx"):
        rwx = [s["name"] for s in snapshot.get("storageClasses") or [] if "ReadWriteMany" in s.get("accessModes", [])]
        if rwx:
            v["uploads"]["className"] = rwx[0]
    if snapshot and "ingress_class_missing" in codes and snapshot.get("ingressClasses"):
        v["ingress"]["className"] = snapshot["ingressClasses"][0]["name"]
    if spec.get("ingressClass"):
        v["ingress"]["className"] = spec["ingressClass"]
    if int(spec.get("gpus", 0)):
        v["gpu"].update({"nodeSelector": {"nvidia.com/gpu.present": "true"},
                         "tolerations": [{"key": "nvidia.com/gpu", "operator": "Exists", "effect": "NoSchedule"}]})
    return v


def plan(findings: list[Finding]) -> dict:
    """Who does what before install day."""
    out: dict = {"rendered": [], "customer": [], "ask": []}
    for f in findings:
        item = {"code": f.code, "stage": f.stage, "message": f.message, "runbook": f.runbook}
        if f.severity == "unknown":
            item["covers"] = f.covers
        out[f.resolution].append(item)
    return out


def tfvars(spec: dict, cfg: dict | None = None) -> dict:
    cfg = cfg or settings_mod.load()
    t = spec["target"]
    gpus = int(spec.get("gpus", 0))
    return {
        "cluster_name": f"hep-{spec['name']}",
        "kubernetes_version": spec.get("kubernetesVersion", "1.31"),
        "cpu_node_count": {"small": 2, "medium": 3, "large": 5}[spec.get("profile", "medium")],
        "gpu_node_count": gpus,
        "gpu_machine_type": GPU_TYPES.get(t, ""),
        "namespace": spec.get("namespace", "hep"),
        "pod_security_level": "restricted",
        "chart_path": cfg["render"]["chart"],
    }


def mirror_sync_script(spec: dict, cfg: dict | None = None) -> str:
    """For air-gapped customers: the images to copy into their mirror, as a script their team runs once."""
    cfg = cfg or settings_mod.load()
    src = cfg["render"]["image"]["registry"]
    dst = spec.get("registryMirror", "REGISTRY_MIRROR")
    lines = ["#!/usr/bin/env bash", "# Copy the release's images into the customer's mirror. Run from a host that can reach both.", "set -euo pipefail"]
    for img in cfg["render"]["images"]:
        name = img if "/" in img else f"{cfg['render']['image']['repository'].rsplit('/', 1)[0]}/{img}"
        lines.append(f"skopeo copy --all docker://{src}/{name} docker://{dst}/{img}")
    return "\n".join(lines) + "\n"
