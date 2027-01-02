"""Qt integration tests for the Typspeed main window."""

from __future__ import annotations

import os
import sys
import threading
from datetime import datetime, timezone
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

from PySide6.QtCore import Qt, QTimer  # noqa: E402
from PySide6.QtGui import QKeySequence  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from typspeed.config import AppConfig, load_config, save_config  # noqa: E402
from typspeed.gui import runtime as gui_runtime  # noqa: E402
from typspeed.gui.controller import Phase  # noqa: E402
from typspeed.gui.dialogs import ResultDialog, SettingsDialog, StatsDialog  # noqa: E402
from typspeed.gui.main_window import MainWindow  # noqa: E402
from typspeed.gui.style import build_stylesheet  # noqa: E402
from typspeed.localization import translate  # noqa: E402
from typspeed.stats import AttemptRecord, load_stats, save_stats, utc_timestamp  # noqa: E402
from typspeed.texts import (  # noqa: E402
    SourceError,
    TextDocument,
    normalize_text,
    select_target_from_normalized,
)
from typspeed.typing import FinishReason, TestState, format_clock  # noqa: E402

FIXED_WALL_TIME = datetime(2026, 1, 2, 10, 30, tzinfo=timezone.utc)
LONG_TEXT = "lorem ipsum dolor sit amet consectetur adipiscing elit " * 80
SHORT_TEXT = "abcde"


@pytest.fixture(autouse=True)
def styled_application(qapp: QApplication) -> None:
    qapp.setStyleSheet(build_stylesheet())


@pytest.fixture(autouse=True)
def cleanup_top_level_widgets(qapp: QApplication):
    yield
    # Destroy closed windows immediately so their application-wide shortcuts do
    # not outlive the test and become ambiguous with the next window's actions.
    for widget in qapp.topLevelWidgets():
        widget.close()
        widget.deleteLater()
    qapp.processEvents()


def make_window(
    qtbot,
    tmp_path: Path,
    *,
    text: str = LONG_TEXT,
    title: str = "Article",
    loader=None,
    url_loader=None,
    file_loader=None,
    config: AppConfig | None = None,
    saved_config: AppConfig | None = None,
    config_path: Path | None = None,
    stats_path: Path | None = None,
    clock=None,
):
    path = config_path if config_path is not None else tmp_path / "config.toml"
    if saved_config is not None and not path.exists():
        save_config(saved_config, path)
    kwargs: dict[str, object] = {}
    if clock is not None:
        kwargs["clock"] = clock
    window = MainWindow(
        config=config if config is not None else AppConfig(duration_seconds=60, ui_language="ru"),
        saved_config=saved_config,
        config_path=path,
        stats_path=stats_path,
        wikipedia_loader=loader or (lambda language, needed: TextDocument(text=text, title=title)),
        url_loader=url_loader,
        file_loader=file_loader,
        wall_clock=lambda: FIXED_WALL_TIME,
        **kwargs,  # type: ignore[arg-type]
    )
    qtbot.addWidget(window)
    window.show()
    return window, path


def start_ready(qtbot, window: MainWindow) -> None:
    window.start()
    qtbot.waitUntil(lambda: window.controller.session is not None, timeout=4000)
    qtbot.waitUntil(
        lambda: QApplication.focusWidget() is window.typing_view,
        timeout=2000,
    )


def wait_modal(qtbot, callback, *, delay_ms: int = 50) -> dict[str, object]:
    captured: dict[str, object] = {}

    def handle() -> None:
        dialog = QApplication.activeModalWidget()
        captured["dialog"] = dialog
        if dialog is not None:
            callback(dialog, captured)

    QTimer.singleShot(delay_ms, handle)
    return captured


def type_text(qtbot, window: MainWindow, text: str) -> None:
    QTest.keyClicks(window.typing_view, text)


