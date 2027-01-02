"""Read-only painter widget that renders the text being typed."""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontDatabase,
    QFontMetricsF,
    QKeyEvent,
    QPainter,
    QPaintEvent,
    QResizeEvent,
    QTextLayout,
    QTextOption,
)
from PySide6.QtWidgets import QAbstractScrollArea, QWidget

from .style import (
    TYPING_BG,
    TYPING_CORRECT,
    TYPING_CURSOR_BG,
    TYPING_CURSOR_FG,
    TYPING_UNTYPED,
    TYPING_WRONG,
    TYPING_WRONG_SPACE_BG,
)

_ROLE_UNTYPED = "untyped"
_ROLE_CORRECT = "correct"
_ROLE_WRONG = "wrong"
_ROLE_WRONG_SPACE = "wrong_space"
_ROLE_CURSOR = "cursor"

_COLORS = {
    _ROLE_UNTYPED: (QColor(TYPING_UNTYPED), None),
    _ROLE_CORRECT: (QColor(TYPING_CORRECT), None),
    _ROLE_WRONG: (QColor(TYPING_WRONG), None),
    _ROLE_WRONG_SPACE: (QColor("#ffffff"), QColor(TYPING_WRONG_SPACE_BG)),
    _ROLE_CURSOR: (QColor(TYPING_CURSOR_FG), QColor(TYPING_CURSOR_BG)),
}


