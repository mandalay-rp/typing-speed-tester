"""Colors, widget helpers, and Qt style sheet for the Typspeed desktop GUI."""

from __future__ import annotations

from PySide6.QtWidgets import QWidget


def set_property(widget: QWidget, name: str, value: object) -> None:
    """Update a dynamic Qt property and restyle the widget if it changed."""
    if widget.property(name) == value:
        return
    widget.setProperty(name, value)
    widget.style().unpolish(widget)
    widget.style().polish(widget)
    widget.update()


def set_tone(widget: QWidget, tone: str | None) -> None:
    """Set the semantic text color of a label (``green``, ``red``, ...)."""
    set_property(widget, "tone", tone or "")


BG = "#0f1117"
PANEL = "#171a23"
PANEL_ALT = "#12151d"
BORDER = "#272c3b"
BORDER_STRONG = "#343b50"
TEXT = "#e8ebf2"
MUTED = "#8b93a7"
ACCENT = "#5b8af5"
GREEN = "#4fd18b"
RED = "#ff5f6d"
YELLOW = "#f2c94c"
CYAN = "#56cfe1"
MAGENTA = "#c792ea"

TYPING_BG = "#151821"
TYPING_UNTYPED = "#7e879c"
TYPING_CORRECT = "#5cd68d"
TYPING_WRONG = "#ff6b78"
TYPING_WRONG_SPACE_BG = "#a8323f"
TYPING_CURSOR_BG = "#e8ebf2"
TYPING_CURSOR_FG = "#101218"