def test_initial_loading_cancel_and_stale_result_is_ignored(qtbot, tmp_path: Path) -> None:
    gate = threading.Event()

    def slow_loader(language: str, needed_chars: int) -> TextDocument:
        gate.wait(5)
        return TextDocument(text=LONG_TEXT, title="Late")

    window, _ = make_window(qtbot, tmp_path, loader=slow_loader)
    try:
        window.start()
        qtbot.waitUntil(lambda: window.controller.is_loading, timeout=2000)
        assert window._stack.currentWidget() is window._loading_page
        assert window._loading_cancel_button.isVisible()
        assert window._loading_cancel_button.isEnabled()
        assert window._loading_cancel_button.text() == translate("ru", "common.cancel")
        assert window._loading_label.text() == translate("ru", "loading.text")
        assert window._loading_bar.isVisible()
        assert not window._controls_panel.isVisible()
        assert not window._url_input.isEnabled()

        qtbot.mouseClick(window._loading_cancel_button, Qt.MouseButton.LeftButton)
        qtbot.waitUntil(lambda: not window.controller.is_loading, timeout=2000)
        assert window.controller.phase is Phase.ERROR
        assert window.controller.load_error == translate("ru", "error.load_cancelled")
        assert window.controller.session is None
        assert window._stack.currentWidget() is window._error_page
        assert window._error_message_label.text() == translate("ru", "error.load_cancelled")
        assert window._error_title_label.text() == translate("ru", "error.title")
        assert window._controls_panel.isVisible()
        assert window._retry_button.isVisible()
        qtbot.waitUntil(
            lambda: QApplication.focusWidget() is window._retry_button,
            timeout=2000,
        )
    finally:
        gate.set()

    qtbot.waitUntil(lambda: all(not thread.is_alive() for thread in window._threads), timeout=3000)
    qtbot.wait(50)
    # The cancelled worker result is stale and must not replace the error page.
    assert window.controller.phase is Phase.ERROR
    assert window.controller.load_error == translate("ru", "error.load_cancelled")
    assert window.controller.session is None
    assert window._stack.currentWidget() is window._error_page


def test_loading_success_displays_text_header_and_live_metrics(
    qtbot,
    tmp_path: Path,
    fake_clock,
) -> None:
    clock = fake_clock()
    window, _ = make_window(qtbot, tmp_path, clock=clock)
    start_ready(qtbot, window)

    session = window.controller.session
    assert session is not None
    assert window._stack.currentWidget() is window._typing_page
    assert window.typing_view.target() == session.target
    assert window._controls_panel.isVisible()
    assert window._notice_bar.isHidden()
    assert window._source_label.toolTip() == translate(
        "ru",
        "source.wikipedia",
        code="EN",
        title="Article",
    )
    assert window._time_caption.text() == translate("ru", "common.time")
    assert window._time_value.text() == format_clock(60)
    assert window._net_value.text() == "—"
    assert window._accuracy_value.text() == "—"
    assert window._progress_value.text() == "—"
    assert window._duration_label.text() == format_clock(60)
    assert window._controls_hint.text() == translate("ru", "hint.ready")
    assert window._footer_hint_label.text() == translate("ru", "gui.footer_hint")
    assert window._settings_button.text() == translate("ru", "common.settings")
    assert window._browse_button.text() == translate("ru", "gui.browse")
    assert window._typing_view._input_enabled is True
    assert window._typing_view._focus_locked is False

    type_text(qtbot, window, "lo")
    assert window.controller.session is not None
    assert window.controller.session.typed == "lo"
    assert window.controller.phase is Phase.RUNNING
    assert window._typing_view._focus_locked is True
    assert window._time_caption.text() == translate("ru", "common.remaining")
    assert window._time_value.text() == format_clock(60)
    assert window._time_value.property("tone") == "yellow"
    assert window._timer.isActive()

    clock.advance(15)
    window._on_timer()
    assert window._time_value.text() == format_clock(45)
    snapshot = session.metrics()
    assert window._net_value.text() == str(int(round(snapshot.net_cpm)))
    assert window._accuracy_value.text() == f"{snapshot.accuracy:.1f}%"
    assert window._progress_value.text() == f"{round(snapshot.progress * 100)}%"
    assert window._typing_view._typed == "lo"
    assert window._typing_view._cursor_index == 2
    # Rendering the custom-painted widget must not raise.
    assert not window.grab().isNull()


