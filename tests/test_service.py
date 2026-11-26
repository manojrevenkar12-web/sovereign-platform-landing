import os

import pytest

pytest.importorskip("haystack")
pytest.importorskip("fastapi")


def test_query_metrics_and_readiness(tmp_path):
    os.environ["DATA_DIR"] = str(tmp_path)
    os.environ["HAYSTACK_TELEMETRY_ENABLED"] = "False"
    from fastapi.testclient import TestClient

    import service.app as app_mod
    c = TestClient(app_mod.app)
    app_mod.DATA = tmp_path
    app_mod.STORE_FILE = tmp_path / "documents.json"
    assert c.get("/readyz").json()["documents"] >= 4
    r = c.post("/query", json={"query": "Widerspruch Bescheid"}).json()
    assert "Widerspruch" in r["documents"][0]["content"]
    assert c.post("/query", json={"query": ""}).status_code == 422
    n = c.post("/documents", json={"content": "Neue Regel für Anträge."}).json()["documents"]
    assert n >= 5
    assert (tmp_path / "documents.json").exists()
    assert 'http_requests_total{code="200",route="/query"}' in c.get("/metrics").text
