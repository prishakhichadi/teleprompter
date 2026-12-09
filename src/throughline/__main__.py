"""Command-line entry point: ``throughline`` or ``python -m throughline``."""

from __future__ import annotations

import argparse
import logging
import sys
from logging.handlers import RotatingFileHandler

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
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(sys.argv[1:] if argv is None else argv)
    paths = AppPaths.default()
    configure_logging(paths, verbose=args.verbose)
    logging.getLogger(__name__).info("%s %s starting", APP_NAME, __version__)
    from throughline.ui.app import run

    return run(paths, [sys.argv[0]])


if __name__ == "__main__":
    sys.exit(main())
