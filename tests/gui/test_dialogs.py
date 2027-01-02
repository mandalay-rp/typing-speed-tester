"""Qt tests for the result, statistics, and settings dialogs."""

from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QDialog, QLabel  # noqa: E402

from typspeed.gui.dialogs import (  # noqa: E402
    ResultDialog,
    SettingsDialog,
    StatsChart,
    StatsDialog,
)
from typspeed.gui.style import build_stylesheet  # noqa: E402
from typspeed.localization import translate  # noqa: E402
from typspeed.stats import (  # noqa: E402
    AttemptRecord,
    format_attempt_time,
    format_cpm_delta,
    format_total_time,
    summarize_attempts,
    utc_timestamp,
)
from typspeed.typing import (  # noqa: E402
    FinishReason,
    Metrics,
    format_accuracy,
    format_cpm,
    format_elapsed,
)

BASE_TIME = datetime(2026, 1, 2, 12, 0, tzinfo=timezone.utc)


@pytest.fixture(autouse=True)
def styled_application(qapp: QApplication) -> None:
    qapp.setStyleSheet(build_stylesheet())


def make_metrics(**overrides) -> Metrics:
    values = {
        "elapsed_seconds": 60.0,
        "elapsed_minutes": 1.0,
        "net_cpm": 345.6,
        "gross_cpm": 360.0,
        "accuracy": 97.5,
        "typed_total": 360,
        "correct_keystrokes": 351,
        "wrong_keystrokes": 9,
        "typed_final": 351,
        "correct_final": 340,
        "incorrect_final": 11,
        "target_length": 400,
        "progress": 0.85,
    }
    values.update(overrides)
    return Metrics(**values)


def make_attempt(index: int, **overrides) -> AttemptRecord:
    values = {
        "completed_at": utc_timestamp(BASE_TIME + timedelta(days=index)),
        "source": f"Wikipedia RU · Article {index}",
        "finish_reason": "time",
        "duration_seconds": 60,
        "elapsed_seconds": 60.0,
        "net_cpm": 180.0 + index * 15.5,
        "gross_cpm": 190.0 + index * 15.5,
        "accuracy": 95.0 + (index % 4),
        "typed_total": 190 + index * 15,
        "correct_final": 180 + index * 15,
        "typed_final": 188 + index * 15,
        "target_length": 400,
    }
    values.update(overrides)
    return AttemptRecord(**values)


def find_label(dialog: QDialog, object_name: str) -> QLabel:
    label = dialog.findChild(QLabel, object_name)
    assert label is not None, f"label {object_name!r} not found"
    return label


def test_result_dialog_shows_metrics_and_localized_labels(qtbot) -> None:
    metrics = make_metrics()
    dialog = ResultDialog(metrics, FinishReason.TIME, ui_language="ru")
    qtbot.addWidget(dialog)
    dialog.show()

    assert dialog.windowTitle() == translate("ru", "result.title")
    assert dialog._result_net_label.text() == format_cpm(metrics.net_cpm)
    assert dialog._result_gross_label.text() == format_cpm(metrics.gross_cpm)
    assert dialog._result_accuracy_label.text() == format_accuracy(metrics.accuracy)
    assert dialog._result_time_label.text() == format_elapsed(metrics.elapsed_seconds)
    assert find_label(dialog, "result-reason").text() == translate(
        "ru",
        "result.reason.time",
    )
    assert find_label(dialog, "result-detail").text() == translate(
        "ru",
        "result.detail",
        correct=metrics.correct_final,
        typed=metrics.typed_final,
        total=metrics.typed_total,
        target=metrics.target_length,
        progress=85,
    )
    assert find_label(dialog, "result-hint").text() == translate("ru", "result.hint")
    assert dialog._continue_button.text() == translate("ru", "result.button.continue")
    assert dialog._new_button.text() == translate("ru", "result.button.new")
    assert dialog._stats_button.text() == translate("ru", "common.statistics")
    assert dialog._close_button.text() == translate("ru", "common.close")
    assert dialog._continue_button.isDefault()
    assert dialog.action == "close"
    assert not dialog.grab().isNull()

    english = ResultDialog(metrics, FinishReason.TEXT_COMPLETE, ui_language="en")
    qtbot.addWidget(english)
    assert english.windowTitle() == translate("en", "result.title")
    assert find_label(english, "result-reason").text() == translate(
        "en",
        "result.reason.text_complete",
    )
    assert english._continue_button.text() == translate("en", "result.button.continue")

    manual = ResultDialog(metrics, FinishReason.MANUAL, ui_language="en")
    qtbot.addWidget(manual)
    assert find_label(manual, "result-reason").text() == translate(
        "en",
        "result.reason.manual",
    )
    unknown = ResultDialog(metrics, None, ui_language="ru")
    qtbot.addWidget(unknown)
    assert find_label(unknown, "result-reason").text() == translate("ru", "result.title")


