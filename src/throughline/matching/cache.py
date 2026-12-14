"""On-disk cache of script embeddings, keyed by model and exact text."""

from __future__ import annotations

import hashlib
import logging
from typing import TYPE_CHECKING

import numpy as np

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

    import numpy.typing as npt

logger = logging.getLogger(__name__)


class EmbeddingCache:
    """Stores one ``.npy`` file per (model, list of texts).

    Re-opening the same deck skips embedding entirely; any edit to the script
    changes the key, so stale vectors are never served.
    """

    def __init__(self, directory: Path) -> None:
        self._directory = directory

    def key(self, model_id: str, texts: Sequence[str]) -> str:
        digest = hashlib.sha256(model_id.encode())
        for text in texts:
            digest.update(b"\x1f")
            digest.update(text.encode())
        return digest.hexdigest()

    def load(self, model_id: str, texts: Sequence[str]) -> npt.NDArray[np.float32] | None:
        path = self._directory / f"{self.key(model_id, texts)}.npy"
        if not path.exists():
            return None
        try:
            vectors = np.load(path, allow_pickle=False)
        except (OSError, ValueError):
            logger.warning("Discarding unreadable embedding cache file %s", path.name)
            path.unlink(missing_ok=True)
            return None
        if vectors.shape[0] != len(texts):
            return None
        return np.asarray(vectors, dtype=np.float32)

    def store(self, model_id: str, texts: Sequence[str], vectors: npt.NDArray[np.float32]) -> None:
        self._directory.mkdir(parents=True, exist_ok=True)
        final = self._directory / f"{self.key(model_id, texts)}.npy"
        temporary = final.with_suffix(".tmp.npy")
        np.save(temporary, vectors, allow_pickle=False)
        temporary.replace(final)
