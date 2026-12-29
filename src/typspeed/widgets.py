"""Textual widgets and pure rendering helpers for Typspeed."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace

from rich.cells import cell_len
from rich.segment import Segment
from rich.style import Style
from rich.text import Text
from textual import events
from textual.app import ComposeResult
from textual.binding import Binding, BindingsMap
from textual.containers import Container, Grid, Horizontal, Vertical, VerticalScroll
from textual.geometry import Size
from textual.screen import ModalScreen
from textual.scroll_view import ScrollView
from textual.strip import Strip
from textual.widget import Widget
from textual.widgets import Button, Input, LoadingIndicator, Static

from .localization import resolve_ui_language, translate
from .stats import (
    AttemptRecord,
    format_attempt_time,
    format_cpm_delta,
    format_total_time,
    summarize_attempts,
)
from .typing import FinishReason, Metrics, format_accuracy, format_cpm, format_elapsed

# ---------------------------------------------------------------------------
# Visual styles for the typing pane
# ---------------------------------------------------------------------------

TARGET_UNTYPED_STYLE = Style(dim=True)
TARGET_CORRECT_STYLE = Style(color="green", bold=True)
TARGET_ERROR_STYLE = Style(color="red", bold=True)
TARGET_ERROR_SPACE_STYLE = Style(bgcolor="red")
CURSOR_STYLE = Style(reverse=True, bold=True)


def localize_bindings(
    bindings_map: BindingsMap,
    action_keys: Mapping[str, str],
    language: object = "auto",
) -> None:
    """Replace descriptions of selected bindings with localized messages."""
    resolved = resolve_ui_language(language)
    for key, key_bindings in list(bindings_map.key_to_bindings.items()):
        updated: list[Binding] = []
        for binding in key_bindings:
            message_key = action_keys.get(binding.action)
            if message_key is None:
                updated.append(binding)
            else:
                updated.append(
                    replace(
                        binding,
                        description=translate(resolved, message_key),
                    )
                )
        bindings_map.key_to_bindings[key] = updated


@dataclass(frozen=True)
class WrappedLine:
    """A half-open range of character indices shown on one visual line."""

    start: int
    end: int


def wrap_indices(target: str, typed: str, width: int) -> list[WrappedLine]:
    """Wrap target characters into visual lines of at most ``width`` cells.

    The slot width for a position is the wider of the target character and the
    character the user put there, so wrapping stays stable when a wide character
    is typed instead of a narrow one.
    """
    safe_width = max(1, width)
    if not target:
        return [WrappedLine(0, 0)]

    lines: list[WrappedLine] = []
    line_start = 0
    used = 0
    typed_length = len(typed)
    for index, target_char in enumerate(target):
        char_width = max(1, cell_len(target_char))
        if index < typed_length:
            char_width = max(char_width, max(1, cell_len(typed[index])))
        if used > 0 and used + char_width > safe_width:
            lines.append(WrappedLine(line_start, index))
            line_start = index
            used = 0
        used += char_width
    lines.append(WrappedLine(line_start, len(target)))
    return lines


def locate_position(
    lines: Sequence[WrappedLine],
    index: int,
    target: str,
    typed: str = "",
) -> tuple[int, int]:
    """Return the visual ``(line, column)`` of a logical character index."""
    if not lines:
        return 0, 0
    last_index = len(lines) - 1
    for line_no, line in enumerate(lines):
        in_line = line.start <= index < line.end
        at_end_of_last = line_no == last_index and index == line.end
        if in_line or at_end_of_last:
            column = 0
            for position in range(line.start, min(index, line.end)):
                width = max(1, cell_len(target[position]))
                if position < len(typed):
                    width = max(width, max(1, cell_len(typed[position])))
                column += width
            return line_no, column
    return last_index, 0


def _pad_segments(segments: list[Segment], used_cells: int, width: int) -> Strip:
    total = used_cells
    if total < width:
        segments.append(Segment(" " * (width - total)))
        total = width
    return Strip(segments, total)


def build_target_strip(
    line: WrappedLine,
    target: str,
    typed: str,
    cursor: int,
    cursor_visible: bool,
    width: int,
) -> Strip:
    """Build one visual line for the target-text pane."""
    segments: list[Segment] = []
    used = 0
    typed_length = len(typed)
    for index in range(line.start, line.end):
        expected = target[index]
        expected_width = max(1, cell_len(expected))
        slot = expected_width
        if index < typed_length:
            slot = max(slot, max(1, cell_len(typed[index])))

        if index < typed_length:
            if typed[index] == expected:
                style = TARGET_CORRECT_STYLE
            elif expected == " ":
                style = TARGET_ERROR_SPACE_STYLE
            else:
                style = TARGET_ERROR_STYLE
        elif cursor_visible and index == cursor:
            style = CURSOR_STYLE
        else:
            style = TARGET_UNTYPED_STYLE

        segments.append(Segment(expected, style))
        used += expected_width
        if slot > expected_width:
            extra = slot - expected_width
            segments.append(Segment(" " * extra, style))
            used += extra
    return _pad_segments(segments, used, width)


class TypingPane(ScrollView):
    """A scrollable, line-rendered pane with typing-specific highlighting."""

    can_focus = False

    def __init__(
        self,
        title: str,
        *,
        name: str | None = None,
        id: str | None = None,
        classes: str | None = None,
    ) -> None:
        super().__init__(name=name, id=id, classes=classes)
        self._target = ""
        self._typed = ""
        self._cursor = 0
        self._cursor_visible = False
        self._ranges: list[WrappedLine] = []
        self._lines: list[Strip | None] = []
        self._built_width = 0
        self.border_title = title

    def set_model(
        self,
        target: str,
        typed: str,
        cursor: int,
        cursor_visible: bool,
    ) -> None:
        """Update displayed content, reusing cached wrap and line data when possible."""
        previous_typed = self._typed
        previous_cursor = self._cursor
        target_changed = target != self._target
        self._target = target
        self._typed = typed
        self._cursor = cursor
        self._cursor_visible = cursor_visible
        width = self._available_width()

        if target_changed or width != self._built_width or not self._ranges:
            self._reflow(width)
            return

        change_index = self._single_typed_change(previous_typed, typed)
        if change_index is None:
            self._invalidate_lines(previous_cursor, cursor)
        elif (
            change_index < 0
            or change_index >= len(self._target)
            or self._cell_width(previous_typed, change_index)
            != self._cell_width(typed, change_index)
        ):
            self._reflow(width)
            return
        else:
            self._invalidate_lines(change_index, previous_cursor, cursor)

        cursor_line = self._line_index_for(cursor) if cursor_visible else 0
        self._finish_update(width, cursor_line)

    def _available_width(self) -> int:
        width = self.scrollable_content_region.width
        if width <= 0:
            width = self.content_size.width
        if width <= 0:
            width = max(1, self.size.width - 4)
        return max(1, width)

    def _reflow(self, width: int) -> None:
        self._ranges = wrap_indices(self._target, self._typed, width)
        self._lines = [None] * len(self._ranges)
        self._built_width = width
        cursor_line = self._line_index_for(self._cursor) if self._cursor_visible else 0
        self._finish_update(width, cursor_line)

    def _rebuild(self) -> None:
        self._reflow(self._available_width())

    def _finish_update(self, width: int, cursor_line: int) -> None:
        self.virtual_size = Size(width, len(self._lines))
        self.refresh()
        self._scroll_to_cursor(cursor_line)

    @staticmethod
    def _single_typed_change(previous: str, current: str) -> int | None:
        """Return the changed index for one append/backspace, None if same, or -1."""
        if current == previous:
            return None
        if len(current) == len(previous) + 1 and current.startswith(previous):
            return len(previous)
        if len(current) == len(previous) - 1 and previous.startswith(current):
            return len(current)
        return -1

    def _cell_width(self, typed: str, index: int) -> int:
        width = max(1, cell_len(self._target[index]))
        if index < len(typed):
            width = max(width, max(1, cell_len(typed[index])))
        return width

    def _line_index_for(self, index: int) -> int:
        if not self._ranges:
            return 0
        last_index = len(self._ranges) - 1
        for line_no, line in enumerate(self._ranges):
            if line.start <= index < line.end or (line_no == last_index and index == line.end):
                return line_no
        return last_index

    def _invalidate_lines(self, *indices: int) -> None:
        for index in indices:
            line_no = self._line_index_for(index)
            if 0 <= line_no < len(self._lines):
                self._lines[line_no] = None

    def _scroll_to_cursor(self, cursor_line: int) -> None:
        viewport = self.scrollable_content_region.height
        if viewport <= 0:
            return
        target = max(0, cursor_line - viewport // 3)
        max_scroll = max(0, len(self._lines) - viewport)
        target = min(target, max_scroll)
        if self.scroll_offset.y != target:
            self.scroll_to(y=target, animate=False, immediate=True)

    def on_resize(self, event: events.Resize) -> None:
        self._rebuild()

    def render_line(self, y: int) -> Strip:
        width = self.scrollable_content_region.width
        if width <= 0:
            width = self._built_width or self.size.width
        if width <= 0:
            return Strip.blank(0, self.rich_style)
        line_index = int(self.scroll_offset.y) + y
        if 0 <= line_index < len(self._lines):
            strip = self._lines[line_index]
            if strip is None:
                line = self._ranges[line_index]
                strip = build_target_strip(
                    line,
                    self._target,
                    self._typed,
                    self._cursor,
                    self._cursor_visible,
                    self._built_width,
                )
                self._lines[line_index] = strip
            return strip.apply_style(self.rich_style).crop_extend(0, width, self.rich_style)
        return Strip.blank(width, self.rich_style)


class TypingWorkspace(Container):
    """Focusable container wrapping the typing pane and forwarding typing keys."""

    can_focus = True

    def __init__(
        self,
        *,
        ui_language: object = "auto",
        name: str | None = None,
        id: str | None = None,
        classes: str | None = None,
    ) -> None:
        super().__init__(name=name, id=id, classes=classes)
        self._ui_language = resolve_ui_language(ui_language)

    def compose(self) -> ComposeResult:
        yield TypingPane(
            translate(self._ui_language, "workspace.title"),
            id="target_pane",
            classes="pane",
        )

    def on_key(self, event: events.Key) -> None:
        handler = getattr(self.app, "handle_typing_key", None)
        if handler is not None and handler(event):
            event.stop()
            event.prevent_default()

    def on_paste(self, event: events.Paste) -> None:
        event.stop()
        event.prevent_default()

    def on_click(self) -> None:
        self.focus()


class HeaderBar(Widget):
    """Single-line header with the Typspeed brand, source label, and metrics."""

    def __init__(self, name: str | None = None, id: str | None = None) -> None:
        super().__init__(name=name, id=id)
        self._source = ""
        self._metrics: tuple[tuple[str, str, str], ...] = ()

    def set_content(self, source: str, metrics: Sequence[tuple[str, str, str]]) -> None:
        """Set the source label and a sequence of (label, value, value_style) metrics."""
        metrics_tuple = tuple(metrics)
        if source == self._source and metrics_tuple == self._metrics:
            return
        self._source = source
        self._metrics = metrics_tuple
        self.refresh()

    def render(self) -> Text:
        width = max(1, self.content_size.width or self.size.width)
        right = Text()
        for index, (label, value, value_style) in enumerate(self._metrics):
            if index:
                right.append("  ")
            if label:
                right.append(f"{label} ", style="dim")
            right.append(value, style=value_style)
        right_length = cell_len(right.plain)

        brand = "Typspeed"
        min_gap = 2
        left_budget = width if right_length == 0 else max(0, width - right_length - min_gap)

        line = Text()
        if left_budget >= len(brand):
            line.append(brand, style="bold cyan")
            remaining = left_budget - len(brand)
            if self._source and remaining >= 4:
                line.append(" · ", style="dim")
                remaining -= 3
                truncated = Text(self._source)
                truncated.truncate(remaining, overflow="ellipsis")
                line.append_text(truncated)
        elif left_budget > 0:
            truncated_brand = Text(brand)
            truncated_brand.truncate(left_budget, overflow="ellipsis")
            line.append_text(truncated_brand)

        if right_length:
            gap = max(min_gap if line.plain else 0, width - cell_len(line.plain) - right_length)
            if gap > 0:
                line.append(" " * gap)
            line.append_text(right)
        return line


class UrlInput(Input):
    """URL text field used in the controls bar."""

    def __init__(self, *, value: str = "", id: str | None = None) -> None:
        super().__init__(
            value=value,
            placeholder="https://example.com/article",
            select_on_focus=True,
            compact=True,
            id=id,
        )


class FileInput(Input):
    """Local file path field used in the controls bar."""

    def __init__(self, *, value: str = "", id: str | None = None) -> None:
        super().__init__(
            value=value,
            placeholder="~/texts/test.txt",
            select_on_focus=True,
            compact=True,
            id=id,
        )


class MouseButton(Button):
    """Clickable button that stays out of the Tab order.

    Keyboard users have dedicated shortcuts for these actions (for example
    ``←``/``→`` for duration and ``Enter``/``Ctrl+R``/``F5``/``Esc`` in the
    results window), so buttons are mouse-only and never steal focus from
    typing.
    """

    can_focus = False


class LoadingPanel(Vertical):
    """Shown while the first text is being downloaded."""

    def __init__(
        self,
        *,
        ui_language: object = "auto",
        name: str | None = None,
        id: str | None = None,
        classes: str | None = None,
    ) -> None:
        super().__init__(name=name, id=id, classes=classes)
        self._ui_language = resolve_ui_language(ui_language)

    def compose(self) -> ComposeResult:
        yield LoadingIndicator()
        yield Static(
            translate(self._ui_language, "loading.active"),
            classes="loading-label",
        )


class ErrorPanel(Vertical):
    """Shown when no text has been loaded yet and loading failed."""

    def __init__(
        self,
        *,
        ui_language: object = "auto",
        name: str | None = None,
        id: str | None = None,
        classes: str | None = None,
    ) -> None:
        super().__init__(name=name, id=id, classes=classes)
        self._ui_language = resolve_ui_language(ui_language)

    def compose(self) -> ComposeResult:
        yield Static(
            translate(self._ui_language, "error.title"),
            classes="error-title",
        )
        yield Static("", id="error_message", classes="error-message")
        yield Static(
            translate(self._ui_language, "error.hint"),
            classes="error-hint",
        )

    def set_message(self, message: str) -> None:
        self.query_one("#error_message", Static).update(message)


def build_progress_lines(
    attempts: Sequence[AttemptRecord],
    *,
    limit: int = 8,
    bar_width: int = 18,
    ui_language: object = "auto",
) -> Text:
    """Render a compact bar chart of recent Net CPM results."""
    recent = list(attempts[-limit:])
    if not recent:
        return Text(
            translate(ui_language, "stats.chart.empty"),
            style="dim",
        )
    peak = max(attempt.net_cpm for attempt in recent)
    first_number = len(attempts) - len(recent) + 1
    lines = Text()
    for offset, attempt in enumerate(recent):
        if offset:
            lines.append("\n")
        number = first_number + offset
        timestamp = format_attempt_time(attempt.completed_at)
        lines.append(f"#{number:>3} ", style="dim")
        lines.append(f"{timestamp:<11} ", style="dim")
        cpm_style = "bold green" if peak > 0 and attempt.net_cpm == peak else None
        lines.append(f"{format_cpm(attempt.net_cpm):>6} ", style=cpm_style)
        if peak > 0:
            filled = int(round(attempt.net_cpm / peak * bar_width))
            if attempt.net_cpm > 0:
                filled = max(1, filled)
            filled = min(bar_width, filled)
        else:
            filled = 0
        lines.append("█" * filled, style="green")
        lines.append("░" * (bar_width - filled), style="dim")
        lines.append(f"  {format_accuracy(attempt.accuracy):>6}", style="cyan")
        lines.append(f"  {format_elapsed(attempt.elapsed_seconds):>8}", style="dim")
    return lines


def build_history_lines(
    attempts: Sequence[AttemptRecord],
    *,
    limit: int = 10,
    source_width: int = 26,
    ui_language: object = "auto",
) -> Text:
    """Render recent attempts as a compact, newest-first text table."""
    language = resolve_ui_language(ui_language)
    recent = list(attempts[-limit:])
    lines = Text()
    number_header = translate(language, "stats.history.number")
    date_header = translate(language, "stats.history.date")
    net_header = translate(language, "common.net_cpm")
    net_width = max(7, cell_len(net_header))
    accuracy_header = translate(language, "stats.history.accuracy")
    source_header = translate(language, "stats.history.source")
    lines.append(
        f"{number_header:>3}  {date_header:<11}  {net_header:>{net_width}}  "
        f"{accuracy_header:>6}  {source_header}",
        style="dim",
    )
    for position, attempt in enumerate(reversed(recent)):
        number = len(attempts) - position
        timestamp = format_attempt_time(attempt.completed_at)
        source = Text(attempt.source or "—")
        source.truncate(source_width, overflow="ellipsis")
        lines.append("\n")
        lines.append(f"{number:>3}  ", style="dim")
        lines.append(f"{timestamp:<11}  ", style="dim")
        lines.append(f"{format_cpm(attempt.net_cpm):>{net_width}}  ", style="green")
        lines.append(f"{format_accuracy(attempt.accuracy):>6}  ", style="cyan")
        lines.append_text(source)
    return lines


_REASON_KEYS = {
    FinishReason.TIME: "result.reason.time",
    FinishReason.TEXT_COMPLETE: "result.reason.text_complete",
    FinishReason.MANUAL: "result.reason.manual",
}

_STATS_BINDING_KEYS = {
    "close": "common.close",
}

_RESULT_BINDING_KEYS = {
    "new_text": "result.button.new",
    "retry": "result.button.continue",
    "show_stats": "common.statistics",
    "close": "common.close",
}


class StatsScreen(ModalScreen[None]):
    """Modal window with aggregate statistics, progress chart, and history."""

    BINDINGS = [
        Binding("escape", "close", "Close"),
        Binding("f2", "close", "Close", show=False),
    ]

    def __init__(
        self,
        attempts: Sequence[AttemptRecord],
        *,
        ui_language: object = "auto",
    ) -> None:
        super().__init__()
        self._ui_language = resolve_ui_language(ui_language)
        localize_bindings(
            self._bindings,
            _STATS_BINDING_KEYS,
            self._ui_language,
        )
        self._attempts = tuple(attempts)

    def _layout_widths(self) -> tuple[int, int]:
        try:
            terminal_width = self.app.size.width
        except Exception:  # pragma: no cover - defensive before the app is ready
            terminal_width = 120
        if terminal_width <= 0:
            terminal_width = 120
        card_width = min(88, max(20, int(terminal_width * 0.94)))
        usable_width = max(16, card_width - 8)
        bar_width = max(4, min(18, usable_width - 42))
        net_header_width = max(
            7,
            cell_len(translate(self._ui_language, "common.net_cpm")),
        )
        fixed_history_width = 35 + (net_header_width - 7)
        source_width = max(0, min(36, usable_width - fixed_history_width))
        return bar_width, source_width

    def compose(self) -> ComposeResult:
        summary = summarize_attempts(self._attempts)
        bar_width, source_width = self._layout_widths()
        language = self._ui_language
        with Vertical(id="stats-card"):
            yield Static(
                translate(language, "stats.title"),
                id="stats-title",
            )
            if not self._attempts:
                with VerticalScroll(id="stats-scroll"):
                    yield Static(
                        translate(language, "stats.empty"),
                        id="stats-empty",
                    )
                    yield Static(
                        translate(language, "stats.empty_hint"),
                        id="stats-empty-hint",
                    )
            else:
                yield Static(
                    translate(
                        language,
                        "stats.subtitle",
                        count=summary.count,
                    ),
                    id="stats-subtitle",
                )
                with VerticalScroll(id="stats-scroll"):
                    with Grid(id="stats-summary"):
                        yield self._metric_card(
                            translate(language, "stats.metric.tests"),
                            str(summary.count),
                            "stats-count",
                        )
                        yield self._metric_card(
                            translate(language, "common.time"),
                            format_total_time(
                                summary.total_seconds,
                                ui_language=language,
                            ),
                            "stats-total-time",
                        )
                        yield self._metric_card(
                            translate(language, "stats.metric.avg_net"),
                            format_cpm(summary.average_net_cpm),
                            "stats-average-net",
                        )
                        yield self._metric_card(
                            translate(language, "stats.metric.best_net"),
                            format_cpm(summary.best_net_cpm),
                            "stats-best-net",
                        )
                        yield self._metric_card(
                            translate(language, "stats.metric.avg_accuracy"),
                            format_accuracy(summary.average_accuracy),
                            "stats-average-accuracy",
                        )
                        progress_delta = summary.net_cpm_change_previous
                        if progress_delta is None:
                            progress_class = "neutral"
                        elif progress_delta > 0:
                            progress_class = "positive"
                        elif progress_delta < 0:
                            progress_class = "negative"
                        else:
                            progress_class = "neutral"
                        yield self._metric_card(
                            translate(language, "stats.metric.change"),
                            format_cpm_delta(progress_delta),
                            "stats-progress",
                            extra_class=progress_class,
                        )
                    yield Static(
                        translate(language, "stats.section.progress"),
                        classes="stats-section-title",
                    )
                    yield Static(
                        build_progress_lines(
                            self._attempts,
                            bar_width=bar_width,
                            ui_language=language,
                        ),
                        id="stats-chart",
                        classes="stats-chart",
                    )
                    if summary.count < 2 or summary.net_cpm_change_first is None:
                        trend = translate(language, "stats.trend.single")
                    else:
                        trend = translate(
                            language,
                            "stats.trend",
                            previous=format_cpm_delta(summary.net_cpm_change_previous),
                            first=format_cpm_delta(summary.net_cpm_change_first),
                        )
                    yield Static(trend, id="stats-trend", classes="stats-trend")
                    yield Static(
                        translate(language, "stats.section.history"),
                        classes="stats-section-title",
                    )
                    yield Static(
                        build_history_lines(
                            self._attempts,
                            source_width=source_width,
                            ui_language=language,
                        ),
                        id="stats-history",
                        classes="stats-history",
                    )
            with Horizontal(id="stats-buttons"):
                yield MouseButton(
                    translate(language, "common.close"),
                    id="stats-close",
                    compact=True,
                )
            yield Static(
                translate(language, "stats.hint"),
                id="stats-hint",
            )

    @staticmethod
    def _metric_card(
        label: str,
        value: str,
        value_id: str,
        *,
        extra_class: str = "",
    ) -> Vertical:
        value_class = "metric-value" if not extra_class else f"metric-value {extra_class}"
        return Vertical(
            Static(label, classes="metric-label"),
            Static(value, id=value_id, classes=value_class),
            classes="metric-card",
        )

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "stats-close":
            event.stop()
            self.dismiss(None)

    def action_close(self) -> None:
        self.dismiss(None)


class ResultScreen(ModalScreen[str]):
    """Modal window with final test metrics and next-step actions."""

    BINDINGS = [
        Binding("enter", "retry", "Continue"),
        Binding("ctrl+r", "retry", "Continue", show=False),
        Binding("f5", "new_text", "New text"),
        Binding("f2", "show_stats", "Statistics"),
        Binding("escape", "close", "Close"),
    ]

    def __init__(
        self,
        metrics: Metrics,
        reason: FinishReason | None,
        *,
        ui_language: object = "auto",
    ) -> None:
        super().__init__()
        self._ui_language = resolve_ui_language(ui_language)
        localize_bindings(
            self._bindings,
            _RESULT_BINDING_KEYS,
            self._ui_language,
        )
        self._metrics = metrics
        self._reason = reason

    def compose(self) -> ComposeResult:
        metrics = self._metrics
        language = self._ui_language
        reason_key = _REASON_KEYS.get(self._reason, "result.title")
        with Vertical(id="result-card"):
            yield Static(
                translate(language, "result.title"),
                id="result-title",
            )
            yield Static(
                translate(language, reason_key),
                id="result-reason",
            )
            with Grid(id="result-metrics"):
                with Vertical(classes="metric-card"):
                    yield Static(
                        translate(language, "common.net_cpm"),
                        classes="metric-label",
                    )
                    yield Static(
                        format_cpm(metrics.net_cpm), id="result-net", classes="metric-value"
                    )
                with Vertical(classes="metric-card"):
                    yield Static(
                        translate(language, "common.gross_cpm"),
                        classes="metric-label",
                    )
                    yield Static(
                        format_cpm(metrics.gross_cpm), id="result-gross", classes="metric-value"
                    )
                with Vertical(classes="metric-card"):
                    yield Static(
                        translate(language, "common.accuracy"),
                        classes="metric-label",
                    )
                    yield Static(
                        format_accuracy(metrics.accuracy),
                        id="result-accuracy",
                        classes="metric-value",
                    )
                with Vertical(classes="metric-card"):
                    yield Static(
                        translate(language, "common.time"),
                        classes="metric-label",
                    )
                    yield Static(
                        format_elapsed(metrics.elapsed_seconds),
                        id="result-time",
                        classes="metric-value",
                    )
            progress_percent = max(0, min(100, int(round(metrics.progress * 100))))
            detail = translate(
                language,
                "result.detail",
                correct=metrics.correct_final,
                typed=metrics.typed_final,
                total=metrics.typed_total,
                target=metrics.target_length,
                progress=progress_percent,
            )
            yield Static(detail, id="result-detail")
            with Horizontal(id="result-buttons"):
                yield MouseButton(
                    translate(language, "result.button.continue"),
                    id="result-retry",
                    variant="primary",
                    compact=True,
                )
                yield MouseButton(
                    translate(language, "result.button.new"),
                    id="result-new",
                    compact=True,
                )
                yield MouseButton(
                    translate(language, "common.statistics"),
                    id="result-stats",
                    compact=True,
                )
                yield MouseButton(
                    translate(language, "common.close"),
                    id="result-close",
                    compact=True,
                )
            yield Static(
                translate(language, "result.hint"),
                id="result-hint",
            )

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "result-stats":
            event.stop()
            self.action_show_stats()
            return
        actions = {
            "result-new": "new",
            "result-retry": "retry",
            "result-close": "close",
        }
        action = actions.get(event.button.id or "")
        if action is not None:
            event.stop()
            self.dismiss(action)

    def action_new_text(self) -> None:
        self.dismiss("new")

    def action_retry(self) -> None:
        self.dismiss("retry")

    def action_show_stats(self) -> None:
        show_stats = getattr(self.app, "action_show_stats", None)
        if callable(show_stats):
            show_stats()

    def action_close(self) -> None:
        self.dismiss("close")
