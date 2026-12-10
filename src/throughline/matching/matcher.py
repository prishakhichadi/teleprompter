"""Score spoken text against every point of a deck."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

import numpy as np

from throughline.domain.segmentation import split_sentences

if TYPE_CHECKING:
    import numpy.typing as npt

    from throughline.domain.model import Deck
    from throughline.matching.cache import EmbeddingCache
    from throughline.matching.embedder import Embedder

logger = logging.getLogger(__name__)

MIN_FRAGMENT_WORDS: Final = 4
"""Shorter fragments ("Okay, so.") are merged into their neighbour before matching."""


@dataclass(frozen=True, slots=True)
class ScoredFragment:
    text: str
    scores: npt.NDArray[np.float32]


class ScriptMatcher:
    """Embeds a deck once and scores transcript fragments against it.

    Each point may have several phrasings (its sentence plus slide bullets);
    a point's score is the best score over its phrasings.
    """

    def __init__(self, deck: Deck, embedder: Embedder, cache: EmbeddingCache | None = None):
        self._deck = deck
        self._embedder = embedder
        self._cache = cache
        self._owners = np.array(
            [i for i, point in enumerate(deck.points) for _ in point.phrasings], dtype=np.intp
        )
        self._phrasings = [text for point in deck.points for text in point.phrasings]
        self._matrix: npt.NDArray[np.float32] | None = None

    @property
    def deck(self) -> Deck:
        return self._deck

    def prepare(self) -> None:
        """Embed (or load from cache) every phrasing. Call off the UI thread."""
        if self._matrix is not None:
            return
        model_id = self._embedder.model_id
        cached = self._cache.load(model_id, self._phrasings) if self._cache else None
        if cached is not None:
            self._matrix = cached
            logger.info("Loaded %d script embeddings from cache", len(self._phrasings))
            # The deck needs no model, but every spoken phrase does: load it now,
            # not on the first phrase, where it held the first match back ~1 s.
            self._embedder.encode(self._phrasings[:1] or ["warm up"])
            return
        self._matrix = self._embedder.encode(self._phrasings)
        if self._cache is not None:
            self._cache.store(model_id, self._phrasings, self._matrix)

    def score(self, text: str) -> npt.NDArray[np.float32]:
        """Cosine similarity of ``text`` to each point (best over phrasings)."""
        return self.score_many([text])[0]

    def score_many(self, texts: list[str]) -> list[npt.NDArray[np.float32]]:
        self.prepare()
        matrix = self._matrix
        if matrix is None or not texts or len(self._deck) == 0:
            return [np.zeros(len(self._deck), dtype=np.float32) for _ in texts]
        similarities = self._embedder.encode(texts) @ matrix.T
        results: list[npt.NDArray[np.float32]] = []
        for row in similarities:
            per_point = np.full(len(self._deck), -1.0, dtype=np.float32)
            np.maximum.at(per_point, self._owners, row.astype(np.float32, copy=False))
            results.append(per_point)
        return results

    def score_transcript(self, text: str) -> list[ScoredFragment]:
        """Split a transcript into sentence fragments and score each one."""
        fragments = merge_short_fragments(split_sentences(text))
        return [
            ScoredFragment(fragment, scores)
            for fragment, scores in zip(fragments, self.score_many(fragments), strict=True)
        ]


def merge_short_fragments(fragments: list[str]) -> list[str]:
    """Attach fragments under ``MIN_FRAGMENT_WORDS`` words to the following one."""
    merged: list[str] = []
    pending = ""
    for fragment in fragments:
        candidate = f"{pending} {fragment}".strip() if pending else fragment
        if len(candidate.split()) < MIN_FRAGMENT_WORDS:
            pending = candidate
            continue
        merged.append(candidate)
        pending = ""
    if pending:
        if merged:
            merged[-1] = f"{merged[-1]} {pending}"
        else:
            merged.append(pending)
    return merged
