"""Fetch papers from two free sources.

- arXiv: preprints (papers shared before formal peer review). This is the
  gap that AI literature tools are weakest on, so we search it directly.
- OpenAlex: a free catalogue of 250M+ published works, with citation links.
"""
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field

import httpx

from . import config

ATOM = "{http://www.w3.org/2005/Atom}"
UA = {"User-Agent": "paper-map/1.0 (" + (config.OPENALEX_EMAIL or "github.com/cosst6/answerthis") + ")"}


@dataclass
class Paper:
    id: str  # "arxiv:2312.10997" or "openalex:W4389519118"
    source: str  # "arxiv" or "openalex"
    title: str
    abstract: str
    authors: list[str] = field(default_factory=list)
    year: int | None = None
    url: str = ""
    doi: str = ""
    is_preprint: bool = False
    cited_by: int = 0
    references: list[str] = field(default_factory=list)  # openalex ids


def norm_title(t: str) -> str:
    return re.sub(r"[^a-z0-9]", "", t.lower())


def clean(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


# ---------- arXiv ----------
def parse_arxiv(xml_text: str) -> list[Paper]:
    root = ET.fromstring(xml_text)
    out = []
    for e in root.findall(ATOM + "entry"):
        raw_id = e.findtext(ATOM + "id") or ""
        m = re.search(r"abs/([^v]+)", raw_id)
        if not m:
            continue
        aid = m.group(1)
        published = e.findtext(ATOM + "published") or ""
        out.append(
            Paper(
                id="arxiv:" + aid,
                source="arxiv",
                title=clean(e.findtext(ATOM + "title")),
                abstract=clean(e.findtext(ATOM + "summary")),
                authors=[clean(a.findtext(ATOM + "name")) for a in e.findall(ATOM + "author")][:8],
                year=int(published[:4]) if published[:4].isdigit() else None,
                url="https://arxiv.org/abs/" + aid,
                doi="10.48550/arxiv." + aid.lower(),
                is_preprint=True,
            )
        )
    return out


def search_arxiv(query: str, n: int) -> list[Paper]:
    r = httpx.get(
        "https://export.arxiv.org/api/query",
        params={"search_query": "all:" + query, "max_results": n, "sortBy": "relevance"},
        headers=UA,
        timeout=20,
        follow_redirects=True,
    )
    r.raise_for_status()
    return parse_arxiv(r.text)


# ---------- OpenAlex ----------
def abstract_from_index(inv: dict | None) -> str:
    """OpenAlex stores abstracts as {word: [positions]}; rebuild the text."""
    if not inv:
        return ""
    pos = {}
    for word, places in inv.items():
        for p in places:
            pos[p] = word
    return " ".join(pos[i] for i in sorted(pos))


OA_FIELDS = "id,doi,title,publication_year,abstract_inverted_index,cited_by_count,referenced_works,primary_location,authorships,type"


def _oa_params(extra: dict) -> dict:
    p = {"select": OA_FIELDS, **extra}
    if config.OPENALEX_EMAIL:
        p["mailto"] = config.OPENALEX_EMAIL
    if config.OPENALEX_API_KEY:
        p["api_key"] = config.OPENALEX_API_KEY
    return p


def parse_openalex_work(w: dict) -> Paper | None:
    title = clean(w.get("title") or "")
    abstract = clean(abstract_from_index(w.get("abstract_inverted_index")))
    if not title:
        return None
    wid = (w.get("id") or "").rsplit("/", 1)[-1]
    doi = (w.get("doi") or "").replace("https://doi.org/", "")
    loc = w.get("primary_location") or {}
    landing = loc.get("landing_page_url") or (("https://doi.org/" + doi) if doi else w.get("id", ""))
    src_name = ((loc.get("source") or {}).get("display_name") or "").lower()
    is_pre = w.get("type") == "preprint" or "arxiv" in src_name or doi.lower().startswith("10.48550")
    return Paper(
        id="openalex:" + wid,
        source="openalex",
        title=title,
        abstract=abstract,
        authors=[clean((a.get("author") or {}).get("display_name", "")) for a in (w.get("authorships") or [])][:8],
        year=w.get("publication_year"),
        url=landing,
        doi=doi,
        is_preprint=is_pre,
        cited_by=w.get("cited_by_count") or 0,
        references=[r.rsplit("/", 1)[-1] for r in (w.get("referenced_works") or [])],
    )


def search_openalex(query: str, n: int) -> list[Paper]:
    r = httpx.get("https://api.openalex.org/works", params=_oa_params({"search": query, "per_page": n}), headers=UA, timeout=20)
    r.raise_for_status()
    return [p for p in (parse_openalex_work(w) for w in r.json().get("results", [])) if p]


def openalex_works(filter_: str, n: int = 12, sort: str | None = None) -> list[Paper]:
    extra = {"filter": filter_, "per_page": n}
    if sort:
        extra["sort"] = sort
    r = httpx.get("https://api.openalex.org/works", params=_oa_params(extra), headers=UA, timeout=20)
    r.raise_for_status()
    return [p for p in (parse_openalex_work(w) for w in r.json().get("results", [])) if p]


def openalex_lookup(paper: Paper) -> Paper | None:
    """Find the OpenAlex record for a paper (works for arXiv preprints via DOI)."""
    if paper.source == "openalex":
        flt = "ids.openalex:" + paper.id.split(":", 1)[1]
    elif paper.doi:
        flt = "doi:" + paper.doi
    else:
        return None
    found = openalex_works(flt, n=1)
    return found[0] if found else None


def search_all(query: str, n: int) -> tuple[list[Paper], list[str]]:
    """Search both sources; drop duplicates (same title). Returns papers + any errors."""
    papers, errors = [], []
    for name, fn in (("arXiv", search_arxiv), ("OpenAlex", search_openalex)):
        try:
            papers += fn(query, n)
        except Exception as ex:  # one source failing should not break search
            errors.append(f"{name}: {type(ex).__name__}")
    seen, out = set(), []
    for p in papers:
        key = norm_title(p.title)
        if key in seen or not p.abstract:
            continue
        seen.add(key)
        out.append(p)
    return out, errors
