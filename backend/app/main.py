"""Paper Map API (FastAPI).

POST /api/search   find papers on arXiv + OpenAlex, store them, rank by meaning
POST /api/answer   short answer where each sentence cites a paper, plus a citation check
GET  /api/graph/ID which papers this one cites, and which papers cite it
GET  /api/health   liveness: the process is up
GET  /api/ready    readiness: the database answers (Kubernetes waits for this)
GET  /metrics      Prometheus metrics: request counts and latency per route
"""
import os
import time
from contextlib import asynccontextmanager

import psycopg

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import answer as ans
from . import config, db, sources
from .embed import embed, embed_query

@asynccontextmanager
async def lifespan(_app):
    db.init()
    embed(["warm up"])  # load the models once at startup, not on the first search
    ans.support_score("warm up", ["warm up"])
    yield


app = FastAPI(title="Paper Map", version="1.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

# ---- Prometheus metrics ----
# Labelled by the route TEMPLATE (e.g. /api/graph/{paper_id:path}), not the raw URL,
# so the number of time series stays small however many papers people open.
REQUESTS = Counter("papermap_http_requests_total", "HTTP requests", ["method", "route", "status"])
LATENCY = Histogram("papermap_http_request_seconds", "HTTP request latency in seconds", ["method", "route"],
                    buckets=(0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10, 30))


@app.middleware("http")
async def record_metrics(request: Request, call_next):
    t0 = time.perf_counter()
    status = 500
    try:
        response = await call_next(request)
        status = response.status_code
        return response
    finally:
        route = getattr(request.scope.get("route"), "path", "unmatched")
        if route != "/metrics":
            REQUESTS.labels(request.method, route, str(status)).inc()
            LATENCY.labels(request.method, route).observe(time.perf_counter() - t0)


class SearchIn(BaseModel):
    query: str = Field(min_length=3, max_length=300)
    k: int = Field(10, ge=1, le=30)


class AnswerIn(BaseModel):
    query: str = Field(min_length=3, max_length=300)
    ids: list[str] | None = None
    k: int = Field(6, ge=2, le=10)


@app.get("/api/health")
def health():
    return {"ok": True}


@app.get("/api/ready")
def ready():
    """Readiness probe: only take traffic once Postgres answers."""
    try:
        with psycopg.connect(config.DATABASE_URL, connect_timeout=3) as c:
            c.execute("SELECT 1")
    except Exception as e:
        raise HTTPException(503, f"database not ready: {type(e).__name__}")
    return {"ok": True}


@app.get("/metrics", include_in_schema=False)
def metrics():
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.get("/api/stats")
def stats():
    with db.connect() as c:
        return db.count(c)


@app.post("/api/search")
def search(body: SearchIn):
    t0 = time.time()
    fetched, errors = sources.search_all(body.query, config.FETCH_PER_SOURCE)
    with db.connect() as c:
        have = db.known_ids(c, [p.id for p in fetched])
        new = [p for p in fetched if p.id not in have]
        if new:
            db.upsert(c, new, embed([p.title + ". " + p.abstract for p in new]))
        qv = embed_query(body.query)
        ids = [p.id for p in fetched]
        results = db.nearest(c, qv, body.k, ids=ids) if ids else db.nearest(c, qv, body.k)
        total = db.count(c)
    return {
        "query": body.query,
        "results": results,
        "fetched": {"arxiv": sum(p.source == "arxiv" for p in fetched), "openalex": sum(p.source == "openalex" for p in fetched), "new": len(new)},
        "errors": errors,
        "library": total,
        "seconds": round(time.time() - t0, 2),
    }


@app.post("/api/answer")
def answer(body: AnswerIn):
    t0 = time.time()
    qv = embed_query(body.query)
    with db.connect() as c:
        papers = db.nearest(c, qv, body.k, ids=body.ids)
    if not papers:
        raise HTTPException(404, "No papers yet. Run a search first.")
    got = ans.llm_answer(body.query, papers)
    if got:
        text, mode = got
    else:
        text, mode = ans.extractive_answer(qv, papers), "extractive (no AI key set)"
    checks = ans.check_citations(text, papers)
    cited = [s for s in checks if s["citations"]]
    supported = sum(s["status"] == "supported" for s in cited)
    return {
        "query": body.query,
        "answer": text,
        "mode": mode,
        "papers": papers,
        "checks": checks,
        "summary": {"sentences": len(checks), "with_citation": len(cited), "supported": supported, "threshold": config.SUPPORT_THRESHOLD},
        "seconds": round(time.time() - t0, 2),
    }


def _node(p: sources.Paper | dict, role: str) -> dict:
    g = p if isinstance(p, dict) else p.__dict__
    return {"id": g["id"], "title": g["title"], "year": g.get("year"), "url": g.get("url"), "is_preprint": g.get("is_preprint"), "cited_by": g.get("cited_by", 0), "role": role}


@app.get("/api/graph/{paper_id:path}")
def graph(paper_id: str):
    with db.connect() as c:
        stored = db.get(c, paper_id)
    if not stored:
        raise HTTPException(404, "Unknown paper id")
    center = sources.Paper(**{k: stored[k] for k in ("id", "source", "title", "abstract", "authors", "year", "url", "doi", "is_preprint", "cited_by")})
    try:
        oa = sources.openalex_lookup(center)
    except Exception:
        oa = None
    nodes, edges = [_node(stored, "center")], []
    if oa:
        wid = oa.id.split(":", 1)[1]
        try:
            refs = sources.openalex_works("ids.openalex:" + "|".join(oa.references[:40]), n=40) if oa.references else []
            refs = sorted(refs, key=lambda p: -p.cited_by)[:10]
            citing = sources.openalex_works("cites:" + wid, n=10, sort="cited_by_count:desc")
        except Exception:
            refs, citing = [], []
        for p in refs:
            nodes.append(_node(p, "reference"))
            edges.append({"source": stored["id"], "target": p.id})
        for p in citing:
            if p.id != oa.id:
                nodes.append(_node(p, "citing"))
                edges.append({"source": p.id, "target": stored["id"]})
    return {"center": stored["id"], "found_in_openalex": bool(oa), "nodes": nodes, "edges": edges}


# ---- serve the built web page (Next.js static export) ----
if os.path.isdir(config.STATIC_DIR):
    app.mount("/_next", StaticFiles(directory=os.path.join(config.STATIC_DIR, "_next")), name="next")

    @app.get("/{path:path}", include_in_schema=False)
    def site(path: str):
        root = os.path.realpath(config.STATIC_DIR)
        f = os.path.realpath(os.path.join(root, path or "index.html"))
        if f.startswith(root + os.sep) and os.path.isfile(f):
            return FileResponse(f)
        return FileResponse(os.path.join(config.STATIC_DIR, "index.html"))
