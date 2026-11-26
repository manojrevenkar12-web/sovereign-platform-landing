"""A customer's landing spec: what they tell us at kickoff. Validated before anything is rendered."""
from __future__ import annotations

import json
from pathlib import Path

import yaml

TARGETS = {"eks", "gke", "aks", "stackit", "onprem", "kind"}
DISTRIBUTIONS = {"eks", "gke", "aks", "ske", "openshift", "rke2", "kind"}
PROFILES = {"small", "medium", "large"}


class SpecError(ValueError):
    pass


def load(path: str | Path) -> dict:
    text = Path(path).read_text()
    data = yaml.safe_load(text) if str(path).endswith((".yaml", ".yml")) else json.loads(text)
    return validate(data)


def validate(s: dict) -> dict:
    problems = []
    for key in ("name", "target", "distribution", "domain", "identity", "profile", "slo"):
        if key not in s:
            problems.append(f"missing {key}")
    if problems:
        raise SpecError("; ".join(problems))
    if s["target"] not in TARGETS:
        problems.append(f"target must be one of {sorted(TARGETS)}")
    if s["distribution"] not in DISTRIBUTIONS:
        problems.append(f"distribution must be one of {sorted(DISTRIBUTIONS)}")
    if s["profile"] not in PROFILES:
        problems.append(f"profile must be one of {sorted(PROFILES)}")
    if s.get("airgapped") and not s.get("registryMirror"):
        problems.append("an air-gapped target needs registryMirror")
    if s.get("identity", {}).get("protocol") not in ("oidc", "saml"):
        problems.append("identity.protocol must be oidc or saml")
    if int(s.get("gpus", 0)) < 0:
        problems.append("gpus must be 0 or more")
    av = s.get("slo", {}).get("availability")
    if not isinstance(av, (int, float)) or not 90 <= av < 100:
        problems.append("slo.availability must be a percentage in [90, 100)")
    if problems:
        raise SpecError("; ".join(problems))
    s.setdefault("gpus", 0)
    s.setdefault("needsRwx", False)
    s.setdefault("airgapped", False)
    s.setdefault("sector", "enterprise")
    return s
