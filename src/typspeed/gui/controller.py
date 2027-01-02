"""UI-independent application flow for the Typspeed desktop GUI.

The controller mirrors the behaviour of the Textual application while staying
free of any Qt imports, so it can be unit-tested with fake loaders and clocks.
"""

from __future__ import annotations

import time
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path

from ..config import (
    AppConfig,
    ConfigError,
    default_config_path,
    load_config,
    sanitize_config,
    save_config,
)
from ..localization import (
    UiLanguage,
    normalize_ui_language,
    resolve_ui_language,
    translate,
)
from ..stats import (
    AttemptRecord,
    StatsError,
    append_attempt,
    load_stats,
    save_stats,
    stats_path_for_config,
    utc_timestamp,
)
from ..texts import (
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
    validate_language,
    validate_local_file,
    validate_url,
)
from ..typing import (
    DEFAULT_DURATION_SECONDS,
    MAX_DURATION_SECONDS,
    MIN_DURATION_SECONDS,
    Clock,
    FinishReason,
    Metrics,
    TestState,
    TypingSession,
    format_clock,
    validate_duration,
)

WallClock = Callable[[], datetime]
WikipediaLoader = Callable[[str, int], TextDocument]
UrlLoader = Callable[[str], TextDocument]
FileLoader = Callable[[str], TextDocument]


class Phase(Enum):
    """High-level phase of the application."""

    __test__ = False  # Prevent pytest from collecting this enum as a test class.

    LOADING = "loading"
    ERROR = "error"
    READY = "ready"
    RUNNING = "running"
    FINISHED = "finished"


@dataclass(frozen=True)
class HeaderInfo:
    """Localized values shown in the header bar for the current snapshot."""

    source: str
    time_label: str
    time_value: str
    net_cpm: str
    accuracy: str
    progress: str
    running: bool


@dataclass(frozen=True)
class LoadJob:
    """A blocking text load that the UI layer should run off the GUI thread."""

    generation: int
    mode: str
    source: str | None
    loader: Callable[[], TextDocument]


class ControllerListener:
    """Callbacks the GUI layer implements; every hook defaults to a no-op."""

    def on_state_changed(self) -> None:
        """A full visual refresh is needed."""

    def on_typing_changed(self) -> None:
        """The typed text or live metrics changed while a test is running."""

    def on_tick(self) -> None:
        """A timer tick elapsed without finishing the test."""

    def on_notify(self, message: str) -> None:
        """Show a non-blocking warning."""

    def on_focus(self, target: str) -> None:
        """Move keyboard focus to ``typing``, ``url``, ``file`` or ``retry``."""

    def on_result(self, metrics: Metrics, reason: FinishReason | None) -> None:
        """Present results for the finished test.

        The UI reports the user's choice back through
        :meth:`AppController.result_closed`.
        """