def test_typing_backspace_restart_and_text_completion_result(qtbot, tmp_path: Path) -> None:
    window, _ = make_window(qtbot, tmp_path, text=SHORT_TEXT, title="Short")
    start_ready(qtbot, window)
    assert window.typing_view.target() == SHORT_TEXT

    type_text(qtbot, window, "ab")
    assert window.controller.session is not None
    assert window.controller.session.typed == "ab"
    QTest.keyClick(window.typing_view, Qt.Key.Key_Backspace)
    assert window.controller.session.typed == "a"

    window.activateWindow()
    qtbot.wait(20)
    QTest.keyClick(window, Qt.Key.Key_R, Qt.KeyboardModifier.ControlModifier)
    assert window.controller.session is not None
    assert window.controller.session.state is TestState.READY
    assert window.controller.session.typed == ""
    assert window.typing_view.target() == SHORT_TEXT
    assert window._typing_view._input_enabled is True
    assert window._typing_view._focus_locked is False
    assert QApplication.focusWidget() is window.typing_view

    def finish_result(dialog, store) -> None:
        store["dialog"] = dialog
        QTest.keyClick(dialog, Qt.Key.Key_Return)

    captured = wait_modal(qtbot, finish_result)
    type_text(qtbot, window, "abcd")
    QTest.keyClick(window.typing_view, Qt.Key.Key_E)
    assert captured.get("dialog") is not None
    assert isinstance(captured["dialog"], ResultDialog)
    assert window._result_dialog is None
    assert window.controller.phase is Phase.READY
    assert window.controller.session is not None
    assert window.controller.session.typed == ""
    # Completing the whole passage wraps the continuation offset to the start.
    assert window.typing_view.target() == SHORT_TEXT
    assert len(window.controller.stats) == 1
    attempt = window.controller.stats[0]
    assert attempt.finish_reason == FinishReason.TEXT_COMPLETE.value
    assert load_stats(tmp_path / "stats.toml") == (attempt,)
    assert window._toast_label.text() == ""


def test_escape_finishes_test_and_continue_advances_text(qtbot, tmp_path: Path) -> None:
    window, _ = make_window(qtbot, tmp_path, text=LONG_TEXT, title="Long")
    start_ready(qtbot, window)
    type_text(qtbot, window, LONG_TEXT[:10])
    assert window.controller.phase is Phase.RUNNING

    captured = wait_modal(qtbot, lambda dialog, store: dialog._continue_button.click())
    window.activateWindow()
    qtbot.wait(20)
    QTest.keyClick(window, Qt.Key.Key_Escape)

    dialog = captured.get("dialog")
    assert isinstance(dialog, ResultDialog)
    assert window.controller.phase is Phase.READY
    assert window.controller.session is not None
    assert window.controller.session.typed == ""
    expected_target = select_target_from_normalized(
        normalize_text(LONG_TEXT),
        60,
        offset=10,
        ui_language="ru",
    )
    assert window.typing_view.target() == expected_target
    assert len(window.controller.stats) == 1
    assert window.controller.stats[0].finish_reason == FinishReason.MANUAL.value
    assert window.focusWidget() is window.typing_view


def test_result_new_action_reloads_text_via_f5(qtbot, tmp_path: Path) -> None:
    state = {"calls": 0}

    def loader(language: str, needed_chars: int) -> TextDocument:
        state["calls"] += 1
        return TextDocument(text=SHORT_TEXT, title=f"Text {state['calls']}")

    window, _ = make_window(qtbot, tmp_path, loader=loader)
    start_ready(qtbot, window)
    assert window.controller.document is not None
    assert window.controller.document.title == "Text 1"

    captured = wait_modal(
        qtbot,
        lambda dialog, store: QTest.keyClick(dialog, Qt.Key.Key_F5),
    )
    type_text(qtbot, window, SHORT_TEXT)
    assert captured.get("dialog") is not None
    qtbot.waitUntil(
        lambda: (
            window.controller.document is not None and window.controller.document.title == "Text 2"
        ),
        timeout=4000,
    )
    assert window.controller.phase is Phase.READY
    assert window.controller.session is not None
    assert window.controller.session.typed == ""
    assert window.typing_view.target() == SHORT_TEXT
    assert state["calls"] == 2
    assert len(window.controller.stats) == 1
    assert not (tmp_path / "config.toml").exists()