_BASE_QSS = """
QWidget {
    color: #e8ebf2;
    font-size: 14px;
}
QMainWindow, QDialog {
    background-color: #0f1117;
}
QFrame#header, QFrame#controls, QFrame#noticeBar, QFrame[role="card"] {
    background-color: #171a23;
    border: 1px solid #272c3b;
    border-radius: 14px;
}
QFrame#noticeBar[state="error"] {
    background-color: #24161b;
    border-color: #6e2c37;
}
QFrame[role="metricCard"] {
    background-color: #12151d;
    border: 1px solid #232838;
    border-radius: 10px;
}
QFrame#typingFrame {
    background-color: #151821;
    border: 1px solid #272c3b;
    border-radius: 14px;
}
QLabel {
    background: transparent;
}
QLabel[role="muted"] {
    color: #8b93a7;
}
QLabel[role="app-title"] {
    font-size: 15px;
    font-weight: 700;
    color: #aab2c5;
}
QLabel[role="metric-label"], QLabel[role="card-title"] {
    color: #8b93a7;
    font-size: 12px;
}
QLabel[role="metric-value"] {
    font-size: 20px;
    font-weight: 700;
}
QLabel[role="duration-value"] {
    font-size: 17px;
    font-weight: 700;
}
QLabel[role="dialog-title"] {
    font-size: 22px;
    font-weight: 700;
}
QLabel[role="section-title"] {
    font-size: 15px;
    font-weight: 600;
}
QLabel[role="error-message"] {
    color: #ff8f98;
}
QLabel[role="notice-error"] {
    color: #ff8f98;
    font-weight: 600;
}
QLabel[tone="green"] {
    color: #4fd18b;
}
QLabel[tone="yellow"] {
    color: #f2c94c;
}
QLabel[tone="cyan"] {
    color: #56cfe1;
}
QLabel[tone="magenta"] {
    color: #c792ea;
}
QLabel[tone="red"] {
    color: #ff7b86;
}
QLabel[tone="muted"] {
    color: #8b93a7;
}
QPushButton {
    background-color: #222736;
    border: 1px solid #323a50;
    border-radius: 8px;
    padding: 7px 14px;
    color: #e8ebf2;
}
QPushButton:hover {
    background-color: #2a3043;
    border-color: #3e4763;
}
QPushButton:pressed {
    background-color: #1c2130;
}
QPushButton:focus {
    border-color: #6a9dff;
}
QPushButton:disabled {
    color: #5b6277;
    background-color: #1a1e29;
    border-color: #222737;
}
QPushButton[variant="primary"] {
    background-color: #3f73e6;
    border-color: #5b8af5;
    color: #ffffff;
    font-weight: 600;
}
QPushButton[variant="primary"]:hover {
    background-color: #4b80f2;
    border-color: #6f9bff;
}
QPushButton[variant="primary"]:pressed {
    background-color: #3563c9;
}
QPushButton[variant="primary"]:disabled {
    background-color: #243250;
    border-color: #2a3858;
    color: #6b7da3;
}
QPushButton[variant="warning"] {
    background-color: #3a2a14;
    border-color: #8a5c22;
    color: #ffd28a;
}
QPushButton[variant="warning"]:hover {
    background-color: #4a3517;
    border-color: #b0782c;
}
QPushButton[variant="ghost"] {
    background-color: transparent;
    border-color: transparent;
    color: #aab2c5;
    padding: 6px 10px;
}
QPushButton[variant="ghost"]:hover {
    background-color: #222736;
    color: #e8ebf2;
}
QPushButton[variant="ghost"]:disabled {
    color: #5b6277;
    background-color: transparent;
}
QLineEdit, QComboBox {
    background-color: #0f1219;
    border: 1px solid #2b3245;
    border-radius: 8px;
    padding: 7px 10px;
    color: #e8ebf2;
    selection-background-color: #3f73e6;
    selection-color: #ffffff;
}
QLineEdit:focus, QComboBox:focus {
    border-color: #5b8af5;
}
QLineEdit:disabled, QComboBox:disabled {
    color: #5b6277;
    background-color: #141821;
    border-color: #202534;
}
QComboBox::drop-down {
    border: none;
    width: 24px;
}
QComboBox QAbstractItemView {
    background-color: #171a23;
    border: 1px solid #2b3245;
    outline: 0;
    padding: 4px;
    selection-background-color: #2d3d5f;
    selection-color: #ffffff;
}
QProgressBar {
    background-color: #202534;
    border: none;
    border-radius: 3px;
    min-height: 6px;
    max-height: 6px;
    text-align: center;
    color: transparent;
}
QProgressBar::chunk {
    background-color: #4f8cff;
    border-radius: 3px;
}
QScrollArea, QScrollArea > QWidget > QWidget, QWidget#statsContent {
    background: transparent;
    border: none;
}
QScrollBar:vertical {
    background: transparent;
    width: 10px;
    margin: 2px;
}
QScrollBar::handle:vertical {
    background: #343b52;
    border-radius: 4px;
    min-height: 28px;
}
QScrollBar::handle:vertical:hover {
    background: #46506f;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical,
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {
    background: transparent;
    height: 0px;
}
QScrollBar:horizontal {
    background: transparent;
    height: 10px;
    margin: 2px;
}
QScrollBar::handle:horizontal {
    background: #343b52;
    border-radius: 4px;
    min-width: 28px;
}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal,
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {
    background: transparent;
    width: 0px;
}
QTableWidget {
    background-color: transparent;
    alternate-background-color: #12151d;
    border: 1px solid #272c3b;
    border-radius: 10px;
    gridline-color: transparent;
    selection-background-color: #25324d;
    selection-color: #ffffff;
}
QHeaderView {
    background-color: #12151d;
    border: none;
}
QHeaderView::section {
    background-color: #12151d;
    color: #8b93a7;
    border: none;
    border-bottom: 1px solid #272c3b;
    padding: 6px 8px;
    font-size: 12px;
    font-weight: 600;
}
QTableCornerButton::section {
    background-color: #12151d;
    border: none;
}
QTableWidget::item {
    padding: 4px 8px;
    border: none;
}
QToolTip {
    background-color: #222736;
    color: #e8ebf2;
    border: 1px solid #3e4763;
    padding: 4px 6px;
}
"""


def build_stylesheet() -> str:
    """Return the application-wide Qt style sheet."""
    return _BASE_QSS


__all__ = [
    "ACCENT",
    "BG",
    "BORDER",
    "BORDER_STRONG",
    "CYAN",
    "GREEN",
    "MAGENTA",
    "MUTED",
    "PANEL",
    "PANEL_ALT",
    "RED",
    "TEXT",
    "TYPING_BG",
    "TYPING_CORRECT",
    "TYPING_CURSOR_BG",
    "TYPING_CURSOR_FG",
    "TYPING_UNTYPED",
    "TYPING_WRONG",
    "TYPING_WRONG_SPACE_BG",
    "YELLOW",
    "build_stylesheet",
    "set_property",
    "set_tone",
]
