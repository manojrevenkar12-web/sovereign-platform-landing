from landing import rca

EV = [("alert", "HEPHighErrorRate 5xx ratio 0.41"), ("ingress", "x509: certificate has expired or is not yet valid"),
      ("batch", "Container report-cron terminated: OOMKilled (exit code 137)")]


def test_accepts_a_quoted_signature():
    v = rca.check(EV, rca.Proposal("cert_expiry", ["x509: certificate has expired"]))
    assert v.accepted and v.runbook


def test_refuses_an_invented_quote():
    v = rca.check(EV, rca.Proposal("idp_key_rotation", ["[api] token signature verification failed: kid not found in JWKS"]))
    assert not v.accepted and "not in the evidence" in v.reasons[0]


def test_refuses_a_cause_read_from_someone_elses_pod():
    v = rca.check(EV, rca.Proposal("oom_on_ingest", ["[batch] Container report-cron terminated: OOMKilled (exit code 137)"]))
    assert not v.accepted


def test_refuses_when_the_evidence_shows_another_cause():
    ev = EV + [("vector-store", "No space left on device")]
    v = rca.check(ev, rca.Proposal("cert_expiry", ["x509: certificate has expired"]))
    assert not v.accepted and "pvc_disk_full" in v.reasons[-1]


def test_refuses_unknown_cause_and_empty_proposal():
    assert not rca.check(EV, rca.Proposal("cosmic_rays", ["x509"])).accepted
    assert not rca.check(EV, None).accepted


def test_rules_model_and_parse():
    p = rca.RulesModel().propose(EV)
    assert p.cause == "cert_expiry" and rca.check(EV, p).accepted
    assert rca.parse('Sure: {"cause": "cert_expiry", "quotes": ["x509"]}').cause == "cert_expiry"
    assert rca.parse("no json") is None
    assert rca.parse('{"cause": "x", "quotes": "not a list"}') is None


def test_claude_without_a_key_goes_to_an_engineer(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    assert rca.ClaudeModel().propose(EV) is None
