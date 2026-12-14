"""Deterministic test doubles for the engine's ports."""

from __future__ import annotations

import hashlib
from typing import TYPE_CHECKING

import numpy as np

from throughline.domain.text import content_words
from throughline.matching.embedder import normalize_rows

if TYPE_CHECKING:
    from collections.abc import Sequence

    import numpy.typing as npt

DIMENSIONS = 256


class BagOfWordsEmbedder:
    """Hashes stemmed content words into a vector: same words, same direction.

    Good enough to make matching tests meaningful without downloading a model.
    """

    model_id = "test/bag-of-words"

    def __init__(self) -> None:
        self.calls = 0
        self.texts_encoded = 0

    def encode(self, texts: Sequence[str]) -> npt.NDArray[np.float32]:
        self.calls += 1
        self.texts_encoded += len(texts)
        vectors = np.zeros((len(texts), DIMENSIONS), dtype=np.float32)
        for row, text in enumerate(texts):
            for word in content_words(text):
                bucket = int(hashlib.md5(word.encode(), usedforsecurity=False).hexdigest(), 16)
                vectors[row, bucket % DIMENSIONS] += 1.0
        return normalize_rows(vectors)
