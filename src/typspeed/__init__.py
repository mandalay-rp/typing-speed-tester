"""Typspeed - a terminal typing speed tester."""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("typing-speed-tester")
except PackageNotFoundError:  # pragma: no cover - only when running from an uninstalled checkout
    __version__ = "0.0.0.dev0"

__all__ = ["__version__"]
