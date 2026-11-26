"""The platform service the landing kit deploys: a Haystack retrieval pipeline behind FastAPI, with the health,
readiness and Prometheus metrics the readiness contract alerts on.

Documents persist to /data (a PersistentVolumeClaim), so the StorageClass the preflight chose is exercised.
"""
from __future__ import annotations

import os
import time
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import PlainTextResponse
from haystack import Document, Pipeline
from haystack.components.retrievers.in_memory import InMemoryBM25Retriever
from haystack.document_stores.in_memory import InMemoryDocumentStore
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
from pydantic import BaseModel, Field

DATA = Path(os.environ.get("DATA_DIR", "/data"))
STORE_FILE = DATA / "documents.json"
SEED_DOCS = [
    "Anträge auf Förderung stellen Sie online über das Serviceportal; der Bescheid kommt innerhalb von vier Wochen.",
    "Widerspruch gegen einen Bescheid ist innerhalb eines Monats nach Bekanntgabe schriftlich einzulegen.",
    "The platform keeps every query, answer and retrieved context in the run history for audit.",
    "Upgrades roll out in waves: one canary customer per environment feature, then everyone else.",
]

REQUESTS = Counter("http_requests_total", "HTTP requests", ["route", "code"])
LATENCY = Histogram("http_request_duration_seconds", "Request latency", ["route"], buckets=(0.05, 0.1, 0.25, 0.5, 1, 2, 4, 8))
JWKS_ERRORS = Counter("hep_oidc_jwks_errors_total", "Failures fetching the IdP's signing keys")


def _store() -> InMemoryDocumentStore:
    if STORE_FILE.exists():
        return InMemoryDocumentStore.load_from_disk(str(STORE_FILE))
    store = InMemoryDocumentStore()
    store.write_documents([Document(content=t) for t in SEED_DOCS])
    try:
        DATA.mkdir(parents=True, exist_ok=True)
        store.save_to_disk(str(STORE_FILE))
    except OSError:
        pass  # readiness reports it: /readyz checks the volume is writable
    return store


store = _store()
pipeline = Pipeline()
pipeline.add_component("retriever", InMemoryBM25Retriever(document_store=store, top_k=3))
app = FastAPI(title="rag-service", version="0.3.0")


class Query(BaseModel):
    query: str = Field(min_length=1, max_length=1000)
    top_k: int = Field(default=3, ge=1, le=20)


class Doc(BaseModel):
    content: str = Field(min_length=1, max_length=20000)


@app.middleware("http")
async def metrics_mw(request: Request, call_next):
    start = time.perf_counter()
    route = request.url.path
    try:
        resp = await call_next(request)
        code = resp.status_code
    except Exception:
        code = 500
        raise
    finally:
        if route not in ("/metrics", "/healthz", "/readyz"):
            REQUESTS.labels(route, str(code)).inc()
            LATENCY.labels(route).observe(time.perf_counter() - start)
    return resp


@app.get("/healthz")
def healthz() -> dict:
    return {"status": "ok"}


@app.get("/readyz")
def readyz() -> dict:
    probe = DATA / ".ready"
    try:
        probe.write_text("ok")
    except OSError as e:
        raise HTTPException(503, f"data volume not writable: {e}") from e
    return {"status": "ready", "documents": store.count_documents()}


@app.post("/query")
def query(q: Query) -> dict:
    res = pipeline.run({"retriever": {"query": q.query, "top_k": q.top_k}})
    return {"query": q.query, "documents": [{"content": d.content, "score": round(d.score or 0.0, 4)} for d in res["retriever"]["documents"]]}


@app.post("/documents", status_code=201)
def add(doc: Doc) -> dict:
    store.write_documents([Document(content=doc.content)])
    store.save_to_disk(str(STORE_FILE))
    return {"documents": store.count_documents()}


@app.get("/metrics")
def metrics() -> PlainTextResponse:
    return PlainTextResponse(generate_latest(), media_type=CONTENT_TYPE_LATEST)
