from __future__ import annotations

from typing import TYPE_CHECKING

import numpy as np

from tests.fakes import BagOfWordsEmbedder
from throughline.domain.deck_builder import build_deck
from throughline.domain.model import Slide
from throughline.matching.cache import EmbeddingCache
from throughline.matching.matcher import ScriptMatcher, merge_short_fragments

if TYPE_CHECKING:
    from pathlib import Path


def _deck():  # type: ignore[no-untyped-def]
    return build_deck(
        [
            Slide(0, "Heat", ("Asphalt stores heat",), "Asphalt stores heat all day. Shade helps."),
            Slide(1, "Cost", (), "Each tree costs three hundred dollars."),
        ]
    )


def test_scores_one_value_per_point_using_best_phrasing() -> None:
    matcher = ScriptMatcher(_deck(), BagOfWordsEmbedder())
    scores = matcher.score("asphalt stores heat")
    assert scores.shape == (len(matcher.deck),)
    assert int(np.argmax(scores)) == matcher.deck.index_of("s0.n0")
    assert scores.max() > 0.99  # the alias is an exact bag-of-words match


def test_transcript_split_into_scored_fragments() -> None:
    matcher = ScriptMatcher(_deck(), BagOfWordsEmbedder())
    fragments = matcher.score_transcript(
        "Okay so. Each tree costs three hundred dollars. Shade really helps us all."
    )
    assert [f.text for f in fragments] == [
        "Okay so. Each tree costs three hundred dollars.",
        "Shade really helps us all.",
    ]


def test_cache_avoids_reembedding(tmp_path: Path) -> None:
    cache = EmbeddingCache(tmp_path)
    first = BagOfWordsEmbedder()
    ScriptMatcher(_deck(), first, cache).prepare()
    second = BagOfWordsEmbedder()
    matcher = ScriptMatcher(_deck(), second, cache)
    matcher.prepare()
    assert second.texts_encoded < first.texts_encoded
    matcher.score("tree")
    assert second.calls == 2


def test_prepare_loads_the_model_even_when_the_deck_is_cached(tmp_path: Path) -> None:
    """With cached embeddings the model used to load on the first spoken phrase,
    holding that first match back by about a second."""
    cache = EmbeddingCache(tmp_path)
    ScriptMatcher(_deck(), BagOfWordsEmbedder(), cache).prepare()
    embedder = BagOfWordsEmbedder()
    ScriptMatcher(_deck(), embedder, cache).prepare()
    assert embedder.calls == 1
    assert embedder.texts_encoded == 1


def test_cache_ignores_corrupt_files(tmp_path: Path) -> None:
    cache = EmbeddingCache(tmp_path)
    texts = ["a", "b"]
    (tmp_path / f"{cache.key('m', texts)}.npy").write_bytes(b"not numpy")
    assert cache.load("m", texts) is None
    cache.store("m", texts, np.ones((2, 3), dtype=np.float32))
    loaded = cache.load("m", texts)
    assert loaded is not None
    assert loaded.shape == (2, 3)
    assert cache.load("m", ["a"]) is None


def test_empty_deck_scores_are_empty() -> None:
    matcher = ScriptMatcher(build_deck([]), BagOfWordsEmbedder())
    assert matcher.score("anything").shape == (0,)
    assert matcher.score_many([]) == []


def test_merge_short_fragments() -> None:
    assert merge_short_fragments(["Hi.", "This is a full sentence."]) == [
        "Hi. This is a full sentence."
    ]
    assert merge_short_fragments(["A long enough sentence here.", "Bye."]) == [
        "A long enough sentence here. Bye."
    ]
    assert merge_short_fragments(["Hi."]) == ["Hi."]
    assert merge_short_fragments([]) == []
