"""Frozen application launcher used by the PyInstaller builds."""

from __future__ import annotations

import os
import sys


def _ensure_standard_streams() -> None:
    # Windowed PyInstaller builds on Windows and macOS have no console streams;
    # keep diagnostic prints from failing in that mode.
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w", encoding="utf-8")  # noqa: SIM115
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w", encoding="utf-8")  # noqa: SIM115


def main() -> int:
    _ensure_standard_streams()
    from typspeed.gui.__main__ import main as gui_main

    return gui_main()


if __name__ == "__main__":
    raise SystemExit(main())
