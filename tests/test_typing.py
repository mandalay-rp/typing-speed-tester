"""Tests for pure typing-session logic and formatting."""

from __future__ import annotations

import pytest

from typspeed.typing import (
    FinishReason,
    TestState,
    TypingSession,
    format_accuracy,
    format_clock,
    format_cpm,
    format_elapsed,
    validate_duration,
)


class StepClock:
    def __init__(self, start: float = 0.0) -> None:
        self.now = start

    def __call__(self) -> float:
        return self.now


@pytest.mark.parametrize("seconds", [30, 60, 90, 300, 600])
def test_validate_duration_accepts_valid_values(seconds: int) -> None:
    assert validate_duration(seconds) == seconds


@pytest.mark.parametrize(
    "seconds",
    [0, 15, 29, 31, 45, 61, 630, -30, True, False, 60.0, "60"],
)
def test_validate_duration_rejects_invalid_values(seconds: object) -> None:
    with pytest.raises(ValueError):
        validate_duration(seconds)  # type: ignore[arg-type]


def test_session_rejects_empty_target_and_bad_duration() -> None:
    with pytest.raises(ValueError):
        TypingSession("")
    with pytest.raises(ValueError):
        TypingSession("abc", 45)


def test_typing_errors_are_localized() -> None:
    with pytest.raises(ValueError, match="Duration must be a whole number"):
        validate_duration("60", ui_language="en")  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="Duration must be from 30 to 600"):
        validate_duration(10, ui_language="en")
    with pytest.raises(ValueError, match="Duration must be a multiple of 30"):
        validate_duration(45, ui_language="en")
    with pytest.raises(ValueError, match="Text to type must not be empty"):
        TypingSession("", ui_language="en")
    with pytest.raises(ValueError, match="exactly one character"):
        TypingSession("abc", ui_language="en").type_char("")
    with pytest.raises(ValueError, match="Длительность должна быть целым числом"):
        validate_duration("60", ui_language="ru")  # type: ignore[arg-type]


def test_session_starts_ready_without_elapsed_time() -> None:
    clock = StepClock(100.0)
    session = TypingSession("abc", 60, clock=clock)
    metrics = session.metrics()
    assert session.state is TestState.READY
    assert session.typed == ""
    assert session.remaining_seconds() == 60.0
    assert session.elapsed_seconds() == 0.0
    assert metrics.net_cpm == 0.0
    assert metrics.gross_cpm == 0.0
    assert metrics.accuracy == 100.0
    assert metrics.progress == 0.0
    assert metrics.target_length == 3
    assert session.backspace() is False
    assert session.tick() is False
    assert session.finish() is False
    clock.now += 10.0
    assert session.state is TestState.READY
    assert session.elapsed_seconds() == 0.0


def test_first_printable_character_starts_the_timer() -> None:
    clock = StepClock(50.0)
    session = TypingSession("abc", 60, clock=clock)
    clock.now = 55.0
    assert session.type_char("a") is True
    assert session.state is TestState.RUNNING
    assert session.typed == "a"
    assert session.typed_total == 1
    assert session.correct_keystrokes == 1
    assert session.wrong_keystrokes == 0
    assert session.elapsed_seconds() == 0.0
    clock.now = 67.0
    assert session.elapsed_seconds() == 12.0
    assert session.remaining_seconds() == 48.0
    assert session.type_char("b") is True
    assert session.correct_keystrokes == 2


def test_net_gross_accuracy_for_positional_errors_and_completion() -> None:
    clock = StepClock(0.0)
    session = TypingSession("abcdef", 60, clock=clock)
    for char in ("a", "b", "c"):
        assert session.type_char(char) is True
    clock.now = 30.0
    for char in ("x", "e", "f"):
        assert session.type_char(char) is True

    assert session.state is TestState.FINISHED
    assert session.finish_reason is FinishReason.TEXT_COMPLETE
    assert session.elapsed_seconds() == 30.0
    assert session.remaining_seconds() == 0.0
    metrics = session.metrics()
    assert metrics.elapsed_seconds == 30.0
    assert metrics.typed_total == 6
    assert metrics.correct_keystrokes == 5
    assert metrics.wrong_keystrokes == 1
    assert metrics.typed_final == 6
    assert metrics.correct_final == 5
    assert metrics.incorrect_final == 1
    assert metrics.progress == 1.0
    assert metrics.accuracy == pytest.approx(5 / 6 * 100.0)
    assert metrics.net_cpm == pytest.approx(10.0)
    assert metrics.gross_cpm == pytest.approx(12.0)
    # Characters typed after completion are ignored.
    clock.now = 40.0
    assert session.type_char("z") is False
    assert session.typed == "abcxef"
    assert session.typed_total == 6


