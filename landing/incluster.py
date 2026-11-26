"""Checks that only make sense from inside the customer's cluster: DNS, egress to the registry (direct and through the
proxy), the IdP's discovery document and its certificate, and the registry mirror. Runs as a Job; prints one JSON object.

    python -m landing.incluster --domain rag.example --issuer https://idp/realms/x [--proxy http://p:3128]
                                [--registry ghcr.io] [--mirror registry.local/hep --images a:1,b:2] [--token-file f]
"""
from __future__ import annotations

import argparse
import base64
import json
import socket
import ssl
import urllib.error
import urllib.request


def dns(host: str) -> str:
    try:
        socket.getaddrinfo(host, 443)
        return "ok"
    except socket.gaierror as e:
        return "nxdomain" if e.errno in (socket.EAI_NONAME, getattr(socket, "EAI_NODATA", -5)) else "error"


def _get(url: str, proxy: str | None = None, timeout: float = 6.0, method: str = "GET") -> int:
    handlers = [urllib.request.ProxyHandler({"http": proxy, "https": proxy} if proxy else {})]
    opener = urllib.request.build_opener(*handlers)
    req = urllib.request.Request(url, method=method, headers={"Accept": "application/vnd.oci.image.index.v1+json, application/json"})
    try:
        with opener.open(req, timeout=timeout) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code


def egress(registry: str, proxy: str | None) -> dict:
    def reach(p: str | None) -> str:
        try:
            _get(f"https://{registry}/v2/", proxy=p)
            return "ok"
        except Exception:  # noqa: BLE001 - any failure to connect means blocked from here
            return "blocked"
    return {"registry": reach(None), "registryViaProxy": reach(proxy) if proxy else None}


def oidc(issuer: str, token_file: str | None) -> dict:
    url = issuer.rstrip("/") + "/.well-known/openid-configuration"
    try:
        status = _get(url)
        disc = "ok" if status == 200 else "unreachable"
    except urllib.error.URLError as e:
        disc = "tls_untrusted" if isinstance(e.reason, ssl.SSLCertVerificationError) else "unreachable"
    except Exception:  # noqa: BLE001
        disc = "unreachable"
    claims = None
    if disc == "ok" and token_file:
        try:
            payload = open(token_file).read().strip().split(".")[1]
            claims = sorted(json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4))))
        except Exception:  # noqa: BLE001 - an unreadable token is an unknown, not a finding
            claims = None
    return {"discovery": disc, "claims": claims}


def mirror(mirror_ref: str, images: list[str]) -> dict:
    host, _, prefix = mirror_ref.partition("/")
    try:
        _get(f"https://{host}/v2/")
    except Exception:  # noqa: BLE001
        return {"reachable": False, "missing": None}
    missing = []
    for img in images:
        name, _, tag = img.partition(":")
        repo = f"{prefix}/{name}".strip("/")
        try:
            if _get(f"https://{host}/v2/{repo}/manifests/{tag}", method="HEAD") != 200:
                missing.append(img)
        except Exception:  # noqa: BLE001
            missing.append(img)
    return {"reachable": True, "missing": missing}


def main(argv: list[str] | None = None) -> dict:
    ap = argparse.ArgumentParser()
    ap.add_argument("--domain", required=True)
    ap.add_argument("--issuer", required=True)
    ap.add_argument("--proxy")
    ap.add_argument("--registry", default="ghcr.io")
    ap.add_argument("--mirror")
    ap.add_argument("--images", default="")
    ap.add_argument("--token-file")
    a = ap.parse_args(argv)
    out = {"dns": {a.domain: dns(a.domain)}, "oidc": oidc(a.issuer, a.token_file), "egress": {}, "mirror": None}
    if a.mirror:
        out["egress"] = {"registry": "blocked", "registryViaProxy": None}
        out["mirror"] = mirror(a.mirror, [i for i in a.images.split(",") if i])
    else:
        out["egress"] = egress(a.registry, a.proxy)
    print(json.dumps(out))
    return out


if __name__ == "__main__":
    main()
