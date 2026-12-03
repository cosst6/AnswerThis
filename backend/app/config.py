"""Settings, read from environment variables (see .env.example)."""
import os

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://postgres:postgres@localhost:5432/papermap")

# Embedding model: turns text into 384 numbers so we can search by meaning.
EMBED_MODEL = os.getenv("EMBED_MODEL", "BAAI/bge-small-en-v1.5")
EMBED_DIM = 384

# Optional AI model for written answers. With no key, the app still works:
# it builds the answer from the most relevant sentence of each paper.
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")
LLM_MODEL = os.getenv("LLM_MODEL", "")  # empty = provider default

# OpenAlex asks callers to identify themselves; this also gets faster service.
OPENALEX_EMAIL = os.getenv("OPENALEX_EMAIL", "")
OPENALEX_API_KEY = os.getenv("OPENALEX_API_KEY", "")

# How many papers to fetch from each source per search.
FETCH_PER_SOURCE = int(os.getenv("FETCH_PER_SOURCE", "15"))

# Citation checker: a small "cross-encoder" model that reads a claim and a
# sentence TOGETHER and scores how well the sentence backs the claim (0 to 1).
# It beat plain meaning-similarity in eval/README.md, so it is the default.
CHECK_MODEL = os.getenv("CHECK_MODEL", "jinaai/jina-reranker-v1-tiny-en")
# Score at or above this = "supported". Set in eval/README.md so that 90% of
# real citations pass.
SUPPORT_THRESHOLD = float(os.getenv("SUPPORT_THRESHOLD", "0.8"))

STATIC_DIR = os.getenv("STATIC_DIR", os.path.join(os.path.dirname(__file__), "..", "static"))
