# 4. Upgrade in waves; act on a model's root cause only after code checks it

## Context
Upgrading every customer at once spreads a release that breaks on one environment feature (air-gapped mirrors,
OpenShift, old Kubernetes) to every customer with that feature. A triage model that is acted on directly is fast, but
it is wrong about one time in five.

## Decision
Waves: block what the manifest declares incompatible, then upgrade a canary set that covers every feature in the live
estate, and stop on a broken canary. RCA: the model proposes a cause from a closed list and quotes evidence. Code
verifies the quotes and signatures, and refuses when another cause's signature is present.

## Consequences
Customers hit by a bad release fall from about 17 to about 1 per seed. Wrong causes acted on fall from about 21 to 1.5
per 100 incidents. About a third of incidents still go to an engineer, with the verified lines attached.
