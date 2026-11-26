"""Customer estates with their hidden truth: what is broken in each environment, how long the customer takes to fix
it, what goes wrong in production and which releases break where.

The platform never sees a Customer. It sees what a real engagement sees: the customer's spec (what they tell us at
kickoff), the questionnaire answers, and a probe snapshot in the same JSON a real `kubectl`-based probe writes.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from world.rng import keyed, pick, tri

ROOT = Path(__file__).resolve().parent.parent
DISTRIBUTION = {"eks": "eks", "gke": "gke", "aks": "aks", "stackit": "ske"}
PUBLIC_NAMES = ["Landesamt", "Stadtwerke", "Bezirksamt", "Ministerium", "Agentur", "Kreisverwaltung", "Bundesinstitut", "Rentenkasse"]
ENTERPRISE_NAMES = ["Kestrel Insurance", "Nordlicht Energy", "Aurum Bank", "Helix Pharma", "Vela Logistics", "Borealis Media",
                    "Corvid Aero", "Talus Telecom", "Lumen Retail", "Ostwind Rail", "Fjord Reinsurance", "Basalt Chemicals",
                    "Meridian Health", "Quarz Automotive", "Silvan Utilities", "Atlas Freight", "Brisk Payments", "Cobalt Steel",
                    "Delta Hospitals", "Ember Foods", "Granit Building", "Harbor Shipping", "Iris Optics", "Juniper Pensions"]
REGIONS = ["Nord", "Süd", "West", "Ost", "Mitte", "Rhein", "Elbe", "Main"]


def load_config(root: Path = ROOT) -> dict:
    return json.loads((root / "config/lab/world.json").read_text())


@dataclass(frozen=True)
class Blocker:
    id: str
    stage: str
    vendor_configurable: bool
    customer_fix_days: float
    questionnaire_caught: bool
    probe_visible: bool
    targeted_caught: bool = False
    manual_config_error: bool = False


@dataclass(frozen=True)
class Incident:
    id: str
    customer: str
    type: str
    day: float
    preventable: bool
    fix_minutes: float
    customer_notices_minutes: float
    alert_minutes: float
    evidence: tuple[tuple[str, str], ...]


@dataclass(frozen=True)
class Release:
    version: str
    day: float
    breaks_on: str | None
    declared: bool
    rollback_minutes: float


@dataclass
class Customer:
    id: str
    name: str
    target: str
    distribution: str
    k8s_minor: int
    airgapped: bool
    public: bool
    gpu: int
    rwx: bool
    restricted_rbac: bool
    kickoff_day: float
    probe_access_days: float
    acceptance_days: float
    install_every_days: int
    blockers: dict[str, Blocker] = field(default_factory=dict)

    @property
    def features(self) -> set[str]:
        f = set()
        if self.airgapped:
            f.add("airgapped")
        if self.distribution == "openshift":
            f.add("openshift")
        if self.k8s_minor < 29:
            f.add("k8s_below_1_29")
        if self.gpu:
            f.add("gpu")
        if self.rwx:
            f.add("rwx")
        if self.target == "stackit":
            f.add("stackit")
        return f

    @property
    def domain(self) -> str:
        return f"rag.{self.id}.example"

    def spec(self) -> dict:
        """What the customer tells us at kickoff. No hidden facts."""
        return {
            "name": self.id,
            "displayName": self.name,
            "target": self.target,
            "distribution": self.distribution,
            "airgapped": self.airgapped,
            "sector": "public" if self.public else "enterprise",
            "domain": self.domain,
            "identity": {"protocol": "oidc", "issuer": f"https://idp.{self.id}.example/realms/main", "groupsClaim": "groups"},
            "proxy": f"http://proxy.{self.id}.example:3128" if not self.airgapped else None,
            "registryMirror": f"registry.{self.id}.example/hep" if self.airgapped else None,
            "gpus": self.gpu,
            "needsRwx": self.rwx,
            "profile": "medium",
            "slo": {"availability": 99.5 if self.public else 99.9, "p95LatencySeconds": 4.0},
        }


class Estate:
    def __init__(self, seed: int, cfg: dict | None = None):
        self.seed = seed
        self.cfg = cfg or load_config()
        r = keyed(seed, "names")
        self._public_names = [f"{a} {b}" for a in PUBLIC_NAMES for b in REGIONS]
        self._enterprise_names = list(ENTERPRISE_NAMES)
        r.shuffle(self._public_names)
        r.shuffle(self._enterprise_names)
        self.customers = [self._customer(i) for i in range(self.cfg["engagements"])]
        self.by_id = {c.id: c for c in self.customers}

    # ---- customers and their blockers -------------------------------------------------------------------
    def _customer(self, i: int) -> Customer:
        c = self.cfg
        r = keyed(self.seed, "customer", i)
        target = pick(r, c["targets"])
        airgapped = r.random() < c["airgapped"][target]
        public = r.random() < c["publicSector"][target]
        distribution = DISTRIBUTION.get(target) or ("openshift" if r.random() < 0.6 else "rke2")
        k8s_minor = r.choice([27, 28, 29, 30, 31]) if target == "onprem" else r.choice([29, 30, 31])
        gpu = r.choice([1, 2, 4]) if r.random() < c["gpuShare"] else 0
        rwx = r.random() < c["rwxShare"]
        sector = "public" if public else "enterprise"
        restricted = r.random() < c["restrictedRbacShare"][sector]
        pool = self._public_names if public else self._enterprise_names
        name = pool.pop() if pool else f"Customer {i:02d}"
        cust = Customer(
            id=f"c{i:02d}", name=name, target=target, distribution=distribution, k8s_minor=k8s_minor, airgapped=airgapped,
            public=public, gpu=gpu, rwx=rwx, restricted_rbac=restricted,
            kickoff_day=round(r.uniform(0, c["kickoffSpreadDays"]), 2),
            probe_access_days=tri(r, c["probeAccessDays"][sector]),
            acceptance_days=tri(r, c["acceptanceDays"][sector]),
            install_every_days=c["installWindowEveryDays"][sector],
        )
        for bid, b in sorted(c["blockers"].items()):
            rb = keyed(self.seed, "blocker", i, bid)
            only = b.get("onlyIf")
            if only == "gpu" and not gpu or only == "rwx" and not rwx:
                continue
            rate = b.get("airgappedRate", b["rate"]) if airgapped else b["rate"]
            if bid == "registry_unreachable" and not airgapped:
                rate = b["rate"]
            if bid == "egress_proxy_required" and airgapped:
                rate = 0.0
            if public:
                rate = min(0.95, rate * c["publicSectorBlockerFactor"])
            if rb.random() >= rate:
                continue
            hidden = b.get("rbacHidden", False) and restricted
            cust.blockers[bid] = Blocker(
                id=bid, stage=b["stage"], vendor_configurable=b["vendorConfigurable"],
                customer_fix_days=tri(rb, b["customerFixDays"]) * (1.25 if public else 1.0),
                questionnaire_caught=rb.random() < b["questionnaire"],
                probe_visible=(not hidden) and rb.random() < b["probe"],
                targeted_caught=rb.random() < c["targetedQuestion"],
                manual_config_error=rb.random() < c["manualConfigErrorRate"],
            )
        return cust

    # ---- what a probe sees --------------------------------------------------------------------------------
    MASKED_BY = {
        "private_ca_untrusted": ("oidc_issuer_unreachable",),
        "oidc_groups_claim_missing": ("oidc_issuer_unreachable", "private_ca_untrusted"),
        "mirror_missing_images": ("registry_unreachable",),
        "egress_proxy_required": ("registry_unreachable",),
        "gpu_driver_too_old": ("gpu_operator_missing",),
    }

    def visible(self, cust: Customer, fixed: frozenset[str] = frozenset()) -> set[str]:
        """Open blockers a probe run now would show: detectable, and not hidden behind another open blocker."""
        open_ = {k for k in cust.blockers if k not in fixed}
        return {k for k in open_ if cust.blockers[k].probe_visible and not any(m in open_ for m in self.MASKED_BY.get(k, ()))}

    def snapshot(self, cust: Customer, fixed: frozenset[str] = frozenset()) -> dict:
        """The probe's JSON for this customer, in the format `landing probe` writes. `fixed` blockers are resolved."""
        visible = self.visible(cust, fixed)

        def seen(bid: str) -> bool:
            """True: the probe shows it broken. A blocker the probe misses, or one hidden behind another, looks fine."""
            return bid in visible

        restricted = cust.restricted_rbac
        snap: dict = {
            "schema": 1,
            "cluster": {"distribution": cust.distribution, "version": f"1.{cust.k8s_minor}"},
            "permissions": {"nodes": not restricted, "crds": not restricted},
            "namespace": {"name": "hep", "labels": {}, "annotations": {}},
            "storageClasses": [],
            "resourceQuotas": [],
            "networkPolicies": [],
            "ingressClasses": [],
            "nodes": None,
            "crds": None,
            "checks": {"dns": {}, "oidc": {}, "egress": {}, "mirror": None},
        }
        # storage
        default_missing = seen("no_default_storageclass")
        rwx_missing = cust.rwx and seen("rwx_storage_missing")
        sc = [{"name": "standard", "default": not default_missing, "provisioner": "csi.vendor", "accessModes": ["ReadWriteOnce"]}]
        if not rwx_missing:
            sc.append({"name": "shared-files", "default": False, "provisioner": "nfs.csi", "accessModes": ["ReadWriteMany"]})
        snap["storageClasses"] = sc
        # namespace policy
        psa = seen("psa_restricted")
        if psa:
            snap["namespace"]["labels"]["pod-security.kubernetes.io/enforce"] = "restricted"
        ext = seen("external_secrets_required")
        if ext:
            snap["namespace"]["annotations"]["policy.example/secrets"] = "external-only"
        # quota
        q = seen("quota_too_low")
        if q:
            snap["resourceQuotas"] = [{"name": "team-quota", "hard": {"requests.cpu": "4", "requests.memory": "16Gi"}}]
        else:
            snap["resourceQuotas"] = [{"name": "team-quota", "hard": {"requests.cpu": "64", "requests.memory": "256Gi"}}]
        # network policies
        nd = seen("network_default_deny")
        if nd:
            snap["networkPolicies"] = [{"name": "default-deny-all", "podSelector": {}, "policyTypes": ["Ingress", "Egress"]}]
        # ingress classes
        ic = seen("ingress_class_missing")
        snap["ingressClasses"] = [{"name": "nginx-internal", "default": not ic}]
        # nodes, GPUs, CRDs
        if not restricted:
            gpu_missing = bool(cust.gpu) and seen("gpu_operator_missing")
            driver_old = bool(cust.gpu) and seen("gpu_driver_too_old")
            short = bool(cust.gpu) and seen("gpu_capacity_short")
            nodes = [{"name": f"cpu-{k}", "labels": {}, "allocatable": {"cpu": "16", "memory": "64Gi"}} for k in range(3)]
            if cust.gpu:
                have = max(0, cust.gpu - 1) if short else cust.gpu
                for k in range(have):
                    n = {"name": f"gpu-{k}", "labels": {"nvidia.com/gpu.present": "true"}, "allocatable": {"cpu": "32", "memory": "128Gi"}}
                    if not gpu_missing:
                        n["allocatable"]["nvidia.com/gpu"] = "1"
                        n["labels"]["nvidia.com/cuda.driver.major"] = "525" if driver_old else "550"
                    nodes.append(n)
            snap["nodes"] = nodes
            crds = ["ingressclassparams.elbv2.k8s.aws"] if cust.target == "eks" else []
            if cust.gpu and not gpu_missing:
                crds.append("clusterpolicies.nvidia.com")
            if ext:
                crds.append("externalsecrets.external-secrets.io")
            snap["crds"] = sorted(crds)
        # in-cluster checks
        dns = seen("dns_record_missing")
        snap["checks"]["dns"] = {cust.domain: "nxdomain" if dns else "ok"}
        unreach, ca, groups = seen("oidc_issuer_unreachable"), seen("private_ca_untrusted"), seen("oidc_groups_claim_missing")
        if unreach:
            snap["checks"]["oidc"] = {"discovery": "unreachable", "claims": None}
        elif ca:
            snap["checks"]["oidc"] = {"discovery": "tls_untrusted", "claims": None}
        else:
            claims = ["sub", "email", "preferred_username"] + ([] if groups else ["groups"])
            snap["checks"]["oidc"] = {"discovery": "ok", "claims": claims}
        if cust.airgapped:
            reach, missing = seen("registry_unreachable"), seen("mirror_missing_images")
            snap["checks"]["egress"] = {"registry": "blocked", "registryViaProxy": None}
            if reach:
                snap["checks"]["mirror"] = {"reachable": False, "missing": None}
            else:
                snap["checks"]["mirror"] = {"reachable": True, "missing": ["hep/vector-store:2.4.1", "hep/reranker:1.9.0"] if missing else []}
        else:
            proxy, reach = seen("egress_proxy_required"), seen("registry_unreachable")
            if reach:
                snap["checks"]["egress"] = {"registry": "blocked", "registryViaProxy": "blocked"}
            elif proxy:
                snap["checks"]["egress"] = {"registry": "blocked", "registryViaProxy": "ok"}
            else:
                snap["checks"]["egress"] = {"registry": "ok", "registryViaProxy": "ok"}
        return snap

    # ---- production -------------------------------------------------------------------------------------
    def incidents(self, cust: Customer) -> list[Incident]:
        """Everything that will go wrong for this customer over the horizon, whenever they go live."""
        out: list[Incident] = []
        for t, spec in sorted(self.cfg["incidents"].items()):
            if t.startswith("_"):
                continue
            only = spec.get("onlyIf")
            if only == "gpu" and not cust.gpu or only == "airgapped" and not cust.airgapped:
                continue
            r = keyed(self.seed, "incidents", cust.id, t)
            day, k = 0.0, 0
            rate = spec["rate"] / 30.0
            while True:
                day += r.expovariate(rate)
                if day > self.cfg["horizonDays"]:
                    break
                ri = keyed(self.seed, "incident", cust.id, t, k)
                out.append(Incident(
                    id=f"{cust.id}-{t}-{k}", customer=cust.id, type=t, day=round(day, 3),
                    preventable=ri.random() < spec["preventable"], fix_minutes=tri(ri, spec["fixMinutes"]),
                    customer_notices_minutes=tri(ri, self.cfg["customerNoticesMinutes"]),
                    alert_minutes=tri(ri, self.cfg["alertMinutes"]),
                    evidence=tuple(self._evidence(t, ri)),
                ))
                k += 1
        return sorted(out, key=lambda x: x.day)

    def _evidence(self, t: str, r) -> list[tuple[str, str]]:
        sig = SIGNATURES[t]
        lines: list[tuple[str, str]] = []
        if r.random() < self.cfg["signatureShown"]:
            lines.append(r.choice(sig))
        lines.extend(r.sample(SYMPTOMS[t], k=min(2, len(SYMPTOMS[t]))))
        while r.random() < self.cfg["noiseLineRate"]:
            lines.append(r.choice(NOISE))
        r.shuffle(lines)
        return lines

    def releases(self) -> list[Release]:
        rc = self.cfg["releases"]
        out, day, k = [], rc["firstDay"], 0
        while day <= self.cfg["horizonDays"]:
            r = keyed(self.seed, "release", k)
            breaks = r.choice(rc["features"]) if r.random() < rc["breakChance"] else None
            out.append(Release(version=f"2.{4 + k}.0", day=day, breaks_on=breaks, declared=breaks is not None and r.random() < rc["declaredShare"],
                               rollback_minutes=tri(r, rc["rollbackMinutes"])))
            day += rc["everyDays"]
            k += 1
        return out


