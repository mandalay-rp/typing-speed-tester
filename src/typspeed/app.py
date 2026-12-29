"""Textual application for Typspeed."""

from __future__ import annotations

import asyncio
import time
import unicodedata
from collections.abc import Awaitable, Callable
from dataclasses import replace
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path

from rich.text import Text
from textual import events, work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Container, Horizontal
from textual.timer import Timer
from textual.widgets import Button, Footer, Input, Static

from .config import (
    AppConfig,
    ConfigError,
    default_config_path,
    load_config,
    sanitize_config,
    save_config,
)
from .localization import UiLanguage, resolve_ui_language, translate
from .stats import (
    AttemptRecord,
    StatsError,
    append_attempt,
    load_stats,
    save_stats,
    stats_path_for_config,
    utc_timestamp,
)
from .texts import (
    MAX_TARGET_CHARS,
    SourceError,
    TextDocument,
    fetch_file_text,
    fetch_url_text,
    fetch_wikipedia_text,
    normalize_text,
    required_chars,
    select_target,
    select_target_from_normalized,
    validate_file_path,
    validate_local_file,
    validate_url,
)
from .typing import (
    DEFAULT_DURATION_SECONDS,
    DURATION_STEP_SECONDS,
    MAX_DURATION_SECONDS,
    MIN_DURATION_SECONDS,
    FinishReason,
    Metrics,
    TestState,
    TypingSession,
    format_clock,
)
from .widgets import (
    ErrorPanel,
    FileInput,
    HeaderBar,
    LoadingPanel,
    MouseButton,
    ResultScreen,
    StatsScreen,
    TypingPane,
    TypingWorkspace,
    UrlInput,
    localize_bindings,
)

WikipediaLoader = Callable[[], Awaitable[TextDocument]]
UrlLoader = Callable[[str], Awaitable[TextDocument]]
FileLoader = Callable[[str], Awaitable[TextDocument]]
Clock = Callable[[], float]
WallClock = Callable[[], datetime]

NARROW_LAYOUT_WIDTH = 100
COMPACT_HINT_WIDTH = 76
TIMER_INTERVAL_SECONDS = 0.1

_BINDING_KEYS = {
    "finish_early": "app.binding.finish_early",
    "cancel_load": "app.binding.cancel_load",
    "leave_url_input": "app.binding.leave_input",
    "restart_test": "app.binding.restart_test",
    "show_stats": "common.statistics",
    "new_text": "app.binding.new_text",
    "duration_down": "app.binding.duration_down",
    "duration_up": "app.binding.duration_up",
    "quit": "app.binding.quit",
}


class Phase(Enum):
    """High-level UI state, derived from the session and loading flags."""

    LOADING = "loading"
    ERROR = "error"
    READY = "ready"
    RUNNING = "running"
    FINISHED = "finished"


