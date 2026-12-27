"""Textual widgets and pure rendering helpers for Typspeed."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

from rich.cells import cell_len
from rich.segment import Segment
from rich.style import Style
from rich.text import Text
from textual import events
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Container, Grid, Horizontal, Vertical
from textual.geometry import Size
from textual.screen import ModalScreen
from textual.scroll_view import ScrollView
from textual.strip import Strip
from textual.widget import Widget
from textual.widgets import Button, Input, LoadingIndicator, Static

from .typing import FinishReason, Metrics, format_accuracy, format_cpm, format_elapsed

# ---------------------------------------------------------------------------
# Visual styles for typing panes
# ---------------------------------------------------------------------------

TARGET_UNTYPED_STYLE = Style(dim=True)
TARGET_CORRECT_STYLE = Style(color="green", bold=True)
TARGET_ERROR_STYLE = Style(color="red", bold=True)
TARGET_ERROR_SPACE_STYLE = Style(bgcolor="red")
CURSOR_STYLE = Style(reverse=True, bold=True)
INPUT_CORRECT_STYLE = Style(bold=True)
INPUT_ERROR_STYLE = Style(color="white", bgcolor="red", bold=True)

PaneMode = Literal["target", "input"]


@dataclass(frozen=True)
class WrappedLine:
    """A half-open range of character indices shown on one visual line."""

    start: int
    end: int


def wrap_indices(target: str, typed: str, width: int) -> list[WrappedLine]:
    """Wrap target characters into visual lines of at most ``width`` cells.

    The slot width for a position is the wider of the target character and the
    character the user put there, so both panes wrap identically even when a
    wide character was typed instead of a narrow one.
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


def build_input_strip(
    line: WrappedLine,
    target: str,
    typed: str,
    cursor: int,
    cursor_visible: bool,
    width: int,
) -> Strip:
    """Build one visual line for the user-input pane."""
    segments: list[Segment] = []
    used = 0
    typed_length = len(typed)
    cursor_placed = not cursor_visible
    for index in range(line.start, line.end):
        expected = target[index]
        slot = max(1, cell_len(expected))
        if index < typed_length:
            entered = typed[index]
            slot = max(slot, max(1, cell_len(entered)))
            style = INPUT_CORRECT_STYLE if entered == expected else INPUT_ERROR_STYLE
            segments.append(Segment(entered, style))
            entered_width = max(1, cell_len(entered))
            used += entered_width
            if slot > entered_width:
                extra = slot - entered_width
                segments.append(Segment(" " * extra, style))
                used += extra
        elif not cursor_placed and index == cursor:
            segments.append(Segment(" " * slot, CURSOR_STYLE))
            used += slot
            cursor_placed = True
    return _pad_segments(segments, used, width)


class TypingPane(ScrollView):
    """A scrollable, line-rendered pane with typing-specific highlighting."""

    can_focus = False

    def __init__(
        self,
        title: str,
        *,
        mode: PaneMode,
        name: str | None = None,
        id: str | None = None,
        classes: str | None = None,
    ) -> None:
        super().__init__(name=name, id=id, classes=classes)
        self._mode: PaneMode = mode
        self._target = ""
        self._typed = ""
        self._cursor = 0
        self._cursor_visible = False
        self._lines: list[Strip] = []
        self._built_width = 0
        self.border_title = title

    def set_model(
        self,
        target: str,
        typed: str,
        cursor: int,
        cursor_visible: bool,
    ) -> None:
        """Update displayed content and rebuild wrapped lines."""
        self._target = target
        self._typed = typed
        self._cursor = cursor
        self._cursor_visible = cursor_visible
        self._rebuild()

    def _available_width(self) -> int:
        width = self.scrollable_content_region.width
        if width <= 0:
            width = self.content_size.width
        if width <= 0:
            width = max(1, self.size.width - 4)
        return max(1, width)

    def _rebuild(self) -> None:
        width = self._available_width()
        builder = build_target_strip if self._mode == "target" else build_input_strip
        cursor_line = 0
        if not self._target:
            self._lines = [Strip.blank(width, Style())]
        else:
            ranges = wrap_indices(self._target, self._typed, width)
            self._lines = [
                builder(line, self._target, self._typed, self._cursor, self._cursor_visible, width)
                for line in ranges
            ]
            if self._cursor_visible:
                cursor_line, _ = locate_position(ranges, self._cursor, self._target, self._typed)
        self._built_width = width
        self.virtual_size = Size(width, len(self._lines))
        self.refresh()
        self._scroll_to_cursor(cursor_line)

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
            strip = self._lines[line_index].apply_style(self.rich_style)
            return strip.crop_extend(0, width, self.rich_style)
        return Strip.blank(width, self.rich_style)


