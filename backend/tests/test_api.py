"""End-to-end API test against a real Postgres (pgvector). External paper
sources are replaced by a fixed list so the test is fast and repeatable.
Skipped automatically when no database is reachable."""
import pytest

from app import db, sources

PAPERS = [
    sources.Paper(id="arxiv:0001", source="arxiv", title="Retrieval reduces hallucination in language models",
                  abstract="We show that retrieving documents before answering reduces hallucination in large language models. Accuracy improves by 12 points.",
                  year=2024, url="https://arxiv.org/abs/0001", doi="10.48550/arxiv.0001", is_preprint=True),
    sources.Paper(id="openalex:W2", source="openalex", title="Rice leaf disease detection with vision transformers",
                  abstract="We classify rice leaf diseases from photos using a vision transformer. The model reaches high accuracy on field images.",
                  year=2023, url="https://example.org/2", cited_by=5),
]


@pytest.fixture(scope="module")
def client():
    try:
        db.init()
    except Exception:
        pytest.skip("no database")
    from fastapi.testclient import TestClient
    from app import main

    main.sources.search_all = lambda q, n: (PAPERS, [])
    with db.connect() as c:
        c.execute("DELETE FROM papers WHERE id = ANY(%s)", ([p.id for p in PAPERS],))
    with TestClient(main.app) as tc:
        yield tc


def test_search_ranks_by_meaning(client):
    r = client.post("/api/search", json={"query": "do language models hallucinate less with retrieval", "k": 2})
    assert r.status_code == 200
    d = r.json()
    assert d["results"][0]["id"] == "arxiv:0001"
    assert d["results"][0]["is_preprint"] is True


def test_answer_has_checked_citations(client):
    r = client.post("/api/answer", json={"query": "does retrieval reduce hallucination", "ids": [p.id for p in PAPERS]})
    assert r.status_code == 200
    d = r.json()
    assert d["summary"]["with_citation"] >= 1
    assert all(c["similarity"] is not None for s in d["checks"] for c in s["citations"])
