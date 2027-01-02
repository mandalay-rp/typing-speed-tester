"""Modal dialogs for results, statistics, and settings."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from pathlib import Path

from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import (
    QCloseEvent,
    QColor,
    QFont,
    QFontMetrics,
    QKeyEvent,
    QPainter,
    QPaintEvent,
)
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..localization import normalize_ui_language, resolve_ui_language, translate
from ..stats import (
    AttemptRecord,
    format_attempt_time,
    format_cpm_delta,
    format_total_time,
    summarize_attempts,
)
from ..typing import FinishReason, Metrics, format_accuracy, format_cpm, format_elapsed
from . import style

_REASON_KEYS = {
    FinishReason.TIME: "result.reason.time",
    FinishReason.TEXT_COMPLETE: "result.reason.text_complete",
    FinishReason.MANUAL: "result.reason.manual",
}


def _label(
    text: str,
    *,
    role: str | None = None,
    tone: str | None = None,
    object_name: str | None = None,
    wrap: bool = False,
    align: Qt.AlignmentFlag | None = None,
) -> QLabel:
    widget = QLabel(text)
    if role is not None:
        widget.setProperty("role", role)
    if tone is not None:
        widget.setProperty("tone", tone)
    if object_name is not None:
        widget.setObjectName(object_name)
    widget.setWordWrap(wrap)
    if align is not None:
        widget.setAlignment(align)
    return widget


def _button(
    text: str,
    *,
    variant: str | None = None,
    object_name: str | None = None,
) -> QPushButton:
    button = QPushButton(text)
    if variant is not None:
        button.setProperty("variant", variant)
    if object_name is not None:
        button.setObjectName(object_name)
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    return button


def _metric_card(
    caption: str,
    value: str,
    *,
    tone: str | None = None,
    value_object_name: str | None = None,
) -> tuple[QFrame, QLabel]:
    card = QFrame()
    card.setProperty("role", "metricCard")
    layout = QVBoxLayout(card)
    layout.setContentsMargins(14, 12, 14, 12)
    layout.setSpacing(4)
    layout.addWidget(_label(caption, role="card-title"))
    value_label = _label(
        value,
        role="metric-value",
        tone=tone,
        object_name=value_object_name,
    )
    layout.addWidget(value_label)
    return card, value_label


class ResultDialog(QDialog):
    """Modal summary shown when a test finishes."""

    def __init__(
        self,
        metrics: Metrics,
        reason: FinishReason | None,
        *,
        ui_language: object = "auto",
        stats_callback: Callable[[QWidget], None] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._language = resolve_ui_language(ui_language)
        self._stats_callback = stats_callback
        self.action = "close"
        self.setModal(True)
        self.setWindowTitle(self._text("result.title"))
        self.setMinimumWidth(600)

        root = QVBoxLayout(self)
        root.setContentsMargins(28, 24, 28, 22)
        root.setSpacing(14)

        root.addWidget(_label(self._text("result.title"), role="dialog-title"))
        reason_key = _REASON_KEYS.get(reason, "result.title")
        root.addWidget(
            _label(
                self._text(reason_key),
                role="muted",
                object_name="result-reason",
            )
        )

        cards = QGridLayout()
        cards.setHorizontalSpacing(10)
        cards.setVerticalSpacing(10)
        metrics_row = [
            (
                self._text("common.net_cpm"),
                format_cpm(metrics.net_cpm),
                "green",
                "result-net",
            ),
            (
                self._text("common.gross_cpm"),
                format_cpm(metrics.gross_cpm),
                None,
                "result-gross",
            ),
            (
                self._text("common.accuracy"),
                format_accuracy(metrics.accuracy),
                "cyan",
                "result-accuracy",
            ),
            (
                self._text("common.time"),
                format_elapsed(metrics.elapsed_seconds),
                "yellow",
                "result-time",
            ),
        ]
        for column, (caption, value, tone, object_name) in enumerate(metrics_row):
            card, value_label = _metric_card(
                caption,
                value,
                tone=tone,
                value_object_name=object_name,
            )
            cards.addWidget(card, 0, column)
            cards.setColumnStretch(column, 1)
            setattr(self, f"_{object_name.replace('-', '_')}_label", value_label)
        root.addLayout(cards)

        progress_percent = max(0, min(100, int(round(metrics.progress * 100))))
        detail = self._text(
            "result.detail",
            correct=metrics.correct_final,
            typed=metrics.typed_final,
            total=metrics.typed_total,
            target=metrics.target_length,
            progress=progress_percent,
        )
        root.addWidget(_label(detail, role="muted", object_name="result-detail", wrap=True))

        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        buttons.addStretch(1)
        self._continue_button = _button(
            self._text("result.button.continue"),
            variant="primary",
            object_name="result-continue",
        )
        self._new_button = _button(
            self._text("result.button.new"),
            object_name="result-new",
        )
        self._stats_button = _button(
            self._text("common.statistics"),
            object_name="result-stats",
        )
        self._close_button = _button(
            self._text("common.close"),
            object_name="result-close",
        )
        for button in (
            self._continue_button,
            self._new_button,
            self._stats_button,
            self._close_button,
        ):
            button.setAutoDefault(False)
            button.setDefault(False)
            buttons.addWidget(button)
        self._continue_button.setDefault(True)
        root.addLayout(buttons)

        root.addWidget(
            _label(
                self._text("result.hint"),
                role="muted",
                object_name="result-hint",
                wrap=True,
                align=Qt.AlignmentFlag.AlignHCenter,
            )
        )

        self._continue_button.clicked.connect(lambda: self._finish("continue"))
        self._new_button.clicked.connect(lambda: self._finish("new"))
        self._stats_button.clicked.connect(self._open_stats)
        self._close_button.clicked.connect(self.reject)
        self._continue_button.setFocus()

    def _text(self, key: str, /, **values: object) -> str:
        return translate(self._language, key, **values)

    def _finish(self, action: str) -> None:
        self.action = action
        self.accept()

    def _open_stats(self) -> None:
        if self._stats_callback is not None:
            self._stats_callback(self)

    def reject(self) -> None:
        self.action = "close"
        super().reject()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        key = event.key()
        modifiers = event.modifiers()
        if key == Qt.Key.Key_F2:
            self._open_stats()
            event.accept()
            return
        if key == Qt.Key.Key_F5:
            self._finish("new")
            return
        if key == Qt.Key.Key_R and modifiers & Qt.KeyboardModifier.ControlModifier:
            self._finish("continue")
            return
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self._finish("continue")
            return
        if key == Qt.Key.Key_Escape:
            self.reject()
            return
        super().keyPressEvent(event)


class StatsChart(QWidget):
    """Paint a compact bar chart of the most recent Net CPM results."""

    LIMIT = 8
    ROW_HEIGHT = 32
    PADDING = 8

    def __init__(
        self,
        attempts: Sequence[AttemptRecord],
        *,
        ui_language: object = "auto",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._language = resolve_ui_language(ui_language)
        self._all = tuple(attempts)
        self._recent = self._all[-self.LIMIT :]
        self._first_number = len(self._all) - len(self._recent) + 1
        self._peak = max((attempt.net_cpm for attempt in self._recent), default=0.0)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def sizeHint(self) -> QSize:
        return QSize(560, self._height())

    def minimumSizeHint(self) -> QSize:
        return QSize(280, self._height())

    def _height(self) -> int:
        return self.PADDING * 2 + len(self._recent) * self.ROW_HEIGHT

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        font = self.font()
        bold_font = QFont(font)
        bold_font.setBold(True)
        metrics = QFontMetrics(font)
        width = float(self.width())
        left = 2.0
        right = width - 2.0
        number_width = 46.0
        date_width = float(metrics.horizontalAdvance("00.00 00:00") + 14)
        cpm_width = float(max(64, metrics.horizontalAdvance("0000.0") + 16))
        accuracy_width = float(max(62, metrics.horizontalAdvance("100.0%") + 16))
        time_width = float(max(64, metrics.horizontalAdvance("00:00.0") + 16))
        gap = 10.0
        time_x = right - time_width
        accuracy_x = time_x - gap - accuracy_width
        bar_x = left + number_width + date_width + cpm_width + gap
        bar_width = max(40.0, accuracy_x - gap - bar_x)
        bar_y_offset = (self.ROW_HEIGHT - 10.0) / 2.0
        row_flags = Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft
        right_flags = Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight
        for row, attempt in enumerate(self._recent):
            row_top = float(self.PADDING + row * self.ROW_HEIGHT)
            painter.setFont(font)
            painter.setPen(QColor(style.MUTED))
            painter.drawText(
                QRectF(left, row_top, number_width, self.ROW_HEIGHT),
                row_flags,
                f"#{self._first_number + row:>3}",
            )
            painter.drawText(
                QRectF(left + number_width, row_top, date_width, self.ROW_HEIGHT),
                row_flags,
                format_attempt_time(attempt.completed_at),
            )
            peak = self._peak > 0 and attempt.net_cpm == self._peak
            painter.setFont(bold_font if peak else font)
            painter.setPen(QColor(style.GREEN if peak else style.TEXT))
            painter.drawText(
                QRectF(
                    left + number_width + date_width,
                    row_top,
                    cpm_width,
                    self.ROW_HEIGHT,
                ),
                right_flags,
                format_cpm(attempt.net_cpm),
            )
            painter.setFont(font)
            bar_top = row_top + bar_y_offset
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor("#232838"))
            painter.drawRoundedRect(QRectF(bar_x, bar_top, bar_width, 10.0), 5.0, 5.0)
            if self._peak > 0 and attempt.net_cpm > 0:
                filled = max(
                    6.0,
                    min(bar_width, attempt.net_cpm / self._peak * bar_width),
                )
                painter.setBrush(QColor(style.GREEN))
                painter.drawRoundedRect(QRectF(bar_x, bar_top, filled, 10.0), 5.0, 5.0)
            painter.setPen(QColor(style.CYAN))
            painter.drawText(
                QRectF(accuracy_x, row_top, accuracy_width, self.ROW_HEIGHT),
                right_flags,
                format_accuracy(attempt.accuracy),
            )
            painter.setPen(QColor(style.MUTED))
            painter.drawText(
                QRectF(time_x, row_top, time_width, self.ROW_HEIGHT),
                right_flags,
                format_elapsed(attempt.elapsed_seconds),
            )


class StatsDialog(QDialog):
    """Modal statistics window with summary cards, chart, and history."""

    def __init__(
        self,
        attempts: Sequence[AttemptRecord],
        *,
        ui_language: object = "auto",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._language = resolve_ui_language(ui_language)
        self._attempts = tuple(attempts)
        self.setModal(True)
        self.setWindowTitle(self._text("stats.title"))
        self.resize(840, 720)
        self.setMinimumSize(640, 480)

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 18)
        root.setSpacing(12)

        root.addWidget(
            _label(self._text("stats.title"), role="dialog-title", object_name="stats-title")
        )

        if not self._attempts:
            empty = QVBoxLayout()
            empty.setSpacing(8)
            empty.addStretch(1)
            empty.addWidget(
                _label(
                    self._text("stats.empty"),
                    role="section-title",
                    object_name="stats-empty",
                    wrap=True,
                    align=Qt.AlignmentFlag.AlignHCenter,
                )
            )
            empty.addWidget(
                _label(
                    self._text("stats.empty_hint"),
                    role="muted",
                    object_name="stats-empty-hint",
                    wrap=True,
                    align=Qt.AlignmentFlag.AlignHCenter,
                )
            )
            empty.addStretch(1)
            root.addLayout(empty, 1)
        else:
            summary = summarize_attempts(self._attempts)
            root.addWidget(
                _label(
                    self._text("stats.subtitle", count=summary.count),
                    role="muted",
                    object_name="stats-subtitle",
                )
            )
            scroll = QScrollArea(self)
            scroll.setWidgetResizable(True)
            scroll.setFrameShape(QFrame.Shape.NoFrame)
            scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            content = QWidget()
            content.setObjectName("statsContent")
            content_layout = QVBoxLayout(content)
            content_layout.setContentsMargins(0, 0, 6, 0)
            content_layout.setSpacing(12)

            delta = summary.net_cpm_change_previous
            if delta is None:
                delta_tone: str | None = None
            elif delta > 0:
                delta_tone = "green"
            elif delta < 0:
                delta_tone = "red"
            else:
                delta_tone = None
            cards_data = [
                (
                    self._text("stats.metric.tests"),
                    str(summary.count),
                    None,
                    "stats-count",
                ),
                (
                    self._text("common.time"),
                    format_total_time(
                        summary.total_seconds,
                        ui_language=self._language,
                    ),
                    None,
                    "stats-total-time",
                ),
                (
                    self._text("stats.metric.avg_net"),
                    format_cpm(summary.average_net_cpm),
                    None,
                    "stats-average-net",
                ),
                (
                    self._text("stats.metric.best_net"),
                    format_cpm(summary.best_net_cpm),
                    "green",
                    "stats-best-net",
                ),
                (
                    self._text("stats.metric.avg_accuracy"),
                    format_accuracy(summary.average_accuracy),
                    "cyan",
                    "stats-average-accuracy",
                ),
                (
                    self._text("stats.metric.change"),
                    format_cpm_delta(delta),
                    delta_tone,
                    "stats-progress",
                ),
            ]
            cards = QGridLayout()
            cards.setHorizontalSpacing(10)
            cards.setVerticalSpacing(10)
            for index, (caption, value, tone, object_name) in enumerate(cards_data):
                card, _ = _metric_card(
                    caption,
                    value,
                    tone=tone,
                    value_object_name=object_name,
                )
                row, column = divmod(index, 3)
                cards.addWidget(card, row, column)
                cards.setColumnStretch(column, 1)
            content_layout.addLayout(cards)

            content_layout.addWidget(
                _label(
                    self._text("stats.section.progress"),
                    role="section-title",
                    object_name="stats-section-progress",
                )
            )
            self.chart = StatsChart(
                self._attempts,
                ui_language=self._language,
            )
            self.chart.setObjectName("stats-chart")
            content_layout.addWidget(self.chart)

            if summary.count < 2 or summary.net_cpm_change_first is None:
                trend_text = self._text("stats.trend.single")
            else:
                trend_text = self._text(
                    "stats.trend",
                    previous=format_cpm_delta(summary.net_cpm_change_previous),
                    first=format_cpm_delta(summary.net_cpm_change_first),
                )
            content_layout.addWidget(
                _label(
                    trend_text,
                    role="muted",
                    object_name="stats-trend",
                    wrap=True,
                )
            )

            content_layout.addWidget(
                _label(
                    self._text("stats.section.history"),
                    role="section-title",
                    object_name="stats-section-history",
                )
            )
            self.table = self._build_table()
            content_layout.addWidget(self.table)
            content_layout.addStretch(1)
            scroll.setWidget(content)
            root.addWidget(scroll, 1)

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        self._close_button = _button(
            self._text("common.close"),
            object_name="stats-close",
        )
        self._close_button.setAutoDefault(False)
        self._close_button.setDefault(False)
        self._close_button.clicked.connect(self.reject)
        buttons.addWidget(self._close_button)
        root.addLayout(buttons)
        root.addWidget(
            _label(
                self._text("stats.hint"),
                role="muted",
                object_name="stats-hint",
                align=Qt.AlignmentFlag.AlignHCenter,
            )
        )

    def _text(self, key: str, /, **values: object) -> str:
        return translate(self._language, key, **values)

    def _build_table(self) -> QTableWidget:
        recent = list(self._attempts[-10:])
        table = QTableWidget(len(recent), 5)
        table.setObjectName("stats-history")
        headers = [
            self._text("stats.history.number"),
            self._text("stats.history.date"),
            self._text("common.net_cpm"),
            self._text("stats.history.accuracy"),
            self._text("stats.history.source"),
        ]
        table.setHorizontalHeaderLabels(headers)
        table.verticalHeader().setVisible(False)
        table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        table.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        table.setShowGrid(False)
        table.setAlternatingRowColors(True)
        table.setWordWrap(False)
        table.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        table.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        header = table.horizontalHeader()
        header.setHighlightSections(False)
        for column in range(4):
            header.setSectionResizeMode(column, QHeaderView.ResizeMode.Fixed)
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        header.setDefaultAlignment(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft)
        font_metrics = table.fontMetrics()
        number_width = 44
        date_width = max(100, font_metrics.horizontalAdvance(headers[1]) + 24)
        net_width = max(96, font_metrics.horizontalAdvance(headers[2]) + 24)
        accuracy_width = max(
            82,
            font_metrics.horizontalAdvance(headers[3]) + 24,
            font_metrics.horizontalAdvance("100.0%") + 24,
        )
        table.setColumnWidth(0, number_width)
        table.setColumnWidth(1, date_width)
        table.setColumnWidth(2, net_width)
        table.setColumnWidth(3, accuracy_width)

        right_flags = Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight
        left_flags = Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft
        for row, attempt in enumerate(reversed(recent)):
            number = len(self._attempts) - row
            values = [
                (str(number), right_flags, style.MUTED),
                (format_attempt_time(attempt.completed_at), left_flags, style.MUTED),
                (format_cpm(attempt.net_cpm), right_flags, style.GREEN),
                (format_accuracy(attempt.accuracy), right_flags, style.CYAN),
                (attempt.source or "—", left_flags, None),
            ]
            for column, (text, alignment, color) in enumerate(values):
                item = QTableWidgetItem(text)
                item.setTextAlignment(alignment)
                if color is not None:
                    item.setForeground(QColor(color))
                if column == 4 and attempt.source:
                    item.setToolTip(attempt.source)
                table.setItem(row, column, item)
        table.resizeRowsToContents()
        rows_height = sum(table.rowHeight(row) for row in range(len(recent)))
        table.setFixedHeight(
            table.horizontalHeader().height() + rows_height + 2 * table.frameWidth() + 4
        )
        return table

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() in (Qt.Key.Key_Escape, Qt.Key.Key_F2):
            self.reject()
            event.accept()
            return
        super().keyPressEvent(event)


class SettingsDialog(QDialog):
    """Modal settings dialog for interface and Wikipedia languages.

    Changing the interface language selector previews the switch immediately
    through ``preview_callback``; cancelling restores the initial language.
    """

    def __init__(
        self,
        *,
        ui_language: object = "auto",
        ui_language_setting: str = "auto",
        wikipedia_language: str = "en",
        preview_callback: Callable[[str], None] | None = None,
        apply_callback: Callable[[str, str], None] | None = None,
        install_shortcut_callback: Callable[[], Sequence[Path]] | None = None,
        remove_shortcut_callback: Callable[[], Sequence[Path]] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._language = resolve_ui_language(ui_language)
        self._preview_callback = preview_callback
        self._apply_callback = apply_callback
        self._install_shortcut_callback = install_shortcut_callback
        self._remove_shortcut_callback = remove_shortcut_callback
        self._initial_setting = normalize_ui_language(ui_language_setting)
        self._preview_applied = False
        self._shortcut_message: tuple[str, str | None] | None = None
        self.setModal(True)
        self.setMinimumWidth(480)

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 22, 24, 20)
        root.setSpacing(14)

        self._title_label = _label("", role="dialog-title")
        root.addWidget(self._title_label)

        form = QGridLayout()
        form.setHorizontalSpacing(14)
        form.setVerticalSpacing(10)
        self._ui_language_label = _label("", object_name="settings-ui-language-label")
        form.addWidget(self._ui_language_label, 0, 0)
        self.ui_language_combo = QComboBox()
        self.ui_language_combo.setObjectName("settings-ui-language")
        self.ui_language_combo.addItem("", "auto")
        self.ui_language_combo.addItem("", "ru")
        self.ui_language_combo.addItem("", "en")
        index = self.ui_language_combo.findData(self._initial_setting)
        self.ui_language_combo.setCurrentIndex(max(0, index))
        form.addWidget(self.ui_language_combo, 0, 1)

        self._wikipedia_language_label = _label(
            "",
            object_name="settings-wikipedia-language-label",
        )
        form.addWidget(self._wikipedia_language_label, 1, 0)
        self.wikipedia_input = QLineEdit(wikipedia_language)
        self.wikipedia_input.setObjectName("settings-wikipedia-language")
        self.wikipedia_input.setMaximumWidth(140)
        form.addWidget(self.wikipedia_input, 1, 1, alignment=Qt.AlignmentFlag.AlignLeft)
        form.setColumnStretch(1, 1)

        self._hint_label = _label("", role="muted", wrap=True)
        form.addWidget(self._hint_label, 2, 0, 1, 2)
        root.addLayout(form)

        self._error_label = _label(
            "",
            role="error-message",
            object_name="settings-error",
            wrap=True,
        )
        self._error_label.setVisible(False)
        root.addWidget(self._error_label)

        self._shortcut_section = QWidget()
        shortcut_layout = QVBoxLayout(self._shortcut_section)
        shortcut_layout.setContentsMargins(0, 0, 0, 0)
        shortcut_layout.setSpacing(8)
        self._shortcut_hint_label = _label(
            "",
            role="muted",
            object_name="settings-shortcut-hint",
            wrap=True,
        )
        shortcut_layout.addWidget(self._shortcut_hint_label)
        shortcut_buttons = QHBoxLayout()
        shortcut_buttons.setSpacing(8)
        self._install_shortcut_button = _button(
            "",
            object_name="settings-install-shortcut",
        )
        self._remove_shortcut_button = _button(
            "",
            object_name="settings-remove-shortcut",
        )
        for button in (self._install_shortcut_button, self._remove_shortcut_button):
            button.setAutoDefault(False)
            button.setDefault(False)
            shortcut_buttons.addWidget(button)
        shortcut_buttons.addStretch(1)
        shortcut_layout.addLayout(shortcut_buttons)
        self._shortcut_status_label = _label(
            "",
            role="muted",
            tone="green",
            object_name="settings-shortcut-status",
            wrap=True,
        )
        self._shortcut_status_label.setVisible(False)
        shortcut_layout.addWidget(self._shortcut_status_label)
        self._shortcut_section.setVisible(
            install_shortcut_callback is not None or remove_shortcut_callback is not None
        )
        root.addWidget(self._shortcut_section)

        self._install_shortcut_button.clicked.connect(self._install_shortcut)
        self._remove_shortcut_button.clicked.connect(self._remove_shortcut)
        self._install_shortcut_button.setVisible(install_shortcut_callback is not None)
        self._remove_shortcut_button.setVisible(remove_shortcut_callback is not None)

        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        buttons.addStretch(1)
        self._cancel_button = _button(
            "",
            variant="ghost",
            object_name="settings-cancel",
        )
        self._cancel_button.setAutoDefault(False)
        self._save_button = _button(
            "",
            variant="primary",
            object_name="settings-save",
        )
        self._save_button.setDefault(True)
        self._cancel_button.clicked.connect(self.reject)
        self._save_button.clicked.connect(self._save)
        buttons.addWidget(self._cancel_button)
        buttons.addWidget(self._save_button)
        root.addLayout(buttons)

        self._retranslate()
        self.ui_language_combo.currentIndexChanged.connect(self._on_language_changed)
        self.wikipedia_input.setFocus()

    def _text(self, key: str, /, **values: object) -> str:
        return translate(self._language, key, **values)

    def _retranslate(self) -> None:
        self.setWindowTitle(self._text("common.settings"))
        self._title_label.setText(self._text("common.settings"))
        self._ui_language_label.setText(self._text("gui.settings.ui_language"))
        self._wikipedia_language_label.setText(self._text("gui.settings.wikipedia_language"))
        self._hint_label.setText(self._text("gui.settings.wikipedia_hint"))
        self._cancel_button.setText(self._text("common.cancel"))
        self._save_button.setText(self._text("common.save"))
        for index, setting in enumerate(("auto", "ru", "en")):
            self.ui_language_combo.setItemText(index, self._text(f"gui.language.{setting}"))
        self._shortcut_hint_label.setText(self._text("gui.shortcut.hint"))
        self._install_shortcut_button.setText(self._text("gui.shortcut.install_button"))
        self._remove_shortcut_button.setText(self._text("gui.shortcut.remove_button"))
        self._render_shortcut_message()

    def _render_shortcut_message(self) -> None:
        if self._shortcut_message is None:
            self._shortcut_status_label.clear()
            self._shortcut_status_label.setVisible(False)
            return
        key, paths = self._shortcut_message
        if paths is None:
            self._shortcut_status_label.setText(self._text(key))
        else:
            self._shortcut_status_label.setText(self._text(key, paths=paths))
        self._shortcut_status_label.setVisible(True)

    def _run_shortcut_action(
        self,
        callback: Callable[[], Sequence[Path]],
        *,
        success_key: str,
        empty_key: str | None = None,
    ) -> None:
        self._error_label.setVisible(False)
        self._shortcut_message = None
        self._render_shortcut_message()
        try:
            paths = list(callback())
        except OSError as exc:
            self._error_label.setText(self._text("gui.shortcut.error", error=str(exc)))
            self._error_label.setVisible(True)
            self.adjustSize()
            return
        if paths:
            self._shortcut_message = (
                success_key,
                "\n".join(str(path) for path in paths),
            )
        elif empty_key is not None:
            self._shortcut_message = (empty_key, None)
        else:
            self._shortcut_message = (success_key, "")
        self._render_shortcut_message()
        self.adjustSize()

    def _install_shortcut(self) -> None:
        if self._install_shortcut_callback is None:
            return
        self._run_shortcut_action(
            self._install_shortcut_callback,
            success_key="gui.shortcut.created",
        )

    def _remove_shortcut(self) -> None:
        if self._remove_shortcut_callback is None:
            return
        self._run_shortcut_action(
            self._remove_shortcut_callback,
            success_key="gui.shortcut.removed",
            empty_key="gui.shortcut.none",
        )

    def _on_language_changed(self, index: int) -> None:
        setting = self.ui_language_combo.itemData(index)
        normalized = normalize_ui_language(setting if setting is not None else "auto")
        self._language = resolve_ui_language(normalized)
        self._retranslate()
        if self._preview_callback is not None:
            self._preview_applied = True
            self._preview_callback(normalized)
        self._error_label.setVisible(False)
        self.adjustSize()

    def values(self) -> tuple[str, str]:
        setting = self.ui_language_combo.currentData()
        return (str(setting) if setting else "auto", self.wikipedia_input.text())

    def _save(self) -> None:
        setting, code = self.values()
        if self._apply_callback is not None:
            try:
                self._apply_callback(setting, code)
            except ValueError as exc:
                self._error_label.setText(str(exc))
                self._error_label.setVisible(True)
                self.wikipedia_input.setFocus()
                self.wikipedia_input.selectAll()
                return
        self._preview_applied = False
        self.accept()

    def reject(self) -> None:
        if self._preview_applied and self._preview_callback is not None:
            self._preview_applied = False
            self._preview_callback(self._initial_setting)
        super().reject()

    def closeEvent(self, event: QCloseEvent) -> None:
        if self._preview_applied and self._preview_callback is not None:
            self._preview_applied = False
            self._preview_callback(self._initial_setting)
        super().closeEvent(event)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key.Key_Escape:
            self.reject()
            event.accept()
            return
        super().keyPressEvent(event)


__all__ = [
    "ResultDialog",
    "SettingsDialog",
    "StatsChart",
    "StatsDialog",
]
