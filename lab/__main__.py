"""python -m lab dev [--check] | heldout | gate | report | estate"""
from __future__ import annotations

import hashlib
import json
import sys
from datetime import UTC, datetime

from lab import report
from lab.designs import BY_ID
from lab.run import run
from lab.study import study

ROOT = report.ROOT
CONFIG = ["config/lab/world.json", "config/lab/seeds.json", "config/lab/gates.json", "config/platform.json"]


def dump(x) -> str:
    return json.dumps(x, indent=2, sort_keys=False) + "\n"


def config_hash() -> str:
    h = hashlib.sha256()
    for f in CONFIG:
        h.update((ROOT / f).read_bytes())
    return h.hexdigest()[:16]


def seeds(name: str) -> list[int]:
    return json.loads((ROOT / "config/lab/seeds.json").read_text())[name]


def print_gates(name: str, res: dict) -> bool:
    ok = True
    for g in report.gates(res):
        ok &= g["pass"]
        print(f"{name} {'pass' if g['pass'] else 'FAIL'} {g['id']}: {g['value']} {g['op']} {g['limit']}")
    return ok


def cmd_dev(check: bool) -> int:
    out = dump(study(seeds("dev")))
    p = ROOT / "reports/dev.json"
    if check:
        if not p.exists() or p.read_text() != out:
            print("reports/dev.json does not reproduce; run `python -m lab dev` and commit it")
            return 1
        print("dev results reproduce exactly")
        return 0 if print_gates("dev", json.loads(out)) else 1
    p.parent.mkdir(exist_ok=True)
    p.write_text(out)
    return 0 if print_gates("dev", json.loads(out)) else 1


def cmd_heldout() -> int:
    lock = ROOT / "reports/heldout.lock"
    if lock.exists():
        print(f"held-out seeds already ran ({lock.read_text().strip()}); they run once")
        return 1
    res = study(seeds("heldout"))
    (ROOT / "reports/heldout.json").write_text(dump(res))
    lock.write_text(f"ran {datetime.now(UTC).strftime('%Y-%m-%dT%H:%M:%SZ')} on config {config_hash()}\n")
    print_gates("heldout", res)
    return 0


def cmd_gate() -> int:
    ok = print_gates("dev", json.loads((ROOT / "reports/dev.json").read_text()))
    hp = ROOT / "reports/heldout.json"
    if hp.exists():
        print_gates("heldout", json.loads(hp.read_text()))
    return 0 if ok else 1


def cmd_report() -> int:
    dev = json.loads((ROOT / "reports/dev.json").read_text())
    hp = ROOT / "reports/heldout.json"
    held = json.loads(hp.read_text()) if hp.exists() else None
    (ROOT / "REPORT.md").write_text(report.full(dev, held))
    readme = (ROOT / "README.md").read_text()
    a, b = "<!-- results:start -->", "<!-- results:end -->"
    i, j = readme.index(a), readme.index(b)
    (ROOT / "README.md").write_text(readme[: i + len(a)] + "\n" + report.dashboard(dev, held) + "\n" + readme[j:])
    web = {"dev": dev, "heldout": held, "gates": {"dev": report.gates(dev), "heldout": report.gates(held) if held else []}}
    (ROOT / "console/data/results.json").write_text(dump(web))
    (ROOT / "console/data/estate.json").write_text(dump(estate_board(seeds("dev")[0])))
    print("wrote REPORT.md, the README dashboard, console/data/results.json and console/data/estate.json")
    return 0


def estate_board(seed: int) -> dict:
    """The engagement board the console shows: one seed, the platform design, as a solution engineer would see it."""
    res = run(seed, BY_ID["platform"])
    est = res["estate"]
    rows = []
    for c in est.customers:
        e = res["engagements"][c.id]
        rows.append({
            "id": c.id, "name": c.name, "target": c.target, "distribution": c.distribution, "airgapped": c.airgapped,
            "sector": "public" if c.public else "enterprise", "gpus": c.gpu,
            "kickoff": round(e.kickoff, 1), "probe": round(e.kickoff + c.probe_access_days, 1),
            "installed": next(ev["day"] for ev in e.events if ev["what"] == "installed"),
            "live": None if e.golive is None else round(e.golive, 1),
            "daysToLive": None if e.golive is None else round(e.golive - e.kickoff, 1),
            "failedInstalls": e.failed_installs,
            "findings": [{"code": f["code"], "severity": f["severity"], "stage": f["stage"], "resolution": f["resolution"], "message": f["message"], "runbook": f["runbook"]}
                         for f in e.findings],
            "incidents": e.incidents, "prevented": e.prevented, "incidentMinutes": round(e.incident_minutes + e.release_minutes, 0),
        })
    return {"seed": seed, "design": "platform", "horizonDays": est.cfg["horizonDays"], "customers": rows}


def main(argv: list[str]) -> int:
    if not argv:
        print(__doc__)
        return 2
    cmd = argv[0]
    if cmd == "dev":
        return cmd_dev("--check" in argv)
    if cmd == "heldout":
        return cmd_heldout()
    if cmd == "gate":
        return cmd_gate()
    if cmd == "report":
        return cmd_report()
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
