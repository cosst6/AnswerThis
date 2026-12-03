"""Fast tests that need no internet and no database."""
from app import answer, sources

ARXIV_XML = """<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <entry>
    <id>http://arxiv.org/abs/2312.10997v5</id>
    <published>2023-12-18T00:00:00Z</published>
    <title>Retrieval-Augmented Generation for
      Large Language Models: A Survey</title>
    <summary>  Large language models show impressive abilities. They also hallucinate.  </summary>
    <author><name>Yunfan Gao</name></author>
    <author><name>Yun Xiong</name></author>
  </entry>
</feed>"""


def test_parse_arxiv():
    [p] = sources.parse_arxiv(ARXIV_XML)
    assert p.id == "arxiv:2312.10997"
    assert p.title == "Retrieval-Augmented Generation for Large Language Models: A Survey"
    assert p.is_preprint and p.year == 2023
    assert p.authors == ["Yunfan Gao", "Yun Xiong"]
    assert p.doi == "10.48550/arxiv.2312.10997"


def test_abstract_from_inverted_index():
    inv = {"RAG": [0], "reduces": [1], "hallucination": [2], "a": [3], "lot": [4]}
    assert sources.abstract_from_index(inv) == "RAG reduces hallucination a lot"
    assert sources.abstract_from_index(None) == ""


def test_parse_openalex_work_marks_preprints():
    w = {
        "id": "https://openalex.org/W123",
        "doi": "https://doi.org/10.48550/arxiv.2401.00001",
        "title": "A preprint",
        "publication_year": 2024,
        "abstract_inverted_index": {"Hello": [0], "world": [1]},
        "cited_by_count": 7,
        "referenced_works": ["https://openalex.org/W9"],
        "primary_location": {"landing_page_url": "https://arxiv.org/abs/2401.00001", "source": {"display_name": "arXiv (Cornell University)"}},
        "authorships": [{"author": {"display_name": "A. Person"}}],
        "type": "article",
    }
    p = sources.parse_openalex_work(w)
    assert p.id == "openalex:W123" and p.is_preprint and p.references == ["W9"] and p.cited_by == 7


def test_norm_title_dedup_key():
    assert sources.norm_title("RAG: A Survey!") == sources.norm_title("rag a survey")


def test_split_and_parse_citations():
    text = "RAG grounds answers in documents [1]. It can still fail [2, 3]. Short."
    sents = answer.split_sentences(text)
    assert len(sents) == 2
    assert answer.parse_citations(sents[1]) == [2, 3]
    assert answer.parse_citations("no cite here") == []
