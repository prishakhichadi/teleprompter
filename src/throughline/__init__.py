"""Throughline: a privacy-first presentation co-pilot."""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("throughline")
except PackageNotFoundError:  # running from a source checkout without installing
    __version__ = "0.0.0+source"
