# Paper Map

**Search preprints and published papers together, get a short answer where every
sentence cites a paper, check whether each citation really supports its sentence,
and see each paper's citation map.**

[![Demo: search, answer with checked citations, citation map](docs/media/demo.gif)](docs/media/demo.mp4)

*Demo (click for the full-quality MP4).*

## Why I built it

AI literature-review tools are fast, but reviewers point out two weak spots:
fields that rely on **preprints and conference papers** are covered less well,
and every auto-generated claim still has to be **checked by hand**. Paper Map
targets both:

1. **Preprints first-class.** Every search goes to arXiv *and* OpenAlex (250M+
   published works), removes duplicates, and ranks everything together by meaning.
   Each result is labelled *Preprint* or *Published*.
2. **Answers with checked citations.** A short answer is written from the top
   papers (RAG: find papers first, then answer only from them). Then a small
   checking model scores every sentence against the paper it cites.
   Weak matches get a wavy line: *check this*.
3. **Citation map.** For any paper: what it cites and what cites it (OpenAlex),
   sized by citation count.

## Does the citation check work? (measured, not assumed)

On 259 papers, I tested how often each checker lets a *wrong* citation (same
topic, wrong paper) pass while letting 90% of real citations pass:

| Checker | AUC | Wrong citations that pass |
|---|---|---|
| Meaning similarity | 0.765 | 60.6% |
| Cross-encoder (used) | **0.824** | **45.9%** |

So the check helps, but it is a flag for human review, not proof.
Details and next steps: [`eval/README.md`](eval/README.md).

## Screens

| Search + answer | Citation map |
|---|---|
| ![](docs/media/3-answer-and-results.png) | ![](docs/media/4-citation-map.png) |

![Answer with checked citations](docs/media/2-answer.png)

Full demo video: [`docs/media/demo.mp4`](docs/media/demo.mp4)

## How it works

```
Next.js + Tailwind page ──► FastAPI ──► arXiv API + OpenAlex API
                              │
                              ├─ fastembed (bge-small) → 384-number "meaning vectors"
                              ├─ Postgres + pgvector → stores papers, nearest-meaning search
                              ├─ Gemini or Groq (optional) → written answer with [n] citations
                              └─ cross-encoder (jina-reranker-tiny) → citation check
```

| Part | Tech |
|---|---|
| Web page | Next.js 16, React 19, TypeScript, Tailwind, d3-force (graph layout) |
| API | Python 3.13, FastAPI |
| Database | Postgres 16 + pgvector (HNSW index) |
| Search by meaning | fastembed, `BAAI/bge-small-en-v1.5` |
| Answer writing | Gemini / Groq, any model (optional; without a key it picks the best sentence from each paper) |
| Citation check | `jinaai/jina-reranker-v1-tiny-en` cross-encoder |
| Ops | Docker, docker compose, Kubernetes manifests (health/readiness probes, rolling updates), Prometheus `/metrics`, GitHub Actions CI (tests + lint + build + deploy to a kind cluster + smoke test), Render blueprint |

The page is built as static files and served by FastAPI, so the whole app is **one service + one database**.

## Run it

**With Docker (one command):**

```bash
cp .env.example .env        # optional: add GEMINI_API_KEY or GROQ_API_KEY
docker compose up --build   # then open http://localhost:8000
```

**Without Docker:**

```bash
# database: Postgres 16 with the pgvector extension, database "papermap"
cd backend && pip install -r requirements.txt
uvicorn app.main:app --reload            # API on :8000
cd ../frontend && npm ci
NEXT_PUBLIC_API_BASE=http://localhost:8000 npm run dev   # page on :3000
```

**On Kubernetes** (any cluster; here a local [kind](https://kind.sigs.k8s.io/) one):

```bash
docker build -t paper-map .
kind create cluster --name papermap
kind load docker-image paper-map:latest --name papermap
kubectl apply -f k8s/                     # Postgres + pgvector, then 2 app pods behind a Service
kubectl rollout status deploy/papermap
kubectl port-forward svc/papermap 8000:80 # then open http://localhost:8000
```

- `/api/health` is the liveness probe (restart if the process hangs); `/api/ready` is the readiness probe (no traffic until Postgres answers), so rolling updates never send requests to a pod that can't serve them.
- `/metrics` serves Prometheus metrics: request count and latency per route (`papermap_http_requests_total`, `papermap_http_request_seconds`). Pods carry the usual `prometheus.io/scrape` annotations.
- CI does exactly this on every push: it deploys the freshly built image to a throwaway kind cluster and smoke-tests it through the Service.
- The bundled Postgres is a demo (one replica, demo password in `k8s/postgres.yaml`); for real use, point `DATABASE_URL` at a managed database.

**Tests:** `cd backend && pytest` (the API test uses a real Postgres and skips if none is running).

## Deploy free on Render

1. Render → **New → Blueprint** → pick this repo (uses [`render.yaml`](render.yaml)).
2. Optionally set `GEMINI_API_KEY` when asked.
3. Wait for the build, then open the URL.

Free-plan limits (from Render's docs): the app sleeps after 15 minutes idle and
takes about a minute to wake; the free database expires after 30 days.

## API

| Method | Path | What it does |
|---|---|---|
| POST | `/api/search` `{query}` | fetch from arXiv + OpenAlex, store, rank by meaning |
| POST | `/api/answer` `{query, ids?}` | answer with citations + per-sentence check |
| GET | `/api/graph/{id}` | references and citing papers |
| GET | `/api/stats` | papers stored |
| GET | `/api/health`, `/api/ready` | liveness / readiness (database reachable) |
| GET | `/metrics` | Prometheus metrics |

## Limits

- Abstracts only, not full text, so claims about details deeper in a paper can't be checked.
- The citation check misses many same-topic wrong citations (see the eval). Treat "supported" as "probably", not "proven".
- Without an AI key the answer is a stitched list of the best sentence from each paper, not a written summary.
