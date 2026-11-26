"""One design, one estate: every engagement from kickoff to go-live, then production and upgrades to the horizon.

The lab is the only place where the platform's output meets the world's truth. The platform code it calls
(preflight, render, readiness, waves, rca) is the same code the CLI runs against a real cluster.
"""
from __future__ import annotations

import math
import statistics
from dataclasses import dataclass, field

from lab.designs import Design
from lab.sim_model import SimModel
from landing import preflight, rca, readiness, waves
from landing import settings as settings_mod
from world.estate import Customer, Estate
from world.rng import keyed, tri

STAGE_INDEX = {s: i for i, s in enumerate(preflight.STAGES)}
HOURS = {"kickoff": 6, "questionnaire": 3, "preflight": 2, "ask": 0.5, "manual_fix": 3, "rendered_fix": 0.5, "customer_fix": 1.5,
         "failed_attempt": 6, "install": 4, "readiness_manual": 16, "readiness_generated": 3, "upgrade_manual": 1.5, "upgrade_wave": 0.3,
         "ticket": 0.5}
ENGINEER_RCA = {"accuracy": 0.88, "minutes": [45, 90, 180]}
# An escalation from the checker arrives with the verified lines and the reasons the cause was refused.
ENGINEER_ASSISTED = {"accuracy": 0.93, "minutes": [20, 40, 90]}
REWORK_MINUTES = [60, 120, 240]
NOTES_READ = 0.7


@dataclass
class Engagement:
    customer: str
    kickoff: float
    golive: float | None
    blockers: int
    known_before_install: int
    probe_found: int
    false_alarms: int
    failed_installs: int
    hours_to_golive: float
    rendered: int = 0
    customer_actions: int = 0
    asked: int = 0
    incidents: int = 0
    prevented: int = 0
    incident_minutes: float = 0.0
    live_months: float = 0.0
    rca_right: int = 0
    rca_wrong_acted: int = 0
    rca_to_engineer: int = 0
    release_hits: int = 0
    release_minutes: float = 0.0
    ops_hours: float = 0.0
    events: list = field(default_factory=list)


def _window(t: float, every: int) -> float:
    return math.ceil(t / every - 1e-9) * every


