# Repeatable tasks

**Onboard a customer.** Write `customers/<name>.yaml`; `landing validate` checks it. Run `landing probe` against their
cluster, or have their team run it and send `snapshot.json`. Then run `landing preflight` and send the customer the
`customer` items from `landing render`'s `plan.json`. Re-probe the day before the install window.

**Add a preflight check.** Add the snapshot field to `landing/probe.py` (or `landing/incluster.py` if it needs the
customer's network), then the check and its runbook line to `landing/preflight.py`. If render can fix it, add it to
`RENDERED` and to `landing/render.py`. Add the blocker to `config/lab/world.json` and to the world's snapshot, then
extend `tests/test_preflight.py`. Run `lab dev` and `lab report`.

**Support a new target.** Add `deploy/terraform/modules/<target>` and `targets/<target>` using the landing module. Add
the target to `landing/spec.py` and its GPU machine type to `render.GPU_TYPES`. CI validates every directory under
`targets/`.

**Change an SLO policy.** Edit `readiness.burnRates` or the warning ratios in `config/platform.json`, re-render the
example, and extend `deploy/prometheus/tests.yaml` so promtool proves the new alert fires and stays quiet when it
should.

**Plan an upgrade.** Write the release manifest (`version`, `minK8sMinor`, `incompatible`) and the live inventory, then
run `landing waves inventory.json manifest.json`. Upgrade the first wave, soak for `waves.soakHours`, then the rest.

**Triage an incident.** Export events and log lines as `{"evidence": [[component, line], ...]}` and run
`landing rca evidence.json --model claude`. Exit code 3 means an engineer takes it; the reasons say why.

**Refresh the screenshots.** Run `python3 -m http.server 8765 --directory console`, then
`python3 scripts/screenshots.py`.