@pytest.mark.parametrize(
    ("key", "modifiers", "expected_action", "expected_result"),
    [
        (
            Qt.Key.Key_Return,
            Qt.KeyboardModifier.NoModifier,
            "continue",
            QDialog.DialogCode.Accepted,
        ),
        (
            Qt.Key.Key_Enter,
            Qt.KeyboardModifier.NoModifier,
            "continue",
            QDialog.DialogCode.Accepted,
        ),
        (
            Qt.Key.Key_R,
            Qt.KeyboardModifier.ControlModifier,
            "continue",
            QDialog.DialogCode.Accepted,
        ),
        (Qt.Key.Key_F5, Qt.KeyboardModifier.NoModifier, "new", QDialog.DialogCode.Accepted),
        (Qt.Key.Key_Escape, Qt.KeyboardModifier.NoModifier, "close", QDialog.DialogCode.Rejected),
    ],
)
def test_result_dialog_keyboard_actions(
    qtbot,
    key,
    modifiers,
    expected_action: str,
    expected_result: QDialog.DialogCode,
) -> None:
    dialog = ResultDialog(make_metrics(), FinishReason.MANUAL, ui_language="ru")
    qtbot.addWidget(dialog)
    dialog.show()
    dialog.activateWindow()
    QTest.keyClick(dialog, key, modifiers)
    assert dialog.action == expected_action
    assert dialog.result() == expected_result


def test_result_dialog_buttons_and_stats_callback(qtbot) -> None:
    opened: list[object] = []

    def callback(parent) -> None:
        opened.append(parent)

    continue_dialog = ResultDialog(
        make_metrics(),
        FinishReason.TIME,
        ui_language="en",
        stats_callback=callback,
    )
    qtbot.addWidget(continue_dialog)
    continue_dialog.show()
    continue_dialog._stats_button.click()
    assert opened == [continue_dialog]
    assert continue_dialog.isVisible()  # still open
    continue_dialog._continue_button.click()
    assert continue_dialog.action == "continue"
    assert continue_dialog.result() == QDialog.DialogCode.Accepted

    new_dialog = ResultDialog(make_metrics(), FinishReason.TIME, ui_language="en")
    qtbot.addWidget(new_dialog)
    new_dialog.show()
    new_dialog._new_button.click()
    assert new_dialog.action == "new"
    assert new_dialog.result() == QDialog.DialogCode.Accepted

    close_dialog = ResultDialog(make_metrics(), FinishReason.TIME, ui_language="en")
    qtbot.addWidget(close_dialog)
    close_dialog.show()
    close_dialog._close_button.click()
    assert close_dialog.action == "close"
    assert close_dialog.result() == QDialog.DialogCode.Rejected

    f2_dialog = ResultDialog(
        make_metrics(),
        FinishReason.TIME,
        ui_language="en",
        stats_callback=callback,
    )
    qtbot.addWidget(f2_dialog)
    f2_dialog.show()
    f2_dialog.activateWindow()
    QTest.keyClick(f2_dialog, Qt.Key.Key_F2)
    assert opened[-1] is f2_dialog
    assert f2_dialog.isVisible()  # F2 must not close the results dialog

    no_callback = ResultDialog(make_metrics(), FinishReason.TIME, ui_language="en")
    qtbot.addWidget(no_callback)
    no_callback.show()
    no_callback._stats_button.click()  # no callback: no-op


