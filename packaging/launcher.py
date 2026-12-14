"""Frozen-app entry point (PyInstaller needs a script, not a module path)."""

import multiprocessing
import sys

if __name__ == "__main__":
    # Libraries start multiprocessing helpers by relaunching sys.executable, which
    # in a packaged app is Throughline itself. This turns those launches into the
    # helper they're meant to be instead of a second copy of the app.
    multiprocessing.freeze_support()

    from throughline.__main__ import main

    sys.exit(main())