def engagement(est: Estate, cust: Customer, d: Design, cfg: dict) -> Engagement:
    w = est.cfg
    t0 = cust.kickoff_day
    spec = cust.spec()
    hours = HOURS["kickoff"] + HOURS["questionnaire"]
    known: dict[str, float] = {b: t0 + 3 for b, x in cust.blockers.items() if x.questionnaire_caught}
    probe_found = false_alarms = asked = 0
    findings = []
    if d.preflight:
        tp = t0 + cust.probe_access_days
        hours += HOURS["preflight"]
        findings = preflight.run(est.snapshot(cust), spec, cfg)
        for f in findings:
            if f.severity == "blocker":
                if f.code in cust.blockers:
                    probe_found += 1
                    known[f.code] = min(known.get(f.code, math.inf), tp)
                else:
                    false_alarms += 1
            else:
                asked += 1
                hours += HOURS["ask"]
                for code in f.covers:
                    b = cust.blockers.get(code)
                    if b and b.targeted_caught:
                        known[code] = min(known.get(code, math.inf), tp + 2)
    rendered_codes = preflight.RENDERED if d.render else set()
    resolved: dict[str, float] = {}
    manual_error: set[str] = set()
    rendered_n = customer_n = 0

    def resolve(bid: str, day: float) -> float:
        nonlocal hours, rendered_n, customer_n
        b = cust.blockers[bid]
        if bid in rendered_codes and b.vendor_configurable:
            rendered_n += 1
            hours += HOURS["rendered_fix"]
            return day + (1.0 if bid in ("private_ca_untrusted", "mirror_missing_images") else 0.25)
        if b.vendor_configurable:
            hours += HOURS["manual_fix"]
            if b.manual_config_error:
                manual_error.add(bid)
            return day + 1.0
        customer_n += 1
        hours += HOURS["customer_fix"]
        return day + b.customer_fix_days

    for bid, day in sorted(known.items()):
        resolved[bid] = resolve(bid, day)
    t = _window(max([t0 + w["plannedInstallDay"]] + list(resolved.values())), cust.install_every_days)
    if d.preflight:
        # Probe again the day before the install window: fixes made since may uncover what they were hiding.
        hours += 1
        fixed = frozenset(b for b, r in resolved.items() if r <= t - 1 + 1e-9)
        for f in preflight.run(est.snapshot(cust, fixed=fixed), spec, cfg):
            if f.severity == "blocker" and f.code in cust.blockers and f.code not in known:
                probe_found += 1
                known[f.code] = t - 1
                resolved[f.code] = resolve(f.code, t - 1)
        t = _window(max([t] + list(resolved.values())), cust.install_every_days)
    known_before = len(known)
    failed = 0
    for _ in range(30):
        failing = [b for b in cust.blockers if b not in resolved or resolved[b] > t + 1e-9 or b in manual_error]
        if not failing:
            break
        failed += 1
        hours += HOURS["failed_attempt"]
        stage = min(STAGE_INDEX[cust.blockers[b].stage] for b in failing)
        latest = t
        for bid in failing:
            if STAGE_INDEX[cust.blockers[bid].stage] != stage:
                continue
            if bid in manual_error:
                manual_error.discard(bid)
                resolved[bid] = t + 1
                hours += 2
            elif bid not in known:
                known[bid] = t
                resolved[bid] = resolve(bid, t)
                manual_error.discard(bid)  # a fix made with the failure in front of you is right
            latest = max(latest, resolved[bid])
        t = _window(max(latest, t + 1), cust.install_every_days)
    hours += HOURS["install"] + (HOURS["readiness_generated"] if d.readiness else HOURS["readiness_manual"])
    golive = t + cust.acceptance_days + (0.5 if d.readiness else 2.0)
    e = Engagement(cust.id, t0, golive if golive <= w["horizonDays"] else None, len(cust.blockers), known_before, probe_found,
                   false_alarms, failed, round(hours, 2), rendered_n, customer_n, asked)
    e.events = [{"day": round(t0, 1), "what": "kickoff"}, {"day": round(t, 1), "what": "installed"}, {"day": round(golive, 1), "what": "live"}]
    e.findings = [f.to_dict() for f in findings]  # type: ignore[attr-defined]
    return e


def production(est: Estate, cust: Customer, e: Engagement, d: Design, model: SimModel, cfg: dict) -> None:
    if e.golive is None:
        return
    e.live_months = (est.cfg["horizonDays"] - e.golive) / 30
    for inc in est.incidents(cust):
        if inc.day <= e.golive:
            continue
        e.incidents += 1
        if d.readiness and inc.preventable and inc.type in readiness.PROACTIVE:
            e.prevented += 1
            e.ops_hours += HOURS["ticket"]
            continue
        detect = inc.alert_minutes if d.readiness else inc.customer_notices_minutes
        ev = list(inc.evidence)
        right, minutes, acted = _triage(est.seed, inc, ev, d, model, cfg, e)
        rework = 0.0
        if not right and acted:
            e.rca_wrong_acted += 1
            rework = tri(keyed(est.seed, "rework", inc.id), REWORK_MINUTES)
        elif right:
            e.rca_right += 1
        e.incident_minutes += detect + minutes + inc.fix_minutes + rework


def _triage(seed: int, inc, ev, d: Design, model: SimModel, cfg: dict, e: Engagement) -> tuple[bool, float, bool]:
    def engineer(assisted: bool = False) -> tuple[bool, float, bool]:
        r = keyed(seed, "engineer", inc.id)
        p = ENGINEER_ASSISTED if assisted else ENGINEER_RCA
        right = r.random() < p["accuracy"]
        minutes = tri(r, p["minutes"])
        e.ops_hours += minutes / 60
        return right, minutes, True

    if d.rca == "manual":
        return engineer()
    prop = model.propose(inc.id, inc.type, ev)
    e.ops_hours += 0.2
    if d.rca == "unchecked":
        return prop.cause == inc.type, 10.0, True
    v = rca.check(ev, prop, cfg)
    if v.accepted:
        return v.cause == inc.type, 10.0, True
    e.rca_to_engineer += 1
    right, minutes, acted = engineer(assisted=True)
    return right, minutes + 10.0, acted


