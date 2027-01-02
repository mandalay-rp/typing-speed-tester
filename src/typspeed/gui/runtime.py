"""Qt runtime bootstrap for the Typspeed desktop GUI."""

from __future__ import annotations

import sys
from importlib import resources
from pathlib import Path

from ..config import AppConfig


def run_gui(
    *,
    effective: AppConfig,
    stored: AppConfig,
    config_path: Path,
) -> int:
    """Create the Qt application and show the main window.

    If a ``QApplication`` already exists (for example in tests or an embedded
    host), the window is shown without starting a nested event loop.
    """
    from PySide6.QtWidgets import QApplication

    from .main_window import MainWindow
    from .style import build_stylesheet

    application = QApplication.instance()
    created = application is None
    if application is None:
        application = QApplication(sys.argv[:1])
    application.setApplicationName("Typspeed")
    application.setApplicationDisplayName("Typspeed")
    application.setOrganizationName("Typspeed")
    application.setWindowIcon(_window_icon())
    application.setStyleSheet(build_stylesheet())

    window = MainWindow(
        config=effective,
        saved_config=stored,
        config_path=config_path,
    )
    window.show()
    window.start()
    if not created:
        return 0
    return int(application.exec())


__all__ = ["run_gui"]


def _window_icon():
    from PySide6.QtGui import QIcon

    icon_path = resources.files("typspeed.gui").joinpath("assets", "typspeed.png")
    return QIcon(str(icon_path))
