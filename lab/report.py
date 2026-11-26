"""Gates, the README dashboard and REPORT.md, all from reports/. Never edit the output by hand."""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def at(d: dict, path: str):
    for p in path.split("."):
        d = d[p]
    return d


def gates(res: dict) -> list[dict]:
    out = []
    for g in json.loads((ROOT / "config/lab/gates.json").read_text())["gates"]:
        v = at(res, g["path"])
        limit = at(res, g["ref"]) * g["factor"] if "ref" in g else g["value"]
        ok = v <= limit + 1e-9 if g["op"] == "<=" else v >= limit - 1e-9
        out.append({"id": g["id"], "text": g["text"], "value": round(v, 4), "op": g["op"], "limit": round(limit, 4), "pass": ok})
    return out


def pct(x: float) -> str:
    return f"{x * 100:.0f}%"


def num(x: float, d: int = 1) -> str:
    return f"{x:,.{d}f}"


DESIGN_ORDER = ["checklist", "agent_unchecked", "platform", "no_preflight", "no_render", "no_readiness", "all_at_once", "rca_unchecked"]
BLOCKER_LABELS = {
    "dns_record_missing": "DNS record missing", "egress_proxy_required": "Egress only through a proxy", "external_secrets_required": "Secrets must come from an external store",
    "gpu_capacity_short": "Fewer GPUs than the spec", "gpu_driver_too_old": "NVIDIA driver too old", "gpu_operator_missing": "GPU Operator missing",
    "ingress_class_missing": "No default IngressClass", "mirror_missing_images": "Images missing from the mirror", "network_default_deny": "Default-deny NetworkPolicy",
    "no_default_storageclass": "No default StorageClass", "oidc_groups_claim_missing": "Token lacks the groups claim", "oidc_issuer_unreachable": "IdP unreachable from the cluster",
    "private_ca_untrusted": "IdP signed by a private CA", "psa_restricted": "Pod Security: restricted", "quota_too_low": "ResourceQuota below the profile",
    "registry_unreachable": "Registry or mirror unreachable", "rwx_storage_missing": "No ReadWriteMany storage",
}


