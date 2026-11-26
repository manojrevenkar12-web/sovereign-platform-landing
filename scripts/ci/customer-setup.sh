#!/usr/bin/env bash
# Play the customer: a namespace that enforces restricted Pod Security, denies all traffic by default, has a tight
# quota, and a cluster whose only StorageClass is not marked default. This is what CI lands on.
set -euo pipefail
kubectl create namespace hep
kubectl label namespace hep pod-security.kubernetes.io/enforce=restricted pod-security.kubernetes.io/enforce-version=latest
kubectl apply -n hep -f - <<'YAML'
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata: {name: default-deny-all}
spec:
  podSelector: {}
  policyTypes: [Ingress, Egress]
---
apiVersion: v1
kind: ResourceQuota
metadata: {name: team-quota}
spec:
  hard: {requests.cpu: "1", requests.memory: 2Gi}
YAML
kubectl annotate storageclass standard storageclass.kubernetes.io/is-default-class- --overwrite
