"""Headless UI tests for TypspeedApp using Textual Pilot."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from textual import events
from textual.widgets import Button, Static

from typspeed.app import Phase, TypspeedApp
from typspeed.config import AppConfig, load_config
from typspeed.stats import AttemptRecord, load_stats, save_stats
from typspeed.texts import SourceError, TextDocument, select_target
from typspeed.typing import FinishReason, TestState
from typspeed.widgets import (
    FileInput,
    ResultScreen,
    StatsScreen,
    TypingWorkspace,
    UrlInput,
    locate_position,
    wrap_indices,
)

BASE_TEXT = "abcdefghij klmnopqrst uvwxyz abcdefghij klmnopqrst uvwxyz "
LONG_POOL = (BASE_TEXT * 350).strip()
DOC = TextDocument(
    text=LONG_POOL,
    title="Тестовая статья",
    source_url="https://ru.wikipedia.org/wiki/Test",
)
ALT_POOL = ("новый текст для второго теста " * 120).strip()
ALT_DOC = TextDocument(
    text=ALT_POOL,
    title="Вторая статья",
    source_url="https://ru.wikipedia.org/wiki/Second",
)
SHORT_DOC = TextDocument(text="abc", title="Короткая статья")
NEXT_DOC = TextDocument(text="xyz", title="Следующая статья")


class SequenceLoader:
    """Async loader that returns documents or raises exceptions in sequence."""

    def __init__(self, *outcomes: TextDocument | Exception) -> None:
        self._outcomes = list(outcomes)
        self.calls = 0

    async def __call__(self) -> TextDocument:
        index = min(self.calls, len(self._outcomes) - 1)
        self.calls += 1
        outcome = self._outcomes[index]
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


class MappingUrlLoader:
    """Async URL loader backed by a dict of URL to document or exception."""

    def __init__(self, mapping: dict[str, TextDocument | Exception]) -> None:
        self.mapping = mapping
        self.calls: list[str] = []

    async def __call__(self, url: str) -> TextDocument:
        self.calls.append(url)
        if url not in self.mapping:
            raise AssertionError(f"Unexpected URL request: {url}")
        outcome = self.mapping[url]
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


async def unexpected_url_loader(url: str) -> TextDocument:
    raise AssertionError(f"Unexpected URL request: {url}")


class MappingFileLoader:
    """Async file loader backed by a dict of path to document or exception."""

    def __init__(self, mapping: dict[str, TextDocument | Exception]) -> None:
        self.mapping = mapping
        self.calls: list[str] = []

    async def __call__(self, path: str) -> TextDocument:
        self.calls.append(path)
        if path not in self.mapping:
            raise AssertionError(f"Unexpected file request: {path}")
        outcome = self.mapping[path]
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


async def unexpected_file_loader(path: str) -> TextDocument:
    raise AssertionError(f"Unexpected file request: {path}")


def build_app(
    tmp_path: Path,
    wikipedia_loader: Callable[[], Awaitable[TextDocument]],
    *,
    url_loader: Callable[[str], Awaitable[TextDocument]] | None = None,
    file_loader: Callable[[str], Awaitable[TextDocument]] | None = None,
    config: AppConfig | None = None,
    saved_config: AppConfig | None = None,
    clock: Callable[[], float] | None = None,
    stats_path: Path | None = None,
    wall_clock: Callable[[], datetime] | None = None,
) -> TypspeedApp:
    return TypspeedApp(
        config=config if config is not None else AppConfig(),
        saved_config=saved_config,
        config_path=tmp_path / "config.toml",
        wikipedia_loader=wikipedia_loader,
        url_loader=url_loader or unexpected_url_loader,
        file_loader=file_loader or unexpected_file_loader,
        clock=clock or (lambda: 1000.0),
        stats_path=stats_path,
        wall_clock=wall_clock,
    )


def stored_attempt(
    *,
    completed_at: str = "2026-12-28T10:00:00+00:00",
    source: str = "Wikipedia EN · «Тестовая статья»",
    net_cpm: float = 100.0,
    accuracy: float = 90.0,
    elapsed_seconds: float = 30.0,
) -> AttemptRecord:
    return AttemptRecord(
        completed_at=completed_at,
        source=source,
        finish_reason="time",
        duration_seconds=60,
        elapsed_seconds=elapsed_seconds,
        net_cpm=net_cpm,
        gross_cpm=net_cpm + 10.0,
        accuracy=accuracy,
        typed_total=120,
        correct_final=100,
        typed_final=100,
        target_length=900,
    )


async def settle(app: TypspeedApp, pilot: Any) -> None:
    await app.workers.wait_for_complete()
    await pilot.pause()


def header_text(app: TypspeedApp) -> str:
    return app._header.render().plain


def notice_text(app: TypspeedApp) -> str:
    return str(app._notice.content)


def static_text(app: TypspeedApp, selector: str) -> str:
    widget = app.screen.query_one(selector, Static)
    return str(widget.content)


def active_actions(app: TypspeedApp) -> set[str]:
    return {
        active.binding.action
        for active in app.screen.active_bindings.values()
        if active.binding.show
    }


def active_binding_descriptions(app: TypspeedApp) -> dict[str, str]:
    return {
        active.binding.action: active.binding.description
        for active in app.screen.active_bindings.values()
        if active.binding.show
    }


def config_path(tmp_path: Path) -> Path:
    return tmp_path / "config.toml"


# ---------------------------------------------------------------------------
# Startup, loading, and layout
# ---------------------------------------------------------------------------


async def test_startup_loads_wikipedia_and_shows_ready_workspace(
    tmp_path: Path, fake_clock: Any
) -> None:
    clock = fake_clock()
    wiki = SequenceLoader(DOC)
    app = build_app(tmp_path, wiki, clock=clock)
    async with app.run_test(size=(120, 32)) as pilot:
        await settle(app, pilot)

        assert app.phase is Phase.READY
        assert wiki.calls == 1
        assert app.document == DOC
        assert app.session is not None
        assert app.session.state is TestState.READY
        assert app.session.duration_seconds == 60
        assert app.session.target == select_target(LONG_POOL, 60)
        assert len(app.session.target) <= 900
        assert app.session.target.startswith("abcdefghij klmnopqrst")

        assert app._workspace.display is True
        assert app._controls.display is True
        assert app._loading_panel.display is False
        assert app._error_panel.display is False
        assert app._retry_button.display is False
        assert app._notice.display is False
        assert isinstance(app.focused, TypingWorkspace)
        assert app._workspace.has_class("narrow") is False
        assert len(app.query("#input_pane")) == 0
        assert len(app.query("#target_pane")) == 1

        header = header_text(app)
        assert "Typspeed" in header
        assert "Wikipedia EN · «Тестовая статья»" in header
        assert "Время 1:00" in header
        assert "Чистые символы/мин —" in header
        assert "Точность —" in header
        assert "Печатайте, чтобы начать" in str(app._controls_hint.content)
        assert "1:00" in str(app._duration_value.content)
        assert not config_path(tmp_path).exists()

        actions = active_actions(app)
        assert {"new_text", "duration_down", "duration_up", "quit"} <= actions
        assert "finish_early" not in actions
        assert "restart_test" not in actions


async def test_default_wikipedia_loader_uses_configured_language(
    tmp_path: Path, monkeypatch: Any
) -> None:
    calls: list[tuple[str, int]] = []

    def fake_fetch_wikipedia_text(
        *,
        language: str = "en",
        needed_chars: int = 0,
        ui_language: object = "auto",
    ) -> TextDocument:
        calls.append((language, needed_chars))
        return DOC

    monkeypatch.setattr("typspeed.app.fetch_wikipedia_text", fake_fetch_wikipedia_text)
    app = TypspeedApp(
        config=AppConfig(language="ru"),
        config_path=tmp_path / "config.toml",
        clock=lambda: 1000.0,
    )
    async with app.run_test(size=(120, 32)) as pilot:
        await settle(app, pilot)
        assert calls == [("ru", 1800)]
        assert "Wikipedia RU · «Тестовая статья»" in header_text(app)


async def test_startup_normalizes_hard_to_type_characters_in_target(
    tmp_path: Path, fake_clock: Any
) -> None:
    doc = TextDocument(text=("Ёлка — «большая» … " * 40).strip(), title="Текст")
    app = build_app(tmp_path, SequenceLoader(doc), clock=fake_clock())
    async with app.run_test(size=(120, 32)) as pilot:
        await settle(app, pilot)
        assert app.session is not None
        target = app.session.target
        assert target.startswith('Елка - "большая" ... Елка')
        assert "ё" not in target
        assert "—" not in target
        assert "«" not in target
        assert "»" not in target
        assert "…" not in target


async def test_loading_state_blocks_typing_until_text_arrives(
    tmp_path: Path, fake_clock: Any
) -> None:
    clock = fake_clock()
    gate = asyncio.Event()

    async def gated_loader() -> TextDocument:
        await gate.wait()
        return DOC

    app = build_app(tmp_path, gated_loader, clock=clock)
    async with app.run_test(size=(120, 32)) as pilot:
        await pilot.pause(0.05)

        assert app.phase is Phase.LOADING
        assert app._loading_panel.display is True
        assert app._workspace.display is False
        assert app._controls.display is False
        assert app._error_panel.display is False
        assert app.session is None
        assert "Загрузка текста…" in header_text(app)

        await pilot.press("a")
        await pilot.press("b")
        assert app.session is None
        assert app.phase is Phase.LOADING

        gate.set()
        await settle(app, pilot)
        assert app.phase is Phase.READY
        assert app.session is not None
        assert app.session.typed == ""
        assert app._workspace.display is True


async def test_escape_cancels_initial_loading(tmp_path: Path, fake_clock: Any) -> None:
    started = asyncio.Event()

    async def slow_loader() -> TextDocument:
        started.set()
        await asyncio.Event().wait()
        return DOC

    app = build_app(tmp_path, slow_loader, clock=fake_clock())
    async with app.run_test(size=(120, 32)) as pilot:
        await asyncio.wait_for(started.wait(), timeout=1)
        await pilot.pause()
        assert app.phase is Phase.LOADING
        assert "cancel_load" in active_actions(app)

        await pilot.press("escape")
        await pilot.pause()

        assert app.phase is Phase.ERROR
        assert app._is_loading is False
        assert app._error_panel.display is True
        assert static_text(app, "#error_message") == "Загрузка отменена."
        assert app.focused is app._retry_button
        assert "cancel_load" not in active_actions(app)


async def test_escape_cancels_reload_and_keeps_existing_text(
    tmp_path: Path, fake_clock: Any
) -> None:
    clock = fake_clock()
    reload_started = asyncio.Event()
    calls = 0

    async def loader() -> TextDocument:
        nonlocal calls
        calls += 1
        if calls == 1:
            return DOC
        reload_started.set()
        await asyncio.Event().wait()
        return NEXT_DOC

    app = build_app(tmp_path, loader, clock=clock)
    async with app.run_test(size=(120, 32)) as pilot:
        await settle(app, pilot)
        assert app.session is not None
        original_target = app.session.target

        await pilot.press("f5")
        await asyncio.wait_for(reload_started.wait(), timeout=1)
        await pilot.pause()
        assert app._is_loading is True
        assert app._notice.display is True

        await pilot.press("escape")
        await pilot.pause()

        assert app._is_loading is False
        assert app.phase is Phase.READY
        assert app.session is not None
        assert app.session.target == original_target
        assert app._notice.display is False
        assert isinstance(app.focused, TypingWorkspace)

        await pilot.press("a")
        assert app.session.typed == "a"


async def test_narrow_layout_toggles_on_resize(tmp_path: Path, fake_clock: Any) -> None:
    clock = fake_clock()
    app = build_app(tmp_path, SequenceLoader(DOC), clock=clock)
    async with app.run_test(size=(120, 32)) as pilot:
        await settle(app, pilot)
        assert app._workspace.has_class("narrow") is False

        await pilot.resize_terminal(80, 24)
        await pilot.pause()
        assert app._workspace.has_class("narrow") is True

        await pilot.press("a")
        assert app.session is not None
        assert app.session.typed == "a"
        assert app.phase is Phase.RUNNING

        await pilot.resize_terminal(120, 32)
        await pilot.pause()
        assert app._workspace.has_class("narrow") is False
        assert app._target_pane.scrollable_content_region.width > 40
        assert "Tab — URL" in str(app._controls_hint.content)


async def test_clicking_pane_refocuses_workspace_and_long_text_scrolls(
    tmp_path: Path, fake_clock: Any
) -> None:
    clock = fake_clock()
    app = build_app(tmp_path, SequenceLoader(DOC), clock=clock)
    async with app.run_test(size=(80, 12)) as pilot:
        await settle(app, pilot)
        assert "Tab — URL" in str(app._controls_hint.content)

        await pilot.press("tab")
        await pilot.pause()
        assert isinstance(app.focused, UrlInput)
        assert await pilot.click("#target_pane") is True
        await pilot.pause()
        assert isinstance(app.focused, TypingWorkspace)

        target = app.session.target  # type: ignore[union-attr]
        for char in target[:450]:
            assert app.handle_typing_key(events.Key(char, char)) is True
        await pilot.pause()
        assert app.session is not None
        assert app.session.typed_length == 450
        assert app.session.state is TestState.RUNNING

        pane = app._target_pane
        assert pane.scroll_offset.y > 0
        width = pane.scrollable_content_region.width
        height = pane.scrollable_content_region.height
        cursor_line, _ = locate_position(
            wrap_indices(target, app.session.typed, width),
            app.session.typed_length,
            target,
            app.session.typed,
        )
        top = int(pane.scroll_offset.y)
        assert top <= cursor_line < top + height


# ---------------------------------------------------------------------------
# Typing, timer, and results
# ---------------------------------------------------------------------------


async def test_typing_live_metrics_backspace_and_early_finish(
    tmp_path: Path, fake_clock: Any
) -> None:
    clock = fake_clock()
    app = build_app(tmp_path, SequenceLoader(DOC), clock=clock)
    async with app.run_test(size=(120, 32)) as pilot:
        await settle(app, pilot)
        target_length = len(app.session.target)  # type: ignore[union-attr]

        await pilot.press("a", "b", "x")
        assert app.phase is Phase.RUNNING
        assert app.session is not None
        assert app.session.typed == "abx"
        assert app.session.typed_total == 3
        assert app.session.correct_keystrokes == 2
        assert app.session.wrong_keystrokes == 1
        assert app._controls.display is False
        assert isinstance(app.focused, TypingWorkspace)

        actions = active_actions(app)
        assert {"finish_early", "restart_test", "quit"} <= actions
        assert "new_text" not in actions
        assert "duration_down" not in actions

        clock.advance(30.0)
        await pilot.press("c")
        assert app.session.typed == "abxc"
        assert app.session.typed_total == 4
        assert app.session.correct_keystrokes == 2
        assert app.session.wrong_keystrokes == 2
        header = header_text(app)
        assert "Осталось 0:30" in header
        assert "Чистые символы/мин 4" in header
        assert "Точность 50.0%" in header

        await pilot.press("backspace")
        assert app.session.typed == "abx"
        assert app.session.typed_total == 4
        assert app.session.correct_keystrokes == 2
        assert app.session.wrong_keystrokes == 2

        await pilot.press("escape")
        await pilot.pause()
        assert isinstance(app.screen, ResultScreen)
        assert app.session.state is TestState.FINISHED
        assert app.session.finish_reason is FinishReason.MANUAL
        assert app.session.elapsed_seconds() == 30.0

        assert static_text(app, "#result-reason") == "Тест завершён досрочно"
        assert static_text(app, "#result-net") == "4.0"
        assert static_text(app, "#result-gross") == "8.0"
        assert static_text(app, "#result-accuracy") == "50.0%"
        assert static_text(app, "#result-time") == "0:30.0"
        metric_labels = [str(widget.content) for widget in app.screen.query(".metric-label")]
        assert metric_labels == [
            "Чистые символы/мин",
            "Все нажатия/мин",
            "Точность",
            "Время",
        ]
        detail = static_text(app, "#result-detail")
        assert "Верных: 2 из 3" in detail
        assert "Нажатий: 4" in detail
        assert f"Текст: {target_length}" in detail

        await pilot.press("escape")
        await pilot.pause()
        assert app.screen is not None
        assert not isinstance(app.screen, ResultScreen)
        assert app.phase is Phase.READY
        assert app.session.typed == ""
        assert app.session.state is TestState.READY
        assert isinstance(app.focused, TypingWorkspace)
        assert app._controls.display is True
        assert app._retry_button.display is False


async def test_timer_expiry_finishes_test_and_shows_results(
    tmp_path: Path, fake_clock: Any
) -> None:
    clock = fake_clock()
    app = build_app(tmp_path, SequenceLoader(DOC), clock=clock)
    async with app.run_test(size=(120, 32)) as pilot:
        await settle(app, pilot)
        await pilot.press("a", "b")
        clock.advance(61.0)
        app._on_timer()
        await pilot.pause()

        assert isinstance(app.screen, ResultScreen)
        assert app.session is not None
        assert app.session.state is TestState.FINISHED
        assert app.session.finish_reason is FinishReason.TIME
        assert app.session.elapsed_seconds() == 60.0
        assert static_text(app, "#result-reason") == "Время вышло"
        assert static_text(app, "#result-net") == "2.0"
        assert static_text(app, "#result-gross") == "2.0"
        assert static_text(app, "#result-accuracy") == "100.0%"
        assert static_text(app, "#result-time") == "1:00.0"


async def test_late_character_after_deadline_is_ignored_and_finishes_test(
    tmp_path: Path, fake_clock: Any
) -> None:
    clock = fake_clock()
    app = build_app(tmp_path, SequenceLoader(DOC), clock=clock)
    async with app.run_test(size=(120, 32)) as pilot:
        await settle(app, pilot)
        await pilot.press("a", "b")
        clock.advance(61.0)
        await pilot.press("c")
        await pilot.pause()

        assert isinstance(app.screen, ResultScreen)
        assert app.session is not None
        assert app.session.typed == "ab"
        assert app.session.typed_total == 2
        assert app.session.finish_reason is FinishReason.TIME
        assert app.session.elapsed_seconds() == 60.0
        assert static_text(app, "#result-reason") == "Время вышло"


async def test_completing_text_opens_results_and_enter_continues_by_default(
    tmp_path: Path, fake_clock: Any
) -> None:
    clock = fake_clock()
    wiki = SequenceLoader(SHORT_DOC, NEXT_DOC)
    app = build_app(tmp_path, wiki, clock=clock)
    async with app.run_test(size=(120, 32)) as pilot:
        await settle(app, pilot)
        assert app.session is not None
        assert app.session.target == "abc"

        await pilot.press("a")
        clock.advance(10.0)
        await pilot.press("b", "c")
        await pilot.pause()

        assert isinstance(app.screen, ResultScreen)
        assert app.session.state is TestState.FINISHED
        assert app.session.finish_reason is FinishReason.TEXT_COMPLETE
        assert static_text(app, "#result-reason") == "Текст набран до конца"
        assert static_text(app, "#result-net") == "18.0"
        assert static_text(app, "#result-gross") == "18.0"
        assert static_text(app, "#result-accuracy") == "100.0%"
        assert static_text(app, "#result-time") == "0:10.0"
        assert static_text(app, "#result-hint") == (
            "Enter — продолжить · F5 — новый текст\nF2 — статистика · Esc — закрыть"
        )
        continue_button = app.screen.query_one("#result-retry", Button)
        new_button = app.screen.query_one("#result-new", Button)
        assert str(continue_button.label) == "Продолжить"
        assert continue_button.variant == "primary"
        assert str(new_button.label) == "Новый текст"
        assert new_button.variant == "default"

        await pilot.press("enter")
        await pilot.pause()

        assert not isinstance(app.screen, ResultScreen)
        assert wiki.calls == 1
        assert app.document == SHORT_DOC
        assert app.session is not None
        assert app.session.target == "abc"
        assert app.session.typed == ""
        assert app.phase is Phase.READY
        assert isinstance(app.focused, TypingWorkspace)
        assert "«Короткая статья»" in header_text(app)
        assert not config_path(tmp_path).exists()

        await pilot.press("f5")
        await settle(app, pilot)
        assert wiki.calls == 2
        assert app.document == NEXT_DOC
        assert app.session is not None
        assert app.session.target == "xyz"
        assert "«Следующая статья»" in header_text(app)


async def test_results_ctrl_r_and_escape_retry_same_text_without_reloading(
    tmp_path: Path, fake_clock: Any
) -> None:
    clock = fake_clock()
    wiki = SequenceLoader(SHORT_DOC)
    app = build_app(tmp_path, wiki, clock=clock)
    async with app.run_test(size=(120, 32)) as pilot:
        await settle(app, pilot)
        await pilot.press("a", "b", "c")
        await pilot.pause()
        assert isinstance(app.screen, ResultScreen)

        await pilot.press("ctrl+r")
        await pilot.pause()
        assert not isinstance(app.screen, ResultScreen)
        assert wiki.calls == 1
        assert app.session is not None
        assert app.session.state is TestState.READY
        assert app.session.target == "abc"
        assert app.session.typed == ""
        assert isinstance(app.focused, TypingWorkspace)
        assert "Время 1:00" in header_text(app)
        assert "Чистые символы/мин —" in header_text(app)

        await pilot.press("a", "b", "c")
        await pilot.pause()
        assert isinstance(app.screen, ResultScreen)
        await pilot.press("escape")
        await pilot.pause()
        assert not isinstance(app.screen, ResultScreen)
        assert wiki.calls == 1
        assert app.phase is Phase.READY
        assert app.session.typed == ""


async def test_continue_resumes_same_text_from_last_typed_position(
    tmp_path: Path, fake_clock: Any
) -> None:
    clock = fake_clock()
    wiki = SequenceLoader(DOC)
    app = build_app(tmp_path, wiki, clock=clock)
    async with app.run_test(size=(120, 32)) as pilot:
        await settle(app, pilot)
        assert app.session is not None
        assert app.session.target == select_target(LONG_POOL, 60)

        await pilot.press("a", "b", "c")
        await pilot.press("escape")
        await pilot.pause()
        assert isinstance(app.screen, ResultScreen)
        assert "Enter — продолжить" in static_text(app, "#result-hint")
        assert "F5 — новый текст" in static_text(app, "#result-hint")
        assert str(app.screen.query_one("#result-retry", Button).label) == "Продолжить"

        await pilot.press("enter")
        await pilot.pause()
        assert not isinstance(app.screen, ResultScreen)
        assert wiki.calls == 1
        assert app.phase is Phase.READY
        assert app.session.state is TestState.READY
        assert app.session.target == select_target(LONG_POOL, 60, offset=3)
        assert app.session.target.startswith("defghij klmnopqrst")
        assert app.session.typed == ""
        assert isinstance(app.focused, TypingWorkspace)

        await pilot.press("d", "e", "f")
        await pilot.press("escape")
        await pilot.pause()
        assert isinstance(app.screen, ResultScreen)
        await pilot.press("escape")
        await pilot.pause()
        assert not isinstance(app.screen, ResultScreen)
        assert wiki.calls == 1
        assert app.phase is Phase.READY
        assert app.session.target == select_target(LONG_POOL, 60, offset=6)
        assert app.session.target.startswith("ghij klmnopqrst")
        assert app.session.typed == ""


async def test_continue_uses_final_buffer_and_counts_errors_as_typed(
    tmp_path: Path, fake_clock: Any
) -> None:
    clock = fake_clock()
    wiki = SequenceLoader(DOC)
    app = build_app(tmp_path, wiki, clock=clock)
    async with app.run_test(size=(120, 32)) as pilot:
        await settle(app, pilot)
        await pilot.press("a", "b", "c", "backspace")
        await pilot.press("escape")
        await pilot.pause()
        assert isinstance(app.screen, ResultScreen)
        await pilot.press("ctrl+r")
        await pilot.pause()
        assert app.session is not None
        assert app.session.target == select_target(LONG_POOL, 60, offset=2)
        assert app.session.target.startswith("cdefghij klmnopqrst")

        await pilot.press("z")
        await pilot.press("escape")
        await pilot.pause()
        assert isinstance(app.screen, ResultScreen)
        await pilot.press("ctrl+r")
        await pilot.pause()
        assert app.session.target == select_target(LONG_POOL, 60, offset=3)
        assert app.session.target.startswith("defghij klmnopqrst")


async def test_continue_after_timeout_advances_by_typed_characters(
    tmp_path: Path, fake_clock: Any
) -> None:
    clock = fake_clock()
    wiki = SequenceLoader(DOC)
    app = build_app(tmp_path, wiki, clock=clock)
    async with app.run_test(size=(120, 32)) as pilot:
        await settle(app, pilot)
        await pilot.press("a", "b")
        clock.advance(61.0)
        app._on_timer()
        await pilot.pause()
        assert isinstance(app.screen, ResultScreen)
        await pilot.press("ctrl+r")
        await pilot.pause()
        assert app.session is not None
        assert app.session.target == select_target(LONG_POOL, 60, offset=2)
        assert app.session.target.startswith("cdefghij klmnopqrst")


async def test_continue_progress_survives_duration_change(tmp_path: Path, fake_clock: Any) -> None:
    clock = fake_clock()
    wiki = SequenceLoader(DOC)
    app = build_app(tmp_path, wiki, clock=clock)
    async with app.run_test(size=(120, 32)) as pilot:
        await settle(app, pilot)
        await pilot.press("a", "b", "c")
        await pilot.press("escape")
        await pilot.pause()
        await pilot.press("ctrl+r")
        await pilot.pause()
        assert app.session is not None
        assert app.session.target == select_target(LONG_POOL, 60, offset=3)

        await pilot.press("right")
        await pilot.pause()
        assert app.config.duration_seconds == 90
        assert app.session.duration_seconds == 90
        assert app.session.target == select_target(LONG_POOL, 90, offset=3)
        assert app.session.typed == ""
        assert isinstance(app.focused, TypingWorkspace)

        await pilot.press("left")
        await pilot.pause()
        assert app.session.duration_seconds == 60
        assert app.session.target == select_target(LONG_POOL, 60, offset=3)


async def test_new_text_and_f5_reload_reset_continue_progress(
    tmp_path: Path, fake_clock: Any
) -> None:
    clock = fake_clock()
    wiki = SequenceLoader(DOC, ALT_DOC, DOC)
    app = build_app(tmp_path, wiki, clock=clock)
    async with app.run_test(size=(120, 32)) as pilot:
        await settle(app, pilot)
        await pilot.press("a", "b", "c")
        await pilot.press("escape")
        await pilot.pause()
        await pilot.press("ctrl+r")
        await pilot.pause()
        assert app.session is not None
        assert app.session.target == select_target(LONG_POOL, 60, offset=3)

        await pilot.press("d", "e", "f")
        await pilot.press("escape")
        await pilot.pause()
        assert isinstance(app.screen, ResultScreen)
        await pilot.press("f5")
        await settle(app, pilot)
        assert wiki.calls == 2
        assert app.document == ALT_DOC
        assert app.session is not None
        assert app.session.target == select_target(ALT_POOL, 60)
        assert app.session.typed == ""

        await pilot.press("a")
        await pilot.press("escape")
        await pilot.pause()
        assert isinstance(app.screen, ResultScreen)
        await pilot.press("escape")
        await pilot.pause()
        assert not isinstance(app.screen, ResultScreen)
        assert app.session is not None
        assert app.session.target == select_target(ALT_POOL, 60, offset=1)

        await pilot.press("f5")
        await settle(app, pilot)
        assert wiki.calls == 3
        assert app.document == DOC
        assert app.session is not None
        assert app.session.target == select_target(LONG_POOL, 60)


async def test_continue_position_is_kept_when_new_text_load_fails(
    tmp_path: Path, fake_clock: Any
) -> None:
    clock = fake_clock()
    wiki = SequenceLoader(DOC, SourceError("Сервис недоступен."))
    app = build_app(tmp_path, wiki, clock=clock)
    async with app.run_test(size=(120, 32)) as pilot:
        await settle(app, pilot)
        await pilot.press("a", "b", "c")
        await pilot.press("escape")
        await pilot.pause()
        assert isinstance(app.screen, ResultScreen)
        await pilot.press("f5")
        await settle(app, pilot)
        assert wiki.calls == 2
        assert app.document == DOC
        assert app.phase is Phase.READY
        assert app.session is not None
        assert app.session.target == select_target(LONG_POOL, 60, offset=3)
        assert app._notice.display is True
        assert "Сервис недоступен." in notice_text(app)


async def test_result_modal_buttons_work_with_mouse(tmp_path: Path, fake_clock: Any) -> None:
    clock = fake_clock()
    wiki = SequenceLoader(SHORT_DOC, NEXT_DOC)
    app = build_app(tmp_path, wiki, clock=clock)
    async with app.run_test(size=(120, 32)) as pilot:
        await settle(app, pilot)
        await pilot.press("a", "b", "c")
        await pilot.pause()
        assert isinstance(app.screen, ResultScreen)
        assert await pilot.click("#result-retry") is True
        await pilot.pause()
        assert not isinstance(app.screen, ResultScreen)
        assert wiki.calls == 1
        assert app.session.typed == ""

        await pilot.press("a", "b", "c")
        await pilot.pause()
        assert isinstance(app.screen, ResultScreen)
        assert await pilot.click("#result-new") is True
        await settle(app, pilot)
        assert wiki.calls == 2
        assert app.document == NEXT_DOC
        assert app.session.target == "xyz"
        assert app.phase is Phase.READY

        await pilot.press("x", "y", "z")
        await pilot.pause()
        assert isinstance(app.screen, ResultScreen)
        assert await pilot.click("#result-close") is True
        await pilot.pause()
        assert not isinstance(app.screen, ResultScreen)
        assert app.phase is Phase.READY
        assert app.session.target == "xyz"
        assert app.session.typed == ""


async def test_ctrl_r_during_test_restarts_same_text(tmp_path: Path, fake_clock: Any) -> None:
    clock = fake_clock()
    wiki = SequenceLoader(DOC)
    app = build_app(tmp_path, wiki, clock=clock)
    async with app.run_test(size=(120, 32)) as pilot:
        await settle(app, pilot)
        target = app.session.target  # type: ignore[union-attr]
        await pilot.press("a", "b")
        assert app.phase is Phase.RUNNING

        await pilot.press("ctrl+r")
        await pilot.pause()
        assert app.phase is Phase.READY
        assert wiki.calls == 1
        assert app.session is not None
        assert app.session.target == target
        assert app.session.typed == ""
        assert app._controls.display is True
        assert isinstance(app.focused, TypingWorkspace)
        assert not isinstance(app.screen, ResultScreen)


async def test_paste_is_ignored_during_test(tmp_path: Path, fake_clock: Any) -> None:
    clock = fake_clock()
    app = build_app(tmp_path, SequenceLoader(DOC), clock=clock)
    async with app.run_test(size=(120, 32)) as pilot:
        await settle(app, pilot)
        await pilot.press("a")

        assert app.session is not None
        app._workspace.post_message(events.Paste("bcdef"))
        await pilot.pause()
        assert app.session.typed == "a"
        assert app.session.typed_total == 1
        assert app.phase is Phase.RUNNING


# ---------------------------------------------------------------------------
# Duration controls and URL field focus
# ---------------------------------------------------------------------------


async def test_duration_controls_arrows_buttons_and_persistence(
    tmp_path: Path, fake_clock: Any
) -> None:
    clock = fake_clock()
    wiki = SequenceLoader(DOC)
    app = build_app(tmp_path, wiki, clock=clock)
    async with app.run_test(size=(120, 32)) as pilot:
        await settle(app, pilot)
        path = config_path(tmp_path)

        await pilot.press("right")
        await pilot.pause()
        assert app.config.duration_seconds == 90
        assert app.session is not None
        assert app.session.duration_seconds == 90
        assert app.session.target == select_target(LONG_POOL, 90)
        assert len(app.session.target) > len(select_target(LONG_POOL, 60))
        assert app.session.typed == ""
        assert str(app._duration_value.content) == "1:30"
        assert load_config(path) == AppConfig(90, "wikipedia", "")

        await pilot.press("left")
        await pilot.pause()
        assert app.config.duration_seconds == 60
        assert load_config(path) == AppConfig(60, "wikipedia", "")

        assert await pilot.click("#time_up") is True
        await pilot.pause()
        assert app.config.duration_seconds == 90
        assert app.session.duration_seconds == 90
        assert isinstance(app.focused, TypingWorkspace)
        assert load_config(path) == AppConfig(90, "wikipedia", "")

        assert await pilot.click("#time_down") is True
        await pilot.pause()
        assert app.config.duration_seconds == 60
        assert isinstance(app.focused, TypingWorkspace)
        assert "Время 1:00" in header_text(app)


async def test_duration_lower_bound_cannot_go_below_30_seconds(
    tmp_path: Path, fake_clock: Any
) -> None:
    clock = fake_clock()
    app = build_app(
        tmp_path,
        SequenceLoader(DOC),
        config=AppConfig(duration_seconds=30),
        clock=clock,
    )
    async with app.run_test(size=(120, 32)) as pilot:
        await settle(app, pilot)
        assert app.session is not None
        assert app.session.duration_seconds == 30
        assert app.session.target == select_target(LONG_POOL, 30)
        assert app._time_down.disabled is True
        assert app._time_up.disabled is False

        await pilot.press("left")
        await pilot.pause()
        assert app.config.duration_seconds == 30
        assert app.session.duration_seconds == 30
        await pilot.click("#time_down")
        await pilot.pause()
        assert app.config.duration_seconds == 30


async def test_duration_upper_bound_cannot_go_above_10_minutes(
    tmp_path: Path, fake_clock: Any
) -> None:
    clock = fake_clock()
    app = build_app(
        tmp_path,
        SequenceLoader(DOC),
        config=AppConfig(duration_seconds=600),
        clock=clock,
    )
    async with app.run_test(size=(120, 32)) as pilot:
        await settle(app, pilot)
        path = config_path(tmp_path)
        assert app.session is not None
        assert app.session.duration_seconds == 600
        assert app.session.target == select_target(LONG_POOL, 600)
        assert 8000 < len(app.session.target) <= 9000
        assert app._time_up.disabled is True
        assert app._time_down.disabled is False

        await pilot.press("right")
        await pilot.pause()
        assert app.config.duration_seconds == 600
        await pilot.click("#time_up")
        await pilot.pause()
        assert app.config.duration_seconds == 600

        await pilot.press("left")
        await pilot.pause()
        assert app.config.duration_seconds == 570
        assert app.session.duration_seconds == 570
        assert load_config(path) == AppConfig(570, "wikipedia", "")


async def test_url_field_focus_blocks_arrow_duration_changes_but_not_buttons(
    tmp_path: Path, fake_clock: Any
) -> None:
    clock = fake_clock()
    app = build_app(tmp_path, SequenceLoader(DOC), clock=clock)
    async with app.run_test(size=(120, 32)) as pilot:
        await settle(app, pilot)
        await pilot.press("tab")
        await pilot.pause()
        assert isinstance(app.focused, UrlInput)
        actions = active_actions(app)
        assert "leave_url_input" in actions
        assert "duration_up" not in actions
        assert "new_text" in actions

        await pilot.press("left")
        await pilot.press("right")
        await pilot.pause()
        assert app.config.duration_seconds == 60
        assert isinstance(app.focused, UrlInput)

        assert await pilot.click("#time_up") is True
        await pilot.pause()
        assert app.config.duration_seconds == 90
        assert isinstance(app.focused, TypingWorkspace)
        assert load_config(config_path(tmp_path)) == AppConfig(90, "wikipedia", "")


async def test_escape_in_url_field_returns_to_workspace(tmp_path: Path, fake_clock: Any) -> None:
    clock = fake_clock()
    app = build_app(tmp_path, SequenceLoader(DOC), clock=clock)
    async with app.run_test(size=(120, 32)) as pilot:
        await settle(app, pilot)
        await pilot.press("tab")
        await pilot.pause()
        assert isinstance(app.focused, UrlInput)
        assert "leave_url_input" in active_actions(app)

        await pilot.press("escape")
        await pilot.pause()
        assert isinstance(app.focused, TypingWorkspace)
        assert app.phase is Phase.READY

        await pilot.press("right")
        await pilot.pause()
        assert app.config.duration_seconds == 90


# ---------------------------------------------------------------------------
# Custom URLs, errors, source switching, and configuration precedence
# ---------------------------------------------------------------------------


async def test_custom_url_loading_and_source_switching_persist_settings(
    tmp_path: Path, fake_clock: Any
) -> None:
    clock = fake_clock()
    url = "https://example.com/article"
    url_doc = TextDocument(
        text=("custom url source text with enough words " * 60).strip(),
        title="example.com",
        source_url=url,
    )
    wiki = SequenceLoader(DOC, ALT_DOC)
    urls = MappingUrlLoader({url: url_doc})
    app = build_app(tmp_path, wiki, url_loader=urls, clock=clock)
    path = config_path(tmp_path)
    async with app.run_test(size=(120, 32)) as pilot:
        await settle(app, pilot)
        await pilot.press("tab")
        await pilot.pause()
        assert isinstance(app.focused, UrlInput)

        app._url_input.value = url
        await pilot.press("enter")
        await settle(app, pilot)

        assert urls.calls == [url]
        assert app.document == url_doc
        assert app.session is not None
        assert app.session.target == select_target(url_doc.text, 60)
        assert app.session.typed == ""
        assert "URL · example.com" in header_text(app)
        assert app._notice.display is False
        assert app._retry_button.display is False
        assert isinstance(app.focused, TypingWorkspace)
        assert load_config(path) == AppConfig(60, "url", url)

        assert await pilot.click("#load_wiki") is True
        await settle(app, pilot)
        assert wiki.calls == 2
        assert app.document == ALT_DOC
        assert "Wikipedia EN · «Вторая статья»" in header_text(app)
        assert load_config(path) == AppConfig(60, "wikipedia", url)
        assert isinstance(app.focused, TypingWorkspace)


async def test_custom_url_failure_keeps_old_text_and_retry_uses_edited_url(
    tmp_path: Path, fake_clock: Any
) -> None:
    clock = fake_clock()
    bad_url = "https://bad.example/fail"
    good_url = "https://good.example/text"
    good_doc = TextDocument(
        text=("good text from another url " * 80).strip(),
        title="good.example",
        source_url=good_url,
    )
    urls = MappingUrlLoader(
        {
            bad_url: SourceError("Сервер вернул ошибку 500."),
            good_url: good_doc,
        }
    )
    app = build_app(tmp_path, SequenceLoader(DOC), url_loader=urls, clock=clock)
    path = config_path(tmp_path)
    async with app.run_test(size=(120, 32)) as pilot:
        await settle(app, pilot)
        old_document = app.document
        old_target = app.session.target  # type: ignore[union-attr]

        await pilot.press("tab")
        await pilot.pause()
        assert isinstance(app.focused, UrlInput)
        app._url_input.value = bad_url
        await pilot.press("enter")
        await settle(app, pilot)

        assert app.phase is Phase.READY
        assert urls.calls == [bad_url]
        assert app.document is old_document
        assert app.session is not None
        assert app.session.target == old_target
        assert app._notice.display is True
        assert "Сервер вернул ошибку 500." in notice_text(app)
        assert app._retry_button.display is True
        assert app._retry_button.disabled is False
        assert isinstance(app.focused, UrlInput)
        assert app._url_input.disabled is False
        assert not path.exists()

        assert await pilot.click("#retry_load") is True
        await settle(app, pilot)
        assert urls.calls == [bad_url, bad_url]
        assert app.phase is Phase.READY
        assert app.document is old_document
        assert app._notice.display is True
        assert isinstance(app.focused, UrlInput)

        app._url_input.value = good_url
        assert await pilot.click("#retry_load") is True
        await settle(app, pilot)
        assert urls.calls == [bad_url, bad_url, good_url]
        assert app.document == good_doc
        assert app.session is not None
        assert app.session.target == select_target(good_doc.text, 60)
        assert app._notice.display is False
        assert app._retry_button.display is False
        assert "URL · good.example" in header_text(app)
        assert isinstance(app.focused, TypingWorkspace)
        assert load_config(path) == AppConfig(60, "url", good_url)


async def test_invalid_url_input_shows_error_without_loading(
    tmp_path: Path, fake_clock: Any
) -> None:
    clock = fake_clock()
    urls = MappingUrlLoader({})
    app = build_app(tmp_path, SequenceLoader(DOC), url_loader=urls, clock=clock)
    async with app.run_test(size=(120, 32)) as pilot:
        await settle(app, pilot)
        old_target = app.session.target  # type: ignore[union-attr]
        await pilot.press("tab")
        await pilot.pause()
        app._url_input.value = "ftp://not-http.example"
        await pilot.press("enter")
        await pilot.pause()

        assert urls.calls == []
        assert app.phase is Phase.READY
        assert app.session.target == old_target
        assert app._notice.display is True
        assert "http://" in notice_text(app)
        assert app._retry_button.display is True
        assert isinstance(app.focused, UrlInput)
        assert not config_path(tmp_path).exists()


async def test_initial_failure_shows_error_panel_and_retry_succeeds(
    tmp_path: Path, fake_clock: Any
) -> None:
    clock = fake_clock()
    wiki = SequenceLoader(SourceError("Нет соединения с Википедией."), DOC)
    app = build_app(tmp_path, wiki, clock=clock)
    path = config_path(tmp_path)
    async with app.run_test(size=(120, 32)) as pilot:
        await settle(app, pilot)

        assert app.phase is Phase.ERROR
        assert app.session is None
        assert app._workspace.display is False
        assert app._loading_panel.display is False
        assert app._error_panel.display is True
        assert app._controls.display is True
        assert app._retry_button.display is True
        assert app._retry_button.disabled is False
        assert app._notice.display is False
        assert isinstance(app.focused, Button)
        assert app.focused.id == "retry_load"
        assert "Нет соединения с Википедией." in static_text(app, "#error_message")
        assert "Источник не загружен" in header_text(app)
        assert "Время 1:00" in header_text(app)
        assert not path.exists()

        assert await pilot.click("#time_up") is True
        await pilot.pause()
        assert app.config.duration_seconds == 90
        assert app.phase is Phase.ERROR
        assert str(app._duration_value.content) == "1:30"
        assert load_config(path) == AppConfig(90, "wikipedia", "")
        assert not isinstance(app.focused, TypingWorkspace)

        assert await pilot.click("#retry_load") is True
        await settle(app, pilot)
        assert wiki.calls == 2
        assert app.phase is Phase.READY
        assert app.document == DOC
        assert app.session is not None
        assert app.session.duration_seconds == 90
        assert app.session.target == select_target(LONG_POOL, 90)
        assert app._workspace.display is True
        assert app._error_panel.display is False
        assert app._retry_button.display is False
        assert app._notice.display is False
        assert isinstance(app.focused, TypingWorkspace)
        assert load_config(path) == AppConfig(90, "wikipedia", "")


async def test_initial_url_failure_focuses_url_field_and_allows_new_url(
    tmp_path: Path, fake_clock: Any
) -> None:
    clock = fake_clock()
    bad_url = "https://bad.example/fail"
    good_url = "https://good.example/text"
    good_doc = TextDocument(
        text=("fresh text after fixing the url " * 80).strip(),
        title="good.example",
        source_url=good_url,
    )
    urls = MappingUrlLoader(
        {
            bad_url: SourceError("Сервер вернул ошибку 503."),
            good_url: good_doc,
        }
    )
    stored = AppConfig(60, "url", bad_url)
    app = build_app(
        tmp_path,
        SequenceLoader(DOC),
        url_loader=urls,
        config=stored,
        clock=clock,
    )
    path = config_path(tmp_path)
    async with app.run_test(size=(120, 32)) as pilot:
        await settle(app, pilot)

        assert app.phase is Phase.ERROR
        assert app._error_panel.display is True
        assert "Сервер вернул ошибку 503." in static_text(app, "#error_message")
        assert isinstance(app.focused, UrlInput)
        assert app._url_input.value == bad_url
        assert app._url_input.disabled is False
        assert app._retry_button.display is True
        assert app._retry_button.disabled is False
        assert urls.calls == [bad_url]
        assert not path.exists()

        app._url_input.value = good_url
        await pilot.press("enter")
        await settle(app, pilot)
        assert urls.calls == [bad_url, good_url]
        assert app.phase is Phase.READY
        assert app.document == good_doc
        assert app.session is not None
        assert app.session.target == select_target(good_doc.text, 60)
        assert app._error_panel.display is False
        assert app._retry_button.display is False
        assert isinstance(app.focused, TypingWorkspace)
        assert load_config(path) == AppConfig(60, "url", good_url)


async def test_cli_duration_override_is_not_persisted_until_ui_change(
    tmp_path: Path, fake_clock: Any
) -> None:
    clock = fake_clock()
    stored = AppConfig(60, "wikipedia", "https://saved.example/old")
    effective = AppConfig(90, "wikipedia", "https://saved.example/old")
    app = build_app(
        tmp_path,
        SequenceLoader(DOC),
        config=effective,
        saved_config=stored,
        clock=clock,
    )
    path = config_path(tmp_path)
    async with app.run_test(size=(120, 32)) as pilot:
        await settle(app, pilot)
        assert app.session is not None
        assert app.session.duration_seconds == 90
        assert app.session.target == select_target(LONG_POOL, 90)
        assert not path.exists()

        await pilot.press("right")
        await pilot.pause()
        assert app.config.duration_seconds == 120
        # The UI change to duration is saved, while the CLI override of source is untouched.
        assert load_config(path) == AppConfig(120, "wikipedia", "https://saved.example/old")


async def test_cli_language_override_is_not_persisted_after_ui_change(
    tmp_path: Path, fake_clock: Any
) -> None:
    clock = fake_clock()
    stored = AppConfig(60, "wikipedia", "https://saved.example/old", "en")
    effective = AppConfig(60, "wikipedia", "https://saved.example/old", "ru")
    app = build_app(
        tmp_path,
        SequenceLoader(DOC),
        config=effective,
        saved_config=stored,
        clock=clock,
    )
    path = config_path(tmp_path)
    async with app.run_test(size=(120, 32)) as pilot:
        await settle(app, pilot)
        assert "Wikipedia RU · «Тестовая статья»" in header_text(app)

        await pilot.press("right")
        await pilot.pause()
        assert app.config.duration_seconds == 90
        assert app.config.language == "ru"
        assert load_config(path) == AppConfig(90, "wikipedia", "https://saved.example/old", "en")


async def test_cli_url_override_is_not_persisted_until_ui_source_change(
    tmp_path: Path, fake_clock: Any
) -> None:
    clock = fake_clock()
    saved_url = "https://saved.example/old"
    cli_url = "https://cli.example/text"
    new_url = "https://new.example/text"
    cli_doc = TextDocument(
        text=("cli override url text " * 80).strip(),
        title="cli.example",
        source_url=cli_url,
    )
    saved_doc = TextDocument(
        text=("saved url text " * 80).strip(),
        title="saved.example",
        source_url=saved_url,
    )
    new_doc = TextDocument(
        text=("new url text " * 80).strip(),
        title="new.example",
        source_url=new_url,
    )
    urls = MappingUrlLoader({cli_url: cli_doc, saved_url: saved_doc, new_url: new_doc})
    stored = AppConfig(60, "wikipedia", saved_url)
    effective = AppConfig(60, "url", cli_url)
    app = build_app(
        tmp_path,
        SequenceLoader(ALT_DOC),
        url_loader=urls,
        config=effective,
        saved_config=stored,
        clock=clock,
    )
    path = config_path(tmp_path)
    async with app.run_test(size=(120, 32)) as pilot:
        await settle(app, pilot)
        assert app.document == cli_doc
        assert urls.calls == [cli_url]
        assert not path.exists()

        # Changing duration in the UI saves the duration only, not the CLI URL override.
        assert await pilot.click("#time_up") is True
        await pilot.pause()
        assert load_config(path) == AppConfig(90, "wikipedia", saved_url)

        # Explicitly loading a URL through the UI persists that URL and switches the source.
        app._url_input.value = new_url
        await pilot.click("#load_url")
        await settle(app, pilot)
        assert urls.calls == [cli_url, new_url]
        assert app.document == new_doc
        assert load_config(path) == AppConfig(90, "url", new_url)

        # Switching to Wikipedia via the UI persists the source mode and keeps the last URL.
        assert await pilot.click("#load_wiki") is True
        await settle(app, pilot)
        assert app.document == ALT_DOC
        assert load_config(path) == AppConfig(90, "wikipedia", new_url)


async def test_local_file_loading_and_source_switching_persist_settings(
    tmp_path: Path, fake_clock: Any
) -> None:
    clock = fake_clock()
    sample = tmp_path / "texts" / "passage.txt"
    sample.parent.mkdir()
    sample.write_text("placeholder", encoding="utf-8")
    file_doc = TextDocument(
        text=("local file source text with enough words " * 60).strip(),
        title="passage.txt",
    )
    wiki = SequenceLoader(DOC, ALT_DOC)
    files = MappingFileLoader({str(sample): file_doc})
    app = build_app(tmp_path, wiki, file_loader=files, clock=clock)
    path = config_path(tmp_path)
    async with app.run_test(size=(120, 32)) as pilot:
        await settle(app, pilot)
        app._file_input.focus()
        await pilot.pause()
        assert isinstance(app.focused, FileInput)

        app._file_input.value = str(sample)
        await pilot.press("enter")
        await settle(app, pilot)

        assert files.calls == [str(sample)]
        assert app.document == file_doc
        assert app.session is not None
        assert app.session.target == select_target(file_doc.text, 60)
        assert app.session.typed == ""
        assert "Файл · passage.txt" in header_text(app)
        assert app._notice.display is False
        assert app._retry_button.display is False
        assert isinstance(app.focused, TypingWorkspace)
        assert load_config(path) == AppConfig(
            duration_seconds=60,
            source_mode="file",
            custom_url="",
            language="en",
            custom_file=str(sample),
        )

        assert await pilot.click("#load_wiki") is True
        await settle(app, pilot)
        assert wiki.calls == 2
        assert app.document == ALT_DOC
        assert "Wikipedia EN · «Вторая статья»" in header_text(app)
        assert load_config(path) == AppConfig(
            duration_seconds=60,
            source_mode="wikipedia",
            custom_url="",
            language="en",
            custom_file=str(sample),
        )


async def test_local_file_failure_keeps_old_text_and_retry_uses_edited_path(
    tmp_path: Path, fake_clock: Any
) -> None:
    clock = fake_clock()
    bad_path = tmp_path / "bad.txt"
    bad_path.write_text("bad", encoding="utf-8")
    good_path = tmp_path / "good.txt"
    good_path.write_text("good", encoding="utf-8")
    good_doc = TextDocument(
        text=("good text from another local file " * 80).strip(),
        title="good.txt",
    )
    files = MappingFileLoader(
        {
            str(bad_path): SourceError("Не удалось прочитать файл: нет доступа."),
            str(good_path): good_doc,
        }
    )
    app = build_app(tmp_path, SequenceLoader(DOC), file_loader=files, clock=clock)
    path = config_path(tmp_path)
    async with app.run_test(size=(120, 32)) as pilot:
        await settle(app, pilot)
        old_document = app.document
        old_target = app.session.target  # type: ignore[union-attr]

        app._file_input.focus()
        await pilot.pause()
        app._file_input.value = str(bad_path)
        await pilot.press("enter")
        await settle(app, pilot)

        assert app.phase is Phase.READY
        assert files.calls == [str(bad_path)]
        assert app.document is old_document
        assert app.session is not None
        assert app.session.target == old_target
        assert app._notice.display is True
        assert "нет доступа" in notice_text(app)
        assert app._retry_button.display is True
        assert app._retry_button.disabled is False
        assert isinstance(app.focused, FileInput)
        assert not path.exists()

        assert await pilot.click("#retry_load") is True
        await settle(app, pilot)
        assert files.calls == [str(bad_path), str(bad_path)]
        assert app.document is old_document
        assert app._notice.display is True
        assert isinstance(app.focused, FileInput)

        app._file_input.value = str(good_path)
        assert await pilot.click("#retry_load") is True
        await settle(app, pilot)
        assert files.calls == [str(bad_path), str(bad_path), str(good_path)]
        assert app.document == good_doc
        assert app.session is not None
        assert app.session.target == select_target(good_doc.text, 60)
        assert app._notice.display is False
        assert app._retry_button.display is False
        assert "Файл · good.txt" in header_text(app)
        assert isinstance(app.focused, TypingWorkspace)
        assert load_config(path) == AppConfig(
            duration_seconds=60,
            source_mode="file",
            custom_url="",
            language="en",
            custom_file=str(good_path),
        )


async def test_invalid_or_missing_file_input_shows_error_without_loading(
    tmp_path: Path, fake_clock: Any
) -> None:
    clock = fake_clock()
    files = MappingFileLoader({})
    app = build_app(tmp_path, SequenceLoader(DOC), file_loader=files, clock=clock)
    async with app.run_test(size=(120, 32)) as pilot:
        await settle(app, pilot)
        old_target = app.session.target  # type: ignore[union-attr]
        app._file_input.focus()
        await pilot.pause()

        app._file_input.value = str(tmp_path / "missing.txt")
        await pilot.press("enter")
        await pilot.pause()

        assert files.calls == []
        assert app.phase is Phase.READY
        assert app.session is not None
        assert app.session.target == old_target
        assert app._notice.display is True
        assert "не найден" in notice_text(app)
        assert app._retry_button.display is True
        assert isinstance(app.focused, FileInput)
        assert not config_path(tmp_path).exists()

        app._file_input.value = "   "
        await pilot.press("enter")
        await pilot.pause()
        assert files.calls == []
        assert "путь" in notice_text(app).lower()
        assert isinstance(app.focused, FileInput)


async def test_initial_local_file_failure_focuses_file_field_and_allows_new_path(
    tmp_path: Path, fake_clock: Any
) -> None:
    clock = fake_clock()
    bad_path = tmp_path / "bad.txt"
    bad_path.write_text("bad", encoding="utf-8")
    good_path = tmp_path / "good.txt"
    good_path.write_text("good", encoding="utf-8")
    good_doc = TextDocument(
        text=("fresh text after fixing the local file path " * 80).strip(),
        title="good.txt",
    )
    files = MappingFileLoader(
        {
            str(bad_path): SourceError("Файл недоступен."),
            str(good_path): good_doc,
        }
    )
    stored = AppConfig(
        duration_seconds=60,
        source_mode="file",
        custom_url="",
        language="en",
        custom_file=str(bad_path),
    )
    app = build_app(tmp_path, SequenceLoader(DOC), file_loader=files, config=stored, clock=clock)
    path = config_path(tmp_path)
    async with app.run_test(size=(120, 32)) as pilot:
        await settle(app, pilot)

        assert app.phase is Phase.ERROR
        assert app._error_panel.display is True
        assert "Файл недоступен." in static_text(app, "#error_message")
        assert isinstance(app.focused, FileInput)
        assert app._file_input.value == str(bad_path)
        assert app._file_input.disabled is False
        assert app._retry_button.display is True
        assert app._retry_button.disabled is False
        assert files.calls == [str(bad_path)]
        assert not path.exists()

        app._file_input.value = str(good_path)
        await pilot.press("enter")
        await settle(app, pilot)
        assert files.calls == [str(bad_path), str(good_path)]
        assert app.phase is Phase.READY
        assert app.document == good_doc
        assert app._error_panel.display is False
        assert app._retry_button.display is False
        assert isinstance(app.focused, TypingWorkspace)
        assert "Файл · good.txt" in header_text(app)
        assert load_config(path) == AppConfig(
            duration_seconds=60,
            source_mode="file",
            custom_url="",
            language="en",
            custom_file=str(good_path),
        )


async def test_f5_and_new_text_reload_current_local_file(tmp_path: Path, fake_clock: Any) -> None:
    clock = fake_clock()
    sample = tmp_path / "sample.txt"
    sample.write_text("abc", encoding="utf-8")
    file_doc = TextDocument(text="abc", title="sample.txt")
    files = MappingFileLoader({str(sample): file_doc})
    stored = AppConfig(
        duration_seconds=60,
        source_mode="file",
        custom_url="",
        language="en",
        custom_file=str(sample),
    )
    app = build_app(tmp_path, SequenceLoader(DOC), file_loader=files, config=stored, clock=clock)
    path = config_path(tmp_path)
    async with app.run_test(size=(120, 32)) as pilot:
        await settle(app, pilot)
        assert files.calls == [str(sample)]
        assert app.document == file_doc
        assert app.session is not None
        assert app.session.target == "abc"
        assert "Файл · sample.txt" in header_text(app)
        assert not path.exists()

        await pilot.press("a", "b", "c")
        await pilot.pause()
        assert isinstance(app.screen, ResultScreen)
        await pilot.press("f5")
        await settle(app, pilot)
        assert files.calls == [str(sample), str(sample)]
        assert app.phase is Phase.READY
        assert app.document == file_doc
        assert app.session is not None
        assert app.session.target == "abc"
        assert isinstance(app.focused, TypingWorkspace)
        assert not path.exists()

        await pilot.press("f5")
        await settle(app, pilot)
        assert files.calls == [str(sample), str(sample), str(sample)]
        assert app.phase is Phase.READY
        assert app.document == file_doc
        assert isinstance(app.focused, TypingWorkspace)
        assert "Файл · sample.txt" in header_text(app)
        assert not path.exists()


async def test_cli_file_override_is_not_persisted_until_ui_file_change(
    tmp_path: Path, fake_clock: Any
) -> None:
    clock = fake_clock()
    saved_path = tmp_path / "saved.txt"
    saved_path.write_text("saved", encoding="utf-8")
    cli_path = tmp_path / "cli.txt"
    cli_path.write_text("cli", encoding="utf-8")
    new_path = tmp_path / "new.txt"
    new_path.write_text("new", encoding="utf-8")
    cli_doc = TextDocument(
        text=("cli override file text " * 80).strip(),
        title="cli.txt",
    )
    new_doc = TextDocument(
        text=("new file text " * 80).strip(),
        title="new.txt",
    )
    files = MappingFileLoader({str(cli_path): cli_doc, str(new_path): new_doc})
    stored = AppConfig(
        duration_seconds=60,
        source_mode="wikipedia",
        custom_url="",
        language="en",
        custom_file=str(saved_path),
    )
    effective = AppConfig(
        duration_seconds=60,
        source_mode="file",
        custom_url="",
        language="en",
        custom_file=str(cli_path),
    )
    app = build_app(
        tmp_path,
        SequenceLoader(ALT_DOC),
        file_loader=files,
        config=effective,
        saved_config=stored,
        clock=clock,
    )
    path = config_path(tmp_path)
    async with app.run_test(size=(120, 32)) as pilot:
        await settle(app, pilot)
        assert app.document == cli_doc
        assert files.calls == [str(cli_path)]
        assert not path.exists()

        assert await pilot.click("#time_up") is True
        await pilot.pause()
        assert load_config(path) == AppConfig(
            duration_seconds=90,
            source_mode="wikipedia",
            custom_url="",
            language="en",
            custom_file=str(saved_path),
        )

        app._file_input.value = str(new_path)
        assert await pilot.click("#load_file") is True
        await settle(app, pilot)
        assert files.calls == [str(cli_path), str(new_path)]
        assert app.document == new_doc
        assert "Файл · new.txt" in header_text(app)
        assert load_config(path) == AppConfig(
            duration_seconds=90,
            source_mode="file",
            custom_url="",
            language="en",
            custom_file=str(new_path),
        )


async def test_default_file_loader_uses_fetch_file_text(
    tmp_path: Path, monkeypatch: Any, fake_clock: Any
) -> None:
    clock = fake_clock()
    sample = tmp_path / "sample.txt"
    sample.write_text("Текст", encoding="utf-8")
    calls: list[str] = []

    def fake_fetch_file_text(path: str, *, ui_language: object = "auto") -> TextDocument:
        calls.append(path)
        return DOC

    monkeypatch.setattr("typspeed.app.fetch_file_text", fake_fetch_file_text)
    app = TypspeedApp(
        config=AppConfig(
            duration_seconds=60,
            source_mode="file",
            custom_url="",
            language="en",
            custom_file=str(sample),
        ),
        config_path=tmp_path / "config.toml",
        clock=clock,
    )
    async with app.run_test(size=(120, 32)) as pilot:
        await settle(app, pilot)
        assert calls == [str(sample)]
        assert app.document == DOC
        assert "Файл · Тестовая статья" in header_text(app)


async def test_file_field_focus_blocks_arrows_and_escape_returns_to_workspace(
    tmp_path: Path, fake_clock: Any
) -> None:
    clock = fake_clock()
    app = build_app(tmp_path, SequenceLoader(DOC), clock=clock)
    async with app.run_test(size=(120, 32)) as pilot:
        await settle(app, pilot)
        app._file_input.focus()
        await pilot.pause()
        assert isinstance(app.focused, FileInput)
        actions = active_actions(app)
        assert "leave_url_input" in actions
        assert "duration_up" not in actions
        assert "new_text" in actions

        await pilot.press("left")
        await pilot.press("right")
        await pilot.pause()
        assert app.config.duration_seconds == 60
        assert isinstance(app.focused, FileInput)

        await pilot.press("escape")
        await pilot.pause()
        assert isinstance(app.focused, TypingWorkspace)
        assert app.phase is Phase.READY


async def test_f5_reloads_current_source_without_changing_saved_settings(
    tmp_path: Path, fake_clock: Any
) -> None:
    clock = fake_clock()
    wiki = SequenceLoader(DOC, ALT_DOC)
    app = build_app(tmp_path, wiki, clock=clock)
    async with app.run_test(size=(120, 32)) as pilot:
        await settle(app, pilot)
        assert app.document == DOC

        await pilot.press("f5")
        await settle(app, pilot)
        assert wiki.calls == 2
        assert app.document == ALT_DOC
        assert app.session is not None
        assert app.session.target == select_target(ALT_POOL, 60)
        assert app.session.typed == ""
        assert app.phase is Phase.READY
        assert "«Вторая статья»" in header_text(app)
        assert isinstance(app.focused, TypingWorkspace)
        assert not config_path(tmp_path).exists()


async def test_duration_change_persists_even_when_config_cannot_be_written(
    tmp_path: Path, fake_clock: Any
) -> None:
    clock = fake_clock()
    # Point config_path at an existing directory so save_config raises ConfigError.
    directory = tmp_path / "config-dir"
    directory.mkdir()
    app = TypspeedApp(
        config=AppConfig(),
        config_path=directory,
        wikipedia_loader=SequenceLoader(DOC),
        clock=clock,
    )
    async with app.run_test(size=(120, 32)) as pilot:
        await settle(app, pilot)
        await pilot.press("right")
        await pilot.pause()
        assert app.config.duration_seconds == 90
        assert app.session is not None
        assert app.session.duration_seconds == 90
        assert app.phase is Phase.READY


# ---------------------------------------------------------------------------
# Statistics and progress
# ---------------------------------------------------------------------------


async def test_completed_test_is_saved_and_stats_are_visible_in_results_and_workspace(
    tmp_path: Path, fake_clock: Any
) -> None:
    clock = fake_clock()
    fixed_time = datetime(2026, 12, 28, 10, 15, tzinfo=timezone.utc)
    wiki = SequenceLoader(SHORT_DOC, NEXT_DOC)
    app = build_app(
        tmp_path,
        wiki,
        clock=clock,
        wall_clock=lambda: fixed_time,
    )
    async with app.run_test(size=(120, 32)) as pilot:
        await settle(app, pilot)
        assert "Прогресс —" in header_text(app)
        assert "show_stats" in active_actions(app)

        await pilot.press("a")
        await pilot.pause()
        assert "Прогресс 33%" in header_text(app)
        clock.advance(10.0)
        await pilot.press("b", "c")
        await pilot.pause()

        assert isinstance(app.screen, ResultScreen)
        assert "Прогресс: 100%" in static_text(app, "#result-detail")
        assert "F2 — статистика" in static_text(app, "#result-hint")
        assert len(app.stats) == 1
        attempt = app.stats[0]
        assert attempt.completed_at == "2026-12-28T10:15:00+00:00"
        assert attempt.source == "Wikipedia EN · «Короткая статья»"
        assert attempt.finish_reason == "text_complete"
        assert attempt.duration_seconds == 60
        assert attempt.elapsed_seconds == 10.0
        assert attempt.net_cpm == 18.0
        assert attempt.gross_cpm == 18.0
        assert attempt.accuracy == 100.0
        assert attempt.typed_total == 3
        assert attempt.correct_final == 3
        assert attempt.typed_final == 3
        assert attempt.target_length == 3
        assert app.stats_path == tmp_path / "stats.toml"
        assert load_stats(app.stats_path) == app.stats

        await pilot.press("f2")
        await pilot.pause()
        assert isinstance(app.screen, StatsScreen)
        assert static_text(app, "#stats-title") == "Статистика и прогресс"
        assert "Сохранено тестов: 1" in static_text(app, "#stats-subtitle")
        assert static_text(app, "#stats-count") == "1"
        assert static_text(app, "#stats-total-time") == "10 с"
        assert static_text(app, "#stats-average-net") == "18.0"
        assert static_text(app, "#stats-best-net") == "18.0"
        assert static_text(app, "#stats-average-accuracy") == "100.0%"
        assert static_text(app, "#stats-progress") == "—"
        assert "#  1" in static_text(app, "#stats-chart")
        assert "18.0" in static_text(app, "#stats-chart")
        assert "Короткая статья" in static_text(app, "#stats-history")
        assert "Пройдите ещё один тест" in static_text(app, "#stats-trend")

        await pilot.press("escape")
        await pilot.pause()
        assert isinstance(app.screen, ResultScreen)

        await pilot.press("f5")
        await settle(app, pilot)
        assert wiki.calls == 2
        assert app.document == NEXT_DOC
        assert app.session is not None
        assert app.session.target == "xyz"

        await pilot.press("f2")
        await pilot.pause()
        assert isinstance(app.screen, StatsScreen)
        assert static_text(app, "#stats-count") == "1"
        assert "Короткая статья" in static_text(app, "#stats-history")
        await pilot.press("escape")
        await pilot.pause()
        assert not isinstance(app.screen, StatsScreen)
        assert isinstance(app.focused, TypingWorkspace)


async def test_stats_screen_loads_saved_history_and_shows_aggregate_progress(
    tmp_path: Path, fake_clock: Any
) -> None:
    attempts = (
        stored_attempt(
            completed_at="2026-12-28T10:00:00+00:00",
            net_cpm=100.0,
            accuracy=90.0,
            elapsed_seconds=30.0,
        ),
        stored_attempt(
            completed_at="2026-12-28T10:05:00+00:00",
            net_cpm=150.0,
            accuracy=95.0,
            elapsed_seconds=60.0,
        ),
        stored_attempt(
            completed_at="2026-12-28T10:10:00+00:00",
            source="Файл · article.txt",
            net_cpm=210.0,
            accuracy=100.0,
            elapsed_seconds=90.0,
        ),
    )
    save_stats(attempts, tmp_path / "stats.toml")
    app = build_app(tmp_path, SequenceLoader(DOC), clock=fake_clock())
    async with app.run_test(size=(120, 32)) as pilot:
        await settle(app, pilot)
        assert app.stats == attempts

        await pilot.press("f2")
        await pilot.pause()
        assert isinstance(app.screen, StatsScreen)
        assert static_text(app, "#stats-count") == "3"
        assert static_text(app, "#stats-total-time") == "3 мин"
        assert static_text(app, "#stats-average-net") == "153.3"
        assert static_text(app, "#stats-best-net") == "210.0"
        assert static_text(app, "#stats-average-accuracy") == "95.0%"
        assert static_text(app, "#stats-progress") == "+60.0 CPM"
        assert (
            static_text(app, "#stats-trend")
            == "К прошлому тесту: +60.0 CPM · к первому: +110.0 CPM"
        )
        stats_labels = [str(widget.content) for widget in app.screen.query(".metric-label")]
        assert stats_labels == [
            "Тестов",
            "Время",
            "Средняя чистая скорость",
            "Лучшая чистая скорость",
            "Средняя точность",
            "Динамика",
        ]
        assert static_text(app, ".stats-section-title") == "Динамика чистой скорости"
        chart = static_text(app, "#stats-chart")
        assert "#  1" in chart
        assert "#  2" in chart
        assert "#  3" in chart
        assert "100.0" in chart
        assert "210.0" in chart
        history = static_text(app, "#stats-history")
        assert "Чистые символы/мин" in history.splitlines()[0]
        assert "Net CPM" not in history
        assert "Файл · article.txt" in history
        assert history.splitlines()[1].lstrip().startswith("3 ")

        await pilot.press("f2")
        await pilot.pause()
        assert not isinstance(app.screen, StatsScreen)
        assert isinstance(app.focused, TypingWorkspace)

        await pilot.press("f2")
        await pilot.pause()
        assert isinstance(app.screen, StatsScreen)
        assert await pilot.click("#stats-close") is True
        await pilot.pause()
        assert not isinstance(app.screen, StatsScreen)
        assert isinstance(app.focused, TypingWorkspace)


async def test_stats_key_is_disabled_during_running_test_and_available_from_results(
    tmp_path: Path, fake_clock: Any
) -> None:
    clock = fake_clock()
    app = build_app(tmp_path, SequenceLoader(DOC), clock=clock)
    async with app.run_test(size=(120, 32)) as pilot:
        await settle(app, pilot)
        assert "show_stats" in active_actions(app)

        await pilot.press("a")
        await pilot.pause()
        assert app.phase is Phase.RUNNING
        assert "show_stats" not in active_actions(app)
        await pilot.press("f2")
        await pilot.pause()
        assert not isinstance(app.screen, StatsScreen)

        await pilot.press("escape")
        await pilot.pause()
        assert isinstance(app.screen, ResultScreen)
        await pilot.press("f2")
        await pilot.pause()
        assert isinstance(app.screen, StatsScreen)
        assert static_text(app, "#stats-count") == "1"

        await pilot.press("escape")
        await pilot.pause()
        assert isinstance(app.screen, ResultScreen)
        await pilot.press("escape")
        await pilot.pause()
        assert not isinstance(app.screen, ResultScreen)


async def test_stats_write_failure_keeps_in_memory_stats_and_shows_warning(
    tmp_path: Path, fake_clock: Any
) -> None:
    blocker = tmp_path / "blocker"
    blocker.write_text("not a directory", encoding="utf-8")
    stats_path = blocker / "stats.toml"
    app = build_app(
        tmp_path,
        SequenceLoader(SHORT_DOC),
        clock=fake_clock(),
        stats_path=stats_path,
    )
    notifications: list[str] = []

    async with app.run_test(size=(120, 32)) as pilot:
        notifications.clear()
        app.notify = lambda message, **kwargs: notifications.append(message)  # type: ignore[method-assign]
        await settle(app, pilot)
        await pilot.press("a", "b", "c")
        await pilot.pause()

        assert isinstance(app.screen, ResultScreen)
        assert len(app.stats) == 1
        assert not stats_path.exists()
        assert len(notifications) == 1
        assert "Не удалось сохранить статистику" in notifications[0]
        assert "stats.toml" in notifications[0]

        await pilot.press("f2")
        await pilot.pause()
        assert isinstance(app.screen, StatsScreen)
        assert static_text(app, "#stats-count") == "1"


async def test_result_stats_button_works_with_mouse(tmp_path: Path, fake_clock: Any) -> None:
    app = build_app(
        tmp_path,
        SequenceLoader(SHORT_DOC),
        clock=fake_clock(),
        wall_clock=lambda: datetime(2026, 12, 28, 12, 0, tzinfo=timezone.utc),
    )
    async with app.run_test(size=(120, 32)) as pilot:
        await settle(app, pilot)
        await pilot.press("a", "b", "c")
        await pilot.pause()
        assert isinstance(app.screen, ResultScreen)

        assert await pilot.click("#result-stats") is True
        await pilot.pause()
        assert isinstance(app.screen, StatsScreen)
        assert static_text(app, "#stats-count") == "1"

        assert await pilot.click("#stats-close") is True
        await pilot.pause()
        assert isinstance(app.screen, ResultScreen)


async def test_stats_screen_empty_state_and_no_file_created(
    tmp_path: Path, fake_clock: Any
) -> None:
    app = build_app(tmp_path, SequenceLoader(DOC), clock=fake_clock())
    async with app.run_test(size=(120, 32)) as pilot:
        await settle(app, pilot)
        await pilot.press("f2")
        await pilot.pause()

        assert isinstance(app.screen, StatsScreen)
        assert static_text(app, "#stats-title") == "Статистика и прогресс"
        assert static_text(app, "#stats-empty") == "Пока нет завершённых тестов."
        assert "Завершите первый тест" in static_text(app, "#stats-empty-hint")
        assert len(app.screen.query("#stats-summary")) == 0
        assert not app.stats_path.exists()

        await pilot.press("escape")
        await pilot.pause()
        assert not isinstance(app.screen, StatsScreen)
        assert isinstance(app.focused, TypingWorkspace)


# ---------------------------------------------------------------------------
# Interface localization
# ---------------------------------------------------------------------------


async def test_explicit_ui_language_overrides_system_locale_in_ui(
    tmp_path: Path, fake_clock: Any
) -> None:
    app = build_app(
        tmp_path,
        SequenceLoader(DOC),
        config=AppConfig(ui_language="en"),
        clock=fake_clock(),
    )
    async with app.run_test(size=(120, 32)) as pilot:
        await settle(app, pilot)

        assert app.ui_language == "en"
        assert app.sub_title == "Typing Speed Tester"
        assert app._target_pane.border_title == "Text to type"
        header = header_text(app)
        assert 'Wikipedia EN · "Тестовая статья"' in header
        assert "Time 1:00" in header
        assert "Net CPM —" in header
        assert "Accuracy —" in header
        assert "Progress —" in header
        assert "Время" not in header
        assert str(app._controls_hint.content) == "Start typing · Tab — URL / file"

        labels = [str(widget.content) for widget in app.query(".control_label")]
        assert labels == ["Time", "URL", "File"]
        assert str(app._time_down.label) == "−30 s"
        assert str(app._time_up.label) == "+30 s"
        assert str(app._load_button.label) == "Load"
        assert str(app._wiki_button.label) == "Wikipedia"
        assert str(app._retry_button.label) == "Retry"
        assert str(app._load_file_button.label) == "Open"

        descriptions = active_binding_descriptions(app)
        assert descriptions["show_stats"] == "Statistics"
        assert descriptions["new_text"] == "Another text"
        assert descriptions["duration_down"] == "−30 s"
        assert descriptions["duration_up"] == "+30 s"
        assert descriptions["quit"] == "Quit"


async def test_auto_ui_language_follows_system_locale_and_allows_explicit_override(
    tmp_path: Path, fake_clock: Any, monkeypatch: Any
) -> None:
    monkeypatch.setenv("LANG", "en_US.UTF-8")
    app_en = build_app(
        tmp_path,
        SequenceLoader(DOC),
        config=AppConfig(ui_language="auto"),
        clock=fake_clock(),
    )
    async with app_en.run_test(size=(120, 32)) as pilot:
        await settle(app_en, pilot)
        assert app_en.ui_language == "en"
        assert "Time 1:00" in header_text(app_en)
        assert "Accuracy —" in header_text(app_en)

    app_ru = build_app(
        tmp_path,
        SequenceLoader(DOC),
        config=AppConfig(ui_language="ru"),
        clock=fake_clock(),
    )
    async with app_ru.run_test(size=(120, 32)) as pilot:
        await settle(app_ru, pilot)
        assert app_ru.ui_language == "ru"
        assert "Время 1:00" in header_text(app_ru)
        assert "Точность —" in header_text(app_ru)


async def test_english_loading_panel_and_initial_error_ui(tmp_path: Path, fake_clock: Any) -> None:
    gate = asyncio.Event()

    async def gated_loader() -> TextDocument:
        await gate.wait()
        return DOC

    app = build_app(
        tmp_path,
        gated_loader,
        config=AppConfig(ui_language="en"),
        clock=fake_clock(),
    )
    async with app.run_test(size=(120, 32)) as pilot:
        await pilot.pause(0.05)
        assert "Loading text…" in header_text(app)
        assert static_text(app, ".loading-label") == "Loading text…"
        gate.set()
        await settle(app, pilot)

    async def failing_url_loader(url: str) -> TextDocument:
        raise SourceError("Network unavailable.")

    error_config = AppConfig(
        source_mode="url",
        custom_url="https://example.com/article",
        ui_language="en",
    )
    error_app = build_app(
        tmp_path,
        SequenceLoader(DOC),
        url_loader=failing_url_loader,
        config=error_config,
        clock=fake_clock(),
    )
    async with error_app.run_test(size=(120, 32)) as pilot:
        await settle(error_app, pilot)
        assert error_app.phase is Phase.ERROR
        assert static_text(error_app, ".error-title") == "Could not load text"
        assert static_text(error_app, "#error_message") == "Network unavailable."
        assert static_text(error_app, ".error-hint") == "Fix the URL or file path and try again."
        assert "Source not loaded" in header_text(error_app)
        assert "Time 1:00" in header_text(error_app)
        assert str(error_app._controls_hint.content) == "Fix the URL or press Retry"
        assert str(error_app._retry_button.label) == "Retry"


async def test_english_results_and_statistics_screens(tmp_path: Path, fake_clock: Any) -> None:
    clock = fake_clock()
    app = build_app(
        tmp_path,
        SequenceLoader(SHORT_DOC, NEXT_DOC),
        config=AppConfig(ui_language="en"),
        clock=clock,
    )
    async with app.run_test(size=(120, 32)) as pilot:
        await settle(app, pilot)
        await pilot.press("a")
        await pilot.pause()
        clock.advance(10.0)
        await pilot.press("b", "c")
        await pilot.pause()

        assert isinstance(app.screen, ResultScreen)
        assert static_text(app, "#result-title") == "Test complete"
        assert static_text(app, "#result-reason") == "Text completed"
        metric_labels = [str(widget.content) for widget in app.screen.query(".metric-label")]
        assert metric_labels == ["Net CPM", "Gross CPM", "Accuracy", "Time"]
        detail = static_text(app, "#result-detail")
        assert "Correct: 3 of 3" in detail
        assert "Keystrokes: 3" in detail
        assert "Progress: 100%" in detail
        assert static_text(app, "#result-hint") == (
            "Enter — continue · F5 — new text\nF2 — statistics · Esc — close"
        )
        assert app.screen.query_one("#result-retry", Button).variant == "primary"
        assert app.screen.query_one("#result-new", Button).variant == "default"
        result_buttons = {
            button_id: str(app.screen.query_one(button_id, Button).label)
            for button_id in (
                "#result-new",
                "#result-retry",
                "#result-stats",
                "#result-close",
            )
        }
        assert result_buttons == {
            "#result-new": "New text",
            "#result-retry": "Continue",
            "#result-stats": "Statistics",
            "#result-close": "Close",
        }
        descriptions = active_binding_descriptions(app)
        assert descriptions["new_text"] == "New text"
        assert descriptions["retry"] == "Continue"
        assert descriptions["show_stats"] == "Statistics"
        assert descriptions["close"] == "Close"

        await pilot.press("f2")
        await pilot.pause()
        assert isinstance(app.screen, StatsScreen)
        assert static_text(app, "#stats-title") == "Statistics and progress"
        assert static_text(app, "#stats-subtitle") == ("Tests saved: 1 · stored locally")
        stats_labels = [str(widget.content) for widget in app.screen.query(".metric-label")]
        assert stats_labels == [
            "Tests",
            "Time",
            "Average Net CPM",
            "Best Net CPM",
            "Average accuracy",
            "Change",
        ]
        assert static_text(app, "#stats-total-time") == "10 s"
        assert static_text(app, "#stats-progress") == "—"
        assert static_text(app, "#stats-trend") == ("Complete one more test to see progress.")
        assert static_text(app, ".stats-section-title") == "Net CPM progress"
        chart = static_text(app, "#stats-chart")
        assert "#  1" in chart and "18.0" in chart
        history = static_text(app, "#stats-history")
        assert "Date" in history
        assert "Acc." in history
        assert "Source" in history
        assert 'Wikipedia EN · "Короткая статья"' in history
        assert "Источник" not in history
        assert str(app.screen.query_one("#stats-close", Button).label) == "Close"
        assert static_text(app, "#stats-hint") == "Esc or F2 — close"
        assert active_binding_descriptions(app)["close"] == "Close"


async def test_english_empty_statistics_screen(tmp_path: Path, fake_clock: Any) -> None:
    app = build_app(
        tmp_path,
        SequenceLoader(DOC),
        config=AppConfig(ui_language="en"),
        clock=fake_clock(),
    )
    async with app.run_test(size=(120, 32)) as pilot:
        await settle(app, pilot)
        await pilot.press("f2")
        await pilot.pause()

        assert isinstance(app.screen, StatsScreen)
        assert static_text(app, "#stats-title") == "Statistics and progress"
        assert static_text(app, "#stats-empty") == "No completed tests yet."
        assert static_text(app, "#stats-empty-hint") == (
            "Complete your first test to see summary metrics, "
            "a progress chart, and your results history here."
        )
        assert len(app.screen.query("#stats-summary")) == 0
        assert not app.stats_path.exists()


async def test_english_config_and_stats_write_warnings(tmp_path: Path, fake_clock: Any) -> None:
    config_directory = tmp_path / "config-dir"
    config_directory.mkdir()
    blocker = tmp_path / "blocker"
    blocker.write_text("not a directory", encoding="utf-8")
    stats_path = blocker / "stats.toml"

    app = TypspeedApp(
        config=AppConfig(ui_language="en"),
        config_path=config_directory,
        wikipedia_loader=SequenceLoader(SHORT_DOC),
        clock=fake_clock(),
        stats_path=stats_path,
    )
    notifications: list[str] = []
    async with app.run_test(size=(120, 32)) as pilot:
        app.notify = lambda message, **kwargs: notifications.append(message)  # type: ignore[method-assign]
        await settle(app, pilot)
        await pilot.press("right")
        await pilot.pause()
        assert notifications[-1].startswith("Could not save settings")
        assert str(config_directory) in notifications[-1]

        notifications.clear()
        await pilot.press("a", "b", "c")
        await pilot.pause()
        assert isinstance(app.screen, ResultScreen)
        assert notifications
        assert notifications[0].startswith("Could not save statistics")
        assert "stats.toml" in notifications[0]
