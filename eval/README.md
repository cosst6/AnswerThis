# Can a cheap model catch a wrong citation?

AI literature tools put a citation on every sentence. The risky failure is not
a missing citation: it's a citation to a paper on the **right topic** that
doesn't actually back the claim. This test measures how well two small, free
models catch that.

## Test

From 259 papers in the database (arXiv + OpenAlex, 9 topics):

- **Real citation:** a claim (the paper's own title) cited to its own paper.
- **Wrong citation:** the same claim cited to the most similar *other* paper.

Each checker scores claim vs. the best-matching sentence of the cited abstract.

## Results

| Checker | AUC | Wrong citations that still pass, when 90% of real ones pass |
|---|---|---|
| Meaning similarity (`bge-small-en-v1.5`) | 0.765 | 60.6% |
| Cross-encoder (`jina-reranker-v1-tiny-en`) | **0.824** | **45.9%** |

AUC = chance a random real citation scores above a random wrong one
(0.5 = coin flip, 1.0 = perfect). Raw numbers: [`results.json`](results.json).

## What this means

- The cross-encoder (reads claim and sentence together) is clearly better, so
  the app uses it, with the threshold set at 0.8 (about 90% of real citations pass).
- **It is still not good enough to trust alone:** about 46% of same-topic wrong
  citations still pass. So the app marks low scores "check this" instead of
  claiming a citation is proven.
- Next step: test a natural-language-inference model (one trained to say
  "this sentence supports / contradicts / is unrelated to that one") and a
  bigger reranker, and build a test set of real AI-written answers with
  human labels, since titles are an easier kind of claim than generated sentences.

## Run it

```bash
cd backend
python ../eval/citation_check_eval.py   # needs ≥20 papers in the database
```