def test_reload_failure_shows_notice_retry_preserves_text_and_recovers(
    qtbot,
    tmp_path: Path,
) -> None:
    state = {"fail": True}

    def url_loader(url: str) -> TextDocument:
        if state["fail"]:
            raise SourceError("Сайт недоступен")
        return TextDocument(text="fresh text for typing " * 40, title="Fresh")

    window, config_path = make_window(
        qtbot,
        tmp_path,
        url_loader=url_loader,
        text=LONG_TEXT,
        title="Old",
    )
    start_ready(qtbot, window)
    old_target = window.typing_view.target()

    # An invalid URL fails immediately and keeps the old text and focus in the field.
    window._url_input.setText("not a url")
    qtbot.mouseClick(window._load_url_button, Qt.MouseButton.LeftButton)
    assert window.controller.is_loading is False
    assert window.controller.load_error
    assert window.typing_view.target() == old_target
    assert QApplication.focusWidget() is window._url_input
    assert window._notice_bar.isVisible()
    assert window._notice_label.text() == translate(
        "ru",
        "error.notice",
        message=window.controller.load_error,
    )
    assert window._notice_cancel_button.isHidden()
    assert window._retry_button.isVisible()

    # A rejected remote load keeps the old text and points at the URL field.
    window._url_input.setText("https://example.com/new")
    qtbot.mouseClick(window._load_url_button, Qt.MouseButton.LeftButton)
    qtbot.waitUntil(
        lambda: (
            not window.controller.is_loading and window.controller.load_error == "Сайт недоступен"
        ),
        timeout=4000,
    )
    assert window.typing_view.target() == old_target
    assert window.controller.phase is Phase.READY
    assert window._notice_bar.isVisible()
    assert window._notice_bar.property("state") == "error"
    assert window._notice_label.property("tone") == "red"
    assert window._notice_label.text() == translate(
        "ru",
        "error.notice",
        message="Сайт недоступен",
    )
    assert window._retry_button.isVisible()
    assert QApplication.focusWidget() is window._url_input
    assert window._url_input.selectedText() == "https://example.com/new"
    assert window._controls_hint.text() == translate("ru", "hint.ready")

    state["fail"] = False
    qtbot.mouseClick(window._retry_button, Qt.MouseButton.LeftButton)
    qtbot.waitUntil(
        lambda: (
            window.controller.document is not None and window.controller.document.title == "Fresh"
        ),
        timeout=4000,
    )
    assert window.controller.load_error is None
    assert window._notice_bar.isHidden()
    assert window._retry_button.isHidden()
    assert window.typing_view.target().startswith("fresh text")
    assert QApplication.focusWidget() is window.typing_view
    saved = load_config(config_path)
    assert saved.source_mode == "url"
    assert saved.custom_url == "https://example.com/new"


def test_cancel_reload_with_existing_text_keeps_old_text_and_focus(
    qtbot,
    tmp_path: Path,
) -> None:
    gate = threading.Event()

    def slow_url(url: str) -> TextDocument:
        gate.wait(5)
        return TextDocument(text="late text " * 50, title="Late")

    window, _ = make_window(qtbot, tmp_path, url_loader=slow_url, text=LONG_TEXT, title="Old")
    start_ready(qtbot, window)
    old_target = window.typing_view.target()
    try:
        window._url_input.setText("https://example.com/slow")
        QTest.keyClick(window._url_input, Qt.Key.Key_Return)
        qtbot.waitUntil(lambda: window.controller.is_loading, timeout=2000)

        assert window.controller.phase is Phase.READY
        assert window._notice_bar.isVisible()
        assert window._notice_label.text() == translate("ru", "loading.active")
        assert window._notice_bar.property("state") == "info"
        assert window._notice_cancel_button.isVisible()
        assert not window._url_input.isEnabled()
        assert not window._file_input.isEnabled()
        assert not window._load_url_button.isEnabled()
        assert not window._open_file_button.isEnabled()
        assert not window._wikipedia_button.isEnabled()
        assert not window._browse_button.isEnabled()
        assert not window._actions["new_text"].isEnabled()
        assert window._typing_view._input_enabled is False
        # Key presses are ignored while a reload is in flight.
        type_text(qtbot, window, "lorem")
        assert window.controller.session is not None
        assert window.controller.session.typed == ""

        qtbot.mouseClick(window._notice_cancel_button, Qt.MouseButton.LeftButton)
        qtbot.waitUntil(lambda: not window.controller.is_loading, timeout=2000)
        assert window.controller.load_error is None
        assert window.controller.phase is Phase.READY
        assert window.typing_view.target() == old_target
        assert window._notice_bar.isHidden()
        assert window._url_input.isEnabled()
        assert window._typing_view._input_enabled is True
        assert QApplication.focusWidget() is window.typing_view
    finally:
        gate.set()

    qtbot.waitUntil(lambda: all(not thread.is_alive() for thread in window._threads), timeout=3000)
    qtbot.wait(60)
    assert window.controller.document is not None
    assert window.controller.document.title == "Old"
    assert window.typing_view.target() == old_target
    assert window._notice_bar.isHidden()
    type_text(qtbot, window, "lo")
    assert window.controller.session is not None
    assert window.controller.session.typed == "lo"


