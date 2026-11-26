"""Upgrade waves across customers: block what the release notes say cannot run, then upgrade one canary for every
feature the estate has before everyone else, and stop if a canary breaks."""
from __future__ import annotations


def compatible(customer: dict, manifest: dict) -> str | None:
    """Reason the release cannot go to this customer, or None."""
    if customer.get("k8sMinor", 99) < manifest.get("minK8sMinor", 0):
        return f"needs Kubernetes 1.{manifest['minK8sMinor']}, cluster runs 1.{customer['k8sMinor']}"
    bad = sorted(set(manifest.get("incompatible", [])) & set(customer.get("features", [])))
    if bad:
        return f"release notes: not supported with {', '.join(bad)}"
    return None


def plan(inventory: list[dict], manifest: dict) -> dict:
    """inventory: [{name, features, k8sMinor, sector}] of live customers."""
    blocked, eligible = {}, []
    for c in sorted(inventory, key=lambda c: c["name"]):
        why = compatible(c, manifest)
        if why:
            blocked[c["name"]] = why
        else:
            eligible.append(c)
    # Canaries: greedily cover every feature present, preferring enterprise customers (shorter change windows) with
    # the most features, so a break shows on one customer per feature, not on all of them.
    want = set().union(*[set(c["features"]) for c in eligible]) if eligible else set()
    canaries, covered = [], set()
    pool = list(eligible)
    while covered != want:
        best = max(pool, key=lambda c: (len(set(c["features"]) - covered), c.get("sector") != "public", c["name"]))
        if not set(best["features"]) - covered:
            break
        canaries.append(best)
        covered |= set(best["features"])
        pool.remove(best)
    if not canaries and eligible:
        canaries = [eligible[0]]
    rest = [c for c in eligible if c not in canaries]
    return {"version": manifest.get("version"), "blocked": blocked,
            "waves": [[c["name"] for c in canaries], [c["name"] for c in rest]] if rest else [[c["name"] for c in canaries]]}
