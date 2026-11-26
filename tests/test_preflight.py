import json

import pytest

from landing import preflight
from landing import spec as spec_mod
from tests.conftest import ROOT
from world.estate import Estate


@pytest.mark.parametrize("seed", [501, 502, 9])
def test_finds_every_blocker_the_probe_can_see_and_nothing_else(seed):
    est = Estate(seed)
    for c in est.customers:
        found = {f.code for f in preflight.run(est.snapshot(c), c.spec()) if f.severity == "blocker"}
        visible = est.visible(c)
        assert visible <= found, (c.id, visible - found)
        assert found <= set(c.blockers), (c.id, found - set(c.blockers))


def test_a_clean_cluster_has_no_findings():
    est = Estate(501)
    for c in est.customers:
        if not c.restricted_rbac:
            snap = est.snapshot(c, fixed=frozenset(c.blockers))
            assert preflight.run(snap, c.spec()) == [], c.id
            return
    pytest.fail("no customer with full RBAC")


def test_restricted_rbac_asks_instead_of_guessing():
    est = Estate(501)
    c = next(c for c in est.customers if c.restricted_rbac and c.gpu)
    fs = preflight.run(est.snapshot(c), c.spec())
    gpu = [f for f in fs if f.code == "gpu_unknown"]
    assert gpu and gpu[0].resolution == "ask" and "gpu_operator_missing" in gpu[0].covers
    assert not any(f.code.startswith("gpu_") and f.severity == "blocker" for f in fs)


def test_example_customer():
    spec = spec_mod.load(ROOT / "customers/landesamt-nord.yaml")
    snap = json.loads((ROOT / "customers/landesamt-nord.snapshot.json").read_text())
    codes = [f.code for f in preflight.run(snap, spec)]
    assert codes == ["mirror_missing_images", "rwx_storage_missing", "gpu_driver_too_old", "psa_restricted", "private_ca_untrusted", "network_default_deny"]


def test_findings_are_ordered_by_install_stage():
    est = Estate(502)
    for c in est.customers:
        stages = [preflight.STAGES.index(f.stage) for f in preflight.run(est.snapshot(c), c.spec())]
        assert stages == sorted(stages)


def test_spec_validation():
    with pytest.raises(spec_mod.SpecError, match="registryMirror"):
        spec_mod.validate({"name": "x", "target": "onprem", "distribution": "rke2", "domain": "d", "identity": {"protocol": "oidc"},
                           "profile": "small", "slo": {"availability": 99.5}, "airgapped": True})
    with pytest.raises(spec_mod.SpecError, match="availability"):
        spec_mod.validate({"name": "x", "target": "eks", "distribution": "eks", "domain": "d", "identity": {"protocol": "oidc"},
                           "profile": "small", "slo": {"availability": 100}})