def test_f5_in_ready_state_loads_new_text(qtbot, tmp_path: Path) -> None:
    state = {"calls": 0}

    def loader(language: str, needed_chars: int) -> TextDocument:
        state["calls"] += 1
        return TextDocument(text=LONG_TEXT, title=f"Text {state['calls']}")

    window, _ = make_window(qtbot, tmp_path, loader=loader)
    start_ready(qtbot, window)
    assert window.controller.document is not None
    assert window.controller.document.title == "Text 1"

    window.activateWindow()
    qtbot.wait(20)
    QTest.keyClick(window, Qt.Key.Key_F5)
    qtbot.waitUntil(
        lambda: (
            window.controller.document is not None and window.controller.document.title == "Text 2"
        ),
        timeout=4000,
    )
    assert window.controller.phase is Phase.READY
    assert state["calls"] == 2
    assert QApplication.focusWidget() is window.typing_view
    assert not (tmp_path / "config.toml").exists()


def test_duration_buttons_arrows_and_focus_in_inputs(qtbot, tmp_path: Path) -> None:
    window, config_path = make_window(
        qtbot,
        tmp_path,
        config=AppConfig(duration_seconds=60, ui_language="ru"),
        saved_config=AppConfig(duration_seconds=60, ui_language="ru"),
    )
    start_ready(qtbot, window)
    assert window._duration_label.text() == "1:00"

    window.activateWindow()
    qtbot.wait(20)
    QTest.keyClick(window, Qt.Key.Key_Right)
    assert window.controller.config.duration_seconds == 90
    assert window._duration_label.text() == "1:30"
    assert window._time_value.text() == "1:30"
    assert load_config(config_path).duration_seconds == 90
    assert QApplication.focusWidget() is window.typing_view

    qtbot.mouseClick(window._time_down_button, Qt.MouseButton.LeftButton)
    assert window.controller.config.duration_seconds == 60
    assert window._duration_label.text() == "1:00"
    assert QApplication.focusWidget() is window.typing_view

    # Arrow shortcuts are disabled while a text field has focus, and Esc returns to typing.
    window._url_input.setText("abc")
    qtbot.mouseClick(window._url_input, Qt.MouseButton.LeftButton)
    window._url_input.setCursorPosition(0)
    assert QApplication.focusWidget() is window._url_input
    qtbot.waitUntil(lambda: not window._actions["duration_up"].isEnabled(), timeout=1000)
    assert not window._actions["duration_down"].isEnabled()
    QTest.keyClick(window._url_input, Qt.Key.Key_Right)
    assert window.controller.config.duration_seconds == 60
    assert window._url_input.cursorPosition() == 1

    QTest.keyClick(window, Qt.Key.Key_Escape)
    qtbot.waitUntil(
        lambda: QApplication.focusWidget() is window.typing_view,
        timeout=1000,
    )
    qtbot.waitUntil(lambda: window._actions["duration_up"].isEnabled(), timeout=1000)
    QTest.keyClick(window, Qt.Key.Key_Right)
    assert window.controller.config.duration_seconds == 90


def test_duration_bounds_disable_controls(qtbot, tmp_path: Path) -> None:
    window, _ = make_window(
        qtbot,
        tmp_path,
        config=AppConfig(duration_seconds=600, ui_language="ru"),
        saved_config=AppConfig(duration_seconds=600, ui_language="ru"),
        config_path=tmp_path / "max.toml",
    )
    start_ready(qtbot, window)
    assert window._duration_label.text() == "10:00"
    assert not window._time_up_button.isEnabled()
    assert window._time_down_button.isEnabled()
    window.activateWindow()
    qtbot.wait(20)
    QTest.keyClick(window, Qt.Key.Key_Right)
    assert window.controller.config.duration_seconds == 600
    qtbot.mouseClick(window._time_down_button, Qt.MouseButton.LeftButton)
    assert window.controller.config.duration_seconds == 570
    assert window._time_up_button.isEnabled()

    second, _ = make_window(
        qtbot,
        tmp_path,
        config=AppConfig(duration_seconds=30, ui_language="ru"),
        saved_config=AppConfig(duration_seconds=30, ui_language="ru"),
        config_path=tmp_path / "min.toml",
    )
    start_ready(qtbot, second)
    assert not second._time_down_button.isEnabled()
    second.activateWindow()
    qtbot.wait(20)
    QTest.keyClick(second, Qt.Key.Key_Left)
    assert second.controller.config.duration_seconds == 30
    qtbot.mouseClick(second._time_up_button, Qt.MouseButton.LeftButton)
    assert second.controller.config.duration_seconds == 60
    assert second._duration_label.text() == "1:00"


