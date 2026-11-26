# 1. Probe the customer's cluster, then preflight a snapshot

## Context
Most failed installs in self-hosted landings come from the customer's environment: proxies, private CAs, missing
DNS, default-deny policies, Pod Security, storage, GPUs. Kickoff questionnaires catch about a third of these. The rest
appear on install day, one stage at a time, and each costs a change window.

## Decision
A read-only probe collects what kubectl can see, and runs a Job with the platform's own image for the network-level
checks. It writes one JSON snapshot. Preflight is a pure function of that snapshot and the spec, so the same code runs
in the lab, in CI on kind, and at a customer who would rather run the probe themselves and send us the file. When
permissions hide something, preflight asks a targeted question instead of guessing.

## Consequences
Customers can review exactly what the probe reads. Some blockers hide others (an unreachable IdP hides its CA), so we
probe again before the install window. In the lab, blockers known before install day rise from 39% to 97%, with no
false alarms.
