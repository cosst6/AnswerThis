"""Text -> vector ("embedding"). Similar meaning gives similar vectors."""
from functools import lru_cache

import numpy as np

from . import config


@lru_cache(maxsize=1)
def _model():
    from fastembed import TextEmbedding

    return TextEmbedding(model_name=config.EMBED_MODEL)


def embed(texts: list[str]) -> np.ndarray:
    """Return one normalised vector per text (shape: n x 384)."""
    if not texts:
        return np.zeros((0, config.EMBED_DIM), dtype=np.float32)
    vecs = np.array(list(_model().embed(texts)), dtype=np.float32)
    norms = np.linalg.norm(vecs, axis=1, keepdims=True)
    return vecs / np.clip(norms, 1e-9, None)


def embed_query(text: str) -> np.ndarray:
    # bge models work best when a search query carries this short instruction.
    return embed(["Represent this sentence for searching relevant passages: " + text])[0]
