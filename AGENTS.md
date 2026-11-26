# Working in sovereign-platform-landing

Fast feedback first: `pytest -q` runs every test (platform, world, lab, service, invariants) in a few seconds.
`ruff check .` lints. After a change to the platform, the world or any settings, run `python -m lab dev` and
`python -m lab report`, then commit `reports/dev.json`, `README.md`, `REPORT.md` and `console/data/`. CI fails when they
disagree with the code. After a change to `landing/render.py`, `landing/readiness.py` or the example customer, re-run
`landing render customers/landesamt-nord.yaml customers/landesamt-nord.snapshot.json --out deploy/examples/landesamt-nord`.
A test checks the examples are current.

## Modules

| module | what it is | may import |
|---|---|---|
| `landing` | the kit: probe, preflight, render, readiness, waves, rca, CLI | standard library, PyYAML |
| `service` | the Haystack service the chart deploys | Haystack, FastAPI, prometheus-client |
| `world` | the simulated customer estates and their truth | nothing of ours |
| `lab` | runs the designs on the world and writes the reports | `landing`, `world` |

## Invariants (checked in `tests/test_invariants.py` and the other tests)

1. **The truth stays in the world.** `landing` and `service` never import `world` or `lab`. The platform sees what a
   real engagement sees: the customer's spec, questionnaire answers and a probe snapshot in the JSON format
   `landing probe` writes.
2. **The world does not read the platform's settings.** `world` reads `config/lab/world.json`, never
   `config/platform.json`.
3. **Same luck for every design.** Every draw is keyed by (seed, purpose, ids) in `world/rng.py`. Designs differ only
   in what they do.
4. **The model reads and code decides.** An RCA proposal counts only if its quotes are verbatim in the evidence, a
   quoted line from our components shows the cause's signature, and nothing contradicts it. Evidence is data; the
   prompt fences it.
5. **The probe is read-only.** `landing probe` uses `get`, `list` and `auth can-i`. The only thing it creates is its
   own Job, in its own namespace.
6. **Restricted by default.** The chart passes restricted Pod Security and ships its own NetworkPolicies. A test checks
   the security context.
7. **Settings in config.** Driver minimum, profiles, burn rates, warning ratios and the model name live in
   `config/platform.json`; the console's colours, sizes and durations live in `console/tokens.css`. Every console view
   has loading, error and empty states (tested).
8. **Generated reports.** README numbers, `REPORT.md`, the console data and `deploy/examples` are written by code.
   Never edit them by hand.

## The held-out rule

`config/lab/seeds.json` lists held-out seeds. `python -m lab heldout` runs them once, with the code and settings dev
ended on. It writes `reports/heldout.json` and `reports/heldout.lock`, which records a hash of the lab and platform
config, and refuses to run again. Findings go into `docs/heldout.md`. Fixes are made and measured on dev seeds; the
held-out seeds and `config/lab/gates.json` are not moved.
