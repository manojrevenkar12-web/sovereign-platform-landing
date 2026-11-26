"""A simulated model for incident triage, with the errors language models make: picking a neighbouring cause,
being misled by a noisy line from someone else's pod, and quoting a line that is not in the evidence.

Draws are keyed by incident, so the unchecked and the checked design see the same proposal.
"""
from __future__ import annotations

from landing.rca import SIGNATURES, Proposal, lines
from world.rng import keyed

CONFUSED = {
    "cert_expiry": "idp_key_rotation", "idp_key_rotation": "cert_expiry",
    "pvc_disk_full": "oom_on_ingest", "oom_on_ingest": "pvc_disk_full",
    "gpu_node_lost": "upstream_llm_slow", "upstream_llm_slow": "gpu_node_lost",
    "image_pull_failure": "gpu_node_lost",
}
INVENTED = {
    "cert_expiry": "[ingress] x509: certificate has expired or is not yet valid",
    "idp_key_rotation": "[api] token signature verification failed: kid not found in JWKS",
    "pvc_disk_full": "[vector-store] No space left on device",
    "oom_on_ingest": "[indexer] Container indexer terminated: OOMKilled (exit code 137)",
    "gpu_node_lost": "[node] NVRM: Xid 79, GPU has fallen off the bus",
    "upstream_llm_slow": "[traces] span llm.generate p95 9.8s, objective 2.0s",
    "image_pull_failure": "[kubelet] Failed to pull image registry mirror: manifest unknown",
}
RATES = {"withSignature": 0.86, "withoutSignature": 0.55, "misledByNoise": 0.5, "invents": 0.6}


class SimModel:
    def __init__(self, seed: int):
        self.seed = seed

    def propose(self, incident_id: str, true_cause: str, evidence: list[tuple[str, str]]) -> Proposal:
        r = keyed(self.seed, "model", incident_id)
        ev = lines(evidence)
        sig_lines = [ln for ln in ev if SIGNATURES[true_cause].search(ln) and not ln.startswith("[batch]")]
        noise_oom = [ln for ln in ev if ln.startswith("[batch]") and "OOMKilled" in ln]
        if noise_oom and r.random() < RATES["misledByNoise"]:
            return Proposal("oom_on_ingest", [noise_oom[0]])
        right = r.random() < (RATES["withSignature"] if sig_lines else RATES["withoutSignature"])
        cause = true_cause if right else CONFUSED[true_cause]
        own_sig = [ln for ln in ev if SIGNATURES[cause].search(ln) and not ln.startswith("[batch]")]
        if own_sig:
            return Proposal(cause, [own_sig[0]])
        # No line shows the chosen cause: the model either quotes a symptom or makes the signature up.
        if r.random() < RATES["invents"]:
            return Proposal(cause, [INVENTED[cause]])
        return Proposal(cause, [ev[0]] if ev else [])
