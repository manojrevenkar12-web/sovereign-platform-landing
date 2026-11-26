"""Probe a real cluster with kubectl and write the snapshot that preflight reads.

Read-only: list and get, plus `auth can-i`. The in-cluster checks run as a Job in their own namespace with the
service image, so they see the network exactly as the platform's pods will.
"""
from __future__ import annotations

import json
import subprocess
import time

RWX_PROVISIONERS = ("nfs", "cephfs", "efs.csi", "filestore", "file.csi.azure", "azurefile", "csi-nfs", "gluster", "nfs.csi")


class Kubectl:
    def __init__(self, kubeconfig: str | None = None, context: str | None = None):
        self.base = ["kubectl"] + (["--kubeconfig", kubeconfig] if kubeconfig else []) + (["--context", context] if context else [])

    def run(self, *args: str, check: bool = True, input_: str | None = None) -> subprocess.CompletedProcess:
        return subprocess.run(self.base + list(args), capture_output=True, text=True, check=check, input=input_)

    def json(self, *args: str) -> dict | None:
        p = self.run(*args, "-o", "json", check=False)
        return json.loads(p.stdout) if p.returncode == 0 and p.stdout.strip() else None

    def can(self, verb: str, resource: str, ns: str | None = None) -> bool:
        p = self.run("auth", "can-i", verb, resource, *(["-n", ns] if ns else []), check=False)
        return p.stdout.strip() == "yes"


def _distribution(nodes: list[dict], api_groups: set[str], fallback: str) -> str:
    if "route.openshift.io" in api_groups:
        return "openshift"
    pid = (nodes[0].get("spec", {}).get("providerID", "") if nodes else "")
    for prefix, name in (("aws://", "eks"), ("gce://", "gke"), ("azure://", "aks"), ("kind://", "kind"), ("openstack://", "ske")):
        if pid.startswith(prefix):
            return name
    return fallback


def collect(spec: dict, namespace: str = "hep", k: Kubectl | None = None, run_checks: bool = True, image: str | None = None) -> dict:
    k = k or Kubectl()
    version = k.json("version") or {}
    minor = "".join(ch for ch in version.get("serverVersion", {}).get("minor", "0") if ch.isdigit())
    perms = {"nodes": k.can("list", "nodes"), "crds": k.can("list", "customresourcedefinitions")}
    raw_nodes = (k.json("get", "nodes") or {}).get("items", []) if perms["nodes"] else []
    api = k.run("api-versions", check=False).stdout.split()
    groups = {a.split("/")[0] for a in api if "/" in a}
    snap: dict = {
        "schema": 1,
        "cluster": {"distribution": _distribution(raw_nodes, groups, spec.get("distribution", "unknown")), "version": f"1.{minor}"},
        "permissions": perms,
        "nodes": None, "crds": None,
    }
    if perms["nodes"]:
        snap["nodes"] = [{
            "name": n["metadata"]["name"],
            "labels": {k_: v for k_, v in n["metadata"].get("labels", {}).items() if k_.startswith("nvidia.com/")},
            "allocatable": {k_: v for k_, v in n["status"].get("allocatable", {}).items() if k_ in ("cpu", "memory", "nvidia.com/gpu")},
        } for n in raw_nodes]
    if perms["crds"]:
        snap["crds"] = sorted(c["metadata"]["name"] for c in (k.json("get", "crd") or {}).get("items", []))
    sc = k.json("get", "storageclass")
    snap["storageClasses"] = None if sc is None else [{
        "name": s["metadata"]["name"],
        "default": s["metadata"].get("annotations", {}).get("storageclass.kubernetes.io/is-default-class") == "true",
        "provisioner": s.get("provisioner", ""),
        "accessModes": ["ReadWriteOnce"] + (["ReadWriteMany"] if any(p in s.get("provisioner", "") for p in RWX_PROVISIONERS) else []),
    } for s in sc.get("items", [])]
    ns = k.json("get", "namespace", namespace)
    snap["namespace"] = {"name": namespace, "labels": {}, "annotations": {}} if ns is None else {
        "name": namespace, "labels": ns["metadata"].get("labels", {}), "annotations": ns["metadata"].get("annotations", {})}
    rq = k.json("get", "resourcequota", "-n", namespace)
    snap["resourceQuotas"] = None if rq is None else [{"name": q["metadata"]["name"], "hard": q.get("spec", {}).get("hard", {})} for q in rq.get("items", [])]
    npj = k.json("get", "networkpolicy", "-n", namespace)
    snap["networkPolicies"] = None if npj is None else [{"name": p["metadata"]["name"], "podSelector": p["spec"].get("podSelector", {}),
                                                         "policyTypes": p["spec"].get("policyTypes", ["Ingress"])} for p in npj.get("items", [])]
    ic = k.json("get", "ingressclass")
    snap["ingressClasses"] = None if ic is None else [{"name": i["metadata"]["name"],
                                                       "default": i["metadata"].get("annotations", {}).get("ingressclass.kubernetes.io/is-default-class") == "true"}
                                                      for i in ic.get("items", [])]
    snap["checks"] = run_incluster(spec, k, image) if run_checks and image else {"dns": {}, "oidc": {}, "egress": {}, "mirror": None}
    return snap


def run_incluster(spec: dict, k: Kubectl, image: str, namespace: str = "landing-probe", timeout_s: int = 120) -> dict:
    args = ["python", "-m", "landing.incluster", "--domain", spec["domain"], "--issuer", spec["identity"].get("issuer", "")]
    if spec.get("proxy"):
        args += ["--proxy", spec["proxy"]]
    if spec.get("airgapped"):
        args += ["--mirror", spec["registryMirror"]]
    k.run("create", "namespace", namespace, check=False)
    job = {
        "apiVersion": "batch/v1", "kind": "Job", "metadata": {"name": "landing-probe", "namespace": namespace},
        "spec": {"backoffLimit": 0, "ttlSecondsAfterFinished": 600, "template": {"spec": {
            "restartPolicy": "Never",
            "securityContext": {"runAsNonRoot": True, "runAsUser": 10001, "seccompProfile": {"type": "RuntimeDefault"}},
            "containers": [{"name": "probe", "image": image, "imagePullPolicy": "IfNotPresent", "command": args,
                            "securityContext": {"allowPrivilegeEscalation": False, "readOnlyRootFilesystem": True, "capabilities": {"drop": ["ALL"]}}}]}}},
    }
    k.run("delete", "job", "landing-probe", "-n", namespace, "--ignore-not-found", check=False)
    k.run("apply", "-f", "-", input_=json.dumps(job))
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        st = (k.json("get", "job", "landing-probe", "-n", namespace) or {}).get("status", {})
        if st.get("succeeded") or st.get("failed"):
            break
        time.sleep(2)
    logs = k.run("logs", "job/landing-probe", "-n", namespace, check=False).stdout.strip().splitlines()
    try:
        return json.loads(logs[-1])
    except (IndexError, json.JSONDecodeError):
        return {"dns": {}, "oidc": {}, "egress": {}, "mirror": None}