def test_backspace_edits_text_but_not_keystroke_counters() -> None:
    clock = StepClock(0.0)
    session = TypingSession("abcde", 60, clock=clock)
    for char in ("a", "x", "b"):
        assert session.type_char(char) is True
    assert session.typed == "axb"
    # a matches, x and b are at wrong positions (b was expected at 2, c at 2).
    snapshot = session.metrics()
    assert snapshot.correct_final == 1
    assert snapshot.typed_total == 3
    assert snapshot.correct_keystrokes == 1
    assert snapshot.wrong_keystrokes == 2

    assert session.backspace() is True
    assert session.backspace() is True
    assert session.typed == "a"
    after = session.metrics()
    assert after.correct_final == 1
    assert after.typed_total == 3
    assert after.correct_keystrokes == 1
    assert after.wrong_keystrokes == 2

    clock.now = 20.0
    for char in ("b", "c", "d", "e"):
        assert session.type_char(char) is True
    assert session.state is TestState.FINISHED
    assert session.finish_reason is FinishReason.TEXT_COMPLETE
    final = session.metrics()
    assert final.typed_total == 7
    assert final.correct_keystrokes == 5
    assert final.wrong_keystrokes == 2
    assert final.correct_final == 5
    assert final.incorrect_final == 0
    assert final.typed_final == 5
    assert final.accuracy == pytest.approx(5 / 7 * 100.0)
    assert final.net_cpm == pytest.approx(15.0)
    assert final.gross_cpm == pytest.approx(21.0)


def test_correct_final_tracks_typing_and_backspace_incrementally() -> None:
    session = TypingSession("abcde", 60, clock=StepClock(0.0))
    for char in ("a", "x", "b"):
        assert session.type_char(char) is True
    assert session.metrics().correct_final == 1

    assert session.backspace() is True
    assert session.metrics().correct_final == 1
    assert session.backspace() is True
    assert session.metrics().correct_final == 1
    assert session.type_char("b") is True
    assert session.type_char("c") is True
    assert session.metrics().correct_final == 3
    assert session.backspace() is True
    snapshot = session.metrics()
    assert snapshot.correct_final == 2
    assert snapshot.incorrect_final == 0
    assert snapshot.typed_final == 2


def test_backspace_to_empty_keeps_running_and_counts_keystrokes() -> None:
    clock = StepClock(0.0)
    session = TypingSession("abc", 60, clock=clock)
    assert session.type_char("a") is True
    assert session.backspace() is True
    assert session.typed == ""
    assert session.state is TestState.RUNNING
    assert session.backspace() is False
    clock.now = 30.0
    metrics = session.metrics()
    assert metrics.typed_total == 1
    assert metrics.correct_keystrokes == 1
    assert metrics.correct_final == 0
    assert metrics.net_cpm == 0.0
    assert metrics.gross_cpm == pytest.approx(2.0)
    assert metrics.accuracy == 100.0


def test_timeout_finishes_exactly_at_deadline_and_ignores_late_char() -> None:
    clock = StepClock(10.0)
    session = TypingSession("abcdefghij", 30, clock=clock)
    assert session.type_char("a") is True
    clock.now = 39.9
    assert session.type_char("b") is True
    assert session.tick() is False
    clock.now = 40.2
    assert session.type_char("c") is False
    assert session.state is TestState.FINISHED
    assert session.finish_reason is FinishReason.TIME
    assert session.typed == "ab"
    assert session.typed_total == 2
    assert session.elapsed_seconds() == 30.0
    assert session.remaining_seconds() == 0.0
    metrics = session.metrics()
    assert metrics.elapsed_seconds == 30.0
    assert metrics.net_cpm == pytest.approx(4.0)
    assert metrics.gross_cpm == pytest.approx(4.0)
    assert session.tick() is False
    assert session.finish() is False


def test_tick_at_deadline_finishes_with_time_reason() -> None:
    clock = StepClock(0.0)
    session = TypingSession("abcdef", 30, clock=clock)
    assert session.type_char("a") is True
    clock.now = 17.5
    assert session.tick() is False
    clock.now = 30.0
    assert session.tick() is True
    assert session.state is TestState.FINISHED
    assert session.finish_reason is FinishReason.TIME
    assert session.elapsed_seconds() == 30.0