def test_browse_fills_file_field_without_loading(qtbot, tmp_path: Path, monkeypatch) -> None:
    sample = tmp_path / "sample.txt"
    sample.write_text(LONG_TEXT, encoding="utf-8")
    calls: list[tuple[object, str, str, str]] = []
    selection = {"value": (str(sample), "Text files (*.txt)")}

    class FakeFileDialog:
        @staticmethod
        def getOpenFileName(parent, title, directory, filters):
            calls.append((parent, title, directory, filters))
            return selection["value"]

    monkeypatch.setattr("typspeed.gui.main_window.QFileDialog", FakeFileDialog)

    def file_loader(path: str) -> TextDocument:
        return TextDocument(text="file text for typing " * 30, title="From file")

    window, config_path = make_window(qtbot, tmp_path, file_loader=file_loader)
    start_ready(qtbot, window)
    old_target = window.typing_view.target()
    old_session = window.controller.session

    qtbot.mouseClick(window._browse_button, Qt.MouseButton.LeftButton)
    assert window._file_input.text() == str(sample)
    assert window.controller.is_loading is False
    assert window.controller.session is old_session
    assert window.typing_view.target() == old_target
    assert len(calls) == 1
    _, title, directory, filters = calls[0]
    assert title == translate("ru", "gui.file_dialog.title")
    assert filters == translate("ru", "gui.file_dialog.filter")
    assert directory == str(Path.home())
    assert not config_path.exists()

    # Cancelling the dialog leaves the current field value untouched.
    selection["value"] = ("", filters)
    qtbot.mouseClick(window._browse_button, Qt.MouseButton.LeftButton)
    assert window._file_input.text() == str(sample)
    assert calls[-1][2] == str(sample.parent)

    # The Open button loads the chosen file.
    qtbot.mouseClick(window._open_file_button, Qt.MouseButton.LeftButton)
    qtbot.waitUntil(
        lambda: (
            window.controller.document is not None
            and window.controller.document.title == "From file"
        ),
        timeout=4000,
    )
    assert window.typing_view.target().startswith("file text")
    saved = load_config(config_path)
    assert saved.source_mode == "file"
    assert saved.custom_file == str(sample)


def test_stats_dialog_via_f2_and_action_states(qtbot, tmp_path: Path) -> None:
    stats_path = tmp_path / "stats.toml"
    attempts = []
    for index in range(2):
        attempts.append(
            AttemptRecord(
                completed_at=utc_timestamp(FIXED_WALL_TIME),
                source=f"Wikipedia RU · Article {index}",
                finish_reason="time",
                duration_seconds=60,
                elapsed_seconds=60.0,
                net_cpm=180.0 + index * 20,
                gross_cpm=190.0 + index * 20,
                accuracy=95.0 + index,
                typed_total=190 + index * 20,
                correct_final=180 + index * 20,
                typed_final=188 + index * 20,
                target_length=400,
            )
        )
    save_stats(tuple(attempts), stats_path, ui_language="ru")

    window, _ = make_window(qtbot, tmp_path, stats_path=stats_path)
    start_ready(qtbot, window)
    assert window._actions["escape"].isEnabled()
    assert not window._actions["restart"].isEnabled()
    assert window._actions["stats"].isEnabled()
    assert window._actions["new_text"].isEnabled()
    assert window._actions["settings"].isEnabled()
    assert window._actions["quit"].isEnabled()

    captured = wait_modal(qtbot, lambda dialog, store: dialog.reject())
    window.activateWindow()
    qtbot.wait(20)
    QTest.keyClick(window, Qt.Key.Key_F2)
    dialog = captured.get("dialog")
    assert isinstance(dialog, StatsDialog)
    assert dialog.table.rowCount() == 2
    assert dialog.windowTitle() == translate("ru", "stats.title")
    assert window._stats_dialog is None
    assert window.focusWidget() is window.typing_view

    type_text(qtbot, window, "lo")
    assert not window._actions["stats"].isEnabled()
    assert not window._actions["new_text"].isEnabled()
    assert not window._actions["settings"].isEnabled()
    assert window._actions["restart"].isEnabled()
    assert not window._actions["duration_up"].isEnabled()
    # F2 is ignored during a running test and opens no dialog.
    window._action_show_stats()
    assert QApplication.activeModalWidget() is None

    window.activateWindow()
    qtbot.wait(20)
    QTest.keyClick(window, Qt.Key.Key_R, Qt.KeyboardModifier.ControlModifier)
    assert window.controller.phase is Phase.READY
    assert window._actions["stats"].isEnabled()
    assert window._actions["new_text"].isEnabled()