class AppController:
    """UI-independent application state, loading, typing, and persistence."""

    def __init__(
        self,
        *,
        config: AppConfig | None = None,
        saved_config: AppConfig | None = None,
        config_path: Path | None = None,
        stats_path: Path | None = None,
        clock: Clock = time.monotonic,
        wall_clock: WallClock | None = None,
        wikipedia_loader: WikipediaLoader | None = None,
        url_loader: UrlLoader | None = None,
        file_loader: FileLoader | None = None,
        listener: ControllerListener | None = None,
    ) -> None:
        self._config_path = config_path if config_path is not None else default_config_path()
        self._stats_path = (
            stats_path if stats_path is not None else stats_path_for_config(self._config_path)
        )
        self._clock: Clock = clock
        self._wall_clock: WallClock = (
            wall_clock if wall_clock is not None else (lambda: datetime.now(timezone.utc))
        )
        self._listener: ControllerListener = (
            listener if listener is not None else ControllerListener()
        )
        self._stats: tuple[AttemptRecord, ...] = load_stats(self._stats_path)

        initial = (
            sanitize_config(replace(config))
            if config is not None
            else load_config(self._config_path)
        )
        self.config: AppConfig = initial
        self._ui_language: UiLanguage = resolve_ui_language(initial.ui_language)
        self._saved_config: AppConfig = (
            sanitize_config(replace(saved_config)) if saved_config is not None else replace(initial)
        )
        self._wikipedia_loader: WikipediaLoader = (
            wikipedia_loader if wikipedia_loader is not None else self._default_wikipedia_loader
        )
        self._url_loader: UrlLoader = (
            url_loader if url_loader is not None else self._default_url_loader
        )
        self._file_loader: FileLoader = (
            file_loader if file_loader is not None else self._default_file_loader
        )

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

    # ------------------------------------------------------------------
    # Derived state
    # ------------------------------------------------------------------

    @property
    def config_path(self) -> Path:
        """Path of the TOML configuration file."""
        return self._config_path

    @property
    def saved_config(self) -> AppConfig:
        """Snapshot of the configuration currently persisted on disk."""
        return replace(self._saved_config)

    @property
    def stats_path(self) -> Path:
        """Path of the local statistics file."""
        return self._stats_path

    @property
    def stats(self) -> tuple[AttemptRecord, ...]:
        """Stored completed tests, oldest first."""
        return self._stats

    @property
    def session(self) -> TypingSession | None:
        """Current typing session, if a text has been loaded."""
        return self._session

    @property
    def document(self) -> TextDocument | None:
        """Currently loaded text document."""
        return self._document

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
    def ui_language(self) -> UiLanguage:
        """Resolved interface language for this run."""
        return self._ui_language

    @property
    def is_loading(self) -> bool:
        """Whether a text load is currently in progress."""
        return self._is_loading

    @property
    def load_error(self) -> str | None:
        """Message of the last failed load, if any."""
        return self._load_error

    @property
    def last_attempt_mode(self) -> str:
        """Source mode of the latest load attempt (used to place focus)."""
        return self._last_attempt_mode

    @property
    def result_open(self) -> bool:
        """Whether the result dialog is currently being presented."""
        return self._result_open

    def _text(self, key: str, /, **values: object) -> str:
        return translate(self._ui_language, key, **values)

    def source_label(self) -> str:
        """Human-readable label of the loaded source for the header."""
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

    def header_info(self) -> HeaderInfo:
        """Return localized header values for the current snapshot."""
        time_label = self._text("common.time")
        if self._session is None:
            source = (
                self._text("loading.text")
                if self._is_loading
                else self._text("error.source_not_loaded")
            )
            return HeaderInfo(
                source=source,
                time_label=time_label,
                time_value=format_clock(self.config.duration_seconds),
                net_cpm="—",
                accuracy="—",
                progress="—",
                running=False,
            )
        if self._session.state is TestState.READY:
            return HeaderInfo(
                source=self.source_label(),
                time_label=time_label,
                time_value=format_clock(self.config.duration_seconds),
                net_cpm="—",
                accuracy="—",
                progress="—",
                running=False,
            )
        snapshot = self._session.metrics()
        progress = max(0, min(100, int(round(snapshot.progress * 100))))
        return HeaderInfo(
            source=self.source_label(),
            time_label=self._text("common.remaining"),
            time_value=format_clock(self._session.remaining_seconds()),
            net_cpm=str(int(round(snapshot.net_cpm))),
            accuracy=f"{snapshot.accuracy:.1f}%",
            progress=f"{progress}%",
            running=self._session.state is TestState.RUNNING,
        )

    def hint_text(self, *, wide: bool = True) -> str:
        """Contextual hint shown in the controls row."""
        if self._session is None:
            if self._is_loading:
                return self._text("loading.text")
            if self._last_attempt_mode == "url":
                key = "hint.fix_url" if wide else "hint.fix_url_compact"
            elif self._last_attempt_mode == "file":
                key = "hint.fix_path" if wide else "hint.fix_path_compact"
            else:
                key = "hint.retry" if wide else "hint.retry_compact"
            return self._text(key)
        if self._is_loading:
            return self._text("loading.text")
        return self._text("hint.ready" if wide else "hint.ready_compact")

    # ------------------------------------------------------------------
    # Background loading
    # ------------------------------------------------------------------

    def _default_wikipedia_loader(self, language: str, needed_chars: int) -> TextDocument:
        return fetch_wikipedia_text(
            language=language,
            needed_chars=needed_chars,
            ui_language=self._ui_language,
        )

    def _default_url_loader(self, url: str) -> TextDocument:
        return fetch_url_text(url, ui_language=self._ui_language)

    def _default_file_loader(self, path: str) -> TextDocument:
        return fetch_file_text(path, ui_language=self._ui_language)

    def initialize(self) -> LoadJob | None:
        """Start loading the configured source (stored settings are kept)."""
        if self.config.source_mode == "url":
            try:
                url = validate_url(self.config.custom_url, ui_language=self._ui_language)
            except SourceError as exc:
                self._set_load_error(
                    str(exc),
                    mode="url",
                    url=self.config.custom_url,
                    persist_source=False,
                    focus=False,
                )
                return None
            return self._start_load("url", url, persist_source=False)
        if self.config.source_mode == "file":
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
                    focus=False,
                )
                return None
            return self._start_load("file", file_path, persist_source=False)
        return self._start_load("wikipedia", None, persist_source=False)

    def load_url_input(self, raw_value: str, *, persist_source: bool) -> LoadJob | None:
        """Validate the URL field and start loading it."""
        if self._is_loading or self.phase not in {Phase.READY, Phase.ERROR}:
            return None
        try:
            url = validate_url(raw_value, ui_language=self._ui_language)
        except SourceError as exc:
            self._set_load_error(
                str(exc),
                mode="url",
                url=raw_value.strip(),
                persist_source=persist_source,
            )
            return None
        return self._start_load("url", url, persist_source=persist_source)

    def _normalized_file_input(self, raw_value: str) -> str:
        try:
            return validate_file_path(raw_value, ui_language=self._ui_language)
        except SourceError:
            return raw_value.strip()

    def load_file_input(self, raw_value: str, *, persist_source: bool) -> LoadJob | None:
        """Validate the local file field and start loading it."""
        if self._is_loading or self.phase not in {Phase.READY, Phase.ERROR}:
            return None
        try:
            file_path = validate_local_file(raw_value, ui_language=self._ui_language)
        except SourceError as exc:
            self._set_load_error(
                str(exc),
                mode="file",
                file_path=self._normalized_file_input(raw_value),
                persist_source=persist_source,
            )
            return None
        return self._start_load("file", file_path, persist_source=persist_source)

    def load_wikipedia(self) -> LoadJob | None:
        """Switch back to a random Wikipedia article and remember the source."""
        if self._is_loading or self.phase not in {Phase.READY, Phase.ERROR}:
            return None
        return self._start_load("wikipedia", None, persist_source=True)

    def retry(self, *, url_value: str = "", file_value: str = "") -> LoadJob | None:
        """Retry the last attempted source using the current field values."""
        if self._is_loading:
            return None
        if self._last_attempt_mode == "url":
            current_value = url_value.strip()
            edited = current_value != (self._last_attempt_url or "")
            persist = True if edited else self._last_persist_source
            return self.load_url_input(url_value, persist_source=persist)
        if self._last_attempt_mode == "file":
            current_value = self._normalized_file_input(file_value)
            edited = current_value != (self._last_attempt_file or "")
            persist = True if edited else self._last_persist_source
            return self.load_file_input(file_value, persist_source=persist)
        return self._start_load(
            "wikipedia",
            None,
            persist_source=self._last_persist_source,
        )

    def reload_current(self) -> LoadJob | None:
        """Reload the current source from scratch without changing saved config."""
        if self._is_loading:
            return None
        if self.config.source_mode == "url":
            try:
                url = validate_url(self.config.custom_url, ui_language=self._ui_language)
            except SourceError as exc:
                self._set_load_error(
                    str(exc),
                    mode="url",
                    url=self.config.custom_url,
                    persist_source=False,
                )
                return None
            return self._start_load("url", url, persist_source=False)
        if self.config.source_mode == "file":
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
                return None
            return self._start_load("file", file_path, persist_source=False)
        return self._start_load("wikipedia", None, persist_source=False)

    def new_text(self) -> LoadJob | None:
        """Handle ``F5`` in the ready state."""
        if self.phase is not Phase.READY or self._is_loading:
            return None
        return self.reload_current()

    def cancel_load(self) -> None:
        """Cancel the active load; a still-running worker result is ignored."""
        if not self._is_loading:
            return
        self._load_generation += 1
        self._is_loading = False
        self._load_error = self._text("error.load_cancelled") if self._session is None else None
        self._refresh_all()
        if self.phase is Phase.ERROR:
            self._focus_for_attempt()
        else:
            self._listener.on_focus("typing")

    def _start_load(self, mode: str, source: str | None, *, persist_source: bool) -> LoadJob:
        self._is_loading = True
        self._load_error = None
        self._load_generation += 1
        generation = self._load_generation
        self._last_attempt_mode = mode
        self._last_attempt_url = source if mode == "url" else None
        self._last_attempt_file = source if mode == "file" else None
        self._last_persist_source = persist_source
        self._refresh_all()
        return LoadJob(
            generation=generation,
            mode=mode,
            source=source,
            loader=self._make_loader(mode, source),
        )

    def _make_loader(self, mode: str, source: str | None) -> Callable[[], TextDocument]:
        if mode == "wikipedia":
            needed_chars = min(
                MAX_TARGET_CHARS,
                required_chars(self.config.duration_seconds, ui_language=self._ui_language)
                + required_chars(
                    DEFAULT_DURATION_SECONDS,
                    ui_language=self._ui_language,
                ),
            )
            language = self.config.language
            loader = self._wikipedia_loader
            return lambda: loader(language, needed_chars)
        if mode == "url":
            url_loader = self._url_loader

            def load_url() -> TextDocument:
                if source is None:
                    raise SourceError(self._text("error.url_required"))
                return url_loader(source)

            return load_url
        if mode == "file":
            file_loader = self._file_loader

            def load_file() -> TextDocument:
                if source is None:
                    raise SourceError(self._text("error.file_required"))
                return file_loader(source)

            return load_file

        def load_unknown() -> TextDocument:
            raise SourceError(self._text("error.unknown_source"))

        return load_unknown

    def complete_load(
        self,
        generation: int,
        *,
        document: TextDocument | None = None,
        error: BaseException | str | None = None,
    ) -> bool:
        """Deliver a worker result. Stale generations are silently ignored."""
        if generation != self._load_generation:
            return False
        if error is not None:
            if isinstance(error, SourceError):
                message = str(error)
            elif isinstance(error, BaseException):
                message = self._text("error.generic", error=error)
            else:
                message = str(error)
            self._handle_load_failure(message)
            return False
        if document is None:
            self._handle_load_failure(self._text("error.empty_source"))
            return False
        try:
            target = select_target(
                document.text,
                self.config.duration_seconds,
                ui_language=self._ui_language,
            )
            if not target:
                raise SourceError(self._text("error.empty_source"))
        except SourceError as exc:
            self._handle_load_failure(str(exc))
            return False
        except Exception as exc:  # noqa: BLE001 - unexpected parser failures stay in the UI
            self._handle_load_failure(self._text("error.generic", error=exc))
            return False
        mode = self._last_attempt_mode
        if mode == "url":
            source: str | None = self._last_attempt_url
        elif mode == "file":
            source = self._last_attempt_file
        else:
            source = None
        self._handle_load_success(document, mode, source, self._last_persist_source)
        return True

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
        self._listener.on_focus("typing")

    def _handle_load_failure(self, message: str) -> None:
        self._is_loading = False
        self._load_error = message
        self._refresh_all()
        if self.phase is Phase.ERROR:
            self._focus_for_attempt()
        elif self.phase is Phase.READY:
            if self._last_attempt_mode in {"url", "file"}:
                self._listener.on_focus(self._last_attempt_mode)
            else:
                self._listener.on_focus("typing")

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
        if focus:
            self._focus_for_attempt()

    def _focus_for_attempt(self) -> None:
        if self._last_attempt_mode in {"url", "file"}:
            self._listener.on_focus(self._last_attempt_mode)
        else:
            self._listener.on_focus("retry")

    # ------------------------------------------------------------------
    # Typing, timer, and results
    # ------------------------------------------------------------------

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

    def type_char(self, char: str) -> bool:
        """Type one character. Returns True only if the input was accepted."""
        session = self._session
        if session is None or self._is_loading or session.state is TestState.FINISHED:
            return False
        normalized = unicodedata.normalize("NFC", char)
        if len(normalized) != 1 or not normalized.isprintable():
            return False
        previous_phase = self.phase
        session.type_char(normalized)
        if previous_phase is Phase.RUNNING and self.phase is Phase.RUNNING:
            self._listener.on_typing_changed()
        else:
            self._refresh_all()
        if session.state is TestState.FINISHED:
            self._finish_test()
        return True

    def backspace(self) -> bool:
        """Delete the last typed character while the test is running."""
        session = self._session
        if session is None or self._is_loading or session.state is not TestState.RUNNING:
            return False
        previous_phase = self.phase
        changed = session.backspace()
        if previous_phase is Phase.RUNNING and self.phase is Phase.RUNNING:
            self._listener.on_typing_changed()
        else:
            self._refresh_all()
        if session.state is TestState.FINISHED:
            self._finish_test()
        return changed

    def tick(self) -> bool:
        """Advance the timer. Returns True if this tick finished the test."""
        session = self._session
        if session is None or session.state is not TestState.RUNNING:
            return False
        if session.tick():
            self._finish_test()
            return True
        self._listener.on_tick()
        return False

    def finish(self) -> bool:
        """Finish a running test early (``Esc``)."""
        session = self._session
        if session is None or session.state is not TestState.RUNNING or self._result_open:
            return False
        session.finish()
        self._refresh_all()
        if session.state is TestState.FINISHED:
            self._finish_test()
        return True

    def restart(self) -> bool:
        """Restart the current passage from its beginning (``Ctrl+R``)."""
        session = self._session
        if session is None or session.state is not TestState.RUNNING or self._is_loading:
            return False
        self._session = TypingSession(
            self._target_text,
            self.config.duration_seconds,
            clock=self._clock,
            ui_language=self._ui_language,
        )
        self._refresh_all()
        self._listener.on_focus("typing")
        return True

    def adjust_duration(self, delta: int) -> bool:
        """Change the test duration by ``delta`` seconds (bounded and stepped)."""
        if self._is_loading or self.phase not in {Phase.READY, Phase.ERROR} or delta == 0:
            return False
        new_duration = self.config.duration_seconds + delta
        if new_duration < MIN_DURATION_SECONDS or new_duration > MAX_DURATION_SECONDS:
            return False
        try:
            validate_duration(new_duration, ui_language=self._ui_language)
        except ValueError:
            return False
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
            self._listener.on_focus("typing")
        return True

    def _finish_test(self) -> None:
        session = self._session
        if session is None or session.state is not TestState.FINISHED or self._result_open:
            return
        self._result_open = True
        metrics = session.metrics()
        reason = session.finish_reason
        self._record_attempt(metrics, reason)
        self._refresh_all()
        self._listener.on_result(metrics, reason)

    def _record_attempt(self, metrics: Metrics, reason: FinishReason | None) -> None:
        attempt = AttemptRecord(
            completed_at=utc_timestamp(self._wall_clock()),
            source=self.source_label(),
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
            self._listener.on_notify(str(exc))

    def result_closed(self, action: str | None) -> LoadJob | None:
        """Handle the user's choice in the result dialog.

        ``"new"`` reloads the current source; every other action continues the
        same text from the position where the test ended.
        """
        self._result_open = False
        if self._session is None:
            return None
        self._advance_progress()
        self._reset_session_at_progress()
        self._refresh_all()
        if action == "new":
            return self.reload_current()
        self._listener.on_focus("typing")
        return None

    # ------------------------------------------------------------------
    # Settings and persistence
    # ------------------------------------------------------------------

    def preview_ui_language(self, ui_language_setting: object) -> None:
        """Switch the interface language for live preview without saving.

        The settings dialog calls this while the user changes the language
        selector; cancelling the dialog restores the saved setting through
        another call to this method.
        """
        normalized_ui = normalize_ui_language(ui_language_setting)
        self.config.ui_language = normalized_ui
        self._ui_language = resolve_ui_language(normalized_ui)
        self._refresh_all()

    def apply_settings(self, ui_language_setting: object, wikipedia_language: str) -> None:
        """Validate and apply the settings dialog values, then persist them.

        Raises ``ValueError`` with a localized message for an invalid Wikipedia
        language code; nothing is changed in that case.
        """
        normalized_language = validate_language(
            wikipedia_language,
            ui_language=self._ui_language,
        )
        normalized_ui = normalize_ui_language(ui_language_setting)
        self.config.ui_language = normalized_ui
        self._saved_config.ui_language = normalized_ui
        self.config.language = normalized_language
        self._saved_config.language = normalized_language
        self._ui_language = resolve_ui_language(normalized_ui)
        self._persist_saved_config()
        self._refresh_all()

    def _persist_saved_config(self) -> None:
        try:
            save_config(self._saved_config, self._config_path)
        except ConfigError as exc:
            self._listener.on_notify(str(exc))

    def _refresh_all(self) -> None:
        self._listener.on_state_changed()


__all__ = [
    "AppController",
    "ControllerListener",
    "HeaderInfo",
    "LoadJob",
    "Phase",
]
