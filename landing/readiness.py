"""Production readiness: the SLOs agreed with the customer become Prometheus alerting rules and a dashboard.

Burn-rate alerts follow the multi-window, multi-burn-rate pattern: page when the error budget burns 14.4x over 1h
(confirmed over 5m) or 6x over 6h (confirmed over 30m), open a ticket at 1x over 3 days. Proactive alerts warn before
a certificate expires, a volume fills or a container reaches its memory limit.
"""
from __future__ import annotations

from landing import settings as settings_mod

# Incident classes a proactive alert can get ahead of, and the alert that does it.
PROACTIVE = {
    "cert_expiry": "HEPCertificateExpiresSoon",
    "pvc_disk_full": "HEPVolumeFillingUp",
    "oom_on_ingest": "HEPMemoryNearLimit",
}

REQ = 'http_requests_total{job="rag-service",namespace="%s"}'
ERR = 'http_requests_total{job="rag-service",namespace="%s",code=~"5.."}'


def _ratio(ns: str, window: str) -> str:
    return f'sum(rate({ERR % ns}[{window}])) / sum(rate({REQ % ns}[{window}]))'


def rules(spec: dict, cfg: dict | None = None) -> dict:
    cfg = cfg or settings_mod.load()
    rc = cfg["readiness"]
    ns = spec.get("namespace", "hep")
    budget = round(1 - spec["slo"]["availability"] / 100, 6)
    p95 = spec["slo"].get("p95LatencySeconds", 4.0)
    record = []
    for w in sorted({b["long"] for b in rc["burnRates"]} | {b["short"] for b in rc["burnRates"]}, key=_seconds):
        record.append({"record": f"hep:error_ratio:rate{w}", "expr": _ratio(ns, w), "labels": {"namespace": ns}})
    alerts = []
    for b in rc["burnRates"]:
        thr = round(b["factor"] * budget, 6)
        alerts.append({
            "alert": f"HEPErrorBudgetBurn{b['long']}",
            "expr": f'hep:error_ratio:rate{b["long"]}{{namespace="{ns}"}} > {thr} and hep:error_ratio:rate{b["short"]}{{namespace="{ns}"}} > {thr}',
            "labels": {"severity": b["severity"], "slo": "availability"},
            "annotations": {"summary": f"Error budget burning {b['factor']}x over {b['long']} (objective {spec['slo']['availability']}%)",
                            "runbook_url": "https://github.com/manojrevenkar12-web/sovereign-platform-landing/blob/main/docs/runbooks.md#error-budget-burn"},
        })
    alerts += [
        {"alert": "HEPLatencyObjectiveMissed",
         "expr": f'histogram_quantile(0.95, sum by (le) (rate(http_request_duration_seconds_bucket{{job="rag-service",namespace="{ns}"}}[10m]))) > {p95}',
         "for": "10m", "labels": {"severity": "page", "slo": "latency"},
         "annotations": {"summary": f"p95 latency above {p95}s for 10 minutes"}},
        {"alert": PROACTIVE["cert_expiry"],
         "expr": f'(probe_ssl_earliest_cert_expiry{{namespace="{ns}"}} - time()) / 86400 < {rc["certExpiryWarnDays"]}',
         "for": "1h", "labels": {"severity": "ticket"}, "annotations": {"summary": f"A certificate expires within {rc['certExpiryWarnDays']} days"}},
        {"alert": PROACTIVE["pvc_disk_full"],
         "expr": f'kubelet_volume_stats_used_bytes{{namespace="{ns}"}} / kubelet_volume_stats_capacity_bytes{{namespace="{ns}"}} > {rc["volumeWarnRatio"]}',
         "for": "15m", "labels": {"severity": "ticket"}, "annotations": {"summary": f"Volume above {int(rc['volumeWarnRatio'] * 100)}% full"}},
        {"alert": PROACTIVE["oom_on_ingest"],
         "expr": (f'max by (pod, container) (container_memory_working_set_bytes{{namespace="{ns}",container!=""}}) / '
                  f'max by (pod, container) (kube_pod_container_resource_limits{{namespace="{ns}",resource="memory"}}) > {rc["memoryWarnRatio"]}'),
         "for": "10m", "labels": {"severity": "ticket"}, "annotations": {"summary": "A container is near its memory limit"}},
        {"alert": "HEPOIDCKeyFetchFailing", "expr": f'increase(hep_oidc_jwks_errors_total{{namespace="{ns}"}}[10m]) > 0',
         "labels": {"severity": "page"}, "annotations": {"summary": "The service cannot fetch the IdP's signing keys"}},
        {"alert": "HEPPodsNotReady",
         "expr": f'sum(kube_pod_status_ready{{namespace="{ns}",condition="false"}}) > 0', "for": "10m",
         "labels": {"severity": "page"}, "annotations": {"summary": "Pods not ready for 10 minutes"}},
    ]
    if int(spec.get("gpus", 0)):
        alerts.append({"alert": "HEPGPUXidErrors", "expr": "max by (Hostname, gpu) (DCGM_FI_DEV_XID_ERRORS) > 0",
                       "labels": {"severity": "page"}, "annotations": {"summary": "A GPU reported an Xid error"}})
    return {
        "apiVersion": "monitoring.coreos.com/v1", "kind": "PrometheusRule",
        "metadata": {"name": f"hep-{spec['name']}-slo", "namespace": ns, "labels": {"release": "kube-prometheus-stack"}},
        "spec": {"groups": [{"name": "hep-slo-recording", "rules": record}, {"name": "hep-alerts", "rules": alerts}]},
    }


def dashboard(spec: dict) -> dict:
    ns = spec.get("namespace", "hep")
    panels = [
        ("Availability, 30 days", f"1 - (sum(increase({ERR % ns}[30d])) / sum(increase({REQ % ns}[30d])))", "percentunit"),
        ("Error budget left", f"1 - ((sum(increase({ERR % ns}[30d])) / sum(increase({REQ % ns}[30d]))) / {round(1 - spec['slo']['availability'] / 100, 6)})", "percentunit"),
        ("p95 latency", f'histogram_quantile(0.95, sum by (le) (rate(http_request_duration_seconds_bucket{{job="rag-service",namespace="{ns}"}}[5m])))', "s"),
        ("Requests per second", f"sum(rate({REQ % ns}[5m]))", "reqps"),
        ("Volume used", f'max(kubelet_volume_stats_used_bytes{{namespace="{ns}"}} / kubelet_volume_stats_capacity_bytes{{namespace="{ns}"}})', "percentunit"),
        ("Days to certificate expiry", f'min((probe_ssl_earliest_cert_expiry{{namespace="{ns}"}} - time()) / 86400)', "d"),
    ]
    return {
        "title": f"HEP — {spec.get('displayName', spec['name'])}", "uid": f"hep-{spec['name']}", "schemaVersion": 39,
        "panels": [{"id": i + 1, "type": "timeseries" if unit in ("s", "reqps") else "stat", "title": t,
                    "gridPos": {"x": (i % 3) * 8, "y": (i // 3) * 6, "w": 8, "h": 6},
                    "fieldConfig": {"defaults": {"unit": unit}}, "targets": [{"expr": e, "refId": "A"}]}
                   for i, (t, e, unit) in enumerate(panels)],
    }


def _seconds(w: str) -> int:
    return int(w[:-1]) * {"m": 60, "h": 3600, "d": 86400}[w[-1]]
