"""How well can a cheap model tell a REAL citation from a WRONG one?

Test set, built from papers already in the database:
- REAL  : a claim (the paper's own title) cited to its own paper.
- WRONG : the same claim cited to a DIFFERENT paper on a very similar topic
          (its nearest neighbour by meaning). This is the hard case that
          matters in practice: right subject, wrong source.

Two checkers are compared:
- similarity    : meaning-similarity of claim vs best abstract sentence (bi-encoder)
- cross-encoder : a small model that reads claim + sentence together

For each we report AUC (chance a random real citation scores above a random
wrong one; 0.5 = coin flip, 1.0 = perfect) and, at the threshold that lets 90%
of real citations pass, how many wrong citations also pass ("false support").

Run:  cd backend && python ../eval/citation_check_eval.py
"""
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from app import db  # noqa: E402
from app.answer import split_sentences, support_score  # noqa: E402
from app.config import CHECK_MODEL  # noqa: E402
from app.embed import embed  # noqa: E402

with db.connect() as c:
    rows = c.execute("SELECT id, title, abstract, embedding FROM papers ORDER BY id").fetchall()

papers = [r for r in rows if len(split_sentences(r[2])) >= 3]
if len(papers) < 20:
    sys.exit("Need at least 20 papers in the database. Run a few searches first.")

vecs = np.array([r[3].to_numpy() for r in papers], dtype=np.float32)
sim = vecs @ vecs.T
np.fill_diagonal(sim, -1)
neighbour = sim.argmax(axis=1)  # most similar OTHER paper
sents = [split_sentences(r[2]) for r in papers]
titles = [r[1] for r in papers]

claim_vecs = embed(titles)
sent_vecs = [embed(s) for s in sents]


def bi(i, j):
    return float(np.max(sent_vecs[j] @ claim_vecs[i]))


def ce(i, j):
    return support_score(titles[i], sents[j])


def evaluate(fn):
    real = np.array([fn(i, i) for i in range(len(papers))])
    wrong = np.array([fn(i, int(neighbour[i])) for i in range(len(papers))])
    auc = float((real[:, None] > wrong[None, :]).mean() + 0.5 * (real[:, None] == wrong[None, :]).mean())
    t90 = float(np.quantile(real, 0.10))  # 90% of real citations score at or above this
    return {
        "auc": round(auc, 3),
        "mean_score": {"real": round(float(real.mean()), 3), "wrong": round(float(wrong.mean()), 3)},
        "threshold_for_90pct_recall": round(t90, 3),
        "false_support_at_90pct_recall": round(float((wrong >= t90).mean()), 3),
    }


result = {
    "papers": len(papers),
    "pairs_each": len(papers),
    "similarity (BAAI/bge-small-en-v1.5)": evaluate(bi),
    f"cross-encoder ({CHECK_MODEL})": evaluate(ce),
}
print(json.dumps(result, indent=2))
(Path(__file__).parent / "results.json").write_text(json.dumps(result, indent=2) + "\n")
