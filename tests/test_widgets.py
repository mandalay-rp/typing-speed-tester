"""Tests for pure text-rendering helpers and pane strips."""

from __future__ import annotations

from rich.segment import Segment
from rich.style import Style

from typspeed.widgets import (
    CURSOR_STYLE,
    INPUT_CORRECT_STYLE,
    INPUT_ERROR_STYLE,
    TARGET_CORRECT_STYLE,
    TARGET_ERROR_SPACE_STYLE,
    TARGET_ERROR_STYLE,
    TARGET_UNTYPED_STYLE,
    WrappedLine,
    build_input_strip,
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


def test_input_strip_shows_typed_chars_errors_and_cursor() -> None:
    strip = build_input_strip(WrappedLine(0, 3), "abc", "ax", 2, True, 6)
    assert strip.text == "ax    "
    assert segments(strip) == [
        ("a", INPUT_CORRECT_STYLE),
        ("x", INPUT_ERROR_STYLE),
        (" ", CURSOR_STYLE),
        ("   ", None),
    ]
    finished = build_input_strip(WrappedLine(0, 3), "abc", "abc", 3, False, 5)
    assert finished.text == "abc  "
    assert segments(finished) == [
        ("a", INPUT_CORRECT_STYLE),
        ("b", INPUT_CORRECT_STYLE),
        ("c", INPUT_CORRECT_STYLE),
        ("  ", None),
    ]


def test_input_strip_cursor_on_next_wrapped_line() -> None:
    target = "abcdef"
    typed = "abcd"
    lines = wrap_indices(target, typed, 4)
    first = build_input_strip(lines[0], target, typed, 4, True, 4)
    second = build_input_strip(lines[1], target, typed, 4, True, 4)
    assert first.text == "abcd"
    assert segments(first) == [
        ("a", INPUT_CORRECT_STYLE),
        ("b", INPUT_CORRECT_STYLE),
        ("c", INPUT_CORRECT_STYLE),
        ("d", INPUT_CORRECT_STYLE),
    ]
    assert second.text == "    "
    assert segments(second) == [
        (" ", CURSOR_STYLE),
        ("   ", None),
    ]


def test_wrong_typed_space_has_red_background() -> None:
    strip = build_input_strip(WrappedLine(0, 4), "ab c", "a bc", 4, False, 4)
    assert strip.text == "a bc"
    assert segments(strip) == [
        ("a", INPUT_CORRECT_STYLE),
        (" ", INPUT_ERROR_STYLE),
        ("b", INPUT_ERROR_STYLE),
        ("c", INPUT_CORRECT_STYLE),
    ]


def test_strip_segments_compare_equal_to_expected_segment_objects() -> None:
    strip = build_target_strip(WrappedLine(0, 1), "a", "", 0, True, 1)
    assert strip._segments == [Segment("a", CURSOR_STYLE)]