def test_stats_dialog_empty_state(qtbot) -> None:
    dialog = StatsDialog([], ui_language="ru")
    qtbot.addWidget(dialog)
    dialog.show()

    assert dialog.windowTitle() == translate("ru", "stats.title")
    assert find_label(dialog, "stats-title").text() == translate("ru", "stats.title")
    assert find_label(dialog, "stats-empty").text() == translate("ru", "stats.empty")
    assert find_label(dialog, "stats-empty-hint").text() == translate("ru", "stats.empty_hint")
    assert dialog._close_button.text() == translate("ru", "common.close")
    assert dialog.size().width() >= 640
    assert not dialog.grab().isNull()

    dialog.activateWindow()
    QTest.keyClick(dialog, Qt.Key.Key_Escape)
    assert dialog.result() == QDialog.DialogCode.Rejected

    reopened = StatsDialog([], ui_language="en")
    qtbot.addWidget(reopened)
    reopened.show()
    reopened.activateWindow()
    QTest.keyClick(reopened, Qt.Key.Key_F2)
    assert reopened.result() == QDialog.DialogCode.Rejected
    assert find_label(reopened, "stats-empty").text() == translate("en", "stats.empty")


def test_stats_dialog_with_attempts_summary_chart_and_table(qtbot) -> None:
    attempts = tuple(make_attempt(index) for index in range(12))
    summary = summarize_attempts(attempts)
    dialog = StatsDialog(attempts, ui_language="ru")
    qtbot.addWidget(dialog)
    dialog.show()

    assert find_label(dialog, "stats-subtitle").text() == translate(
        "ru",
        "stats.subtitle",
        count=12,
    )
    assert find_label(dialog, "stats-count").text() == "12"
    assert find_label(dialog, "stats-total-time").text() == format_total_time(
        summary.total_seconds,
        ui_language="ru",
    )
    assert find_label(dialog, "stats-average-net").text() == format_cpm(summary.average_net_cpm)
    assert find_label(dialog, "stats-best-net").text() == format_cpm(summary.best_net_cpm)
    assert find_label(dialog, "stats-average-accuracy").text() == format_accuracy(
        summary.average_accuracy
    )
    assert find_label(dialog, "stats-progress").text() == format_cpm_delta(
        summary.net_cpm_change_previous
    )
    assert find_label(dialog, "stats-trend").text() == translate(
        "ru",
        "stats.trend",
        previous=format_cpm_delta(summary.net_cpm_change_previous),
        first=format_cpm_delta(summary.net_cpm_change_first),
    )
    assert dialog.findChild(StatsChart, "stats-chart") is dialog.chart
    assert dialog.chart._recent == attempts[-8:]
    assert dialog.chart._first_number == 5
    assert dialog.chart._peak == attempts[-1].net_cpm
    assert dialog.chart.sizeHint().height() == 16 + 8 * 32
    assert not dialog.chart.grab().isNull()

    table = dialog.table
    assert table.rowCount() == 10
    assert table.columnCount() == 5
    headers = [table.horizontalHeaderItem(column).text() for column in range(5)]
    assert headers == [
        translate("ru", "stats.history.number"),
        translate("ru", "stats.history.date"),
        translate("ru", "common.net_cpm"),
        translate("ru", "stats.history.accuracy"),
        translate("ru", "stats.history.source"),
    ]
    newest = attempts[-1]
    assert table.item(0, 0).text() == "12"
    assert table.item(0, 1).text() == format_attempt_time(newest.completed_at)
    assert table.item(0, 2).text() == format_cpm(newest.net_cpm)
    assert table.item(0, 3).text() == format_accuracy(newest.accuracy)
    assert table.item(0, 4).text() == newest.source
    assert table.item(0, 4).toolTip() == newest.source
    assert table.item(9, 0).text() == "3"
    assert table.item(9, 4).text() == attempts[2].source
    assert table.focusPolicy() == Qt.FocusPolicy.NoFocus
    assert not dialog.grab().isNull()

    dialog._close_button.click()
    assert dialog.result() == QDialog.DialogCode.Rejected