# Evidence a responder would see. (component, line)
SIGNATURES = {
    "cert_expiry": [("ingress", "x509: certificate has expired or is not yet valid"),
                    ("api", "remote error: tls: expired certificate")],
    "pvc_disk_full": [("vector-store", "No space left on device"),
                      ("alert", "KubePersistentVolumeFillingUp hep/vector-store-data 97% used")],
    "idp_key_rotation": [("api", "token signature verification failed: kid not found in JWKS"),
                         ("api", "unable to verify JWT: unknown key id")],
    "gpu_node_lost": [("node", "NVRM: Xid 79, GPU has fallen off the bus"),
                      ("node", "Node gpu-0 status is now: NodeNotReady")],
    "oom_on_ingest": [("indexer", "Container indexer terminated: OOMKilled (exit code 137)"),
                      ("indexer", "Last State: Terminated Reason: OOMKilled")],
    "upstream_llm_slow": [("traces", "span llm.generate p95 9.8s, objective 2.0s"),
                          ("api", "upstream model endpoint latency above 8s for 10m")],
    "image_pull_failure": [("kubelet", "Failed to pull image registry mirror: manifest unknown"),
                           ("kubelet", "Back-off pulling image: ImagePullBackOff, not found in mirror")],
}
SYMPTOMS = {
    "cert_expiry": [("alert", "HEPHighErrorRate 5xx ratio 0.41"), ("api", "401 Unauthorized from login callback"), ("ingress", "TLS handshake error")],
    "pvc_disk_full": [("indexer", "ingestion batch failed: write error"), ("alert", "HEPIngestErrors rising"), ("api", "500 Internal Server Error on /files")],
    "idp_key_rotation": [("api", "401 Unauthorized from login callback"), ("alert", "HEPHighErrorRate 4xx ratio 0.37"), ("ingress", "TLS handshake error")],
    "gpu_node_lost": [("scheduler", "0/6 nodes are available: Insufficient nvidia.com/gpu"), ("alert", "HEPLatencyBudgetBurn p95 above objective"), ("api", "request timeout after 30s")],
    "oom_on_ingest": [("alert", "HEPIngestLag 45m"), ("indexer", "Back-off restarting failed container"), ("indexer", "ingestion batch failed: write error")],
    "upstream_llm_slow": [("alert", "HEPLatencyBudgetBurn p95 above objective"), ("api", "request timeout after 30s"), ("api", "retrying generation call")],
    "image_pull_failure": [("scheduler", "pod hep-api-7c9 Pending"), ("alert", "HEPPodsNotReady"), ("api", "503 Service Unavailable")],
}
NOISE = [
    ("batch", "Container report-cron terminated: OOMKilled (exit code 137)"),
    ("node", "Node cpu-2 status is now: NodeReady"),
    ("ingress", "TLS handshake error"),
    ("api", "retrying generation call"),
    ("monitoring", "prometheus scrape timeout for kube-state-metrics"),
]

