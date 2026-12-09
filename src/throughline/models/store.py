"""Download models on first use, with progress, into the app's own cache."""

from __future__ import annotations

import logging
import threading
from pathlib import Path
from typing import TYPE_CHECKING

from throughline.errors import ModelUnavailableError

if TYPE_CHECKING:
    from collections.abc import Callable

    from throughline.models.registry import ModelSpec

logger = logging.getLogger(__name__)

POLL_INTERVAL_S = 0.25


class ModelStore:
    """Resolves models to local directories, downloading them when missing.

    Progress is measured by watching the bytes land in the cache directory,
    which works regardless of how the hub library reports progress.
    """

    def __init__(self, cache_dir: Path) -> None:
        self._cache_dir = cache_dir

    @property
    def cache_dir(self) -> Path:
        return self._cache_dir

    def local_path(self, spec: ModelSpec) -> Path | None:
        """The model's directory if it is fully downloaded, else ``None``."""
        from huggingface_hub import snapshot_download
        from huggingface_hub.errors import LocalEntryNotFoundError

        try:
            path = snapshot_download(
                spec.repo_id,
                allow_patterns=list(spec.allow_patterns),
                cache_dir=str(self._cache_dir),
                local_files_only=True,
            )
        except (LocalEntryNotFoundError, FileNotFoundError, OSError):
            return None
        return Path(path)

    def ensure(
        self,
        spec: ModelSpec,
        on_progress: Callable[[float, str], None] | None = None,
    ) -> Path:
        """Return the local model directory, downloading it if needed."""
        existing = self.local_path(spec)
        if existing is not None:
            return existing
        from huggingface_hub import snapshot_download
        from huggingface_hub.errors import HfHubHTTPError

        logger.info("Downloading %s (~%d MB)", spec.repo_id, spec.approx_download_mb)
        total_bytes = spec.approx_download_mb * 1024 * 1024
        done = threading.Event()
        watcher = threading.Thread(
            target=self._watch_progress,
            args=(spec, total_bytes, done, on_progress),
            name=f"download-progress-{spec.key}",
            daemon=True,
        )
        watcher.start()
        try:
            path = snapshot_download(
                spec.repo_id,
                allow_patterns=list(spec.allow_patterns),
                cache_dir=str(self._cache_dir),
            )
        except (HfHubHTTPError, OSError, ValueError) as exc:
            raise ModelUnavailableError(
                f"Couldn't download the {spec.label.lower()} model ({spec.approx_download_mb} MB).",
                fix="Check your internet connection and try again. This is a one-time download.",
            ) from exc
        finally:
            done.set()
            watcher.join(timeout=1.0)
        if on_progress is not None:
            on_progress(1.0, "Downloaded")
        return Path(path)

    def _repo_dir(self, spec: ModelSpec) -> Path:
        return self._cache_dir / f"models--{spec.repo_id.replace('/', '--')}"

    def _watch_progress(
        self,
        spec: ModelSpec,
        total_bytes: int,
        done: threading.Event,
        on_progress: Callable[[float, str], None] | None,
    ) -> None:
        if on_progress is None:
            return
        blobs = self._repo_dir(spec) / "blobs"
        while not done.wait(POLL_INTERVAL_S):
            received = _directory_size(blobs)
            fraction = min(received / total_bytes, 0.99) if total_bytes else -1.0
            on_progress(fraction, f"{received / 1_048_576:.0f} of ~{spec.approx_download_mb} MB")


def _directory_size(directory: Path) -> int:
    """Bytes in a directory whose files may appear or vanish while we look."""
    total = 0
    for entry in directory.glob("*"):
        try:
            total += entry.stat().st_size
        except FileNotFoundError:
            continue
    return total