class TypingWorkspace(Container):
    """Focusable container wrapping the typing panes and forwarding typing keys."""

    can_focus = True

    def __init__(
        self,
        *,
        show_input: bool = False,
        name: str | None = None,
        id: str | None = None,
        classes: str | None = None,
    ) -> None:
        self.show_input = show_input
        if show_input:
            classes = f"{classes} two-panes" if classes else "two-panes"
        super().__init__(name=name, id=id, classes=classes)

    def compose(self) -> ComposeResult:
        yield TypingPane("Текст для набора", mode="target", id="target_pane", classes="pane")
        if self.show_input:
            yield TypingPane("Ваш ввод", mode="input", id="input_pane", classes="pane")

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


class MouseButton(Button):
    """Clickable button that stays out of the Tab order.

    Keyboard users have dedicated shortcuts for these actions (for example
    ``←``/``→`` for duration and ``Enter``/``Ctrl+R``/``Esc`` in the results
    window), so buttons are mouse-only and never steal focus from typing.
    """

    can_focus = False


class LoadingPanel(Vertical):
    """Shown while the first text is being downloaded."""

    def compose(self) -> ComposeResult:
        yield LoadingIndicator()
        yield Static("Загружаю текст…", classes="loading-label")


class ErrorPanel(Vertical):
    """Shown when no text has been loaded yet and loading failed."""

    def compose(self) -> ComposeResult:
        yield Static("Не удалось загрузить текст", classes="error-title")
        yield Static("", id="error_message", classes="error-message")
        yield Static(
            "Исправьте URL и нажмите «Загрузить» или повторите попытку.",
            classes="error-hint",
        )

    def set_message(self, message: str) -> None:
        self.query_one("#error_message", Static).update(message)


_REASON_TEXT = {
    FinishReason.TIME: "Время вышло",
    FinishReason.TEXT_COMPLETE: "Текст набран до конца",
    FinishReason.MANUAL: "Тест завершён досрочно",
}


class ResultScreen(ModalScreen[str]):
    """Modal window with final test metrics and next-step actions."""

    BINDINGS = [
        Binding("enter", "new_text", "Новый текст"),
        Binding("ctrl+r", "retry", "Повторить"),
        Binding("escape", "close", "Закрыть"),
    ]

    def __init__(self, metrics: Metrics, reason: FinishReason | None) -> None:
        super().__init__()
        self._metrics = metrics
        self._reason = reason

    def compose(self) -> ComposeResult:
        metrics = self._metrics
        with Vertical(id="result-card"):
            yield Static("Тест завершён", id="result-title")
            yield Static(_REASON_TEXT.get(self._reason, "Тест завершён"), id="result-reason")
            with Grid(id="result-metrics"):
                with Vertical(classes="metric-card"):
                    yield Static("Net CPM", classes="metric-label")
                    yield Static(
                        format_cpm(metrics.net_cpm), id="result-net", classes="metric-value"
                    )
                with Vertical(classes="metric-card"):
                    yield Static("Gross CPM", classes="metric-label")
                    yield Static(
                        format_cpm(metrics.gross_cpm), id="result-gross", classes="metric-value"
                    )
                with Vertical(classes="metric-card"):
                    yield Static("Точность", classes="metric-label")
                    yield Static(
                        format_accuracy(metrics.accuracy),
                        id="result-accuracy",
                        classes="metric-value",
                    )
                with Vertical(classes="metric-card"):
                    yield Static("Время", classes="metric-label")
                    yield Static(
                        format_elapsed(metrics.elapsed_seconds),
                        id="result-time",
                        classes="metric-value",
                    )
            detail = (
                f"Верных: {metrics.correct_final} из {metrics.typed_final} · "
                f"Нажатий: {metrics.typed_total} · Текст: {metrics.target_length}"
            )
            yield Static(detail, id="result-detail")
            with Horizontal(id="result-buttons"):
                yield MouseButton("Новый текст", id="result-new", variant="primary", compact=True)
                yield MouseButton("Повторить", id="result-retry", compact=True)
                yield MouseButton("Закрыть", id="result-close", compact=True)
            yield Static(
                "Enter — новый текст · Ctrl+R — повторить\nEsc — закрыть",
                id="result-hint",
            )

    def on_button_pressed(self, event: Button.Pressed) -> None:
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

    def action_close(self) -> None:
        self.dismiss("close")