def test_stats_dialog_single_attempt_and_english(qtbot) -> None:
    attempt = make_attempt(
        0,
        source="",
        net_cpm=120.0,
        accuracy=90.0,
        elapsed_seconds=33.4,
    )
    dialog = StatsDialog([attempt], ui_language="en")
    qtbot.addWidget(dialog)
    dialog.show()
    assert dialog.windowTitle() == translate("en", "stats.title")
    assert find_label(dialog, "stats-trend").text() == translate("en", "stats.trend.single")
    assert dialog.table.rowCount() == 1
    assert dialog.table.item(0, 4).text() == "—"
    assert dialog.chart._peak == 120.0
    assert not dialog.grab().isNull()


def test_stats_chart_handles_empty_and_negative_values(qtbot) -> None:
    empty = StatsChart([], ui_language="ru")
    qtbot.addWidget(empty)
    empty.resize(400, 100)
    empty.show()
    assert empty.sizeHint().height() == 16
    assert empty.minimumSizeHint().height() == 16
    assert not empty.grab().isNull()

    negative = StatsChart([make_attempt(0, net_cpm=-10.0)], ui_language="en")
    qtbot.addWidget(negative)
    negative.resize(400, 120)
    negative.show()
    assert negative.sizeHint().height() == 16 + 32
    assert not negative.grab().isNull()


def test_settings_dialog_initial_state_and_preview_translation(qtbot) -> None:
    previews: list[str] = []
    dialog = SettingsDialog(
        ui_language="ru",
        ui_language_setting="ru",
        wikipedia_language="en",
        preview_callback=previews.append,
    )
    qtbot.addWidget(dialog)
    dialog.show()
    dialog.activateWindow()
    qtbot.waitUntil(lambda: QApplication.focusWidget() is dialog.wikipedia_input, timeout=1000)

    combo = dialog.ui_language_combo
    assert [combo.itemData(index) for index in range(combo.count())] == ["auto", "ru", "en"]
    assert [combo.itemText(index) for index in range(combo.count())] == [
        translate("ru", "gui.language.auto"),
        translate("ru", "gui.language.ru"),
        translate("ru", "gui.language.en"),
    ]
    assert combo.currentData() == "ru"
    assert dialog.wikipedia_input.text() == "en"
    assert dialog.values() == ("ru", "en")
    assert dialog.windowTitle() == translate("ru", "common.settings")
    assert dialog._title_label.text() == translate("ru", "common.settings")
    assert dialog._ui_language_label.text() == translate("ru", "gui.settings.ui_language")
    assert dialog._wikipedia_language_label.text() == translate(
        "ru",
        "gui.settings.wikipedia_language",
    )
    assert dialog._hint_label.text() == translate("ru", "gui.settings.wikipedia_hint")
    assert dialog._save_button.text() == translate("ru", "common.save")
    assert dialog._cancel_button.text() == translate("ru", "common.cancel")
    assert dialog._error_label.isHidden()
    assert not dialog.grab().isNull()

    combo.setCurrentIndex(combo.findData("en"))
    assert previews == ["en"]
    assert dialog._title_label.text() == translate("en", "common.settings")
    assert dialog._ui_language_label.text() == translate("en", "gui.settings.ui_language")
    assert dialog._wikipedia_language_label.text() == translate(
        "en",
        "gui.settings.wikipedia_language",
    )
    assert dialog._hint_label.text() == translate("en", "gui.settings.wikipedia_hint")
    assert dialog._save_button.text() == translate("en", "common.save")
    assert dialog._cancel_button.text() == translate("en", "common.cancel")
    assert [combo.itemText(index) for index in range(combo.count())] == [
        translate("en", "gui.language.auto"),
        translate("en", "gui.language.ru"),
        translate("en", "gui.language.en"),
    ]

    combo.setCurrentIndex(combo.findData("auto"))
    assert previews == ["en", "auto"]
    assert dialog._title_label.text() == translate("ru", "common.settings")
    assert dialog.values() == ("auto", "en")


