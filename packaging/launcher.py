"""Frozen-app entry point (PyInstaller needs a script, not a module path)."""

import sys

from throughline.__main__ import main

if __name__ == "__main__":
    sys.exit(main())
