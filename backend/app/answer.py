"""Write a short answer where every sentence cites a paper, then CHECK each citation.

RAG ("retrieval-augmented generation") = first find relevant papers, then write
an answer using only those papers. The check step is the extra part: for every
sentence, a small checking model reads it next to each sentence of the paper it
cites and scores the best match. Low score = the citation may not support it.
"""
from functools import lru_cache
import re

import httpx
import numpy as np

from . import config
from .embed import embed

FRAMING = re.compile(r"^(finally|in this (paper|work|study)|here,? we|we (propose|present|introduce|discuss))|\b(this (paper|survey|review|research|project|work)|research status|we (propose|present|introduce))\b", re.I)
CITE_RE = re.compile(r"\[(\d+(?:\s*,\s*\d+)*)\]")


def split_sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?])\s+(?=[A-Z(\[])", text.strip())
    return [p.strip() for p in parts if len(p.strip()) > 20]


def parse_citations(sentence: str) -> list[int]:
    nums = []
    for group in CITE_RE.findall(sentence):
        nums += [int(x) for x in group.split(",")]
    return nums


# ---------- answer writers ----------
def extractive_answer(question_vec: np.ndarray, papers: list[dict], max_sentences: int = 5) -> str:
    """No AI key needed: take the single most relevant sentence from each top paper."""
    lines = []
    for i, p in enumerate(papers[:max_sentences], start=1):
        sents = split_sentences(p["abstract"])
        if not sents:
            continue
        sims = embed(sents) @ question_vec
        # Prefer sentences that state a finding over "In this paper we..." framing.
        penalty = np.array([0.15 if FRAMING.search(x) else 0.0 for x in sents])
        best = sents[int(np.argmax(sims - penalty))].rstrip()
        if not best.endswith((".", "!", "?")):
            best += "."
        lines.append(f"{best[:-1]} [{i}].")
    return " ".join(lines)


PROMPT = """You answer research questions using ONLY the numbered paper abstracts below.
Rules:
- Write 3 to 6 sentences of plain English.
- End EVERY sentence with the number of the paper that supports it, like [2] or [1, 3].
- Only state what the cited abstract actually says. If the papers don't answer the question, say so.

Question: {q}

Papers:
{papers}
"""


def _papers_block(papers: list[dict]) -> str:
    return "\n\n".join(f"[{i}] {p['title']} ({p.get('year') or 'n.d.'})\n{p['abstract'][:1500]}" for i, p in enumerate(papers, 1))


def llm_answer(question: str, papers: list[dict]) -> tuple[str, str] | None:
    """Returns (answer, model name) or None when no key is set or the call fails."""
    prompt = PROMPT.format(q=question, papers=_papers_block(papers))
    try:
        if config.GEMINI_API_KEY:
            model = config.LLM_MODEL or "gemini-2.5-flash"
            r = httpx.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                params={"key": config.GEMINI_API_KEY},
                json={"contents": [{"parts": [{"text": prompt}]}], "generationConfig": {"temperature": 0.2}},
                timeout=60,
            )
            r.raise_for_status()
            text = r.json()["candidates"][0]["content"]["parts"][0]["text"]
            return text.strip(), model
        if config.GROQ_API_KEY:
            model = config.LLM_MODEL or "llama-3.3-70b-versatile"
            r = httpx.post(
                "https://api.groq.com/openai/v1/chat/completions",
                headers={"Authorization": "Bearer " + config.GROQ_API_KEY},
                json={"model": model, "temperature": 0.2, "messages": [{"role": "user", "content": prompt}]},
                timeout=60,
            )
            r.raise_for_status()
            return r.json()["choices"][0]["message"]["content"].strip(), model
    except Exception:
        return None
    return None


# ---------- citation check ----------
@lru_cache(maxsize=1)
def _checker():
    from fastembed.rerank.cross_encoder import TextCrossEncoder

    return TextCrossEncoder(model_name=config.CHECK_MODEL)


def support_score(claim: str, abstract_sentences: list[str]) -> float:
    """0..1: how well the best sentence of the abstract backs the claim."""
    raw = max(_checker().rerank(claim, abstract_sentences))
    return float(1 / (1 + np.exp(-raw)))


def check_citations(answer: str, papers: list[dict]) -> list[dict]:
    """For each sentence: which papers it cites, and how well each one supports it."""
    sentences = split_sentences(answer) or ([answer] if answer else [])
    if not sentences:
        return []
    paper_sents: dict[int, list[str]] = {}
    out = []
    for s in sentences:
        claim = CITE_RE.sub("", s).strip()
        cites = parse_citations(s)
        checks = []
        for n in cites:
            if not 1 <= n <= len(papers):
                checks.append({"paper": n, "similarity": None, "supported": False, "note": "cites a paper that was not given"})
                continue
            if n not in paper_sents:
                paper_sents[n] = split_sentences(papers[n - 1]["abstract"]) or [papers[n - 1]["abstract"]]
            score = support_score(claim, paper_sents[n])
            checks.append({"paper": n, "similarity": round(score, 3), "supported": score >= config.SUPPORT_THRESHOLD})
        out.append(
            {
                "sentence": s,
                "citations": checks,
                "status": "no citation" if not cites else ("supported" if all(c["supported"] for c in checks) else "check this"),
            }
        )
    return out
