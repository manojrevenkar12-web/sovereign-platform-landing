from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Design:
    id: str
    label: str
    preflight: bool
    render: bool
    readiness: bool
    waves: bool
    rca: str  # manual | unchecked | checked


DESIGNS = [
    Design("checklist", "Kickoff questionnaire, hand-edited values, customer reports incidents (status quo)", False, False, False, False, "manual"),
    Design("agent_unchecked", "Status quo plus a triage agent whose causes are acted on unchecked", False, False, False, False, "unchecked"),
    Design("platform", "Preflight, rendered config, readiness contract, upgrade waves, checked RCA", True, True, True, True, "checked"),
    Design("no_preflight", "Platform without the preflight probe", False, True, True, True, "checked"),
    Design("no_render", "Platform with findings, but every fix done by hand or by the customer", True, False, True, True, "checked"),
    Design("no_readiness", "Platform without SLO burn-rate and proactive alerts", True, True, False, True, "checked"),
    Design("all_at_once", "Platform upgrading every customer at once", True, True, True, False, "checked"),
    Design("rca_unchecked", "Platform acting on the model's cause without checks", True, True, True, True, "unchecked"),
]
BY_ID = {d.id: d for d in DESIGNS}