def test_backspace_after_deadline_expires_instead_of_editing() -> None:
    clock = StepClock(0.0)
    session = TypingSession("abcdef", 30, clock=clock)
    assert session.type_char("a") is True
    clock.now = 35.0
    assert session.backspace() is False
    assert session.state is TestState.FINISHED
    assert session.finish_reason is FinishReason.TIME
    assert session.typed == "a"
    assert session.elapsed_seconds() == 30.0


def test_manual_finish_uses_actual_elapsed_time() -> None:
    clock = StepClock(10.0)
    session = TypingSession("abcdef", 60, clock=clock)
    assert session.type_char("a") is True
    clock.now = 12.0
    assert session.type_char("b") is True
    clock.now = 14.0
    assert session.type_char("x") is True
    clock.now = 25.0
    assert session.finish() is True
    assert session.state is TestState.FINISHED
    assert session.finish_reason is FinishReason.MANUAL
    assert session.elapsed_seconds() == 15.0
    metrics = session.metrics()
    assert metrics.correct_final == 2
    assert metrics.incorrect_final == 1
    assert metrics.typed_total == 3
    assert metrics.correct_keystrokes == 2
    assert metrics.accuracy == pytest.approx(2 / 3 * 100.0)
    assert metrics.net_cpm == pytest.approx(8.0)
    assert metrics.gross_cpm == pytest.approx(12.0)
    assert session.finish() is False


def test_finish_after_deadline_reports_timeout() -> None:
    clock = StepClock(0.0)
    session = TypingSession("abcdef", 30, clock=clock)
    assert session.type_char("a") is True
    clock.now = 30.5
    assert session.finish() is True
    assert session.finish_reason is FinishReason.TIME
    assert session.elapsed_seconds() == 30.0


def test_completion_early_freezes_elapsed_time() -> None:
    clock = StepClock(0.0)
    session = TypingSession("abc", 60, clock=clock)
    assert session.type_char("a") is True
    clock.now = 10.0
    assert session.type_char("b") is True
    clock.now = 15.0
    assert session.type_char("c") is True
    assert session.state is TestState.FINISHED
    assert session.finish_reason is FinishReason.TEXT_COMPLETE
    clock.now = 50.0
    metrics = session.metrics()
    assert metrics.elapsed_seconds == 15.0
    assert metrics.net_cpm == pytest.approx(12.0)
    assert metrics.gross_cpm == pytest.approx(12.0)
    assert metrics.accuracy == 100.0


def test_immediate_single_character_completion_has_zero_cpm() -> None:
    clock = StepClock(100.0)
    session = TypingSession("a", 60, clock=clock)
    assert session.type_char("a") is True
    assert session.state is TestState.FINISHED
    metrics = session.metrics()
    assert metrics.elapsed_seconds == 0.0
    assert metrics.net_cpm == 0.0
    assert metrics.gross_cpm == 0.0
    assert metrics.correct_final == 1
    assert metrics.accuracy == 100.0


def test_type_char_requires_exactly_one_character() -> None:
    session = TypingSession("abc")
    with pytest.raises(ValueError):
        session.type_char("")
    with pytest.raises(ValueError):
        session.type_char("ab")


@pytest.mark.parametrize(
    ("seconds", "expected"),
    [
        (0, "0:00"),
        (0.4, "0:01"),
        (30, "0:30"),
        (59.1, "1:00"),
        (60, "1:00"),
        (90, "1:30"),
        (600, "10:00"),
    ],
)
def test_format_clock(seconds: float, expected: str) -> None:
    assert format_clock(seconds) == expected


@pytest.mark.parametrize(
    ("seconds", "expected"),
    [
        (0.0, "0:00.0"),
        (0.04, "0:00.0"),
        (5.67, "0:05.7"),
        (37.44, "0:37.4"),
        (59.96, "1:00.0"),
        (60.0, "1:00.0"),
        (125.04, "2:05.0"),
        (600.0, "10:00.0"),
    ],
)
def test_format_elapsed(seconds: float, expected: str) -> None:
    assert format_elapsed(seconds) == expected


def test_format_cpm_and_accuracy() -> None:
    assert format_cpm(312.46) == "312.5"
    assert format_cpm(0.0) == "0.0"
    assert format_accuracy(96.44) == "96.4%"
    assert format_accuracy(100.0) == "100.0%"