def upgrades(est: Estate, custs: list[Customer], engs: dict[str, Engagement], d: Design) -> dict:
    out = {"releases": 0, "breaking": 0, "hits": 0, "blocked": 0}
    for rel in est.releases():
        live = [c for c in custs if engs[c.id].golive is not None and engs[c.id].golive <= rel.day]
        if not live:
            continue
        out["releases"] += 1
        for c in live:
            engs[c.id].ops_hours += HOURS["upgrade_wave"] if d.waves else HOURS["upgrade_manual"]
        if rel.breaks_on is None:
            continue
        out["breaking"] += 1
        affected = [c for c in live if rel.breaks_on in c.features]
        if d.waves:
            manifest = {"version": rel.version, "incompatible": [rel.breaks_on] if rel.declared else []}
            inv = [{"name": c.id, "features": sorted(c.features), "k8sMinor": c.k8s_minor, "sector": "public" if c.public else "enterprise"} for c in live]
            p = waves.plan(inv, manifest)
            out["blocked"] += len(p["blocked"])
            canary = set(p["waves"][0]) if p["waves"] else set()
            hits = [] if rel.declared else [c for c in affected if c.id in canary]
        else:
            hits = [c for c in affected if not (rel.declared and keyed(est.seed, "notes", rel.version, c.id).random() < NOTES_READ)]
        for c in hits:
            r = keyed(est.seed, "release-hit", rel.version, c.id)
            detect = tri(r, est.cfg["alertMinutes"]) if d.readiness else tri(r, est.cfg["customerNoticesMinutes"])
            engs[c.id].release_hits += 1
            engs[c.id].release_minutes += detect + rel.rollback_minutes
            out["hits"] += 1
    return out


def run(seed: int, d: Design, cfg: dict | None = None) -> dict:
    cfg = cfg or settings_mod.load()
    est = Estate(seed)
    model = SimModel(seed)
    engs = {}
    for c in est.customers:
        e = engagement(est, c, d, cfg)
        production(est, c, e, d, model, cfg)
        engs[c.id] = e
    up = upgrades(est, est.customers, engs, d)
    return {"estate": est, "engagements": engs, "upgrades": up}


def metrics(res: dict) -> dict:
    engs = list(res["engagements"].values())
    live = [e for e in engs if e.golive is not None]
    days = sorted(e.golive - e.kickoff for e in live)
    blockers = sum(e.blockers for e in engs)
    months = sum(e.live_months for e in live)
    acted = sum(e.rca_right + e.rca_wrong_acted for e in engs)
    triaged = sum(e.incidents - e.prevented for e in engs)
    return {
        "engagements": len(engs),
        "liveByHorizon": round(len(live) / len(engs), 4),
        "daysToLiveMedian": round(statistics.median(days), 2) if days else None,
        "daysToLiveP90": round(days[min(len(days) - 1, int(0.9 * len(days)))], 2) if days else None,
        "blockersPerEngagement": round(blockers / len(engs), 3),
        "knownBeforeInstall": round(sum(e.known_before_install for e in engs) / max(1, blockers), 4),
        "probeFound": round(sum(e.probe_found for e in engs) / max(1, blockers), 4),
        "falseAlarms": sum(e.false_alarms for e in engs),
        "failedInstallsPerEngagement": round(sum(e.failed_installs for e in engs) / len(engs), 3),
        "hoursToLive": round(statistics.mean(e.hours_to_golive for e in engs), 2),
        "renderedShare": round(sum(e.rendered for e in engs) / max(1, blockers), 4),
        "incidentMinutesPerCustomerMonth": round((sum(e.incident_minutes + e.release_minutes for e in live)) / max(months, 1e-9), 2),
        "incidentsPrevented": round(sum(e.prevented for e in engs) / max(1, sum(e.incidents for e in engs)), 4),
        "wrongCauseActedPer100": round(100 * sum(e.rca_wrong_acted for e in engs) / max(1, triaged), 2),
        "rcaRight": round(sum(e.rca_right for e in engs) / max(1, acted), 4),
        "toEngineer": round(sum(e.rca_to_engineer for e in engs) / max(1, triaged), 4),
        "releaseHits": res["upgrades"]["hits"],
        "breakingReleases": res["upgrades"]["breaking"],
        "opsHoursPerCustomerMonth": round(sum(e.ops_hours for e in live) / max(months, 1e-9), 3),
    }
