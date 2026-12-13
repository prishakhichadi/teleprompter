"""Command-line entry point: ``throughline`` or ``python -m throughline``."""

from __future__ import annotations

import argparse
import logging
import os
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

from throughline import __version__
from throughline.branding import APP_NAME
from throughline.paths import AppPaths

LOG_FORMAT = "%(asctime)s %(levelname)s %(name)s: %(message)s"


def configure_logging(paths: AppPaths, *, verbose: bool) -> None:
    """Log to a rotating file in the user's log folder (and stderr when verbose)."""
    handlers: list[logging.Handler] = []
    try:
        paths.logs.mkdir(parents=True, exist_ok=True)
        handlers.append(
            RotatingFileHandler(
                paths.logs / "throughline.log", maxBytes=1_000_000, backupCount=3, encoding="utf-8"
            )
        )
    except OSError:
        pass
    if verbose or not handlers:
        handlers.append(logging.StreamHandler())
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.INFO, format=LOG_FORMAT, handlers=handlers
    )


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="throughline", description=f"{APP_NAME} presenter co-pilot"
    )
    parser.add_argument("--version", action="version", version=f"{APP_NAME} {__version__}")
    parser.add_argument("--verbose", action="store_true", help="log debug output to the terminal")
    parser.add_argument(
        "--self-test",
        action="store_true",
        help="check that the speech, VAD and embedding runtimes load, then exit",
    )
    parser.add_argument(
        "--download-models",
        action="store_true",
        help="download the speech and matching models for the current settings, then exit "
        "(to prepare a computer that will be offline)",
    )
    return parser.parse_args(argv)


def self_test() -> int:
    """Load every native runtime the app needs (used to smoke-test installers)."""
    import numpy as np

    from throughline.audio.vad import SileroVad

    checks: list[str] = []
    probability = SileroVad().probability(np.zeros(512, dtype=np.float32))
    checks.append(f"vad ok ({probability:.2f})")
    import ctranslate2
    import faster_whisper
    import model2vec

    checks.append(f"ctranslate2 {ctranslate2.__version__}")
    checks.append(f"faster-whisper {faster_whisper.__version__}")
    checks.append(f"model2vec {model2vec.__version__}")
    from throughline.ui.main_window import sample_deck_path

    checks.append(f"sample deck {'ok' if sample_deck_path().is_file() else 'MISSING'}")
    checks.append(_self_test_models())
    sys.stdout.write("\n".join(checks) + "\n")
    return 0 if sample_deck_path().is_file() else 1


def _self_test_models() -> str:
    """Run the speech and embedding models once, if they're already downloaded.

    Loading the libraries proves little on its own: a packaged app can import
    them and still fail on first use. Models aren't bundled, so on a fresh
    machine (CI) this is skipped rather than downloading ~200 MB.
    """
    import numpy as np

    from throughline.domain.deck_builder import build_deck
    from throughline.domain.model import Slide
    from throughline.services.factory import PipelineBuilder
    from throughline.settings.model import Settings

    builder = PipelineBuilder(Settings(), AppPaths.default())
    if builder.missing_models():
        return "models skipped (not downloaded)"
    deck = build_deck([Slide(0, "Check", (), "Trees cool the streets around them.")])
    pipeline = builder.build(deck)
    pipeline.recognizer.transcribe(np.zeros(16_000, dtype=np.float32))
    scores = pipeline.matcher.score("trees cool the streets")
    return f"models ok (match {float(scores.max()):.2f})"


def download_models(paths: AppPaths) -> int:
    """Fetch every model the current settings need, as onboarding would."""
    from throughline.errors import ModelUnavailableError
    from throughline.services.factory import PipelineBuilder
    from throughline.settings.store import SettingsStore

    settings = SettingsStore(paths.settings_file).load()
    builder = PipelineBuilder(settings, paths)
    for spec in builder.missing_models():
        sys.stdout.write(f"Downloading {spec.label} ({spec.approx_download_mb} MB)\n")
        try:
            builder.store.ensure(spec)
        except ModelUnavailableError as exc:
            sys.stdout.write(f"{exc.user_text()}\n")
            return 1
    sys.stdout.write("All models are downloaded.\n")
    return 0


def _ensure_streams() -> None:
    """Windowed builds (PyInstaller ``console=False`` on Windows) have no stdout/stderr;
    give them a sink so argparse and ``--self-test`` can't crash. The exit code still
    reports the result."""
    if sys.stdout is None:
        sys.stdout = Path(os.devnull).open("w", encoding="utf-8")  # noqa: SIM115 - lives for the process
    if sys.stderr is None:
        sys.stderr = Path(os.devnull).open("w", encoding="utf-8")  # noqa: SIM115 - lives for the process


def main(argv: list[str] | None = None) -> int:
    _ensure_streams()
    args = parse_args(sys.argv[1:] if argv is None else argv)
    if args.self_test:
        return self_test()
    if args.download_models:
        return download_models(AppPaths.default())
    paths = AppPaths.default()
    configure_logging(paths, verbose=args.verbose)
    logging.getLogger(__name__).info("%s %s starting", APP_NAME, __version__)
    from throughline.ui.app import run

    return run(paths, [sys.argv[0]])


if __name__ == "__main__":
    sys.exit(main())
