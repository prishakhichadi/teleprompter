"""Tiny OS helpers shared by adapters and the UI."""

from __future__ import annotations

import sys


def current_platform() -> str:
    """``sys.platform``, behind a call so type checkers see every branch."""
    return sys.platform
