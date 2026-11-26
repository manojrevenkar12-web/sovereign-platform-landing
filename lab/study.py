"""Every design on every seed, averaged; plus the preflight's record per blocker and a paired bootstrap on days to live."""
from __future__ import annotations

import statistics
from collections import defaultdict

from lab.designs import BY_ID, DESIGNS
from lab.run import metrics, run
from landing import preflight
from world.rng import keyed


def study(seeds: list[int]) -> dict:
    per = defaultdict(list)
    paired: list[tuple[float, float]] = []
    by_blocker: dict[str, dict] = defaultdict(lambda: {"cases": 0, "probe": 0, "before": 0, "rendered": 0})
    estates = {"engagements": 0, "blockers": 0, "incidents": 0}
    for seed in seeds:
        results = {d.id: run(seed, d) for d in DESIGNS}
        for d in DESIGNS:
            per[d.id].append(metrics(results[d.id]))
        base, plat = results["checklist"]["engagements"], results["platform"]["engagements"]
        for cid in base:
            if base[cid].golive is not None and plat[cid].golive is not None:
                paired.append((base[cid].golive - base[cid].kickoff, plat[cid].golive - plat[cid].kickoff))
        est = results["platform"]["estate"]
        estates["engagements"] += len(est.customers)
        for c in est.customers:
            estates["blockers"] += len(c.blockers)
            estates["incidents"] += len(est.incidents(c))
            e = plat[c.id]
            found = {f["code"] for f in e.findings if f["severity"] == "blocker"}
            for bid, b in c.blockers.items():
                s = by_blocker[bid]
                s["cases"] += 1
                s["probe"] += bid in found
                s["rendered"] += bid in preflight.RENDERED and b.vendor_configurable
    designs = {}
    for d in DESIGNS:
        keys = per[d.id][0].keys()
        designs[d.id] = {k: (round(statistics.mean(m[k] for m in per[d.id]), 4) if per[d.id][0][k] is not None else None) for k in keys}
    return {
        "seeds": seeds,
        "perSeed": {"engagements": estates["engagements"] // len(seeds), "blockers": round(estates["blockers"] / len(seeds), 1),
                    "incidents": round(estates["incidents"] / len(seeds), 1)},
        "designs": designs,
        "labels": {d.id: d.label for d in DESIGNS},
        "preflightByBlocker": {k: {"cases": v["cases"], "probeFound": round(v["probe"] / v["cases"], 4), "rendered": v["rendered"] > 0}
                               for k, v in sorted(by_blocker.items())},
        "daysSaved": _bootstrap(paired, seeds),
    }


def _bootstrap(pairs: list[tuple[float, float]], seeds: list[int]) -> dict:
    diffs = [a - b for a, b in pairs]
    r = keyed(sum(seeds), "bootstrap")
    meds = []
    for _ in range(2000):
        sample = [diffs[r.randrange(len(diffs))] for _ in diffs]
        meds.append(statistics.median(sample))
    meds.sort()
    return {"medianDaysSaved": round(statistics.median(diffs), 2), "ci90": [round(meds[100], 2), round(meds[1899], 2)], "pairs": len(diffs)}


assert "platform" in BY_ID and "checklist" in BY_ID
