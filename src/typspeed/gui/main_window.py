"""Main Qt window for the Typspeed desktop GUI."""

from __future__ import annotations

import contextlib
import sys
import threading
import time
from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import QObject, Qt, QTimer, Signal, Slot
from PySide6.QtGui import QAction, QFontMetrics, QKeySequence, QResizeEvent
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QProgressBar,
    QPushButton,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ..config import AppConfig
from ..localization import translate
from ..texts import TextDocument
from ..typing import (
    DURATION_STEP_SECONDS,
    MAX_DURATION_SECONDS,
    MIN_DURATION_SECONDS,
    Clock,
    FinishReason,
    Metrics,
    TestState,
    format_clock,
)
from . import shortcut, style
from .controller import (
    AppController,
    ControllerListener,
    FileLoader,
    LoadJob,
    Phase,
    UrlLoader,
    WallClock,
    WikipediaLoader,
)
from .dialogs import ResultDialog, SettingsDialog, StatsDialog
from .typing_view import TypingView

TIMER_INTERVAL_MS = 100
TOAST_TIMEOUT_MS = 6000


def _label(
    text: str = "",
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
    text: str = "",
    *,
    variant: str | None = None,
    object_name: str | None = None,
    focusable: bool = False,
) -> QPushButton:
    button = QPushButton(text)
    if variant is not None:
        button.setProperty("variant", variant)
    if object_name is not None:
        button.setObjectName(object_name)
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    if not focusable:
        button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    return button


class _LoadBridge(QObject):
    """Thread-safe bridge delivering background load results to the GUI thread."""

    finished = Signal(int, object, object)


class _WindowListener(ControllerListener):
    """Forward controller callbacks to the main window."""

    def __init__(self, window: MainWindow) -> None:
        self._window = window

    def on_state_changed(self) -> None:
        self._window._on_state_changed()

    def on_typing_changed(self) -> None:
        self._window._on_typing_changed()

    def on_tick(self) -> None:
        self._window._on_tick()

    def on_notify(self, message: str) -> None:
        self._window._on_notify(message)

    def on_focus(self, target: str) -> None:
        self._window._on_focus(target)

    def on_result(self, metrics: Metrics, reason: FinishReason | None) -> None:
        self._window._on_result(metrics, reason)


