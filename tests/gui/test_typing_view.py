"""Qt tests for the custom typing view."""

from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

from PySide6.QtCore import QEvent, Qt  # noqa: E402
from PySide6.QtGui import QKeyEvent  # noqa: E402
from PySide6.QtTest import QSignalSpy, QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from typspeed.gui.typing_view import TypingView  # noqa: E402


def test_char_roles_cover_untyped_correct_wrong_space_and_cursor(qtbot) -> None:
    view = TypingView()
    qtbot.addWidget(view)
    view.resize(400, 200)
    view.show()

    view.set_model("ab c", "ax", 2, True)
    assert view._char_role(0) == "correct"
    assert view._char_role(1) == "wrong"
    assert view._char_role(2) == "cursor"  # cursor wins over untyped
    assert view._char_role(3) == "untyped"

    # Typing a non-space where the target has a space highlights the space cell.
    view.set_model("a b", "ax", 2, False)
    assert view._char_role(0) == "correct"
    assert view._char_role(1) == "wrong_space"
    assert view._char_role(2) == "untyped"

    # A finished session has no cursor, so the last typed character keeps its role.
    view.set_model("ab", "ab", 2, False)
    assert [view._char_role(index) for index in range(2)] == ["correct", "correct"]
    view.set_model("ab", "xb", 2, False)
    assert [view._char_role(index) for index in range(2)] == ["wrong", "correct"]

    # An active cursor overrides a mistaken character at the same index.
    view.set_model("ab", "x", 0, True)
    assert view._char_role(0) == "cursor"
    assert view._char_role(1) == "untyped"

    assert view.target() == "ab"
    assert view._typed == "x"
    assert view._cursor_index == 0


def test_typing_view_wraps_and_scrolls_to_cursor(qtbot) -> None:
    view = TypingView()
    qtbot.addWidget(view)
    view.resize(360, 220)
    view.show()
    qtbot.waitExposed(view)

    text = " ".join(f"word{index}" for index in range(160))
    view.set_model(text, "", 0, True)
    QApplication.processEvents()
    assert len(view._lines) > 3
    assert view._lines[0][0] == 0
    assert view._lines[-1][0] + view._lines[-1][1] == len(text)
    assert view.verticalScrollBar().maximum() > 0
    assert view.verticalScrollBar().value() == 0

    view.set_model(text, text[: len(text) // 2], len(text) // 2, True)
    QApplication.processEvents()
    assert view.verticalScrollBar().value() > 0
    halfway_scroll = view.verticalScrollBar().value()

    view.set_model(text, text[: len(text) - 1], len(text) - 1, True)
    QApplication.processEvents()
    assert view.verticalScrollBar().value() >= halfway_scroll
    assert not view.grab().isNull()

    # Changing the target resets the scroll position.
    view.set_model("short text", "", 0, True)
    assert view.verticalScrollBar().value() == 0
    assert view.verticalScrollBar().maximum() == 0

    # An empty model renders safely.
    view.set_model("", "", 0, False)
    QApplication.processEvents()
    assert not view.grab().isNull()


def test_typing_view_emits_characters_and_backspace_only_when_enabled(qtbot) -> None:
    view = TypingView()
    qtbot.addWidget(view)
    view.resize(500, 200)
    view.show()
    view.activateWindow()
    view.set_model("abc", "", 0, True)
    view.set_input_enabled(True)
    qtbot.waitUntil(lambda: QApplication.focusWidget() is view, timeout=1000)

    chars = QSignalSpy(view.char_typed)
    backspaces = QSignalSpy(view.backspace_requested)

    QTest.keyClicks(view, "ab")
    QTest.keyClick(view, Qt.Key.Key_Backspace)
    QTest.keyClick(view, Qt.Key.Key_Space)
    QTest.keyClick(view, Qt.Key.Key_Return)
    QTest.keyClick(view, Qt.Key.Key_Tab)
    emitted = [chars.at(index)[0] for index in range(chars.count())]
    assert emitted == ["a", "b", " "]
    assert backspaces.count() == 1

    # Pasting and other shortcuts are ignored entirely.
    QApplication.clipboard().setText("pasted")
    QTest.keyClick(view, Qt.Key.Key_V, Qt.KeyboardModifier.ControlModifier)
    QTest.keyClick(view, Qt.Key.Key_A, Qt.KeyboardModifier.ControlModifier)
    QTest.keyClick(view, Qt.Key.Key_V, Qt.KeyboardModifier.AltModifier)
    QTest.keyClick(view, Qt.Key.Key_V, Qt.KeyboardModifier.MetaModifier)
    QTest.keyClick(view, Qt.Key.Key_Backspace, Qt.KeyboardModifier.ControlModifier)
    assert chars.count() == 3
    assert backspaces.count() == 1

    # Ctrl+Alt is AltGr on Windows and still types printable characters.
    alt_gr_event = QKeyEvent(
        QEvent.Type.KeyPress,
        Qt.Key.Key_At,
        Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier,
        "@",
    )
    QApplication.sendEvent(view, alt_gr_event)
    assert chars.count() == 4
    assert chars.at(3)[0] == "@"
    assert alt_gr_event.isAccepted()

    # Input is ignored completely while disabled.
    view.set_input_enabled(False)
    QTest.keyClicks(view, "xy")
    QTest.keyClick(view, Qt.Key.Key_Backspace)
    assert chars.count() == 4
    assert backspaces.count() == 1

    view.set_input_enabled(True)
    QTest.keyClicks(view, "z")
    assert chars.count() == 5
    assert chars.at(chars.count() - 1)[0] == "z"


def test_typing_view_focus_lock_prevents_tab_focus_traversal(qtbot) -> None:
    view = TypingView()
    qtbot.addWidget(view)
    view.resize(400, 200)
    view.show()
    assert view.focusNextPrevChild(True) in (True, False)
    view.set_focus_locked(True)
    assert view.focusNextPrevChild(True) is True
    assert view.focusNextPrevChild(False) is True
    view.set_focus_locked(False)
    assert view.sizeHint().width() >= view.minimumSizeHint().width()
