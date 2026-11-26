"""Preflight: read a probe snapshot of the customer's cluster and say what will break before install day.

Each finding names its stage, the evidence from the snapshot, and who resolves it: the rendered configuration
(we change our values), the customer (with a runbook), or a targeted question when the probe could not see.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field

from landing import settings as settings_mod

STAGES = ["pull", "schedule", "start", "identity", "serve"]

RUNBOOK = {
    "egress_proxy_required": "Rendered: HTTP(S)_PROXY and NO_PROXY set on every workload from the spec's proxy.",
    "registry_unreachable": "Customer: allow egress to the registry, or stand up the registry mirror named in the spec and sync the image list.",
    "mirror_missing_images": "Rendered: image list and a skopeo sync script for the customer's mirror; the customer runs it once.",
    "no_default_storageclass": "Rendered: storageClassName set explicitly to the ReadWriteOnce class the probe found.",
    "rwx_storage_missing": "Customer: provide a ReadWriteMany storage class (NFS CSI, CephFS, Azure Files, Filestore, EFS) for file uploads.",
    "psa_restricted": "Rendered: the restricted-compliant profile (non-root, read-only root filesystem, no capabilities, RuntimeDefault seccomp).",
    "external_secrets_required": "Rendered: secrets come from ExternalSecret objects against the customer's store; no plain Secrets are created.",
    "quota_too_low": "Customer: raise the namespace ResourceQuota to the profile's requests, or agree a smaller profile.",
    "network_default_deny": "Rendered: NetworkPolicies that allow ingress-controller to API, API to vector store, and egress to DNS, IdP and model endpoint.",
    "ingress_class_missing": "Rendered: ingressClassName set to the class the probe listed.",
    "gpu_operator_missing": "Customer: install the NVIDIA GPU Operator (or device plugin) so nodes advertise nvidia.com/gpu.",
    "gpu_driver_too_old": "Customer: upgrade the NVIDIA driver to the supported major version on the GPU pool.",
    "gpu_capacity_short": "Customer: add GPU nodes to the pool, or agree a smaller model or fewer replicas.",
    "dns_record_missing": "Customer: create the DNS record for the platform domain pointing at the ingress load balancer.",
    "oidc_issuer_unreachable": "Customer: allow egress from the cluster to the IdP, or publish the issuer on an internal address.",
    "private_ca_untrusted": "Rendered once the customer sends the CA bundle: mounted into every workload and the IdP client.",
    "oidc_groups_claim_missing": "Customer: add a groups mapper to the client so the token carries the groups claim.",
}


@dataclass
class Finding:
    code: str
    severity: str  # blocker | unknown
    stage: str
    message: str
    evidence: str
    resolution: str  # rendered | customer | ask
    covers: list[str] = field(default_factory=list)

    @property
    def runbook(self) -> str:
        return RUNBOOK.get(self.code, "Ask the customer the targeted question in the message.")

    def to_dict(self) -> dict:
        d = asdict(self)
        d["runbook"] = self.runbook
        return d


RENDERED = {"egress_proxy_required", "mirror_missing_images", "no_default_storageclass", "psa_restricted", "external_secrets_required",
            "network_default_deny", "ingress_class_missing", "private_ca_untrusted"}


def _f(code: str, stage: str, message: str, evidence: str) -> Finding:
    return Finding(code, "blocker", stage, message, evidence, "rendered" if code in RENDERED else "customer")


def _unknown(code: str, stage: str, message: str, covers: list[str]) -> Finding:
    return Finding(code, "unknown", stage, message, "the probe could not read this", "ask", covers)


def _cpu(v: str) -> float:
    return float(v[:-1]) / 1000 if str(v).endswith("m") else float(v)


def _gi(v: str) -> float:
    v = str(v)
    for suffix, mult in (("Gi", 1), ("Mi", 1 / 1024), ("Ti", 1024), ("G", 0.931), ("M", 0.000931)):
        if v.endswith(suffix):
            return float(v[: -len(suffix)]) * mult
    return float(v) / 2**30


def run(snapshot: dict, spec: dict, cfg: dict | None = None) -> list[Finding]:
    cfg = cfg or settings_mod.load()
    pf = cfg["preflight"]
    out: list[Finding] = []
    checks = snapshot.get("checks", {})

    # pull: can the cluster get our images?
    if spec.get("airgapped"):
        mirror = checks.get("mirror")
        if mirror is None:
            out.append(_unknown("mirror_unknown", "pull", "Could not test the registry mirror. Ask: is the mirror up, and does it hold the release's images?",
                                ["registry_unreachable", "mirror_missing_images"]))
        elif not mirror.get("reachable"):
            out.append(_f("registry_unreachable", "pull", "The registry mirror is not reachable from the cluster.", f"mirror {spec.get('registryMirror')} unreachable"))
        elif mirror.get("missing"):
            out.append(_f("mirror_missing_images", "pull", f"{len(mirror['missing'])} images are missing from the mirror.", ", ".join(mirror["missing"])))
    else:
        eg = checks.get("egress", {})
        if eg.get("registry") == "error" or not eg:
            out.append(_unknown("egress_unknown", "pull", "Could not test egress to the registry. Ask: is a proxy required, and is the registry allowed?",
                                ["egress_proxy_required", "registry_unreachable"]))
        elif eg.get("registry") == "blocked" and eg.get("registryViaProxy") == "ok":
            out.append(_f("egress_proxy_required", "pull", "Direct egress is blocked; the registry is reachable through the proxy.", "registry blocked, via proxy ok"))
        elif eg.get("registry") == "blocked":
            out.append(_f("registry_unreachable", "pull", "The registry is blocked, also through the proxy.", "registry blocked, via proxy blocked"))

    # schedule: storage, quota, GPUs
    scs = snapshot.get("storageClasses")
    if scs is None:
        out.append(_unknown("storage_unknown", "schedule", "Could not list storage classes. Ask: which class is default, and is there a ReadWriteMany class?",
                            ["no_default_storageclass", "rwx_storage_missing"]))
    else:
        if scs and not any(s.get("default") for s in scs):
            out.append(_f("no_default_storageclass", "schedule", "No storage class is marked default; volume claims without a class stay Pending.",
                          ", ".join(s["name"] for s in scs)))
        if spec.get("needsRwx") and not any("ReadWriteMany" in s.get("accessModes", []) for s in scs):
            out.append(_f("rwx_storage_missing", "schedule", "File uploads need a ReadWriteMany class and there is none.", ", ".join(s["name"] for s in scs)))
    quotas = snapshot.get("resourceQuotas")
    profile = pf["profiles"][spec.get("profile", "medium")]
    if quotas is None:
        out.append(_unknown("quota_unknown", "schedule", "Could not read ResourceQuotas. Ask for the namespace's CPU and memory quota.", ["quota_too_low"]))
    else:
        for q in quotas:
            hard = q.get("hard", {})
            cpu = hard.get("requests.cpu")
            mem = hard.get("requests.memory")
            if (cpu is not None and _cpu(cpu) < profile["cpu"]) or (mem is not None and _gi(mem) < profile["memoryGi"]):
                out.append(_f("quota_too_low", "schedule", f"Quota {q['name']} is below the {spec.get('profile', 'medium')} profile ({profile['cpu']} CPU, {profile['memoryGi']}Gi).",
                              f"requests.cpu={cpu} requests.memory={mem}"))
    gpus = int(spec.get("gpus", 0))
    if gpus:
        nodes, crds = snapshot.get("nodes"), snapshot.get("crds")
        if nodes is None or crds is None:
            free = "is 1 GPU" if gpus == 1 else f"are {gpus} GPUs"
            out.append(_unknown("gpu_unknown", "schedule", f"No permission to read nodes. Ask: is the GPU Operator installed, which driver, and {free} free?",
                                ["gpu_operator_missing", "gpu_driver_too_old", "gpu_capacity_short"]))
        else:
            advertised = sum(int(n.get("allocatable", {}).get("nvidia.com/gpu", 0)) for n in nodes)
            gpu_nodes = [n for n in nodes if n.get("labels", {}).get("nvidia.com/gpu.present") == "true"]
            operator = advertised > 0 or "clusterpolicies.nvidia.com" in crds
            if not operator:
                out.append(_f("gpu_operator_missing", "schedule", "No node advertises nvidia.com/gpu and the GPU Operator is not installed.",
                              f"{len(gpu_nodes)} GPU nodes, 0 GPUs allocatable"))
            # Without the operator nothing is allocatable yet; count GPU nodes (one GPU each at least) instead.
            capacity = advertised if operator else len(gpu_nodes)
            if capacity < gpus:
                out.append(_f("gpu_capacity_short", "schedule", f"{capacity} GPUs {'allocatable' if operator else 'on labelled nodes'}, the spec needs {gpus}.",
                              f"{capacity} < {gpus}"))
            if operator:
                drivers = [int(n["labels"]["nvidia.com/cuda.driver.major"]) for n in gpu_nodes if "nvidia.com/cuda.driver.major" in n.get("labels", {})]
                old = [d for d in drivers if d < pf["minNvidiaDriverMajor"]]
                if old:
                    out.append(_f("gpu_driver_too_old", "start", f"NVIDIA driver {min(old)} is older than {pf['minNvidiaDriverMajor']}.", f"driver majors {sorted(set(drivers))}"))

    # start: namespace policy
    ns = snapshot.get("namespace")
    if ns is None:
        out.append(_unknown("namespace_unknown", "start", "Could not read the namespace. Ask: which Pod Security level is enforced, and must secrets come from an external store?",
                            ["psa_restricted", "external_secrets_required"]))
    else:
        if ns.get("labels", {}).get("pod-security.kubernetes.io/enforce") == "restricted":
            out.append(_f("psa_restricted", "start", "The namespace enforces the restricted Pod Security level.", "pod-security.kubernetes.io/enforce=restricted"))
        if ns.get("annotations", {}).get("policy.example/secrets") == "external-only":
            out.append(_f("external_secrets_required", "start", "Policy forbids plain Secrets; secrets must come from the external store.", "policy.example/secrets=external-only"))

    # identity
    oidc = checks.get("oidc", {})
    disc = oidc.get("discovery")
    issuer = spec.get("identity", {}).get("issuer", "")
    if disc == "unreachable":
        out.append(_f("oidc_issuer_unreachable", "identity", "The IdP's discovery document is not reachable from the cluster.", issuer))
    elif disc == "tls_untrusted":
        out.append(_f("private_ca_untrusted", "identity", "The IdP's certificate is signed by a CA the workloads do not trust.", issuer))
    elif disc == "ok":
        claims = oidc.get("claims")
        want = spec.get("identity", {}).get("groupsClaim", pf["groupsClaimDefault"])
        if claims is None:
            out.append(_unknown("claims_unknown", "identity", f"Could not read a test token. Ask: does the client's token carry '{want}'?", ["oidc_groups_claim_missing"]))
        elif want not in claims:
            out.append(_f("oidc_groups_claim_missing", "identity", f"Tokens do not carry the '{want}' claim, so RBAC by group cannot work.", ", ".join(claims)))
    else:
        out.append(_unknown("identity_unknown", "identity", "Could not test the IdP. Ask: is it reachable from the cluster, which CA signs it, does the token carry groups?",
                            ["oidc_issuer_unreachable", "private_ca_untrusted", "oidc_groups_claim_missing"]))

    # serve: network, ingress, DNS
    nps = snapshot.get("networkPolicies")
    if nps is None:
        out.append(_unknown("network_unknown", "serve", "Could not list NetworkPolicies. Ask: is there a default-deny policy?", ["network_default_deny"]))
    elif any(p.get("podSelector") == {} and "Ingress" in p.get("policyTypes", []) for p in nps):
        out.append(_f("network_default_deny", "serve", "A default-deny NetworkPolicy blocks traffic between our pods.", ", ".join(p["name"] for p in nps)))
    ics = snapshot.get("ingressClasses")
    if ics is None:
        out.append(_unknown("ingress_unknown", "serve", "Could not list IngressClasses. Ask which class to use.", ["ingress_class_missing"]))
    elif ics and not any(i.get("default") for i in ics) and not spec.get("ingressClass"):
        out.append(_f("ingress_class_missing", "serve", "No default IngressClass and none named in the spec.", ", ".join(i["name"] for i in ics)))
    dns = checks.get("dns", {}).get(spec.get("domain", ""), "error")
    if dns == "nxdomain":
        out.append(_f("dns_record_missing", "serve", f"{spec.get('domain')} does not resolve.", "NXDOMAIN"))
    elif dns != "ok":
        out.append(_unknown("dns_unknown", "serve", f"Could not resolve {spec.get('domain')}. Ask whether the record exists.", ["dns_record_missing"]))

    order = {s: i for i, s in enumerate(STAGES)}
    return sorted(out, key=lambda f: (order[f.stage], f.severity != "blocker", f.code))


def summary(findings: list[Finding]) -> dict:
    return {
        "blockers": sum(f.severity == "blocker" for f in findings),
        "rendered": sum(f.resolution == "rendered" for f in findings),
        "customer": sum(f.resolution == "customer" for f in findings),
        "ask": sum(f.resolution == "ask" for f in findings),
    }