class TypspeedApp(App[None]):
    """Typspeed terminal typing speed tester."""

    CSS_PATH = Path(__file__).with_name("typspeed.tcss")
    TITLE = "Typspeed"
    SUB_TITLE = "Typing Speed Tester"
    ENABLE_COMMAND_PALETTE = False

    BINDINGS = [
        Binding("escape", "finish_early", "Finish test", key_display="Esc"),
        Binding("escape", "cancel_load", "Cancel loading", key_display="Esc"),
        Binding("escape", "leave_url_input", "Back to typing", key_display="Esc"),
        Binding("ctrl+r", "restart_test", "Restart", key_display="Ctrl+R"),
        Binding("f2", "show_stats", "Statistics", key_display="F2"),
        Binding("f5", "new_text", "Another text", key_display="F5"),
        Binding("left", "duration_down", "−30 s", key_display="←"),
        Binding("right", "duration_up", "+30 s", key_display="→"),
        Binding("ctrl+q", "quit", "Quit", key_display="Ctrl+Q", priority=True),
    ]

    def __init__(
        self,
        *,
        config: AppConfig | None = None,
        saved_config: AppConfig | None = None,
        config_path: Path | None = None,
        wikipedia_loader: WikipediaLoader | None = None,
        url_loader: UrlLoader | None = None,
        file_loader: FileLoader | None = None,
        clock: Clock = time.monotonic,
        stats_path: Path | None = None,
        wall_clock: WallClock | None = None,
    ) -> None:
        super().__init__()
        self._config_path = config_path if config_path is not None else default_config_path()
        self._stats_path = (
            stats_path if stats_path is not None else stats_path_for_config(self._config_path)
        )
        self._stats: tuple[AttemptRecord, ...] = load_stats(self._stats_path)
        self._wall_clock: WallClock = (
            wall_clock if wall_clock is not None else (lambda: datetime.now(timezone.utc))
        )
        initial = (
            sanitize_config(replace(config))
            if config is not None
            else load_config(self._config_path)
        )
        self.config: AppConfig = initial
        self._ui_language: UiLanguage = resolve_ui_language(initial.ui_language)
        self.sub_title = translate(self._ui_language, "app.subtitle")
        localize_bindings(self._bindings, _BINDING_KEYS, self._ui_language)
        self._saved_config: AppConfig = (
            sanitize_config(replace(saved_config)) if saved_config is not None else replace(initial)
        )
        if wikipedia_loader is not None:
            self._wikipedia_loader: WikipediaLoader = wikipedia_loader
        else:

            async def _default_wikipedia_loader() -> TextDocument:
                needed_chars = min(
                    MAX_TARGET_CHARS,
                    required_chars(
                        self.config.duration_seconds,
                        ui_language=self._ui_language,
                    )
                    + required_chars(
                        DEFAULT_DURATION_SECONDS,
                        ui_language=self._ui_language,
                    ),
                )
                return await asyncio.to_thread(
                    fetch_wikipedia_text,
                    language=self.config.language,
                    needed_chars=needed_chars,
                    ui_language=self._ui_language,
                )

            self._wikipedia_loader = _default_wikipedia_loader

        if url_loader is not None:
            self._url_loader: UrlLoader = url_loader
        else:

            async def _default_url_loader(url: str) -> TextDocument:
                return await asyncio.to_thread(
                    fetch_url_text,
                    url,
                    ui_language=self._ui_language,
                )

            self._url_loader = _default_url_loader

        if file_loader is not None:
            self._file_loader: FileLoader = file_loader
        else:

            async def _default_file_loader(path: str) -> TextDocument:
                return await asyncio.to_thread(
                    fetch_file_text,
                    path,
                    ui_language=self._ui_language,
                )

            self._file_loader = _default_file_loader

        self._clock: Clock = clock

        self._session: TypingSession | None = None
        self._document: TextDocument | None = None
        self._pool_text = ""
        self._target_offset = 0
        self._target_text = ""
        self._is_loading = False
        self._load_error: str | None = None
        self._load_generation = 0
        self._last_attempt_mode = initial.source_mode
        self._last_attempt_url: str | None = (
            initial.custom_url if initial.source_mode == "url" else None
        )
        self._last_attempt_file: str | None = (
            initial.custom_file if initial.source_mode == "file" else None
        )
        self._last_persist_source = False
        self._result_open = False
        self._widgets_ready = False
        self._timer: Timer | None = None
        self._binding_signature: tuple[object, ...] | None = None

        # Widget references are populated once the DOM is mounted.
        self._header: HeaderBar
        self._workspace: TypingWorkspace
        self._target_pane: TypingPane
        self._loading_panel: LoadingPanel
        self._error_panel: ErrorPanel
        self._notice: Static
        self._controls: Container
        self._duration_value: Static
        self._controls_hint: Static
        self._url_input: UrlInput
        self._file_input: FileInput
        self._time_down: Button
        self._time_up: Button
        self._load_button: Button
        self._load_file_button: Button
        self._wiki_button: Button
        self._retry_button: Button

    # ------------------------------------------------------------------
    # Compose and lifecycle
    # ------------------------------------------------------------------

    def compose(self) -> ComposeResult:
        yield HeaderBar(id="header")
        with Container(id="body"):
            yield TypingWorkspace(id="workspace", ui_language=self._ui_language)
            yield LoadingPanel(id="loading_panel", ui_language=self._ui_language)
            yield ErrorPanel(id="error_panel", ui_language=self._ui_language)
        yield Static("", id="notice")
        with Container(id="controls"):
            with Horizontal(id="time_row", classes="controls_row"):
                yield Static(self._text("common.time"), classes="control_label")
                yield MouseButton(
                    self._text("controls.duration_down"),
                    id="time_down",
                    compact=True,
                )
                yield Static(
                    format_clock(self.config.duration_seconds),
                    id="duration_value",
                )
                yield MouseButton(
                    self._text("controls.duration_up"),
                    id="time_up",
                    compact=True,
                )
                yield Static("", id="controls_hint")
            with Horizontal(id="url_row", classes="controls_row"):
                yield Static(self._text("common.url"), classes="control_label")
                yield UrlInput(value=self.config.custom_url, id="url_input")
                yield Button(
                    self._text("controls.load_url"),
                    id="load_url",
                    variant="primary",
                    compact=True,
                )
                yield Button(
                    self._text("controls.wikipedia"),
                    id="load_wiki",
                    compact=True,
                )
                yield Button(
                    self._text("common.retry"),
                    id="retry_load",
                    variant="warning",
                    compact=True,
                )
            with Horizontal(id="file_row", classes="controls_row"):
                yield Static(self._text("common.file"), classes="control_label")
                yield FileInput(value=self.config.custom_file, id="file_input")
                yield Button(
                    self._text("controls.open_file"),
                    id="load_file",
                    variant="primary",
                    compact=True,
                )
        yield Footer(show_command_palette=False)

    def on_mount(self) -> None:
        self._header = self.query_one("#header", HeaderBar)
        self._workspace = self.query_one("#workspace", TypingWorkspace)
        self._target_pane = self.query_one("#target_pane", TypingPane)
        self._loading_panel = self.query_one("#loading_panel", LoadingPanel)
        self._error_panel = self.query_one("#error_panel", ErrorPanel)
        self._notice = self.query_one("#notice", Static)
        self._controls = self.query_one("#controls", Container)
        self._duration_value = self.query_one("#duration_value", Static)
        self._controls_hint = self.query_one("#controls_hint", Static)
        self._url_input = self.query_one("#url_input", UrlInput)
        self._file_input = self.query_one("#file_input", FileInput)
        self._time_down = self.query_one("#time_down", Button)
        self._time_up = self.query_one("#time_up", Button)
        self._load_button = self.query_one("#load_url", Button)
        self._load_file_button = self.query_one("#load_file", Button)
        self._wiki_button = self.query_one("#load_wiki", Button)
        self._retry_button = self.query_one("#retry_load", Button)
        self._widgets_ready = True
        self._update_layout_mode(self.size.width)
        self._timer = self.set_interval(TIMER_INTERVAL_SECONDS, self._on_timer)
        self._initialize()

    def on_resize(self, event: events.Resize) -> None:
        self._update_layout_mode(event.size.width)
        if self._widgets_ready:
            self._controls_hint.update(self._hint_text())

    def _update_layout_mode(self, width: int) -> None:
        if self._widgets_ready:
            self._workspace.set_class(width < NARROW_LAYOUT_WIDTH, "narrow")

    def _hint_text(self) -> str:
        wide = self.size.width >= COMPACT_HINT_WIDTH
        if self._session is None:
            if self._is_loading:
                return self._text("loading.text")
            if self._last_attempt_mode == "url":
                key = "hint.fix_url" if wide else "hint.fix_url_compact"
                return self._text(key)
            if self._last_attempt_mode == "file":
                key = "hint.fix_path" if wide else "hint.fix_path_compact"
                return self._text(key)
            key = "hint.retry" if wide else "hint.retry_compact"
            return self._text(key)
        if self._is_loading:
            return self._text("loading.text")
        key = "hint.ready" if wide else "hint.ready_compact"
        return self._text(key)

    def _initialize(self) -> None:
        if self.config.source_mode == "url":
            try:
                url = validate_url(
                    self.config.custom_url,
                    ui_language=self._ui_language,
                )
            except SourceError as exc:
                self._set_load_error(
                    str(exc),
                    mode="url",
                    url=self.config.custom_url,
                    persist_source=False,
                    focus=False,
                )
                return
            self._start_load("url", url, persist_source=False)
        elif self.config.source_mode == "file":
            try:
                file_path = validate_local_file(
                    self.config.custom_file,
                    ui_language=self._ui_language,
                )
            except SourceError as exc:
                self._set_load_error(
                    str(exc),
                    mode="file",
                    file_path=self.config.custom_file,
                    persist_source=False,
                )
                return
            self._start_load("file", file_path, persist_source=False)
        else:
            self._start_load("wikipedia", None, persist_source=False)

    # ------------------------------------------------------------------
    # Derived state and UI synchronisation
    # ------------------------------------------------------------------

    @property
    def phase(self) -> Phase:
        """Current high-level phase."""
        if self._session is None:
            return Phase.LOADING if self._is_loading else Phase.ERROR
        state = self._session.state
        if state is TestState.RUNNING:
            return Phase.RUNNING
        if state is TestState.FINISHED:
            return Phase.FINISHED
        return Phase.READY

    @property
    def session(self) -> TypingSession | None:
        """Current typing session (mostly useful for tests and integrations)."""
        return self._session

    @property
    def document(self) -> TextDocument | None:
        """Currently loaded text document."""
        return self._document

    @property
    def stats(self) -> tuple[AttemptRecord, ...]:
        """Stored completed tests, oldest first."""
        return self._stats

    @property
    def stats_path(self) -> Path:
        """Path of the local statistics file."""
        return self._stats_path

    @property
    def ui_language(self) -> UiLanguage:
        """Resolved interface language for this run."""
        return self._ui_language

    def _text(self, key: str, /, **values: object) -> str:
        return translate(self._ui_language, key, **values)

    def _source_label(self) -> str:
        if self._document is None:
            return ""
        title = self._document.title or self._text("source.untitled")
        if self.config.source_mode == "url":
            return self._text("source.url", title=title)
        if self.config.source_mode == "file":
            return self._text("source.file", title=title)
        return self._text(
            "source.wikipedia",
            code=self.config.language.upper(),
            title=title,
        )

    def _binding_state(self) -> tuple[object, ...]:
        return (
            self.phase,
            self._is_loading,
            self._session is not None,
            isinstance(self.focused, Input),
        )

    def _refresh_all(self) -> None:
        if not self._widgets_ready:
            return
        self._sync_ui()
        self._render_target_pane()
        self._refresh_header()
        signature = self._binding_state()
        if signature != self._binding_signature:
            self._binding_signature = signature
            self.refresh_bindings()

    def _refresh_typing(self) -> None:
        if not self._widgets_ready:
            return
        self._render_target_pane()
        self._refresh_header()

    def _sync_ui(self) -> None:
        phase = self.phase
        has_session = self._session is not None
        initial_loading = not has_session and self._is_loading
        initial_error = not has_session and not self._is_loading and self._load_error is not None

        self._workspace.display = has_session
        self._loading_panel.display = initial_loading
        self._error_panel.display = initial_error
        if initial_error:
            self._error_panel.set_message(self._load_error or "")

        controls_visible = (has_session and phase is Phase.READY) or initial_error
        self._controls.display = controls_visible
        busy = self._is_loading or phase in {Phase.RUNNING, Phase.FINISHED}
        self._url_input.disabled = busy
        self._file_input.disabled = busy
        self._load_button.disabled = busy
        self._load_file_button.disabled = busy
        self._wiki_button.disabled = busy

        can_adjust = not busy and phase in {Phase.READY, Phase.ERROR}
        duration = self.config.duration_seconds
        self._time_down.disabled = not can_adjust or duration <= MIN_DURATION_SECONDS
        self._time_up.disabled = not can_adjust or duration >= MAX_DURATION_SECONDS
        self._duration_value.update(format_clock(duration))

        has_error = self._load_error is not None and phase in {Phase.READY, Phase.ERROR}
        self._retry_button.display = has_error
        self._retry_button.disabled = busy or not has_error

        notice_visible = (
            has_session
            and phase is Phase.READY
            and (self._is_loading or self._load_error is not None)
        )
        self._notice.display = notice_visible
        if notice_visible:
            if self._is_loading:
                self._notice.update(Text(self._text("loading.active"), style="dim"))
            else:
                self._notice.update(
                    Text(
                        self._text(
                            "error.notice",
                            message=self._load_error or "",
                        ),
                        style="bold red",
                    )
                )

        self._controls_hint.update(self._hint_text())

    def _select_target_at_progress(self) -> str:
        if not self._pool_text:
            return ""
        if self._target_offset >= len(self._pool_text):
            self._target_offset = 0
        return select_target_from_normalized(
            self._pool_text,
            self.config.duration_seconds,
            offset=self._target_offset,
            ui_language=self._ui_language,
        )

    def _advance_progress(self) -> None:
        session = self._session
        if session is None or not self._pool_text:
            return
        next_offset = self._target_offset + session.typed_length
        self._target_offset = next_offset if next_offset < len(self._pool_text) else 0

    def _reset_session_at_progress(self) -> None:
        self._target_text = self._select_target_at_progress()
        self._session = TypingSession(
            self._target_text,
            self.config.duration_seconds,
            clock=self._clock,
            ui_language=self._ui_language,
        )

    def _render_target_pane(self) -> None:
        session = self._session
        if session is None:
            return
        self._target_pane.set_model(
            session.target,
            session.typed,
            session.typed_length,
            session.state is not TestState.FINISHED,
        )

    def _refresh_header(self) -> None:
        if not self._widgets_ready:
            return
        session = self._session
        time_metric = (
            self._text("common.time"),
            format_clock(self.config.duration_seconds),
            "bold",
        )
        if session is None:
            if self._is_loading:
                self._header.set_content(self._text("loading.text"), [time_metric])
            else:
                self._header.set_content(
                    self._text("error.source_not_loaded"),
                    [time_metric],
                )
            return

        source = self._source_label()
        if session.state is TestState.READY:
            metrics = [
                time_metric,
                (self._text("common.net_cpm"), "—", "dim"),
                (self._text("common.accuracy"), "—", "dim"),
                (self._text("common.progress"), "—", "dim"),
            ]
        else:
            snapshot = session.metrics()
            time_value = format_clock(session.remaining_seconds())
            time_style = "bold yellow" if session.state is TestState.RUNNING else "bold"
            progress = max(0, min(100, int(round(snapshot.progress * 100))))
            metrics = [
                (self._text("common.remaining"), time_value, time_style),
                (
                    self._text("common.net_cpm"),
                    str(int(round(snapshot.net_cpm))),
                    "bold green",
                ),
                (
                    self._text("common.accuracy"),
                    f"{snapshot.accuracy:.1f}%",
                    "bold cyan",
                ),
                (
                    self._text("common.progress"),
                    f"{progress}%",
                    "bold magenta",
                ),
            ]
        self._header.set_content(source, metrics)

    def _persist_saved_config(self) -> None:
        try:
            save_config(self._saved_config, self._config_path)
        except ConfigError as exc:
            self.notify(str(exc), severity="warning", timeout=6)

    # ------------------------------------------------------------------
    # Loading text sources
    # ------------------------------------------------------------------

    def _start_load(
        self,
        mode: str,
        source: str | None,
        *,
        persist_source: bool,
    ) -> None:
        if self._is_loading:
            return
        self._is_loading = True
        self._load_error = None
        self._load_generation += 1
        generation = self._load_generation
        self._last_attempt_mode = mode
        self._last_attempt_url = source if mode == "url" else None
        self._last_attempt_file = source if mode == "file" else None
        self._last_persist_source = persist_source
        self._refresh_all()
        self._load_document(mode, source, persist_source, generation)

    @work(exclusive=True, group="load_text")
    async def _load_document(
        self,
        mode: str,
        source: str | None,
        persist_source: bool,
        generation: int,
    ) -> None:
        try:
            if mode == "wikipedia":
                document = await self._wikipedia_loader()
            elif mode == "url":
                if source is None:
                    raise SourceError(self._text("error.url_required"))
                document = await self._url_loader(source)
            elif mode == "file":
                if source is None:
                    raise SourceError(self._text("error.file_required"))
                document = await self._file_loader(source)
            else:
                raise SourceError(self._text("error.unknown_source"))
            target = select_target(
                document.text,
                self.config.duration_seconds,
                ui_language=self._ui_language,
            )
            if not target:
                raise SourceError(self._text("error.empty_source"))
        except asyncio.CancelledError:
            raise
        except SourceError as exc:
            if generation == self._load_generation:
                self._handle_load_failure(str(exc))
        except Exception as exc:  # noqa: BLE001 - unexpected loader failures must stay in the UI
            if generation == self._load_generation:
                self._handle_load_failure(self._text("error.generic", error=exc))
        else:
            if generation == self._load_generation:
                self._handle_load_success(document, mode, source, persist_source)

    def _handle_load_success(
        self,
        document: TextDocument,
        mode: str,
        source: str | None,
        persist_source: bool,
    ) -> None:
        self._is_loading = False
        self._load_error = None
        self._document = document
        if persist_source:
            if mode == "wikipedia":
                self.config.source_mode = "wikipedia"
                self._saved_config.source_mode = "wikipedia"
            elif mode == "url" and source is not None:
                self.config.source_mode = "url"
                self.config.custom_url = source
                self._saved_config.source_mode = "url"
                self._saved_config.custom_url = source
            elif mode == "file" and source is not None:
                self.config.source_mode = "file"
                self.config.custom_file = source
                self._saved_config.source_mode = "file"
                self._saved_config.custom_file = source
            self._persist_saved_config()
        self._pool_text = normalize_text(document.text)
        self._target_offset = 0
        self._reset_session_at_progress()
        self._refresh_all()
        self._workspace.focus()

    def _handle_load_failure(self, message: str) -> None:
        self._is_loading = False
        self._load_error = message
        self._refresh_all()
        if self.phase is Phase.ERROR:
            if self._last_attempt_mode == "url":
                self._url_input.focus()
            elif self._last_attempt_mode == "file":
                self._file_input.focus()
            else:
                self._retry_button.focus()
        elif self.phase is Phase.READY:
            if self._last_attempt_mode == "url":
                self._url_input.focus()
            elif self._last_attempt_mode == "file":
                self._file_input.focus()
            else:
                self._focus_workspace()

    def _set_load_error(
        self,
        message: str,
        *,
        mode: str,
        url: str | None = None,
        file_path: str | None = None,
        persist_source: bool,
        focus: bool = True,
    ) -> None:
        self._load_error = message
        self._last_attempt_mode = mode
        self._last_attempt_url = url
        self._last_attempt_file = file_path
        self._last_persist_source = persist_source
        self._refresh_all()
        if focus and self._widgets_ready:
            if mode == "file":
                self._file_input.focus()
            elif mode == "url":
                self._url_input.focus()
            else:
                self._retry_button.focus()

    def _load_url_from_input(self, *, persist_source: bool) -> None:
        if self._is_loading or self.phase not in {Phase.READY, Phase.ERROR}:
            return
        raw_value = self._url_input.value
        try:
            url = validate_url(raw_value, ui_language=self._ui_language)
        except SourceError as exc:
            self._set_load_error(
                str(exc),
                mode="url",
                url=raw_value.strip(),
                persist_source=persist_source,
            )
            return
        self._start_load("url", url, persist_source=persist_source)

    def _normalized_file_input(self) -> str:
        raw_value = self._file_input.value
        try:
            return validate_file_path(raw_value, ui_language=self._ui_language)
        except SourceError:
            return raw_value.strip()

    def _load_file_from_input(self, *, persist_source: bool) -> None:
        if self._is_loading or self.phase not in {Phase.READY, Phase.ERROR}:
            return
        raw_value = self._file_input.value
        try:
            file_path = validate_local_file(raw_value, ui_language=self._ui_language)
        except SourceError as exc:
            self._set_load_error(
                str(exc),
                mode="file",
                file_path=self._normalized_file_input(),
                persist_source=persist_source,
            )
            return
        self._start_load("file", file_path, persist_source=persist_source)

    def _load_wikipedia_from_button(self) -> None:
        if self._is_loading or self.phase not in {Phase.READY, Phase.ERROR}:
            return
        self._start_load("wikipedia", None, persist_source=True)

    def _retry_last_attempt(self) -> None:
        if self._is_loading:
            return
        if self._last_attempt_mode == "url":
            current_value = self._url_input.value.strip()
            edited = current_value != (self._last_attempt_url or "")
            persist = True if edited else self._last_persist_source
            self._load_url_from_input(persist_source=persist)
        elif self._last_attempt_mode == "file":
            current_value = self._normalized_file_input()
            edited = current_value != (self._last_attempt_file or "")
            persist = True if edited else self._last_persist_source
            self._load_file_from_input(persist_source=persist)
        else:
            self._start_load(
                "wikipedia",
                None,
                persist_source=self._last_persist_source,
            )

    def _reload_current_source(self) -> None:
        if self._is_loading:
            return
        if self.config.source_mode == "url":
            try:
                url = validate_url(
                    self.config.custom_url,
                    ui_language=self._ui_language,
                )
            except SourceError as exc:
                self._set_load_error(
                    str(exc),
                    mode="url",
                    url=self.config.custom_url,
                    persist_source=False,
                )
                return
            self._start_load("url", url, persist_source=False)
        elif self.config.source_mode == "file":
            try:
                file_path = validate_local_file(
                    self.config.custom_file,
                    ui_language=self._ui_language,
                )
            except SourceError as exc:
                self._set_load_error(
                    str(exc),
                    mode="file",
                    file_path=self.config.custom_file,
                    persist_source=False,
                )
                return
            self._start_load("file", file_path, persist_source=False)
        else:
            self._start_load("wikipedia", None, persist_source=False)

    # ------------------------------------------------------------------
    # Typing, timer, and results
    # ------------------------------------------------------------------

    def _focus_workspace(self) -> None:
        if self._session is not None and self.phase is Phase.READY and not self._is_loading:
            self._workspace.focus()

    def handle_typing_key(self, event: events.Key) -> bool:
        """Process a key event while the typing workspace has focus."""
        session = self._session
        if session is None or self._is_loading or session.state is TestState.FINISHED:
            return False

        if event.is_printable and event.character is not None:
            char = unicodedata.normalize("NFC", event.character)
            if len(char) != 1 or not char.isprintable():
                return False
            previous_phase = self.phase
            session.type_char(char)
            if previous_phase is Phase.RUNNING and self.phase is Phase.RUNNING:
                self._refresh_typing()
            else:
                self._refresh_all()
            if session.state is TestState.FINISHED:
                self._finish_test()
            return True

        if event.key == "backspace":
            if session.state is TestState.RUNNING:
                previous_phase = self.phase
                session.backspace()
                if previous_phase is Phase.RUNNING and self.phase is Phase.RUNNING:
                    self._refresh_typing()
                else:
                    self._refresh_all()
                if session.state is TestState.FINISHED:
                    self._finish_test()
            return True
        return False

    def _on_timer(self) -> None:
        session = self._session
        if not self._widgets_ready or session is None or session.state is not TestState.RUNNING:
            return
        if session.tick():
            self._finish_test()
        else:
            self._refresh_header()

    def _finish_test(self) -> None:
        session = self._session
        if session is None or session.state is not TestState.FINISHED or self._result_open:
            return
        self._result_open = True
        metrics = session.metrics()
        reason = session.finish_reason
        self._record_attempt(metrics, reason)
        self._refresh_all()
        self.push_screen(
            ResultScreen(metrics, reason, ui_language=self._ui_language),
            callback=self._on_result_closed,
        )

    def _record_attempt(self, metrics: Metrics, reason: FinishReason | None) -> None:
        attempt = AttemptRecord(
            completed_at=utc_timestamp(self._wall_clock()),
            source=self._source_label(),
            finish_reason=reason.value if reason is not None else "",
            duration_seconds=self.config.duration_seconds,
            elapsed_seconds=metrics.elapsed_seconds,
            net_cpm=metrics.net_cpm,
            gross_cpm=metrics.gross_cpm,
            accuracy=metrics.accuracy,
            typed_total=metrics.typed_total,
            correct_final=metrics.correct_final,
            typed_final=metrics.typed_final,
            target_length=metrics.target_length,
        )
        self._stats = append_attempt(self._stats, attempt)
        try:
            save_stats(
                self._stats,
                self._stats_path,
                ui_language=self._ui_language,
            )
        except StatsError as exc:
            self.notify(str(exc), severity="warning", timeout=6)

    def _on_result_closed(self, action: str | None) -> None:
        self._result_open = False
        if self._session is None:
            return
        self._advance_progress()
        self._reset_session_at_progress()
        self._refresh_all()
        if action == "new":
            self._reload_current_source()
        else:
            self._focus_workspace()

    def _adjust_duration(self, delta: int) -> None:
        if self._is_loading or self.phase not in {Phase.READY, Phase.ERROR}:
            return
        new_duration = self.config.duration_seconds + delta
        if new_duration < MIN_DURATION_SECONDS or new_duration > MAX_DURATION_SECONDS:
            return
        self.config.duration_seconds = new_duration
        self._saved_config.duration_seconds = new_duration
        self._persist_saved_config()
        if self._document is not None:
            self._target_text = self._select_target_at_progress()
            self._session = TypingSession(
                self._target_text,
                new_duration,
                clock=self._clock,
                ui_language=self._ui_language,
            )
        self._refresh_all()
        if self.phase is Phase.READY:
            self._focus_workspace()

    # ------------------------------------------------------------------
    # Bindings, actions, and events
    # ------------------------------------------------------------------

    def check_action(self, action: str, parameters: tuple[object, ...]) -> bool | None:
        phase = self.phase
        loading = self._is_loading
        if action == "finish_early":
            return phase is Phase.RUNNING
        if action == "cancel_load":
            return loading
        if action == "leave_url_input":
            return (
                phase is Phase.READY
                and not loading
                and self._session is not None
                and isinstance(self.focused, Input)
            )
        if action == "restart_test":
            return phase is Phase.RUNNING
        if action == "show_stats":
            return (
                not loading
                and phase is not Phase.RUNNING
                and not isinstance(self.screen, StatsScreen)
            )
        if action == "new_text":
            return phase is Phase.READY and not loading
        if action in {"duration_down", "duration_up"}:
            return (
                phase in {Phase.READY, Phase.ERROR}
                and not loading
                and not isinstance(self.focused, Input)
            )
        return True

    def action_quit(self) -> None:
        self.exit()

    def action_cancel_load(self) -> None:
        if not self._is_loading:
            return
        self._load_generation += 1
        self.workers.cancel_group(self, "load_text")
        self._is_loading = False
        self._load_error = self._text("error.load_cancelled") if self._session is None else None
        self._refresh_all()
        if self.phase is Phase.ERROR:
            if self._last_attempt_mode == "url":
                self._url_input.focus()
            elif self._last_attempt_mode == "file":
                self._file_input.focus()
            else:
                self._retry_button.focus()
        else:
            self._focus_workspace()

    def action_finish_early(self) -> None:
        session = self._session
        if session is None or session.state is not TestState.RUNNING or self._result_open:
            return
        session.finish()
        self._refresh_all()
        if session.state is TestState.FINISHED:
            self._finish_test()

    def action_leave_url_input(self) -> None:
        if self.phase is Phase.READY:
            self._focus_workspace()

    def action_restart_test(self) -> None:
        session = self._session
        if session is None or session.state is not TestState.RUNNING or self._is_loading:
            return
        self._session = TypingSession(
            self._target_text,
            self.config.duration_seconds,
            clock=self._clock,
            ui_language=self._ui_language,
        )
        self._refresh_all()
        self._focus_workspace()

    def action_show_stats(self) -> None:
        if self._is_loading or self.phase is Phase.RUNNING or isinstance(self.screen, StatsScreen):
            return
        self.push_screen(StatsScreen(self._stats, ui_language=self._ui_language))

    def action_new_text(self) -> None:
        if self.phase is Phase.READY and not self._is_loading:
            self._reload_current_source()

    def action_duration_down(self) -> None:
        if not isinstance(self.focused, Input):
            self._adjust_duration(-DURATION_STEP_SECONDS)

    def action_duration_up(self) -> None:
        if not isinstance(self.focused, Input):
            self._adjust_duration(DURATION_STEP_SECONDS)

    def on_button_pressed(self, event: Button.Pressed) -> None:
        button_id = event.button.id or ""
        if button_id == "time_down":
            self._adjust_duration(-DURATION_STEP_SECONDS)
        elif button_id == "time_up":
            self._adjust_duration(DURATION_STEP_SECONDS)
        elif button_id == "load_url":
            self._load_url_from_input(persist_source=True)
        elif button_id == "load_file":
            self._load_file_from_input(persist_source=True)
        elif button_id == "load_wiki":
            self._load_wikipedia_from_button()
        elif button_id == "retry_load":
            self._retry_last_attempt()
        else:
            return
        event.stop()

    def on_input_submitted(self, event: Input.Submitted) -> None:
        if event.input is self._url_input:
            self._load_url_from_input(persist_source=True)
            event.stop()
        elif event.input is self._file_input:
            self._load_file_from_input(persist_source=True)
            event.stop()


def main() -> None:  # pragma: no cover - convenience re-export for embedding
    from .cli import main as cli_main

    raise SystemExit(cli_main())


__all__ = ["DEFAULT_DURATION_SECONDS", "Phase", "TypspeedApp"]