def test_settings_dialog_cancel_and_close_revert_preview(qtbot) -> None:
    previews: list[str] = []
    dialog = SettingsDialog(
        ui_language="ru",
        ui_language_setting="ru",
        wikipedia_language="en",
        preview_callback=previews.append,
    )
    qtbot.addWidget(dialog)
    dialog.show()
    dialog.ui_language_combo.setCurrentIndex(dialog.ui_language_combo.findData("en"))
    assert previews == ["en"]
    dialog.reject()
    assert previews == ["en", "ru"]
    assert dialog.result() == QDialog.DialogCode.Rejected
    # Rejecting again without another preview must not call the callback again.
    dialog.reject()
    assert previews == ["en", "ru"]

    closed: list[str] = []
    second = SettingsDialog(
        ui_language="ru",
        ui_language_setting="ru",
        wikipedia_language="en",
        preview_callback=closed.append,
    )
    qtbot.addWidget(second)
    second.show()
    second.ui_language_combo.setCurrentIndex(second.ui_language_combo.findData("en"))
    second.close()
    assert closed == ["en", "ru"]

    untouched: list[str] = []
    third = SettingsDialog(
        ui_language="ru",
        ui_language_setting="ru",
        wikipedia_language="en",
        preview_callback=untouched.append,
    )
    qtbot.addWidget(third)
    third.show()
    third.reject()
    assert untouched == []


def test_settings_dialog_save_and_validation_error(qtbot) -> None:
    applied: list[tuple[str, str]] = []
    should_fail = {"value": True}

    def apply_callback(setting: str, code: str) -> None:
        if should_fail["value"]:
            raise ValueError("Неизвестный язык Википедии")
        applied.append((setting, code))

    dialog = SettingsDialog(
        ui_language="ru",
        ui_language_setting="ru",
        wikipedia_language="en",
        apply_callback=apply_callback,
    )
    qtbot.addWidget(dialog)
    dialog.show()
    dialog.activateWindow()

    dialog.ui_language_combo.setCurrentIndex(dialog.ui_language_combo.findData("en"))
    dialog.wikipedia_input.setText("??")
    dialog._save_button.click()
    assert dialog._error_label.isVisible()
    assert dialog._error_label.text() == "Неизвестный язык Википедии"
    assert dialog.isVisible()
    assert applied == []
    qtbot.waitUntil(lambda: QApplication.focusWidget() is dialog.wikipedia_input, timeout=1000)
    assert dialog.wikipedia_input.selectedText() == "??"

    # Changing the language hides the previous error.
    dialog.ui_language_combo.setCurrentIndex(dialog.ui_language_combo.findData("ru"))
    assert dialog._error_label.isHidden()

    should_fail["value"] = False
    dialog.ui_language_combo.setCurrentIndex(dialog.ui_language_combo.findData("en"))
    dialog.wikipedia_input.setText("de")
    dialog._save_button.click()
    assert applied == [("en", "de")]
    assert dialog.result() == QDialog.DialogCode.Accepted
    assert not dialog._error_label.isVisible()


