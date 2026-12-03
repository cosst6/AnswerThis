"""Postgres storage. pgvector lets Postgres store vectors and find the nearest ones."""
import json

import numpy as np
import psycopg
from pgvector.psycopg import register_vector

from . import config
from .sources import Paper

SCHEMA = f"""
CREATE EXTENSION IF NOT EXISTS vector;
CREATE TABLE IF NOT EXISTS papers (
    id TEXT PRIMARY KEY,
    source TEXT NOT NULL,
    title TEXT NOT NULL,
    abstract TEXT NOT NULL,
    authors JSONB NOT NULL DEFAULT '[]',
    year INT,
    url TEXT,
    doi TEXT,
    is_preprint BOOLEAN NOT NULL DEFAULT FALSE,
    cited_by INT NOT NULL DEFAULT 0,
    embedding vector({config.EMBED_DIM}) NOT NULL,
    added_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS papers_embedding_hnsw ON papers USING hnsw (embedding vector_cosine_ops);
CREATE TABLE IF NOT EXISTS citations (
    citing TEXT NOT NULL,
    cited TEXT NOT NULL,
    PRIMARY KEY (citing, cited)
);
"""


def connect() -> psycopg.Connection:
    conn = psycopg.connect(config.DATABASE_URL, autocommit=True)
    conn.execute("CREATE EXTENSION IF NOT EXISTS vector")
    register_vector(conn)
    return conn


def init() -> None:
    with connect() as c:
        c.execute(SCHEMA)


def known_ids(c, ids: list[str]) -> set[str]:
    if not ids:
        return set()
    rows = c.execute("SELECT id FROM papers WHERE id = ANY(%s)", (ids,)).fetchall()
    return {r[0] for r in rows}


def upsert(c, papers: list[Paper], vectors: np.ndarray) -> None:
    for p, v in zip(papers, vectors):
        c.execute(
            """INSERT INTO papers (id, source, title, abstract, authors, year, url, doi, is_preprint, cited_by, embedding)
               VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
               ON CONFLICT (id) DO UPDATE SET cited_by = EXCLUDED.cited_by""",
            (p.id, p.source, p.title, p.abstract, json.dumps(p.authors), p.year, p.url, p.doi, p.is_preprint, p.cited_by, v),
        )
        for ref in p.references:
            c.execute(
                "INSERT INTO citations (citing, cited) VALUES (%s, %s) ON CONFLICT DO NOTHING",
                (p.id, "openalex:" + ref),
            )


COLS = "id, source, title, abstract, authors, year, url, doi, is_preprint, cited_by"


def row_to_dict(r) -> dict:
    keys = COLS.split(", ")
    d = dict(zip(keys, r[: len(keys)]))
    if len(r) > len(keys):
        d["score"] = round(float(r[len(keys)]), 4)
    return d


def nearest(c, qvec: np.ndarray, k: int, ids: list[str] | None = None) -> list[dict]:
    """k closest papers by meaning (cosine). Optionally limited to given ids."""
    where, params = "", [qvec]
    if ids is not None:
        where, params = "WHERE id = ANY(%s)", [qvec, ids]
    rows = c.execute(
        f"SELECT {COLS}, 1 - (embedding <=> %s) AS score FROM papers {where} ORDER BY embedding <=> %s LIMIT %s",
        (*params, qvec, k),
    ).fetchall()
    return [row_to_dict(r) for r in rows]


def get(c, pid: str) -> dict | None:
    r = c.execute(f"SELECT {COLS} FROM papers WHERE id = %s", (pid,)).fetchone()
    return row_to_dict(r) if r else None


def count(c) -> dict:
    total, pre = c.execute("SELECT count(*), count(*) FILTER (WHERE is_preprint) FROM papers").fetchone()
    return {"papers": total, "preprints": pre}