class MainWindow(QMainWindow):
    """Top-level window containing header, typing area, controls, and footer."""

    def __init__(
        self,
        *,
        config: AppConfig | None = None,
        saved_config: AppConfig | None = None,
        config_path: Path | None = None,
        stats_path: Path | None = None,
        wikipedia_loader: WikipediaLoader | None = None,
        url_loader: UrlLoader | None = None,
        file_loader: FileLoader | None = None,
        clock: Clock = time.monotonic,
        wall_clock: WallClock | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Typspeed")
        self.resize(1040, 760)
        self.setMinimumSize(760, 600)

        self._threads: list[threading.Thread] = []
        self._started = False
        self._source_full_text = ""
        self._result_dialog: ResultDialog | None = None
        self._stats_dialog: StatsDialog | None = None
        self._settings_dialog: SettingsDialog | None = None
        self._actions: dict[str, QAction] = {}

        self._bridge = _LoadBridge(self)
        self._bridge.finished.connect(self._on_load_finished)

        self._listener = _WindowListener(self)
        self._controller = AppController(
            config=config,
            saved_config=saved_config,
            config_path=config_path,
            stats_path=stats_path,
            clock=clock,
            wall_clock=wall_clock,
            wikipedia_loader=wikipedia_loader,
            url_loader=url_loader,
            file_loader=file_loader,
            listener=self._listener,
        )

        self._build_ui()
        self._url_input.setText(self._controller.config.custom_url)
        self._file_input.setText(self._controller.config.custom_file)
        self._create_actions()

        self._toast_timer = QTimer(self)
        self._toast_timer.setSingleShot(True)
        self._toast_timer.setInterval(TOAST_TIMEOUT_MS)
        self._toast_timer.timeout.connect(self._clear_toast)

        self._timer = QTimer(self)
        self._timer.setInterval(TIMER_INTERVAL_MS)
        self._timer.timeout.connect(self._on_timer)
        self._timer.start()

        application = QApplication.instance()
        if application is not None:
            application.focusChanged.connect(self._on_application_focus_changed)

        self._sync_ui()
        self._sync_typing()
        self._sync_header()
        self._update_actions()

    # ------------------------------------------------------------------
    # Controller access (for tests and embedding)
    # ------------------------------------------------------------------

    @property
    def controller(self) -> AppController:
        """The UI-independent controller driving this window."""
        return self._controller

    @property
    def typing_view(self) -> TypingView:
        """The text rendering widget."""
        return self._typing_view

    def start(self) -> None:
        """Kick off the initial text load (idempotent)."""
        if self._started:
            return
        self._started = True
        self._start_job(self._controller.initialize())

    # ------------------------------------------------------------------
    # UI construction
    # ------------------------------------------------------------------

    def _build_ui(self) -> None:
        central = QWidget(self)
        root = QVBoxLayout(central)
        root.setContentsMargins(18, 16, 18, 14)
        root.setSpacing(12)

        root.addWidget(self._build_header())
        root.addWidget(self._build_stack(), 1)
        root.addWidget(self._build_notice_bar())
        root.addWidget(self._build_controls())
        root.addWidget(self._build_footer())
        self.setCentralWidget(central)

    def _build_header(self) -> QFrame:
        header = QFrame()
        header.setObjectName("header")
        layout = QHBoxLayout(header)
        layout.setContentsMargins(18, 12, 18, 12)
        layout.setSpacing(22)

        brand_column = QVBoxLayout()
        brand_column.setContentsMargins(0, 0, 0, 0)
        brand_column.setSpacing(2)
        brand = _label("Typspeed", role="app-title", object_name="brandLabel")
        self._source_label = _label(
            "",
            role="muted",
            object_name="headerSource",
        )
        self._source_label.setSizePolicy(
            QSizePolicy.Policy.Ignored,
            QSizePolicy.Policy.Preferred,
        )
        self._source_label.setMinimumWidth(0)
        brand_column.addWidget(brand)
        brand_column.addWidget(self._source_label)
        layout.addLayout(brand_column, 1)

        self._time_caption, self._time_value = self._add_metric(layout, "time")
        self._net_caption, self._net_value = self._add_metric(layout, "net")
        self._accuracy_caption, self._accuracy_value = self._add_metric(layout, "accuracy")
        self._progress_caption, self._progress_value = self._add_metric(layout, "progress")
        return header

    def _add_metric(self, layout: QHBoxLayout, name: str) -> tuple[QLabel, QLabel]:
        box = QWidget()
        box_layout = QVBoxLayout(box)
        box_layout.setContentsMargins(0, 0, 0, 0)
        box_layout.setSpacing(2)
        caption = _label("", role="metric-label", object_name=f"{name}Caption")
        value = _label("—", role="metric-value", object_name=f"{name}Value")
        box_layout.addWidget(caption)
        box_layout.addWidget(value)
        layout.addWidget(box, 0, Qt.AlignmentFlag.AlignVCenter)
        return caption, value

    def _build_stack(self) -> QStackedWidget:
        self._stack = QStackedWidget()
        self._stack.setObjectName("stack")

        # Typing page
        typing_page = QWidget()
        typing_layout = QVBoxLayout(typing_page)
        typing_layout.setContentsMargins(0, 0, 0, 0)
        typing_frame = QFrame()
        typing_frame.setObjectName("typingFrame")
        frame_layout = QVBoxLayout(typing_frame)
        frame_layout.setContentsMargins(2, 2, 2, 2)
        frame_layout.setSpacing(0)
        self._typing_view = TypingView()
        self._typing_view.setObjectName("typingView")
        self._typing_view.char_typed.connect(self._on_char_typed)
        self._typing_view.backspace_requested.connect(self._on_backspace)
        frame_layout.addWidget(self._typing_view)
        typing_layout.addWidget(typing_frame)
        self._typing_page = typing_page
        self._stack.addWidget(typing_page)

        # Initial loading page
        loading_page = QWidget()
        loading_layout = QVBoxLayout(loading_page)
        loading_layout.setContentsMargins(24, 24, 24, 24)
        loading_layout.setSpacing(14)
        loading_layout.addStretch(1)
        self._loading_bar = QProgressBar()
        self._loading_bar.setRange(0, 0)
        self._loading_bar.setTextVisible(False)
        self._loading_bar.setFixedWidth(280)
        self._loading_bar.setSizePolicy(
            QSizePolicy.Policy.Fixed,
            QSizePolicy.Policy.Fixed,
        )
        loading_layout.addWidget(
            self._loading_bar,
            0,
            Qt.AlignmentFlag.AlignHCenter,
        )
        self._loading_label = _label(
            "Загрузка текста…",
            role="section-title",
            object_name="loadingLabel",
            align=Qt.AlignmentFlag.AlignHCenter,
        )
        loading_layout.addWidget(self._loading_label)
        self._loading_cancel_button = _button(
            "",
            object_name="loadingCancel",
        )
        loading_layout.addWidget(
            self._loading_cancel_button,
            0,
            Qt.AlignmentFlag.AlignHCenter,
        )
        self._loading_cancel_button.clicked.connect(self._cancel_load)
        loading_layout.addStretch(1)
        self._loading_page = loading_page
        self._stack.addWidget(loading_page)

        # Initial error page
        error_page = QWidget()
        error_layout = QVBoxLayout(error_page)
        error_layout.setContentsMargins(40, 24, 40, 24)
        error_layout.setSpacing(10)
        error_layout.addStretch(1)
        self._error_title_label = _label(
            "",
            role="dialog-title",
            object_name="errorTitle",
            align=Qt.AlignmentFlag.AlignHCenter,
        )
        error_layout.addWidget(self._error_title_label)
        self._error_message_label = _label(
            "",
            role="error-message",
            object_name="errorMessage",
            wrap=True,
            align=Qt.AlignmentFlag.AlignHCenter,
        )
        self._error_message_label.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Preferred,
        )
        error_layout.addWidget(self._error_message_label)
        self._error_hint_label = _label(
            "",
            role="muted",
            object_name="errorHint",
            wrap=True,
            align=Qt.AlignmentFlag.AlignHCenter,
        )
        error_layout.addWidget(self._error_hint_label)
        error_layout.addStretch(1)
        self._error_page = error_page
        self._stack.addWidget(error_page)

        # Empty placeholder before the first load begins
        self._blank_page = QWidget()
        self._stack.addWidget(self._blank_page)
        return self._stack

    def _build_notice_bar(self) -> QFrame:
        self._notice_bar = QFrame()
        self._notice_bar.setObjectName("noticeBar")
        layout = QHBoxLayout(self._notice_bar)
        layout.setContentsMargins(14, 9, 12, 9)
        layout.setSpacing(10)
        self._notice_label = _label("", object_name="noticeLabel", wrap=True)
        self._notice_label.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Preferred,
        )
        layout.addWidget(self._notice_label, 1)
        self._notice_cancel_button = _button(
            "",
            variant="ghost",
            object_name="noticeCancel",
        )
        self._notice_cancel_button.clicked.connect(self._cancel_load)
        layout.addWidget(self._notice_cancel_button)
        self._notice_bar.setVisible(False)
        return self._notice_bar

    def _build_controls(self) -> QFrame:
        self._controls_panel = QFrame()
        self._controls_panel.setObjectName("controls")
        layout = QVBoxLayout(self._controls_panel)
        layout.setContentsMargins(16, 12, 16, 14)
        layout.setSpacing(9)

        self._controls_hint = _label(
            "",
            role="muted",
            object_name="controlsHint",
            wrap=True,
        )
        self._controls_hint.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Preferred,
        )
        layout.addWidget(self._controls_hint)

        time_row = QHBoxLayout()
        time_row.setSpacing(8)
        self._time_label = _label("", role="muted")
        self._time_down_button = _button("", object_name="timeDown")
        self._duration_label = _label(
            "",
            role="duration-value",
            object_name="durationValue",
            align=Qt.AlignmentFlag.AlignCenter,
        )
        self._duration_label.setMinimumWidth(62)
        self._time_up_button = _button("", object_name="timeUp")
        self._time_down_button.clicked.connect(
            lambda: self._controller.adjust_duration(-DURATION_STEP_SECONDS)
        )
        self._time_up_button.clicked.connect(
            lambda: self._controller.adjust_duration(DURATION_STEP_SECONDS)
        )
        time_row.addWidget(self._time_label)
        time_row.addWidget(self._time_down_button)
        time_row.addWidget(self._duration_label)
        time_row.addWidget(self._time_up_button)
        time_row.addStretch(1)
        layout.addLayout(time_row)

        url_row = QHBoxLayout()
        url_row.setSpacing(8)
        self._url_label = _label("", role="muted")
        self._url_input = QLineEdit()
        self._url_input.setObjectName("urlInput")
        self._url_input.setPlaceholderText("https://example.com/article")
        self._url_input.setMinimumWidth(180)
        self._url_input.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Fixed,
        )
        self._load_url_button = _button(
            "",
            variant="primary",
            object_name="loadUrl",
        )
        self._wikipedia_button = _button("", object_name="loadWiki")
        self._retry_button = _button(
            "",
            variant="warning",
            object_name="retryLoad",
            focusable=True,
        )
        self._load_url_button.clicked.connect(self._load_url_from_input)
        self._url_input.returnPressed.connect(self._load_url_from_input)
        self._wikipedia_button.clicked.connect(self._load_wikipedia)
        self._retry_button.clicked.connect(self._retry_last_attempt)
        url_row.addWidget(self._url_label)
        url_row.addWidget(self._url_input, 1)
        url_row.addWidget(self._load_url_button)
        url_row.addWidget(self._wikipedia_button)
        url_row.addWidget(self._retry_button)
        layout.addLayout(url_row)

        file_row = QHBoxLayout()
        file_row.setSpacing(8)
        self._file_label = _label("", role="muted")
        self._file_input = QLineEdit()
        self._file_input.setObjectName("fileInput")
        self._file_input.setPlaceholderText("~/texts/test.txt")
        self._file_input.setMinimumWidth(180)
        self._file_input.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Fixed,
        )
        self._browse_button = _button("", object_name="browseFile")
        self._open_file_button = _button(
            "",
            variant="primary",
            object_name="loadFile",
        )
        self._browse_button.clicked.connect(self._browse_file)
        self._open_file_button.clicked.connect(self._load_file_from_input)
        self._file_input.returnPressed.connect(self._load_file_from_input)
        file_row.addWidget(self._file_label)
        file_row.addWidget(self._file_input, 1)
        file_row.addWidget(self._browse_button)
        file_row.addWidget(self._open_file_button)
        layout.addLayout(file_row)
        return self._controls_panel

    def _build_footer(self) -> QWidget:
        footer = QWidget()
        layout = QHBoxLayout(footer)
        layout.setContentsMargins(4, 0, 4, 0)
        layout.setSpacing(10)
        self._footer_hint_label = _label("", role="muted", object_name="footerHint")
        self._toast_label = _label(
            "",
            tone="yellow",
            object_name="toastLabel",
            wrap=True,
        )
        self._toast_label.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Preferred,
        )
        self._toast_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self._settings_button = _button("", object_name="settingsButton")
        self._settings_button.clicked.connect(self._open_settings_dialog)
        layout.addWidget(self._footer_hint_label)
        layout.addWidget(self._toast_label, 1)
        layout.addWidget(self._settings_button)
        return footer

    # ------------------------------------------------------------------
    # Actions, shortcuts, and timers
    # ------------------------------------------------------------------

    def _create_actions(self) -> None:
        self._add_action("escape", "Escape", self._action_escape)
        self._add_action("restart", "Ctrl+R", self._action_restart)
        self._add_action("stats", "F2", self._action_show_stats)
        self._add_action("new_text", "F5", self._action_new_text)
        self._add_action("duration_down", "Left", self._action_duration_down)
        self._add_action("duration_up", "Right", self._action_duration_up)
        self._add_action("settings", "Ctrl+,", self._open_settings_dialog)
        quit_action = self._add_action("quit", "Ctrl+Q", self._action_quit)
        quit_action.setShortcutContext(Qt.ShortcutContext.ApplicationShortcut)

    def _add_action(self, name: str, shortcut: str, handler: Callable[[], None]) -> QAction:
        action = QAction(self)
        action.setShortcut(QKeySequence(shortcut))
        action.setShortcutContext(Qt.ShortcutContext.WindowShortcut)
        action.triggered.connect(handler)
        self.addAction(action)
        self._actions[name] = action
        return action

    def _on_timer(self) -> None:
        self._controller.tick()

    def _on_application_focus_changed(self, old: QWidget | None, new: QWidget | None) -> None:
        del old, new
        self._update_actions()

    def _focus_in_input(self) -> bool:
        return self.focusWidget() in (self._url_input, self._file_input)

    def _update_actions(self) -> None:
        controller = self._controller
        phase = controller.phase
        loading = controller.is_loading
        in_input = self._focus_in_input()
        can_adjust = phase in {Phase.READY, Phase.ERROR} and not loading and not in_input
        enabled = {
            "escape": True,
            "restart": phase is Phase.RUNNING,
            "stats": not loading and phase is not Phase.RUNNING,
            "new_text": phase is Phase.READY and not loading,
            "duration_down": can_adjust,
            "duration_up": can_adjust,
            "settings": phase in {Phase.READY, Phase.ERROR} and not loading,
            "quit": True,
        }
        for name, action in self._actions.items():
            action.setEnabled(enabled[name])
        self._settings_button.setEnabled(enabled["settings"])

    # ------------------------------------------------------------------
    # Controller callbacks
    # ------------------------------------------------------------------

    def _on_state_changed(self) -> None:
        self._sync_ui()
        self._sync_typing()
        self._sync_header()
        self._update_actions()

    def _on_typing_changed(self) -> None:
        self._sync_typing()
        self._sync_header()

    def _on_tick(self) -> None:
        self._sync_header()

    def _on_notify(self, message: str) -> None:
        self._toast_label.setText(message)
        self._toast_timer.start()

    def _clear_toast(self) -> None:
        self._toast_label.clear()

    def _on_focus(self, target: str) -> None:
        if target == "typing":
            session = self._controller.session
            if session is not None and session.state is not TestState.FINISHED:
                self._typing_view.setFocus(Qt.FocusReason.OtherFocusReason)
        elif target == "url":
            self._url_input.setFocus(Qt.FocusReason.OtherFocusReason)
            self._url_input.selectAll()
        elif target == "file":
            self._file_input.setFocus(Qt.FocusReason.OtherFocusReason)
            self._file_input.selectAll()
        elif target == "retry" and not self._retry_button.isHidden():
            self._retry_button.setFocus(Qt.FocusReason.OtherFocusReason)
        self._update_actions()

    def _on_result(self, metrics: Metrics, reason: FinishReason | None) -> None:
        dialog = ResultDialog(
            metrics,
            reason,
            ui_language=self._controller.ui_language,
            stats_callback=self._open_stats_dialog,
            parent=self,
        )
        self._result_dialog = dialog
        try:
            dialog.exec()
            action = dialog.action
        finally:
            self._result_dialog = None
            dialog.deleteLater()
        self._start_job(self._controller.result_closed(action))

    # ------------------------------------------------------------------
    # Background loading
    # ------------------------------------------------------------------

    def _start_job(self, job: LoadJob | None) -> None:
        if job is None:
            return
        self._threads = [thread for thread in self._threads if thread.is_alive()]

        def run() -> None:
            try:
                document = job.loader()
            except BaseException as exc:  # noqa: BLE001 - loader failures belong in the UI
                self._emit_load_result(job.generation, None, exc)
            else:
                self._emit_load_result(job.generation, document, None)

        thread = threading.Thread(
            target=run,
            name=f"typspeed-load-{job.generation}",
            daemon=True,
        )
        self._threads.append(thread)
        thread.start()

    def _emit_load_result(
        self,
        generation: int,
        document: TextDocument | None,
        error: BaseException | None,
    ) -> None:
        # The window may have been destroyed while a background worker was finishing.
        with contextlib.suppress(RuntimeError):
            self._bridge.finished.emit(generation, document, error)

    @Slot(int, object, object)
    def _on_load_finished(
        self,
        generation: int,
        document: object,
        error: object,
    ) -> None:
        self._threads = [thread for thread in self._threads if thread.is_alive()]
        self._controller.complete_load(
            generation,
            document=document if isinstance(document, TextDocument) else None,
            error=error if isinstance(error, BaseException) else None,
        )

    # ------------------------------------------------------------------
    # User actions
    # ------------------------------------------------------------------

    def _on_char_typed(self, char: str) -> None:
        self._controller.type_char(char)

    def _on_backspace(self) -> None:
        self._controller.backspace()

    def _load_url_from_input(self) -> None:
        self._start_job(
            self._controller.load_url_input(
                self._url_input.text(),
                persist_source=True,
            )
        )

    def _load_file_from_input(self) -> None:
        self._start_job(
            self._controller.load_file_input(
                self._file_input.text(),
                persist_source=True,
            )
        )

    def _load_wikipedia(self) -> None:
        self._start_job(self._controller.load_wikipedia())

    def _retry_last_attempt(self) -> None:
        self._start_job(
            self._controller.retry(
                url_value=self._url_input.text(),
                file_value=self._file_input.text(),
            )
        )

    def _cancel_load(self) -> None:
        self._controller.cancel_load()

    def _browse_file(self) -> None:
        language = self._controller.ui_language
        start_dir = self._browse_start_directory()
        selected, _ = QFileDialog.getOpenFileName(
            self,
            translate(language, "gui.file_dialog.title"),
            start_dir,
            translate(language, "gui.file_dialog.filter"),
        )
        if selected:
            self._file_input.setText(selected)

    def _browse_start_directory(self) -> str:
        raw = self._file_input.text().strip()
        if raw:
            candidate = Path(raw).expanduser()
            if candidate.is_file():
                return str(candidate.parent)
            if candidate.is_dir():
                return str(candidate)
        return str(Path.home())

    def _action_escape(self) -> None:
        controller = self._controller
        if controller.is_loading:
            self._cancel_load()
            return
        if controller.phase is Phase.RUNNING:
            controller.finish()
            return
        if controller.phase is Phase.READY and self._focus_in_input():
            self._typing_view.setFocus(Qt.FocusReason.OtherFocusReason)
            self._update_actions()

    def _action_restart(self) -> None:
        self._controller.restart()

    def _action_new_text(self) -> None:
        self._start_job(self._controller.new_text())

    def _action_duration_down(self) -> None:
        self._controller.adjust_duration(-DURATION_STEP_SECONDS)

    def _action_duration_up(self) -> None:
        self._controller.adjust_duration(DURATION_STEP_SECONDS)

    def _action_show_stats(self) -> None:
        controller = self._controller
        if controller.is_loading or controller.phase is Phase.RUNNING:
            return
        self._open_stats_dialog()

    def _open_stats_dialog(self, parent: QWidget | None = None) -> None:
        if self._stats_dialog is not None:
            return
        dialog = StatsDialog(
            self._controller.stats,
            ui_language=self._controller.ui_language,
            parent=parent if parent is not None else self,
        )
        self._stats_dialog = dialog
        try:
            dialog.exec()
        finally:
            self._stats_dialog = None
            dialog.deleteLater()

    def _open_settings_dialog(self) -> None:
        controller = self._controller
        if self._settings_dialog is not None:
            return
        if controller.is_loading or controller.phase not in {Phase.READY, Phase.ERROR}:
            return
        saved = controller.saved_config
        dialog = SettingsDialog(
            ui_language=controller.ui_language,
            ui_language_setting=saved.ui_language,
            wikipedia_language=saved.language,
            preview_callback=controller.preview_ui_language,
            apply_callback=controller.apply_settings,
            install_shortcut_callback=self._install_shortcut,
            remove_shortcut_callback=self._remove_shortcut,
            parent=self,
        )
        self._settings_dialog = dialog
        try:
            dialog.exec()
        finally:
            self._settings_dialog = None
            dialog.deleteLater()

    def _install_shortcut(self) -> list[Path]:
        return shortcut.install_shortcut(
            executable=sys.executable,
            ui_language=self._controller.ui_language,
        )

    def _remove_shortcut(self) -> list[Path]:
        return shortcut.remove_shortcut()

    def _action_quit(self) -> None:
        modal = QApplication.activeModalWidget()
        if modal is not None and modal is not self:
            modal.close()
        self.close()

    # ------------------------------------------------------------------
    # Synchronisation
    # ------------------------------------------------------------------

    def _text(self, key: str, /, **values: object) -> str:
        return translate(self._controller.ui_language, key, **values)

    def _sync_texts(self) -> None:
        self.setWindowTitle(f"Typspeed — {self._text('app.subtitle')}")
        self._loading_label.setText(self._text("loading.text"))
        self._loading_cancel_button.setText(self._text("common.cancel"))
        self._error_title_label.setText(self._text("error.title"))
        self._error_hint_label.setText(self._text("error.hint"))
        self._notice_cancel_button.setText(self._text("common.cancel"))
        self._time_label.setText(self._text("common.time"))
        self._time_down_button.setText(self._text("controls.duration_down"))
        self._time_up_button.setText(self._text("controls.duration_up"))
        self._url_label.setText(self._text("common.url"))
        self._load_url_button.setText(self._text("controls.load_url"))
        self._wikipedia_button.setText(self._text("controls.wikipedia"))
        self._retry_button.setText(self._text("common.retry"))
        self._file_label.setText(self._text("common.file"))
        self._browse_button.setText(self._text("gui.browse"))
        self._open_file_button.setText(self._text("controls.open_file"))
        self._footer_hint_label.setText(self._text("gui.footer_hint"))
        self._settings_button.setText(self._text("common.settings"))

    def _sync_ui(self) -> None:
        self._sync_texts()
        controller = self._controller
        phase = controller.phase
        has_session = controller.session is not None
        loading = controller.is_loading
        error = controller.load_error
        initial_loading = not has_session and loading
        initial_error = not has_session and not loading and error is not None

        if has_session:
            page = self._typing_page
        elif initial_loading:
            page = self._loading_page
        elif initial_error:
            page = self._error_page
        else:
            page = self._blank_page
        self._stack.setCurrentWidget(page)
        self._loading_cancel_button.setEnabled(loading)
        self._error_message_label.setText(error or "")

        controls_visible = (has_session and phase is Phase.READY) or initial_error
        self._controls_panel.setVisible(controls_visible)
        busy = loading or phase in {Phase.RUNNING, Phase.FINISHED}
        self._url_input.setEnabled(not busy)
        self._file_input.setEnabled(not busy)
        self._load_url_button.setEnabled(not busy)
        self._open_file_button.setEnabled(not busy)
        self._wikipedia_button.setEnabled(not busy)
        self._browse_button.setEnabled(not busy)

        can_adjust = not busy and phase in {Phase.READY, Phase.ERROR}
        duration = controller.config.duration_seconds
        self._time_down_button.setEnabled(can_adjust and duration > MIN_DURATION_SECONDS)
        self._time_up_button.setEnabled(can_adjust and duration < MAX_DURATION_SECONDS)
        self._duration_label.setText(format_clock(duration))

        has_error = error is not None and phase in {Phase.READY, Phase.ERROR}
        self._retry_button.setVisible(has_error)
        self._retry_button.setEnabled(not busy and has_error)

        notice_visible = has_session and phase is Phase.READY and (loading or error is not None)
        self._notice_bar.setVisible(notice_visible)
        if notice_visible:
            if loading:
                self._notice_label.setText(self._text("loading.active"))
                style.set_tone(self._notice_label, "muted")
                style.set_property(self._notice_bar, "state", "info")
                self._notice_cancel_button.setVisible(True)
                self._notice_cancel_button.setEnabled(True)
            else:
                self._notice_label.setText(self._text("error.notice", message=error or ""))
                style.set_tone(self._notice_label, "red")
                style.set_property(self._notice_bar, "state", "error")
                self._notice_cancel_button.setVisible(False)

        self._controls_hint.setText(controller.hint_text(wide=True))

    def _sync_typing(self) -> None:
        controller = self._controller
        session = controller.session
        if session is None:
            self._typing_view.set_model("", "", 0, False)
            self._typing_view.set_input_enabled(False)
            self._typing_view.set_focus_locked(False)
            return
        state = session.state
        self._typing_view.set_model(
            session.target,
            session.typed,
            session.typed_length,
            state is not TestState.FINISHED,
        )
        self._typing_view.set_input_enabled(
            not controller.is_loading and state in {TestState.READY, TestState.RUNNING}
        )
        self._typing_view.set_focus_locked(state is TestState.RUNNING)

    def _sync_header(self) -> None:
        controller = self._controller
        info = controller.header_info()
        language = controller.ui_language
        self._source_full_text = info.source
        self._source_label.setToolTip(info.source)
        self._elide_source()

        self._time_caption.setText(info.time_label)
        self._net_caption.setText(translate(language, "common.net_cpm"))
        self._accuracy_caption.setText(translate(language, "common.accuracy"))
        self._progress_caption.setText(translate(language, "common.progress"))

        self._time_value.setText(info.time_value)
        self._net_value.setText(info.net_cpm)
        self._accuracy_value.setText(info.accuracy)
        self._progress_value.setText(info.progress)

        style.set_tone(self._time_value, "yellow" if info.running else None)
        self._set_metric_tone(self._net_value, info.net_cpm, "green")
        self._set_metric_tone(self._accuracy_value, info.accuracy, "cyan")
        self._set_metric_tone(self._progress_value, info.progress, "magenta")

    @staticmethod
    def _set_metric_tone(label: QLabel, value: str, tone: str) -> None:
        style.set_tone(label, "muted" if value == "—" else tone)

    def _elide_source(self) -> None:
        if not self._source_full_text:
            self._source_label.clear()
            return
        width = max(24, self._source_label.width())
        metrics = QFontMetrics(self._source_label.font())
        elided = metrics.elidedText(
            self._source_full_text,
            Qt.TextElideMode.ElideRight,
            width,
        )
        self._source_label.setText(elided)

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self._elide_source()


__all__ = ["MainWindow"]