def test_settings_dialog_shortcut_actions_and_retranslation(qtbot, tmp_path: Path) -> None:
    shortcut_path = tmp_path / "Typspeed.desktop"
    calls: list[str] = []
    removals: list[list[Path]] = [[shortcut_path]]

    def install_shortcut() -> list[Path]:
        calls.append("install")
        return [shortcut_path]

    def remove_shortcut() -> list[Path]:
        calls.append("remove")
        return removals[0]

    dialog = SettingsDialog(
        ui_language="ru",
        ui_language_setting="ru",
        wikipedia_language="en",
        install_shortcut_callback=install_shortcut,
        remove_shortcut_callback=remove_shortcut,
    )
    qtbot.addWidget(dialog)
    dialog.show()

    assert not dialog._shortcut_section.isHidden()
    assert dialog._shortcut_hint_label.text() == translate("ru", "gui.shortcut.hint")
    assert dialog._install_shortcut_button.text() == translate(
        "ru",
        "gui.shortcut.install_button",
    )
    assert dialog._remove_shortcut_button.text() == translate(
        "ru",
        "gui.shortcut.remove_button",
    )
    assert dialog._shortcut_status_label.isHidden()

    dialog._install_shortcut_button.click()
    assert calls == ["install"]
    assert dialog._shortcut_status_label.text() == translate(
        "ru",
        "gui.shortcut.created",
        paths=str(shortcut_path),
    )
    assert dialog._shortcut_status_label.isVisible()
    assert dialog._error_label.isHidden()

    dialog.ui_language_combo.setCurrentIndex(dialog.ui_language_combo.findData("en"))
    assert dialog._shortcut_hint_label.text() == translate("en", "gui.shortcut.hint")
    assert dialog._install_shortcut_button.text() == translate(
        "en",
        "gui.shortcut.install_button",
    )
    assert dialog._remove_shortcut_button.text() == translate(
        "en",
        "gui.shortcut.remove_button",
    )
    assert dialog._shortcut_status_label.text() == translate(
        "en",
        "gui.shortcut.created",
        paths=str(shortcut_path),
    )

    dialog._remove_shortcut_button.click()
    assert calls == ["install", "remove"]
    assert dialog._shortcut_status_label.text() == translate(
        "en",
        "gui.shortcut.removed",
        paths=str(shortcut_path),
    )

    removals[0] = []
    dialog._remove_shortcut_button.click()
    assert dialog._shortcut_status_label.text() == translate("en", "gui.shortcut.none")


def test_settings_dialog_shortcut_error_is_shown_inline(qtbot) -> None:
    def failing_install() -> list[Path]:
        raise OSError("permission denied")

    dialog = SettingsDialog(
        ui_language="ru",
        ui_language_setting="ru",
        wikipedia_language="en",
        install_shortcut_callback=failing_install,
    )
    qtbot.addWidget(dialog)
    dialog.show()

    assert not dialog._install_shortcut_button.isHidden()
    assert dialog._remove_shortcut_button.isHidden()

    dialog._install_shortcut_button.click()

    assert dialog._error_label.isVisible()
    assert dialog._error_label.text() == translate(
        "ru",
        "gui.shortcut.error",
        error="permission denied",
    )
    assert dialog._shortcut_status_label.isHidden()
    assert dialog.isVisible()

    dialog.ui_language_combo.setCurrentIndex(dialog.ui_language_combo.findData("en"))
    assert dialog._error_label.isHidden()


def test_settings_dialog_hides_shortcut_section_without_callbacks(qtbot) -> None:
    dialog = SettingsDialog(ui_language="en", ui_language_setting="auto")
    qtbot.addWidget(dialog)
    dialog.show()
    assert dialog._shortcut_section.isHidden()
    assert dialog._install_shortcut_button.isHidden()
    assert dialog._remove_shortcut_button.isHidden()


def test_settings_dialog_without_callbacks(qtbot) -> None:
    dialog = SettingsDialog(ui_language="en", ui_language_setting="auto")
    qtbot.addWidget(dialog)
    dialog.show()
    assert dialog.ui_language_combo.currentData() == "auto"
    assert dialog.values() == ("auto", "en")
    dialog.ui_language_combo.setCurrentIndex(dialog.ui_language_combo.findData("ru"))
    assert dialog._title_label.text() == translate("ru", "common.settings")
    dialog._save_button.click()
    assert dialog.result() == QDialog.DialogCode.Accepted

    dialog2 = SettingsDialog(ui_language="ru", ui_language_setting="ru")
    qtbot.addWidget(dialog2)
    dialog2.show()
    dialog2._cancel_button.click()
    assert dialog2.result() == QDialog.DialogCode.Rejected

    dialog3 = SettingsDialog(ui_language="ru", ui_language_setting="ru")
    qtbot.addWidget(dialog3)
    dialog3.show()
    dialog3.activateWindow()
    QTest.keyClick(dialog3, Qt.Key.Key_Escape)
    assert dialog3.result() == QDialog.DialogCode.Rejected
