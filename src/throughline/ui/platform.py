"""Small OS integrations the UI needs: reduced motion, dark mode, opening URLs."""

from __future__ import annotations

import ctypes
import logging
import subprocess

from throughline.system import current_platform

logger = logging.getLogger(__name__)

_SPI_GETCLIENTAREAANIMATION = 0x1042


def prefers_reduced_motion() -> bool:
    """True when the OS accessibility settings ask apps to minimise animation."""
    try:
        if current_platform() == "darwin":
            result = subprocess.run(
                ["defaults", "read", "com.apple.universalaccess", "reduceMotion"],
                capture_output=True,
                text=True,
                timeout=1.0,
                check=False,
            )
            return result.stdout.strip() == "1"
        if current_platform() == "win32":
            enabled = ctypes.c_bool(True)
            windll = ctypes.windll  # type: ignore[attr-defined,unused-ignore]
            windll.user32.SystemParametersInfoW(
                _SPI_GETCLIENTAREAANIMATION, 0, ctypes.byref(enabled), 0
            )
            return not enabled.value
        result = subprocess.run(
            ["gsettings", "get", "org.gnome.desktop.interface", "enable-animations"],
            capture_output=True,
            text=True,
            timeout=1.0,
            check=False,
        )
        return result.stdout.strip() == "false"
    except (OSError, subprocess.SubprocessError, AttributeError):
        logger.debug("Could not read the reduced-motion preference", exc_info=True)
        return False
