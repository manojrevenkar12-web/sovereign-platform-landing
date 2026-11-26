"""landing: land a self-hosted RAG platform in a customer's cluster.

  landing validate  SPEC
  landing probe     SPEC [--namespace hep] [--image IMG] [--no-checks] [-o snapshot.json]
  landing preflight SPEC SNAPSHOT [--json] [--fail-on-blockers]
  landing render    SPEC SNAPSHOT --out DIR
  landing waves     INVENTORY MANIFEST
  landing rca       EVIDENCE [--model rules|claude]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import yaml

from landing import preflight, rca, readiness, render, waves
from landing import spec as spec_mod


def _load_json(p: str) -> dict:
    return json.loads(Path(p).read_text())


def cmd_preflight(a) -> int:
    spec = spec_mod.load(a.spec)
    findings = preflight.run(_load_json(a.snapshot), spec)
    if a.json:
        print(json.dumps({"summary": preflight.summary(findings), "findings": [f.to_dict() for f in findings]}, indent=2))
    else:
        if not findings:
            print("No blockers found. Ready to install.")
        for f in findings:
            tag = {"rendered": "we fix", "customer": "customer", "ask": "ask"}[f.resolution]
            print(f"{f.stage:9} {f.severity:8} {tag:9} {f.code}: {f.message}")
        s = preflight.summary(findings)
        print(f"\n{s['blockers']} blockers ({s['rendered']} fixed by rendered config, {s['customer']} for the customer), {s['ask']} questions to ask.")
    blocking = [f for f in findings if f.severity == "blocker" and f.resolution == "customer"]
    return 1 if a.fail_on_blockers and blocking else 0


def cmd_render(a) -> int:
    spec = spec_mod.load(a.spec)
    snap = _load_json(a.snapshot)
    findings = preflight.run(snap, spec)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "values.yaml").write_text(yaml.safe_dump(render.values(spec, findings, snap), sort_keys=False))
    (out / "plan.json").write_text(json.dumps(render.plan(findings), indent=2) + "\n")
    (out / "terraform.tfvars.json").write_text(json.dumps(render.tfvars(spec), indent=2) + "\n")
    rules = readiness.rules(spec)
    (out / "prometheus-rules.yaml").write_text(yaml.safe_dump(rules, sort_keys=False))
    (out / "rules.promtool.yaml").write_text(yaml.safe_dump({"groups": rules["spec"]["groups"]}, sort_keys=False))
    (out / "dashboard.json").write_text(json.dumps(readiness.dashboard(spec), indent=2) + "\n")
    if spec.get("airgapped"):
        (out / "mirror-sync.sh").write_text(render.mirror_sync_script(spec))
    print(f"wrote {', '.join(sorted(p.name for p in out.iterdir()))} to {out}")
    return 0


def cmd_probe(a) -> int:
    from landing import probe
    spec = spec_mod.load(a.spec)
    snap = probe.collect(spec, a.namespace, run_checks=not a.no_checks, image=a.image)
    text = json.dumps(snap, indent=2) + "\n"
    if a.o:
        Path(a.o).write_text(text)
        print(f"wrote {a.o}")
    else:
        print(text)
    return 0


def cmd_waves(a) -> int:
    print(json.dumps(waves.plan(_load_json(a.inventory)["customers"], _load_json(a.manifest)), indent=2))
    return 0


def cmd_rca(a) -> int:
    ev = [tuple(x) for x in _load_json(a.evidence)["evidence"]]
    model = rca.ClaudeModel() if a.model == "claude" else rca.RulesModel()
    prop = model.propose(ev)
    v = rca.check(ev, prop)
    print(json.dumps({"proposal": None if prop is None else {"cause": prop.cause, "quotes": prop.quotes},
                      "accepted": v.accepted, "cause": v.cause, "reasons": v.reasons, "runbook": v.runbook}, indent=2))
    return 0 if v.accepted else 3


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="landing", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("validate")
    p.add_argument("spec")
    p = sub.add_parser("probe")
    p.add_argument("spec")
    p.add_argument("--namespace", default="hep")
    p.add_argument("--image")
    p.add_argument("--no-checks", action="store_true")
    p.add_argument("-o")
    p = sub.add_parser("preflight")
    p.add_argument("spec")
    p.add_argument("snapshot")
    p.add_argument("--json", action="store_true")
    p.add_argument("--fail-on-blockers", action="store_true")
    p = sub.add_parser("render")
    p.add_argument("spec")
    p.add_argument("snapshot")
    p.add_argument("--out", required=True)
    p = sub.add_parser("waves")
    p.add_argument("inventory")
    p.add_argument("manifest")
    p = sub.add_parser("rca")
    p.add_argument("evidence")
    p.add_argument("--model", choices=["rules", "claude"], default="rules")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "validate":
            spec_mod.load(a.spec)
            print("spec is valid")
            return 0
        return {"probe": cmd_probe, "preflight": cmd_preflight, "render": cmd_render, "waves": cmd_waves, "rca": cmd_rca}[a.cmd](a)
    except spec_mod.SpecError as e:
        print(f"invalid spec: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
