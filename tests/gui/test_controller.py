"""Tests for the UI-independent GUI controller."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import pytest

from typspeed.config import AppConfig, load_config
from typspeed.gui import controller as controller_module
from typspeed.gui.controller import AppController, ControllerListener, Phase
from typspeed.localization import translate
from typspeed.stats import AttemptRecord, StatsError, load_stats, save_stats, utc_timestamp
from typspeed.texts import (
    MAX_TARGET_CHARS,
    SourceError,
    TextDocument,
    normalize_text,
    required_chars,
    select_target_from_normalized,
)
from typspeed.typing import FinishReason, TestState, format_clock

LONG_TEXT = "alpha beta gamma delta epsilon zeta eta theta iota kappa " * 80
SHORT_TEXT = "alpha beta gamma delta epsilon zeta eta theta iota kappa"
FIXED_WALL_TIME = datetime(2026, 1, 2, 10, 30, tzinfo=timezone.utc)


class RecordingListener(ControllerListener):
    """Collects every controller callback for assertions."""

    def __init__(self) -> None:
        self.state_changes = 0
        self.typing_changes = 0
        self.ticks = 0
        self.notices: list[str] = []
        self.focus: list[str] = []
        self.results: list[tuple[object, object]] = []

    def on_state_changed(self) -> None:
        self.state_changes += 1

    def on_typing_changed(self) -> None:
        self.typing_changes += 1

    def on_tick(self) -> None:
        self.ticks += 1

    def on_notify(self, message: str) -> None:
        self.notices.append(message)

    def on_focus(self, target: str) -> None:
        self.focus.append(target)

    def on_result(self, metrics: object, reason: object) -> None:
        self.results.append((metrics, reason))


def make_controller(
    tmp_path: Path,
    *,
    config: AppConfig | None = None,
    saved_config: AppConfig | None = None,
    wikipedia_loader: object = None,
    url_loader: object = None,
    file_loader: object = None,
    clock: object = None,
    listener: RecordingListener | None = None,
) -> tuple[AppController, RecordingListener]:
    listener = listener if listener is not None else RecordingListener()
    kwargs: dict[str, object] = {}
    if wikipedia_loader is not None:
        kwargs["wikipedia_loader"] = wikipedia_loader
    if url_loader is not None:
        kwargs["url_loader"] = url_loader
    if file_loader is not None:
        kwargs["file_loader"] = file_loader
    if clock is not None:
        kwargs["clock"] = clock
    controller = AppController(
        config=config if config is not None else AppConfig(ui_language="ru"),
        saved_config=saved_config,
        config_path=tmp_path / "config.toml",
        wall_clock=lambda: FIXED_WALL_TIME,
        listener=listener,
        **kwargs,  # type: ignore[arg-type]
    )
    return controller, listener


def load_ready(
    controller: AppController,
    *,
    text: str = LONG_TEXT,
    title: str = "Article",
) -> TextDocument:
    job = controller.initialize()
    assert job is not None
    document = TextDocument(text=text, title=title)
    assert controller.complete_load(job.generation, document=document) is True
    return document


def test_initialize_requests_duration_aware_wikipedia_text(tmp_path: Path) -> None:
    calls: list[tuple[str, int]] = []

    def wikipedia_loader(language: str, needed_chars: int) -> TextDocument:
        calls.append((language, needed_chars))
        return TextDocument(text=LONG_TEXT, title="Article")

    controller, listener = make_controller(
        tmp_path,
        config=AppConfig(duration_seconds=120, language="ru", ui_language="en"),
        wikipedia_loader=wikipedia_loader,
    )
    assert controller.phase is Phase.ERROR
    assert controller.header_info().source == translate("en", "error.source_not_loaded")

    job = controller.initialize()
    assert job is not None
    assert job.mode == "wikipedia"
    assert controller.phase is Phase.LOADING
    assert controller.is_loading is True
    expected_needed = min(
        MAX_TARGET_CHARS,
        required_chars(120, ui_language="en") + required_chars(60, ui_language="en"),
    )
    assert calls == []  # loaders run on the worker thread, not during planning
    document = job.loader()
    assert calls == [("ru", expected_needed)]
    assert controller.header_info().source == translate("en", "loading.text")
    assert controller.hint_text() == translate("en", "loading.text")

    before_changes = listener.state_changes
    assert controller.complete_load(job.generation, document=document) is True

    assert controller.phase is Phase.READY
    assert controller.is_loading is False
    assert controller.load_error is None
    assert controller.document is document
    assert controller.session is not None
    assert controller.session.state is TestState.READY
    assert controller.session.target == select_target_from_normalized(
        normalize_text(LONG_TEXT),
        120,
        ui_language="en",
    )
    assert listener.focus[-1] == "typing"
    assert listener.state_changes > before_changes

    info = controller.header_info()
    assert info.source == translate("en", "source.wikipedia", code="RU", title="Article")
    assert info.time_label == translate("en", "common.time")
    assert info.time_value == format_clock(120)
    assert info.net_cpm == "—"
    assert info.accuracy == "—"
    assert info.progress == "—"
    assert info.running is False
    assert controller.hint_text() == translate("en", "hint.ready")


def test_initial_failures_and_invalid_inputs(tmp_path: Path) -> None:
    controller, listener = make_controller(
        tmp_path,
        config=AppConfig(ui_language="en"),
        wikipedia_loader=lambda language, needed: TextDocument(text=LONG_TEXT, title="A"),
    )
    job = controller.initialize()
    assert job is not None

    source_exc = SourceError("Service unavailable")
    assert controller.complete_load(job.generation, error=source_exc) is False
    assert controller.phase is Phase.ERROR
    assert controller.load_error == "Service unavailable"
    assert controller.session is None
    assert listener.focus[-1] == "retry"

    job = controller.initialize()
    assert job is not None
    generic_exc = RuntimeError("boom")
    assert controller.complete_load(job.generation, error=generic_exc) is False
    assert controller.phase is Phase.ERROR
    assert controller.load_error == translate("en", "error.generic", error=generic_exc)

    job = controller.initialize()
    assert job is not None
    assert controller.complete_load(job.generation, document=None) is False
    assert controller.load_error == translate("en", "error.empty_source")

    job = controller.initialize()
    assert job is not None
    empty_doc = TextDocument(text="   ", title="Empty")
    assert controller.complete_load(job.generation, document=empty_doc) is False
    assert controller.load_error == translate("en", "error.empty_source")

    # Invalid URL input fails immediately and focuses the URL field.
    assert controller.load_url_input("not a url", persist_source=True) is None
    assert controller.last_attempt_mode == "url"
    assert controller.load_error
    assert listener.focus[-1] == "url"


def test_initialize_with_missing_configured_file_does_not_focus(tmp_path: Path) -> None:
    missing = tmp_path / "missing.txt"
    controller, listener = make_controller(
        tmp_path,
        config=AppConfig(source_mode="file", custom_file=str(missing), ui_language="en"),
    )
    assert controller.initialize() is None
    assert controller.is_loading is False
    assert controller.phase is Phase.ERROR
    assert controller.load_error
    assert str(missing) in controller.load_error
    assert listener.focus == []
    assert controller.header_info().source == translate("en", "error.source_not_loaded")


def test_reload_failure_preserves_text_and_retry_recovers(tmp_path: Path) -> None:
    state = {"fail": False, "title": "First"}

    def wikipedia_loader(language: str, needed_chars: int) -> TextDocument:
        if state["fail"]:
            raise SourceError("temporary failure")
        return TextDocument(text=LONG_TEXT, title=str(state["title"]))

    controller, listener = make_controller(tmp_path, wikipedia_loader=wikipedia_loader)
    document = load_ready(controller, title="First")
    old_session = controller.session
    old_target = old_session.target

    state["fail"] = True
    job = controller.reload_current()
    assert job is not None
    assert controller.is_loading is True
    assert controller.complete_load(job.generation, error=SourceError("temporary failure")) is False

    assert controller.phase is Phase.READY
    assert controller.load_error == "temporary failure"
    assert controller.document is document
    assert controller.session is old_session
    assert controller.session.target == old_target
    assert listener.focus[-1] == "typing"
    assert controller.hint_text() == translate("ru", "hint.ready")

    state["fail"] = False
    state["title"] = "Second"
    retry_job = controller.retry()
    assert retry_job is not None
    assert retry_job.mode == "wikipedia"
    assert controller.complete_load(retry_job.generation, document=retry_job.loader()) is True
    assert controller.load_error is None
    assert controller.document is not None
    assert controller.document.title == "Second"
    assert controller.session is not old_session
    assert controller.session.typed == ""
    assert load_config(tmp_path / "config.toml").source_mode == "wikipedia"


def test_url_file_and_wikipedia_sources_persist(tmp_path: Path) -> None:
    url_calls: list[str] = []
    file_calls: list[str] = []
    sample = tmp_path / "sample.txt"
    sample.write_text("Sample text for typing practice. " * 40, encoding="utf-8")

    def url_loader(url: str) -> TextDocument:
        url_calls.append(url)
        return TextDocument(text=LONG_TEXT, title="Page")

    def file_loader(path: str) -> TextDocument:
        file_calls.append(path)
        return TextDocument(text=LONG_TEXT, title="Doc")

    controller, listener = make_controller(tmp_path, url_loader=url_loader, file_loader=file_loader)

    url_job = controller.load_url_input("  https://example.com/article  ", persist_source=True)
    assert url_job is not None
    assert url_job.mode == "url"
    assert controller.load_url_input("https://example.com/other", persist_source=True) is None
    assert controller.complete_load(url_job.generation, document=url_job.loader()) is True
    assert url_calls == ["https://example.com/article"]
    assert controller.config.source_mode == "url"
    assert controller.config.custom_url == "https://example.com/article"
    assert controller.source_label() == translate("ru", "source.url", title="Page")
    saved = load_config(tmp_path / "config.toml")
    assert (saved.source_mode, saved.custom_url) == ("url", "https://example.com/article")

    # Invalid URL keeps the old document visible and focuses the URL field.
    old_session = controller.session
    assert controller.load_url_input("ftp://example.com/article", persist_source=True) is None
    assert controller.phase is Phase.READY
    assert controller.load_error
    assert controller.session is old_session
    assert listener.focus[-1] == "url"
    assert controller.hint_text() == translate("ru", "hint.ready")

    # Invalid file path keeps the old document and focuses the file field.
    missing = tmp_path / "missing.txt"
    assert controller.load_file_input(str(missing), persist_source=True) is None
    assert controller.load_error
    assert listener.focus[-1] == "file"
    assert controller.session is old_session

    file_job = controller.load_file_input(f" {sample} ", persist_source=True)
    assert file_job is not None
    assert controller.complete_load(file_job.generation, document=file_job.loader()) is True
    assert file_calls == [str(sample)]
    assert controller.config.source_mode == "file"
    assert controller.config.custom_file == str(sample)
    assert controller.source_label() == translate("ru", "source.file", title="Doc")
    saved = load_config(tmp_path / "config.toml")
    assert (saved.source_mode, saved.custom_file) == ("file", str(sample))

    wikipedia_job = controller.load_wikipedia()
    assert wikipedia_job is not None
    assert (
        controller.complete_load(
            wikipedia_job.generation,
            document=TextDocument(text=LONG_TEXT, title="Wiki"),
        )
        is True
    )
    assert controller.config.source_mode == "wikipedia"
    assert load_config(tmp_path / "config.toml").source_mode == "wikipedia"
    assert controller.document is not None
    assert controller.document.title == "Wiki"


def test_retry_uses_edited_url_values_and_persists_them(tmp_path: Path) -> None:
    calls: list[str] = []
    failing = {"value": True}

    def url_loader(url: str) -> TextDocument:
        calls.append(url)
        if failing["value"]:
            raise SourceError("offline")
        return TextDocument(text=LONG_TEXT, title="Page")

    controller, listener = make_controller(tmp_path, url_loader=url_loader)
    load_ready(controller, title="Initial")

    job = controller.load_url_input("https://example.com/first", persist_source=False)
    assert job is not None
    assert controller.complete_load(job.generation, error=SourceError("offline")) is False
    assert controller.load_error == "offline"
    assert controller.last_attempt_mode == "url"
    assert listener.focus[-1] == "url"

    # Retrying the unchanged URL keeps the original "do not persist" flag.
    failing["value"] = False
    retry_job = controller.retry(url_value="https://example.com/first")
    assert retry_job is not None
    assert controller.complete_load(retry_job.generation, document=retry_job.loader()) is True
    assert calls == ["https://example.com/first"]
    assert controller.config.source_mode == "wikipedia"
    assert load_config(tmp_path / "config.toml").source_mode == "wikipedia"

    # Editing the URL in the field turns the retry into a persisted source.
    failing["value"] = True
    job = controller.load_url_input("https://example.com/first", persist_source=False)
    assert job is not None
    assert controller.complete_load(job.generation, error=SourceError("offline")) is False
    failing["value"] = False
    retry_job = controller.retry(url_value=" https://example.com/edited ")
    assert retry_job is not None
    assert controller.complete_load(retry_job.generation, document=retry_job.loader()) is True
    assert calls == ["https://example.com/first", "https://example.com/edited"]
    assert controller.config.source_mode == "url"
    assert controller.config.custom_url == "https://example.com/edited"
    saved = load_config(tmp_path / "config.toml")
    assert (saved.source_mode, saved.custom_url) == ("url", "https://example.com/edited")


def test_typing_timer_backspace_restart_and_early_finish(
    tmp_path: Path,
    fake_clock: object,
) -> None:
    clock = fake_clock()  # type: ignore[operator]
    controller, listener = make_controller(
        tmp_path,
        config=AppConfig(duration_seconds=30, ui_language="ru"),
        wikipedia_loader=lambda language, needed: TextDocument(text=SHORT_TEXT, title="Short"),
        clock=clock,
    )
    load_ready(controller, text=SHORT_TEXT, title="Short")
    session = controller.session
    assert session is not None
    target = session.target
    assert target == normalize_text(SHORT_TEXT)

    clock.advance(5)
    assert controller.tick() is False
    assert session.state is TestState.READY

    assert controller.type_char(target[0]) is True
    assert session.state is TestState.RUNNING
    assert controller.phase is Phase.RUNNING
    info = controller.header_info()
    assert info.running is True
    assert info.time_label == translate("ru", "common.remaining")
    assert info.time_value == format_clock(30)
    assert info.progress == f"{round(100 / len(target))}%"

    wrong = "Z" if target[1] != "Z" else "Y"
    assert controller.type_char(wrong) is True
    assert session.typed == target[0] + wrong
    clock.advance(10)
    assert controller.tick() is False
    assert listener.ticks == 1
    assert controller.header_info().time_value == format_clock(20)

    assert controller.backspace() is True
    assert session.typed == target[0]
    assert controller.type_char("\n") is False
    assert controller.type_char("ab") is False

    # Restart resets the passage and waits for the first character again.
    assert controller.restart() is True
    assert controller.session is not None
    assert controller.session is not session
    assert controller.session.state is TestState.READY
    assert controller.session.typed == ""
    assert controller.session.target == target
    assert listener.focus[-1] == "typing"
    assert controller.backspace() is False

    assert controller.type_char(target[0]) is True
    assert controller.type_char(target[1]) is True
    assert controller.type_char(target[2]) is True
    assert controller.finish() is True
    assert controller.phase is Phase.FINISHED
    assert controller.result_open is True
    assert controller.finish() is False
    assert listener.results
    metrics, reason = listener.results[-1]
    assert reason is FinishReason.MANUAL
    assert metrics.typed_total == 3  # type: ignore[attr-defined]
    assert len(controller.stats) == 1
    attempt = controller.stats[0]
    assert attempt.finish_reason == FinishReason.MANUAL.value
    assert attempt.source == translate("ru", "source.wikipedia", code="EN", title="Short")
    assert attempt.duration_seconds == 30
    assert attempt.typed_total == 3
    assert controller.stats_path.exists()
    assert len(load_stats(controller.stats_path)) == 1

    assert controller.result_closed("continue") is None
    assert controller.result_open is False
    assert controller.phase is Phase.READY
    assert controller.session is not None
    assert controller.session.typed == ""
    assert controller.session.target == select_target_from_normalized(
        normalize_text(SHORT_TEXT),
        30,
        offset=3,
        ui_language="ru",
    )

    # Let the timer run out on the next attempt.
    assert controller.type_char(controller.session.target[0]) is True
    clock.advance(31)
    assert controller.tick() is True
    assert controller.phase is Phase.FINISHED
    assert listener.results[-1][1] is FinishReason.TIME
    assert len(controller.stats) == 2
    assert controller.result_closed("close") is None
    assert controller.phase is Phase.READY
    assert controller.session is not None
    assert controller.session.state is TestState.READY


def test_completing_the_text_finishes_and_new_action_reloads(
    tmp_path: Path,
    fake_clock: object,
) -> None:
    clock = fake_clock()  # type: ignore[operator]
    calls = {"count": 0}

    def wikipedia_loader(language: str, needed_chars: int) -> TextDocument:
        calls["count"] += 1
        return TextDocument(text="abc", title=f"Text {calls['count']}")

    controller, listener = make_controller(
        tmp_path,
        config=AppConfig(duration_seconds=30, ui_language="ru"),
        wikipedia_loader=wikipedia_loader,
        clock=clock,
    )
    job = controller.initialize()
    assert job is not None
    assert controller.complete_load(job.generation, document=job.loader()) is True
    session = controller.session
    assert session is not None
    assert session.target == "abc"
    assert controller.document is not None
    assert controller.document.title == "Text 1"

    for char in "abc":
        assert controller.type_char(char) is True
    assert controller.phase is Phase.FINISHED
    assert listener.results[-1][1] is FinishReason.TEXT_COMPLETE
    assert len(controller.stats) == 1

    job = controller.result_closed("new")
    assert job is not None
    assert job.mode == "wikipedia"
    assert controller.is_loading is True
    assert controller.complete_load(job.generation, document=job.loader()) is True
    assert controller.document is not None
    assert controller.document.title == "Text 2"
    assert controller.session is not None
    assert controller.session.target == "abc"


def test_adjust_duration_persists_bounds_and_blocks_while_busy(
    tmp_path: Path,
    fake_clock: object,
) -> None:
    clock = fake_clock()  # type: ignore[operator]
    controller, listener = make_controller(
        tmp_path,
        config=AppConfig(duration_seconds=600, ui_language="ru"),
        wikipedia_loader=lambda language, needed: TextDocument(text=LONG_TEXT, title="Long"),
        clock=clock,
    )

    # Loading blocks adjustments.
    job = controller.initialize()
    assert job is not None
    assert controller.adjust_duration(-30) is False
    assert controller.complete_load(job.generation, document=job.loader()) is True

    # Maximum boundary.
    assert controller.adjust_duration(30) is False
    assert controller.config.duration_seconds == 600
    assert controller.adjust_duration(-30) is True
    assert controller.config.duration_seconds == 570
    assert load_config(tmp_path / "config.toml").duration_seconds == 570
    assert controller.header_info().time_value == format_clock(570)

    # Setting the duration resets the session at the current position.
    assert controller.session is not None
    assert controller.type_char(controller.session.target[0]) is True
    assert controller.adjust_duration(30) is False  # running
    controller.restart()
    assert controller.adjust_duration(0) is False

    min_dir = tmp_path / "min"
    min_dir.mkdir()
    controller, _ = make_controller(
        min_dir,
        config=AppConfig(duration_seconds=30, ui_language="ru"),
        wikipedia_loader=lambda language, needed: TextDocument(text=LONG_TEXT, title="Long"),
    )
    load_ready(controller)
    assert controller.adjust_duration(-30) is False
    assert controller.config.duration_seconds == 30
    assert controller.adjust_duration(30) is True
    assert controller.config.duration_seconds == 60
    assert load_config(tmp_path / "min" / "config.toml").duration_seconds == 60
    assert listener.notices == []


def test_cancel_load_and_ignore_stale_results(tmp_path: Path) -> None:
    controller, listener = make_controller(
        tmp_path,
        wikipedia_loader=lambda language, needed: TextDocument(text=LONG_TEXT, title="One"),
        url_loader=lambda url: TextDocument(text=LONG_TEXT, title="Two"),
    )
    first_job = controller.initialize()
    assert first_job is not None
    assert controller.load_wikipedia() is None
    controller.cancel_load()
    assert controller.is_loading is False
    assert controller.phase is Phase.ERROR
    assert controller.load_error == translate("ru", "error.load_cancelled")
    assert listener.focus[-1] == "retry"
    assert (
        controller.complete_load(
            first_job.generation,
            document=TextDocument(text=LONG_TEXT, title="Stale"),
        )
        is False
    )
    assert controller.phase is Phase.ERROR
    assert controller.session is None

    # Cancel with an existing text keeps the old document and does not show an error.
    old_document = load_ready(controller, title="Old")
    old_session = controller.session
    controller.cancel_load()  # no active load: no-op
    assert controller.phase is Phase.READY
    job = controller.load_url_input("https://example.com/new", persist_source=True)
    assert job is not None
    assert controller.is_loading is True
    controller.cancel_load()
    assert controller.is_loading is False
    assert controller.load_error is None
    assert controller.phase is Phase.READY
    assert controller.session is old_session
    assert listener.focus[-1] == "typing"
    assert (
        controller.complete_load(
            job.generation,
            document=TextDocument(text=LONG_TEXT, title="Late"),
        )
        is False
    )
    assert controller.document is old_document
    assert controller.config.source_mode != "url"


def test_settings_preview_and_apply(tmp_path: Path) -> None:
    controller, listener = make_controller(
        tmp_path,
        config=AppConfig(ui_language="ru", language="en"),
    )
    load_ready(controller, title="Article")

    controller.preview_ui_language("en")
    assert controller.ui_language == "en"
    assert controller.config.ui_language == "en"
    assert controller.saved_config.ui_language == "ru"
    assert controller.header_info().time_label == translate("en", "common.time")
    assert not (tmp_path / "config.toml").exists()

    controller.preview_ui_language("ru")
    assert controller.ui_language == "ru"
    assert controller.header_info().time_label == translate("ru", "common.time")

    controller.apply_settings("en", " DE ")
    assert controller.ui_language == "en"
    assert controller.config.ui_language == "en"
    assert controller.config.language == "de"
    saved = load_config(tmp_path / "config.toml")
    assert (saved.ui_language, saved.language) == ("en", "de")
    assert controller.source_label() == translate(
        "en",
        "source.wikipedia",
        code="DE",
        title="Article",
    )

    with pytest.raises(ValueError):
        controller.apply_settings("ru", "not a language")
    assert controller.ui_language == "en"
    assert controller.config.language == "de"
    assert controller.saved_config.ui_language == "en"
    assert load_config(tmp_path / "config.toml").language == "de"
    assert listener.notices == []


def test_stats_save_failure_notifies_but_keeps_attempt(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def failing_save(*args: object, **kwargs: object) -> None:
        raise StatsError("Не удалось сохранить статистику")

    monkeypatch.setattr(controller_module, "save_stats", failing_save)
    controller, listener = make_controller(
        tmp_path,
        config=AppConfig(duration_seconds=30, ui_language="ru"),
        wikipedia_loader=lambda language, needed: TextDocument(text="abc", title="Text"),
    )
    load_ready(controller, text="abc", title="Text")
    for char in "abc":
        assert controller.type_char(char) is True
    assert controller.phase is Phase.FINISHED
    assert len(controller.stats) == 1
    assert listener.notices == ["Не удалось сохранить статистику"]
    assert listener.results[-1][1] is FinishReason.TEXT_COMPLETE


def test_stats_are_loaded_from_disk_on_start(tmp_path: Path) -> None:
    attempt = AttemptRecord(
        completed_at=utc_timestamp(FIXED_WALL_TIME),
        source="Wikipedia RU · Статья",
        finish_reason="time",
        duration_seconds=60,
        elapsed_seconds=60.0,
        net_cpm=200.0,
        gross_cpm=210.0,
        accuracy=96.0,
        typed_total=210,
        correct_final=200,
        typed_final=205,
        target_length=300,
    )
    save_stats((attempt,), tmp_path / "stats.toml", ui_language="ru")
    controller, _ = make_controller(tmp_path)
    assert controller.stats == (attempt,)
