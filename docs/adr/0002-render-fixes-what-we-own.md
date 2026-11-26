# 2. Fix in rendered config what we can, hand the customer a runbook for the rest

## Context
Hand-edited values files are where vendor-side fixes go wrong: a proxy without NO_PROXY, a CA mounted in one container
but not another.

## Decision
`landing render` maps findings to values: proxy, CA bundle, explicit StorageClass, restricted profile,
NetworkPolicies, IngressClass, ExternalSecrets, mirror image list. The chart is restricted by default, so Pod Security
never needs an exception. Customer-side blockers come back as runbook steps in `plan.json`.

## Consequences
In the lab, rendering instead of hand-editing cuts failed installs from 0.63 to 0.14 per engagement. A new blocker
type needs a check, a runbook line and, if we own the fix, a render rule.
