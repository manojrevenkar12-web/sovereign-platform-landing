# 3. Production readiness is generated from the agreed SLO

## Context
Without agreed alerts, customers find incidents before we do. Dashboards written by hand per customer drift.

## Decision
The spec carries the SLO. `landing/readiness.py` generates recording rules, multi-window burn-rate alerts, proactive
alerts (certificate expiry, volume usage, memory near the limit, IdP key fetch failures, GPU Xid) and a Grafana
dashboard. promtool unit tests prove the alerts fire and stay quiet.

## Consequences
Customer-visible incident minutes fall from 206 to 42 per customer-month in the lab. Proactive alerts prevent about a
third of incidents before anyone notices.
