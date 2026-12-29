"""Tests for pure text-rendering helpers and pane strips."""

from __future__ import annotations

from rich.segment import Segment
from rich.style import Style

from typspeed.stats import AttemptRecord
from typspeed.widgets import (
    CURSOR_STYLE,
    TARGET_CORRECT_STYLE,
    TARGET_ERROR_SPACE_STYLE,
    TARGET_ERROR_STYLE,
    TARGET_UNTYPED_STYLE,
    TypingPane,
    WrappedLine,
    build_history_lines,
    build_progress_lines,
    build_target_strip,
    locate_position,
    wrap_indices,
)


def segments(strip) -> list[tuple[str, Style | None]]:  # type: ignore[no-untyped-def]
    return [(segment.text, segment.style) for segment in strip._segments]


def test_wrap_indices_splits_by_cell_width() -> None:
    lines = wrap_indices("abcdef", "", 4)
    assert lines == [WrappedLine(0, 4), WrappedLine(4, 6)]
    lines = wrap_indices("abcdef", "", 3)
    assert lines == [WrappedLine(0, 3), WrappedLine(3, 6)]
    assert wrap_indices("", "", 10) == [WrappedLine(0, 0)]
    assert wrap_indices("ab", "", 0) == [WrappedLine(0, 1), WrappedLine(1, 2)]


def test_wrap_indices_accounts_for_wide_typed_characters() -> None:
    assert wrap_indices("abcd", "a界c", 3) == [WrappedLine(0, 2), WrappedLine(2, 4)]
    assert wrap_indices("abcd", "", 3) == [WrappedLine(0, 3), WrappedLine(3, 4)]


def test_locate_position_maps_wrap_boundaries_and_end() -> None:
    target = "abcdef"
    lines = wrap_indices(target, "", 4)
    assert locate_position(lines, 0, target) == (0, 0)
    assert locate_position(lines, 3, target) == (0, 3)
    assert locate_position(lines, 4, target) == (1, 0)
    assert locate_position(lines, 6, target) == (1, 2)
    wide_lines = wrap_indices("abcd", "a界c", 3)
    assert locate_position(wide_lines, 2, "abcd", "a界c") == (1, 0)


def test_target_strip_highlights_correct_error_and_cursor() -> None:
    strip = build_target_strip(WrappedLine(0, 3), "abc", "ax", 2, True, 6)
    assert strip.text == "abc   "
    assert strip.cell_length == 6
    assert segments(strip) == [
        ("a", TARGET_CORRECT_STYLE),
        ("b", TARGET_ERROR_STYLE),
        ("c", CURSOR_STYLE),
        ("   ", None),
    ]


def test_target_strip_untyped_and_finished_states() -> None:
    strip = build_target_strip(WrappedLine(0, 3), "abc", "", 0, True, 4)
    assert strip.text == "abc "
    assert segments(strip) == [
        ("a", CURSOR_STYLE),
        ("b", TARGET_UNTYPED_STYLE),
        ("c", TARGET_UNTYPED_STYLE),
        (" ", None),
    ]
    finished = build_target_strip(WrappedLine(0, 3), "abc", "abc", 3, False, 4)
    assert segments(finished) == [
        ("a", TARGET_CORRECT_STYLE),
        ("b", TARGET_CORRECT_STYLE),
        ("c", TARGET_CORRECT_STYLE),
        (" ", None),
    ]


def test_target_strip_marks_wrong_space_with_background_and_keeps_matching_letters() -> None:
    strip = build_target_strip(WrappedLine(0, 3), "a b", "axb", 3, False, 4)
    assert strip.text == "a b "
    assert segments(strip) == [
        ("a", TARGET_CORRECT_STYLE),
        (" ", TARGET_ERROR_SPACE_STYLE),
        ("b", TARGET_CORRECT_STYLE),
        (" ", None),
    ]


def test_strip_segments_compare_equal_to_expected_segment_objects() -> None:
    strip = build_target_strip(WrappedLine(0, 1), "a", "", 0, True, 1)
    assert strip._segments == [Segment("a", CURSOR_STYLE)]


def test_typing_pane_reuses_ranges_and_builds_visible_lines_lazily() -> None:
    pane = TypingPane("Target")
    pane._available_width = lambda: 4  # type: ignore[method-assign]
    pane.set_model("abcdef", "", 0, True)

    assert pane._lines == [None, None]
    assert pane.render_line(0).text == "abcd"
    assert pane.render_line(1).text == "ef  "
    assert pane._lines[0] is not None
    cached_second_line = pane._lines[1]
    cached_ranges = pane._ranges

    pane.set_model("abcdef", "a", 1, True)

    assert pane._ranges is cached_ranges
    assert pane._lines[0] is None
    assert pane._lines[1] is cached_second_line
    assert pane.render_line(0).text == "abcd"

    pane.set_model("abcdef", "a界", 2, True)
    assert pane._ranges == [WrappedLine(0, 3), WrappedLine(3, 6)]
    assert pane._lines == [None, None]


def attempt(number: int, *, source: str = "Wikipedia EN · «Test»") -> AttemptRecord:
    return AttemptRecord(
        completed_at=f"2026-12-28T10:0{number}:00+00:00",
        source=source,
        finish_reason="time",
        duration_seconds=60,
        elapsed_seconds=60.0,
        net_cpm=100.0 + number * 10.0,
        gross_cpm=110.0 + number * 10.0,
        accuracy=90.0 + number,
        typed_total=100 + number,
        correct_final=90 + number,
        typed_final=90 + number,
        target_length=900,
    )


def test_progress_lines_empty_and_scaled_bars() -> None:
    assert build_progress_lines((), ui_language="ru").plain == "Пока нет данных для графика."
    assert build_progress_lines((), ui_language="en").plain == "No data for the chart yet."

    attempts = tuple(attempt(index) for index in range(1, 5))
    lines = build_progress_lines(attempts, limit=3, bar_width=10).plain.splitlines()
    assert len(lines) == 3
    assert lines[0].startswith("#  2 ")
    assert "120.0" in lines[0]
    assert "█" * 9 + "░" * 1 in lines[0]
    assert lines[-1].startswith("#  4 ")
    assert "140.0" in lines[-1]
    assert "█" * 10 in lines[-1]
    assert "94.0%" in lines[-1]


def test_history_lines_are_newest_first_and_truncate_sources() -> None:
    attempts = tuple(
        attempt(index, source="Очень длинное название источника") for index in range(1, 4)
    )
    lines = build_history_lines(
        attempts,
        limit=2,
        source_width=12,
        ui_language="ru",
    ).plain.splitlines()
    assert lines[0].startswith("  №")
    assert "Чистые символы/мин" in lines[0]
    assert "Net CPM" not in lines[0]
    assert "Источник" in lines[0]
    assert lines[0].index("Точн.") == lines[1].index("93.0%")
    assert lines[1].lstrip().startswith("3 ")
    assert lines[2].lstrip().startswith("2 ")
    assert "Очень длинн…" in lines[1]
    assert len(lines) == 3


def test_history_lines_header_is_localized_in_english() -> None:
    attempts = (attempt(1, source="Wikipedia EN"),)
    lines = build_history_lines(attempts, ui_language="en").plain.splitlines()
    assert "#" in lines[0]
    assert "Net CPM" in lines[0]
    assert "Date" in lines[0]
    assert "Acc." in lines[0]
    assert "Source" in lines[0]
    assert "Источник" not in lines[0]
    assert "Wikipedia EN" in lines[1]