def dashboard(dev: dict, held: dict | None) -> str:
    d = dev["designs"]
    b, p, a = d["checklist"], d["platform"], d["all_at_once"]
    ds = dev["daysSaved"]
    s = [
        f"Dev seeds {', '.join(map(str, dev['seeds']))}: per seed {dev['perSeed']['engagements']} customer engagements across EKS, GKE, AKS, STACKIT and on-prem "
        f"(many air-gapped), {dev['perSeed']['blockers']:.0f} hidden environment blockers and {dev['perSeed']['incidents']:.0f} production incidents over 28 weeks. "
        "Every design lands the same customers with the same luck.",
        "",
        "| | | |",
        "|---|---|---|",
        f"| **{num(b['daysToLiveMedian'], 0)} → {num(p['daysToLiveMedian'], 0)} days**<br>Median kickoff to live<br><sub>{ds['medianDaysSaved']:.0f} days saved per engagement, 90% interval {ds['ci90'][0]:.0f}–{ds['ci90'][1]:.0f}</sub> "
        f"| **{pct(b['knownBeforeInstall'])} → {pct(p['knownBeforeInstall'])}**<br>Blockers known before install day<br><sub>{pct(p['probeFound'])} found by the probe itself; {p['falseAlarms']:.0f} false alarms</sub> "
        f"| **{num(b['failedInstallsPerEngagement'], 1)} → {num(p['failedInstallsPerEngagement'], 2)}**<br>Failed install attempts per engagement<br><sub>{pct(p['renderedShare'])} of blockers fixed by rendered config, not the customer</sub> |",
        f"| **{num(b['hoursToLive'], 0)} → {num(p['hoursToLive'], 0)} h**<br>Engineer hours per engagement to live<br><sub>more engagements in parallel per engineer</sub> "
        f"| **{num(b['incidentMinutesPerCustomerMonth'], 0)} → {num(p['incidentMinutesPerCustomerMonth'], 0)} min**<br>Customer-visible incident minutes per customer-month<br><sub>{pct(p['incidentsPrevented'])} of incidents prevented by proactive alerts</sub> "
        f"| **{num(a['releaseHits'], 1)} → {num(p['releaseHits'], 1)}**<br>Customers hit by a bad release, per seed<br><sub>upgrading everyone at once vs canary waves with compatibility checks</sub> |",
        "",
        "### Every design",
        "",
        "| Design | Days to live (median / p90) | Known before install | Failed installs | Engineer hours to live | Incident min / customer-month | Wrong causes acted on / 100 | Bad-release hits |",
        "|---|--:|--:|--:|--:|--:|--:|--:|",
    ]
    for k in DESIGN_ORDER:
        m = d[k]
        name = f"**{dev['labels'][k]}**" if k == "platform" else dev["labels"][k]
        s.append(f"| {name} | {num(m['daysToLiveMedian'], 0)} / {num(m['daysToLiveP90'], 0)} | {pct(m['knownBeforeInstall'])} | {num(m['failedInstallsPerEngagement'], 2)} | "
                 f"{num(m['hoursToLive'], 0)} | {num(m['incidentMinutesPerCustomerMonth'], 0)} | {num(m['wrongCauseActedPer100'], 1)} | {num(m['releaseHits'], 1)} |")
    s += ["", "### What the preflight finds", "", "| Blocker | Engagements with it | Found by the probe | Fixed by |", "|---|--:|--:|---|"]
    for k, v in sorted(dev["preflightByBlocker"].items(), key=lambda kv: -kv[1]["cases"]):
        s.append(f"| {BLOCKER_LABELS.get(k, k)} | {v['cases']} | {pct(v['probeFound'])} | {'rendered config' if v['rendered'] else 'the customer, with a runbook'} |")
    s += ["", "The probe cannot see what restricted RBAC hides (nodes, GPUs); for those it asks the customer a targeted question instead of guessing.", "",
          "### Gates", "", "| Gate | Dev seeds | Held-out seeds |", "|---|---|---|"]
    gh = {g["id"]: g for g in gates(held)} if held else {}
    for g in gates(dev):
        h = gh.get(g["id"])
        hs = f"{'pass' if h['pass'] else 'FAIL'} ({h['value']} {h['op']} {h['limit']})" if h else "not run"
        s.append(f"| {g['text']} | {'pass' if g['pass'] else 'FAIL'} ({g['value']} {g['op']} {g['limit']}) | {hs} |")
    if held:
        hd = held["designs"]
        s += ["", f"Held-out seeds {', '.join(map(str, held['seeds']))} ran once, after the gates were frozen (`reports/heldout.lock`): "
              f"median days to live {num(hd['checklist']['daysToLiveMedian'], 0)} → {num(hd['platform']['daysToLiveMedian'], 0)}, "
              f"blockers known before install {pct(hd['checklist']['knownBeforeInstall'])} → {pct(hd['platform']['knownBeforeInstall'])}, "
              f"incident minutes {num(hd['checklist']['incidentMinutesPerCustomerMonth'], 0)} → {num(hd['platform']['incidentMinutesPerCustomerMonth'], 0)} per customer-month."]
    return "\n".join(s)


def full(dev: dict, held: dict | None) -> str:
    out = ["# Lab report", "", "Generated by `python -m lab report` from `reports/dev.json` and `reports/heldout.json`.", "", "## Dev seeds", "", dashboard(dev, held), ""]
    out += ["## All metrics, dev seeds", "", "| Design | " + " | ".join(dev["designs"]["platform"].keys()) + " |", "|---|" + "--:|" * len(dev["designs"]["platform"])]
    for k in DESIGN_ORDER:
        out.append(f"| {k} | " + " | ".join(str(v) for v in dev["designs"][k].values()) + " |")
    if held:
        out += ["", "## All metrics, held-out seeds", "", "| Design | " + " | ".join(held["designs"]["platform"].keys()) + " |", "|---|" + "--:|" * len(held["designs"]["platform"])]
        for k in DESIGN_ORDER:
            out.append(f"| {k} | " + " | ".join(str(v) for v in held["designs"][k].values()) + " |")
    return "\n".join(out) + "\n"