def test_result_dialog_f2_opens_stats(qtbot, tmp_path: Path) -> None:
    window, _ = make_window(qtbot, tmp_path, text=SHORT_TEXT, title="Short")
    start_ready(qtbot, window)
    opened: dict[str, object] = {}

    def handle_result(dialog, store) -> None:
        def handle_stats() -> None:
            stats = QApplication.activeModalWidget()
            opened["stats"] = stats
            if stats is not None:
                stats.reject()

        QTimer.singleShot(50, handle_stats)
        QTest.keyClick(dialog, Qt.Key.Key_F2)
        # Close the result window after the nested statistics dialog is gone.
        dialog._continue_button.click()

    captured = wait_modal(qtbot, handle_result)
    type_text(qtbot, window, SHORT_TEXT)
    assert isinstance(captured.get("dialog"), ResultDialog)
    assert isinstance(opened.get("stats"), StatsDialog)
    assert window.controller.phase is Phase.READY


def test_settings_dialog_live_preview_cancel_and_apply(qtbot, tmp_path: Path) -> None:
    stored = AppConfig(
        duration_seconds=60,
        source_mode="wikipedia",
        language="en",
        ui_language="ru",
    )
    config_path = tmp_path / "config.toml"
    save_config(stored, config_path)
    window, _ = make_window(
        qtbot,
        tmp_path,
        config=stored,
        saved_config=stored,
        config_path=config_path,
    )
    start_ready(qtbot, window)
    assert window.windowTitle() == f"Typspeed — {translate('ru', 'app.subtitle')}"
    assert window._browse_button.text() == translate("ru", "gui.browse")

    def cancel_after_preview(dialog, store) -> None:
        assert isinstance(dialog, SettingsDialog)
        assert dialog.ui_language_combo.currentData() == "ru"
        assert dialog.wikipedia_input.text() == "en"
        dialog.ui_language_combo.setCurrentIndex(dialog.ui_language_combo.findData("en"))
        assert window.controller.ui_language == "en"
        assert window.windowTitle() == f"Typspeed — {translate('en', 'app.subtitle')}"
        assert window._browse_button.text() == translate("en", "gui.browse")
        assert window._settings_button.text() == translate("en", "common.settings")
        assert dialog.windowTitle() == translate("en", "common.settings")
        assert dialog._save_button.text() == translate("en", "common.save")
        # Preview is not persisted.
        assert load_config(config_path).ui_language == "ru"
        dialog.reject()

    captured = wait_modal(qtbot, cancel_after_preview)
    window.activateWindow()
    qtbot.wait(20)
    QTest.keySequence(window, QKeySequence("Ctrl+,"))
    assert isinstance(captured.get("dialog"), SettingsDialog)
    assert window._settings_dialog is None
    assert window.controller.ui_language == "ru"
    assert window.windowTitle() == f"Typspeed — {translate('ru', 'app.subtitle')}"
    assert window._browse_button.text() == translate("ru", "gui.browse")

    def apply_with_validation(dialog, store) -> None:
        dialog.ui_language_combo.setCurrentIndex(dialog.ui_language_combo.findData("en"))
        dialog.wikipedia_input.setText("not a language!")
        dialog._save_button.click()
        store["error_visible"] = dialog._error_label.isVisible()
        store["error_text"] = dialog._error_label.text()
        store["still_open"] = dialog.isVisible()
        assert QApplication.activeModalWidget() is dialog
        dialog.wikipedia_input.setText("de")
        dialog._save_button.click()

    captured = wait_modal(qtbot, apply_with_validation)
    window.activateWindow()
    qtbot.wait(20)
    QTest.keySequence(window, QKeySequence("Ctrl+,"))
    assert isinstance(captured.get("dialog"), SettingsDialog)
    assert captured.get("error_visible") is True
    assert str(captured.get("error_text"))
    assert captured.get("still_open") is True
    assert window._settings_dialog is None
    assert window.controller.ui_language == "en"
    assert window.controller.config.language == "de"
    saved = load_config(config_path)
    assert (saved.ui_language, saved.language) == ("en", "de")
    assert window.windowTitle() == f"Typspeed — {translate('en', 'app.subtitle')}"
    assert window._settings_button.text() == translate("en", "common.settings")
    assert window.controller.phase is Phase.READY


