# Runbooks

## Error budget burn

The availability SLO is burning faster than the budget allows (`HEPErrorBudgetBurn1h`, `6h` pages; `3d` is a ticket).

1. Open the customer's HEP dashboard: which route, since when, and is the p95 latency also up?
2. Collect the evidence: `kubectl -n hep get events --sort-by=.lastTimestamp`, plus the last 200 log lines of the
   affected pods. Write them as `{"evidence": [[component, line], ...]}`.
3. `landing rca evidence.json --model claude`. If it is accepted, follow its runbook line. If it is refused, the
   reasons say what is missing; triage by hand.
4. Write the RCA into the customer's incident record: cause, evidence lines, fix, and the follow-up that prevents it.

## Certificate expires soon

`HEPCertificateExpiresSoon` opens a ticket 21 days ahead. Check that cert-manager's Certificate is Ready. If the
customer issues certificates by hand, send them the CSR and the expiry date.

## Volume filling up

`HEPVolumeFillingUp` at 80%. Expand the PVC if the StorageClass allows expansion. Otherwise schedule a migration to a
larger volume in the customer's next change window.