class TypingView(QAbstractScrollArea):
    """Paint the target text with per-character highlighting.

    The widget never edits its own content: printable key presses and
    ``Backspace`` are forwarded to the controller as signals, so clipboard
    paste and other editing shortcuts have no effect.
    """

    char_typed = Signal(str)
    backspace_requested = Signal()

    H_MARGIN = 30
    V_MARGIN = 24
    LINE_GAP = 9

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._target = ""
        self._typed = ""
        self._cursor_index = 0
        self._active = True
        self._input_enabled = False
        self._focus_locked = False
        self._layout: QTextLayout | None = None
        self._lines: list[tuple[int, int]] = []
        self._layout_width = -1.0

        font = QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont)
        font.setPixelSize(20)
        self._font = font
        self._bold_font = QFont(font)
        self._bold_font.setBold(True)
        self._metrics = QFontMetricsF(font)
        self._line_height = self._metrics.height() + self.LINE_GAP

        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.verticalScrollBar().setSingleStep(int(round(self._line_height)))
        self.viewport().setAutoFillBackground(False)
        self.setCursor(Qt.CursorShape.IBeamCursor)

    # ------------------------------------------------------------------
    # Public model API
    # ------------------------------------------------------------------

    def target(self) -> str:
        """The text currently displayed for typing."""
        return self._target

    def set_input_enabled(self, enabled: bool) -> None:
        """Allow or ignore typing input."""
        self._input_enabled = enabled

    def set_focus_locked(self, locked: bool) -> None:
        """Keep Tab/Shift+Tab from moving focus away while a test is running."""
        self._focus_locked = locked

    def set_model(self, target: str, typed: str, cursor_index: int, active: bool) -> None:
        """Update the rendered target, typed prefix, cursor and cursor visibility."""
        target_changed = target != self._target
        if target_changed:
            self._target = target
            self._layout_width = -1.0
            self.verticalScrollBar().setValue(0)
        self._typed = typed
        self._cursor_index = max(0, min(cursor_index, len(target)))
        self._active = active
        self._ensure_layout()
        self._update_scrollbars()
        self._scroll_to_cursor()
        self.viewport().update()

    # ------------------------------------------------------------------
    # Layout
    # ------------------------------------------------------------------

    def _content_width(self) -> int:
        return max(120, self.viewport().width() - 2 * self.H_MARGIN)

    def _ensure_layout(self) -> None:
        width = float(self._content_width())
        if self._layout is not None and width == self._layout_width:
            return
        self._layout_width = width
        if not self._target:
            self._layout = None
            self._lines = []
            return
        layout = QTextLayout(self._target, self._font)
        option = QTextOption()
        option.setWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
        layout.setTextOption(option)
        layout.beginLayout()
        lines: list[tuple[int, int]] = []
        while True:
            line = layout.createLine()
            if not line.isValid():
                break
            line.setLineWidth(width)
            lines.append((line.textStart(), line.textLength()))
        layout.endLayout()
        self._layout = layout
        self._lines = lines

    def _total_height(self) -> float:
        if not self._lines:
            return float(2 * self.V_MARGIN)
        return 2 * self.V_MARGIN + len(self._lines) * self._line_height - self.LINE_GAP

    def _update_scrollbars(self) -> None:
        maximum = max(0, int(self._total_height() - self.viewport().height() + 0.999))
        bar = self.verticalScrollBar()
        if bar.maximum() != maximum:
            bar.setRange(0, maximum)
        bar.setPageStep(max(1, self.viewport().height()))
        bar.setSingleStep(int(round(self._line_height)))

    def _line_for_index(self, index: int) -> int:
        if not self._lines:
            return 0
        for line_number, (start, length) in enumerate(self._lines):
            if start <= index < start + length:
                return line_number
        return len(self._lines) - 1

    def _scroll_to_cursor(self) -> None:
        if not self._lines:
            return
        line_number = self._line_for_index(self._cursor_index)
        line_top = self.V_MARGIN + line_number * self._line_height
        line_bottom = line_top + self._line_height
        bar = self.verticalScrollBar()
        scroll = bar.value()
        viewport_height = self.viewport().height()
        margin = self._line_height * 0.5
        if line_top - margin < scroll:
            bar.setValue(max(0, int(line_top - margin)))
        elif line_bottom + margin > scroll + viewport_height:
            bar.setValue(int(line_bottom + margin - viewport_height))

    # ------------------------------------------------------------------
    # Painting
    # ------------------------------------------------------------------

    def _char_role(self, index: int) -> str:
        if self._active and index == self._cursor_index:
            return _ROLE_CURSOR
        if index < len(self._typed):
            if self._typed[index] == self._target[index]:
                return _ROLE_CORRECT
            if self._target[index] == " ":
                return _ROLE_WRONG_SPACE
            return _ROLE_WRONG
        return _ROLE_UNTYPED

    def _paint_line(
        self,
        painter: QPainter,
        start: int,
        length: int,
        left: float,
        line_top: float,
        baseline: float,
    ) -> None:
        end = start + length
        x = left
        metrics = self._metrics
        cell_top = line_top + self.LINE_GAP * 0.25
        cell_height = metrics.height() + self.LINE_GAP * 0.5
        index = start
        while index < end:
            role = self._char_role(index)
            run_end = index + 1
            while run_end < end and self._char_role(run_end) == role:
                run_end += 1
            text = self._target[index:run_end]
            width = metrics.horizontalAdvance(text)
            foreground, background = _COLORS[role]
            if background is not None:
                painter.fillRect(
                    QRectF(x, cell_top, width, cell_height),
                    background,
                )
            painter.setFont(self._bold_font if role != _ROLE_UNTYPED else self._font)
            painter.setPen(foreground)
            painter.drawText(QPointF(x, baseline), text)
            x += width
            index = run_end

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self.viewport())
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        painter.fillRect(self.viewport().rect(), QColor(TYPING_BG))
        if not self._target:
            return
        self._ensure_layout()
        if not self._lines:
            return
        scroll = self.verticalScrollBar().value()
        viewport_height = self.viewport().height()
        first = max(0, int((scroll - self.V_MARGIN) // self._line_height))
        last = min(
            len(self._lines),
            int((scroll + viewport_height - self.V_MARGIN) // self._line_height) + 2,
        )
        baseline_offset = self.LINE_GAP * 0.5 + self._metrics.ascent()
        for line_number in range(first, last):
            start, length = self._lines[line_number]
            line_top = self.V_MARGIN + line_number * self._line_height - scroll
            self._paint_line(
                painter,
                start,
                length,
                float(self.H_MARGIN),
                line_top,
                line_top + baseline_offset,
            )

    # ------------------------------------------------------------------
    # Events
    # ------------------------------------------------------------------

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self._ensure_layout()
        self._update_scrollbars()
        self._scroll_to_cursor()

    def sizeHint(self) -> QSize:
        return QSize(760, 340)

    def minimumSizeHint(self) -> QSize:
        return QSize(320, 160)

    def focusNextPrevChild(self, next_widget: bool) -> bool:
        if self._focus_locked:
            return True
        return super().focusNextPrevChild(next_widget)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if not self._input_enabled:
            super().keyPressEvent(event)
            return
        modifiers = event.modifiers()
        shortcut_modifiers = modifiers & (
            Qt.KeyboardModifier.ControlModifier
            | Qt.KeyboardModifier.AltModifier
            | Qt.KeyboardModifier.MetaModifier
        )
        # Ignore clipboard/menu shortcuts (Ctrl+V, Cmd+V, Alt+F, ...). Ctrl+Alt is
        # allowed because Windows reports AltGr that way for printable characters.
        alt_gr = (
            bool(modifiers & Qt.KeyboardModifier.ControlModifier)
            and bool(modifiers & Qt.KeyboardModifier.AltModifier)
            and not bool(modifiers & Qt.KeyboardModifier.MetaModifier)
        )
        if shortcut_modifiers and not alt_gr:
            event.ignore()
            return
        if event.key() == Qt.Key.Key_Backspace:
            self.backspace_requested.emit()
            event.accept()
            return
        text = event.text()
        if text and text.isprintable():
            self.char_typed.emit(text)
            event.accept()
            return
        event.ignore()


__all__ = ["TypingView"]