def test_settings_dialog_shortcut_buttons_use_shortcut_helpers(
    qtbot,
    tmp_path: Path,
    monkeypatch,
) -> None:
    stored = AppConfig(
        duration_seconds=60,
        source_mode="wikipedia",
        language="en",
        ui_language="ru",
    )
    window, _ = make_window(
        qtbot,
        tmp_path,
        config=stored,
        saved_config=stored,
        config_path=tmp_path / "config.toml",
    )
    start_ready(qtbot, window)
    shortcut_path = tmp_path / "Typspeed.desktop"
    calls: list[tuple[str, object]] = []

    def fake_install(*, executable=None, ui_language="auto"):
        calls.append(("install", (executable, ui_language)))
        return [shortcut_path]

    def fake_remove():
        calls.append(("remove", None))
        return [shortcut_path]

    monkeypatch.setattr(
        "typspeed.gui.main_window.shortcut.install_shortcut",
        fake_install,
    )
    monkeypatch.setattr(
        "typspeed.gui.main_window.shortcut.remove_shortcut",
        fake_remove,
    )

    def click_shortcut_buttons(dialog, store) -> None:
        assert isinstance(dialog, SettingsDialog)
        assert not dialog._shortcut_section.isHidden()
        dialog._install_shortcut_button.click()
        store["installed"] = dialog._shortcut_status_label.text()
        dialog._remove_shortcut_button.click()
        store["removed"] = dialog._shortcut_status_label.text()
        dialog.reject()

    captured = wait_modal(qtbot, click_shortcut_buttons)
    window.activateWindow()
    qtbot.wait(20)
    QTest.keySequence(window, QKeySequence("Ctrl+,"))

    assert isinstance(captured.get("dialog"), SettingsDialog)
    assert calls == [
        ("install", (sys.executable, "ru")),
        ("remove", None),
    ]
    assert captured["installed"] == translate(
        "ru",
        "gui.shortcut.created",
        paths=str(shortcut_path),
    )
    assert captured["removed"] == translate(
        "ru",
        "gui.shortcut.removed",
        paths=str(shortcut_path),
    )
    assert window._settings_dialog is None


def test_notification_toast_and_quit_action(qtbot, tmp_path: Path) -> None:
    window, _ = make_window(qtbot, tmp_path)
    start_ready(qtbot, window)

    window._on_notify("Не удалось сохранить статистику")
    assert window._toast_label.text() == "Не удалось сохранить статистику"
    assert window._toast_timer.isActive()
    assert window._toast_timer.interval() == 6000
    window._clear_toast()
    assert window._toast_label.text() == ""

    assert window._actions["quit"].shortcut() == QKeySequence("Ctrl+Q")
    assert window._actions["settings"].shortcut() == QKeySequence("Ctrl+,")
    window.activateWindow()
    qtbot.wait(20)
    QTest.keySequence(window, QKeySequence("Ctrl+Q"))
    qtbot.waitUntil(lambda: not window.isVisible(), timeout=1000)


def test_run_gui_with_existing_application(
    qapp: QApplication,
    qtbot,
    tmp_path: Path,
    monkeypatch,
) -> None:
    calls: list[object] = []
    captured: dict[str, object] = {}

    class FakeWindow:
        def __init__(self, **kwargs) -> None:
            captured.update(kwargs)
            calls.append("init")

        def show(self) -> None:
            calls.append("show")

        def start(self) -> None:
            calls.append("start")

    monkeypatch.setattr("typspeed.gui.main_window.MainWindow", FakeWindow)
    effective = AppConfig(duration_seconds=120, language="ru", ui_language="ru")
    stored = AppConfig(duration_seconds=60, ui_language="ru")
    config_path = tmp_path / "config.toml"

    result = gui_runtime.run_gui(
        effective=effective,
        stored=stored,
        config_path=config_path,
    )

    assert result == 0
    assert calls == ["init", "show", "start"]
    assert captured == {
        "config": effective,
        "saved_config": stored,
        "config_path": config_path,
    }
    assert qapp.applicationName() == "Typspeed"
    assert qapp.applicationDisplayName() == "Typspeed"
    assert qapp.organizationName() == "Typspeed"
    assert qapp.styleSheet() == build_stylesheet()
    del qtbot
