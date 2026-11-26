import json

import yaml

from landing import preflight, readiness, render, waves
from landing import spec as spec_mod
from tests.conftest import ROOT


def _example():
    spec = spec_mod.load(ROOT / "customers/landesamt-nord.yaml")
    snap = json.loads((ROOT / "customers/landesamt-nord.snapshot.json").read_text())
    return spec, snap, preflight.run(snap, spec)


def test_rendered_values_fix_what_they_claim():
    spec, snap, fs = _example()
    v = render.values(spec, fs, snap)
    assert v["image"]["registry"] == spec["registryMirror"]
    assert v["caBundle"]["enabled"] and v["networkPolicy"]["enabled"]
    assert v["podSecurity"]["profile"] == "restricted"
    assert v["gpu"]["count"] == 2 and v["gpu"]["nodeSelector"] == {"nvidia.com/gpu.present": "true"}
    p = render.plan(fs)
    assert {i["code"] for i in p["customer"]} == {"rwx_storage_missing", "gpu_driver_too_old"}


def test_every_rendered_key_exists_in_the_chart():
    spec, snap, fs = _example()
    chart = yaml.safe_load((ROOT / "deploy/helm/rag-service/values.yaml").read_text())
    for k, val in render.values(spec, fs, snap).items():
        assert k in chart, k
        if isinstance(val, dict):
            for sub in val:
                assert sub in chart[k], f"{k}.{sub}"


def test_proxy_only_when_the_probe_says_so():
    spec = {"name": "x", "domain": "rag.x", "identity": {"issuer": "https://idp"}, "proxy": "http://p:3128", "profile": "small"}
    f = preflight.Finding("egress_proxy_required", "blocker", "pull", "", "", "rendered")
    assert render.values(spec, [f])["proxy"]["enabled"]
    assert not render.values(spec, [])["proxy"]["enabled"]


def test_burn_rate_thresholds_follow_the_objective():
    spec, _, _ = _example()
    r = readiness.rules(spec)
    alerts = {a["alert"]: a for g in r["spec"]["groups"] for a in g["rules"] if "alert" in a}
    assert "> 0.072" in alerts["HEPErrorBudgetBurn1h"]["expr"]  # 14.4 x 0.5% budget
    assert "> 0.03" in alerts["HEPErrorBudgetBurn6h"]["expr"]
    assert alerts["HEPErrorBudgetBurn3d"]["labels"]["severity"] == "ticket"
    for alert in readiness.PROACTIVE.values():
        assert alert in alerts
    assert "HEPGPUXidErrors" in alerts


def test_generated_examples_are_current(tmp_path):
    from landing import cli
    cli.main(["render", str(ROOT / "customers/landesamt-nord.yaml"), str(ROOT / "customers/landesamt-nord.snapshot.json"), "--out", str(tmp_path)])
    for f in tmp_path.iterdir():
        assert (ROOT / "deploy/examples/landesamt-nord" / f.name).read_text() == f.read_text(), f"{f.name} is stale: run landing render"


def test_waves_block_declared_and_canary_every_feature():
    inv = [{"name": "a", "features": ["airgapped", "gpu"], "k8sMinor": 30, "sector": "public"},
           {"name": "b", "features": ["gpu"], "k8sMinor": 30, "sector": "enterprise"},
           {"name": "c", "features": ["rwx"], "k8sMinor": 28, "sector": "enterprise"},
           {"name": "d", "features": [], "k8sMinor": 31, "sector": "enterprise"},
           {"name": "e", "features": ["gpu", "rwx"], "k8sMinor": 31, "sector": "enterprise"}]
    p = waves.plan(inv, {"version": "2.9.0", "minK8sMinor": 29, "incompatible": ["airgapped"]})
    assert set(p["blocked"]) == {"a", "c"}
    canary = p["waves"][0]
    covered = set().union(*[set(c["features"]) for c in inv if c["name"] in canary])
    assert covered == {"gpu", "rwx"} and len(canary) == 1 and canary == ["e"]
    assert sorted(p["waves"][1]) == ["b", "d"]
