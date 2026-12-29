"""Pure typing-test state, metrics, and formatting helpers."""

from __future__ import annotations

import math
import time
from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum

from .localization import translate

MIN_DURATION_SECONDS = 30
MAX_DURATION_SECONDS = 600
DURATION_STEP_SECONDS = 30
DEFAULT_DURATION_SECONDS = 60

Clock = Callable[[], float]


def validate_duration(seconds: int, *, ui_language: object = "auto") -> int:
    """Validate a test duration in seconds and return it unchanged."""
    if isinstance(seconds, bool) or not isinstance(seconds, int):
        raise ValueError(translate(ui_language, "typing.duration.not_int"))
    if not MIN_DURATION_SECONDS <= seconds <= MAX_DURATION_SECONDS:
        raise ValueError(
            translate(
                ui_language,
                "typing.duration.range",
                min=MIN_DURATION_SECONDS,
                max=MAX_DURATION_SECONDS,
            )
        )
    if seconds % DURATION_STEP_SECONDS != 0:
        raise ValueError(
            translate(
                ui_language,
                "typing.duration.step",
                step=DURATION_STEP_SECONDS,
            )
        )
    return seconds


class TestState(Enum):
    """Lifecycle state of a typing test."""

    __test__ = False  # Prevent pytest from collecting this enum as a test class.

    READY = "ready"
    RUNNING = "running"
    FINISHED = "finished"


class FinishReason(Enum):
    """Why a typing test ended."""

    TIME = "time"
    TEXT_COMPLETE = "text_complete"
    MANUAL = "manual"


@dataclass(frozen=True)
class Metrics:
    """A snapshot of typing-test metrics."""

    elapsed_seconds: float
    elapsed_minutes: float
    net_cpm: float
    gross_cpm: float
    accuracy: float
    typed_total: int
    correct_keystrokes: int
    wrong_keystrokes: int
    typed_final: int
    correct_final: int
    incorrect_final: int
    target_length: int
    progress: float


class TypingSession:
    """State machine for a single typing test.

    The session has no UI dependencies. Time comes from an injectable monotonic
    clock, and every mutating method also accepts an explicit timestamp, which
    makes timer behaviour deterministic in tests.
    """

    def __init__(
        self,
        target: str,
        duration_seconds: int = DEFAULT_DURATION_SECONDS,
        *,
        clock: Clock = time.monotonic,
        ui_language: object = "auto",
    ) -> None:
        self._ui_language = ui_language
        if not isinstance(target, str) or not target:
            raise ValueError(translate(self._ui_language, "typing.target.empty"))
        self._target = target
        self._duration = validate_duration(duration_seconds, ui_language=self._ui_language)
        self._clock = clock
        self._typed: list[str] = []
        self._state = TestState.READY
        self._start_time: float | None = None
        self._end_time: float | None = None
        self._finish_reason: FinishReason | None = None
        self._typed_total = 0
        self._correct_keystrokes = 0
        self._wrong_keystrokes = 0
        self._correct_final = 0

    @property
    def target(self) -> str:
        return self._target

    @property
    def duration_seconds(self) -> int:
        return self._duration

    @property
    def typed(self) -> str:
        return "".join(self._typed)

    @property
    def typed_length(self) -> int:
        return len(self._typed)

    @property
    def target_length(self) -> int:
        return len(self._target)

    @property
    def state(self) -> TestState:
        return self._state

    @property
    def finish_reason(self) -> FinishReason | None:
        return self._finish_reason

    @property
    def typed_total(self) -> int:
        return self._typed_total

    @property
    def correct_keystrokes(self) -> int:
        return self._correct_keystrokes

    @property
    def wrong_keystrokes(self) -> int:
        return self._wrong_keystrokes

    def _now(self, now: float | None) -> float:
        return self._clock() if now is None else now

    def _deadline(self) -> float | None:
        if self._start_time is None:
            return None
        return self._start_time + self._duration

    def _finish_at(self, end_time: float, reason: FinishReason) -> None:
        if self._state is not TestState.RUNNING or self._start_time is None:
            return
        deadline = self._start_time + self._duration
        self._state = TestState.FINISHED
        self._finish_reason = reason
        self._end_time = (
            deadline if reason is FinishReason.TIME else max(self._start_time, end_time)
        )

    def _expire_if_due(self, current: float) -> bool:
        """Finish the test if the deadline has passed. Returns True if finished."""
        if self._state is not TestState.RUNNING:
            return False
        deadline = self._deadline()
        if deadline is not None and current >= deadline:
            self._finish_at(deadline, FinishReason.TIME)
            return True
        return False

    def type_char(self, char: str, now: float | None = None) -> bool:
        """Type one character. Returns True only if the character was accepted."""
        if not isinstance(char, str) or len(char) != 1:
            raise ValueError(translate(self._ui_language, "typing.char.single"))
        current = self._now(now)
        if self._state is TestState.FINISHED:
            return False
        if self._expire_if_due(current):
            return False
        if self._state is TestState.READY:
            self._state = TestState.RUNNING
            self._start_time = current
        if len(self._typed) >= len(self._target):
            self._finish_at(current, FinishReason.TEXT_COMPLETE)
            return False

        position = len(self._typed)
        expected = self._target[position]
        self._typed.append(char)
        self._typed_total += 1
        if char == expected:
            self._correct_keystrokes += 1
            self._correct_final += 1
        else:
            self._wrong_keystrokes += 1

        if len(self._typed) == len(self._target):
            self._finish_at(current, FinishReason.TEXT_COMPLETE)
        return True

    def backspace(self, now: float | None = None) -> bool:
        """Delete the last typed character without changing keystroke counters."""
        if self._state is not TestState.RUNNING:
            return False
        current = self._now(now)
        if self._expire_if_due(current):
            return False
        if not self._typed:
            return False
        position = len(self._typed) - 1
        if self._typed[-1] == self._target[position]:
            self._correct_final -= 1
        self._typed.pop()
        return True

    def tick(self, now: float | None = None) -> bool:
        """Check the countdown. Returns True if this tick finished the test."""
        if self._state is not TestState.RUNNING:
            return False
        return self._expire_if_due(self._now(now))

    def finish(self, now: float | None = None) -> bool:
        """Finish a running test early (or by timeout if the deadline has passed)."""
        if self._state is not TestState.RUNNING:
            return False
        current = self._now(now)
        if self._expire_if_due(current):
            return True
        self._finish_at(current, FinishReason.MANUAL)
        return True

    def elapsed_seconds(self, now: float | None = None) -> float:
        """Elapsed time in seconds, capped by the configured duration."""
        if self._start_time is None:
            return 0.0
        if self._end_time is not None:
            return max(0.0, self._end_time - self._start_time)
        current = self._now(now)
        return min(float(self._duration), max(0.0, current - self._start_time))

    def remaining_seconds(self, now: float | None = None) -> float:
        """Time left on the countdown."""
        if self._state is TestState.READY:
            return float(self._duration)
        if self._state is TestState.FINISHED:
            return 0.0
        return max(0.0, float(self._duration) - self.elapsed_seconds(now))

    def metrics(self, now: float | None = None) -> Metrics:
        """Calculate live or final metrics for the current snapshot."""
        elapsed = self.elapsed_seconds(now)
        minutes = elapsed / 60.0
        typed_final = len(self._typed)
        correct_final = self._correct_final
        incorrect_final = typed_final - correct_final
        if minutes > 0.0:
            net_cpm = correct_final / minutes
            gross_cpm = self._typed_total / minutes
        else:
            net_cpm = 0.0
            gross_cpm = 0.0
        accuracy = (
            self._correct_keystrokes / self._typed_total * 100.0 if self._typed_total else 100.0
        )
        progress = typed_final / len(self._target) if self._target else 0.0
        return Metrics(
            elapsed_seconds=elapsed,
            elapsed_minutes=minutes,
            net_cpm=net_cpm,
            gross_cpm=gross_cpm,
            accuracy=accuracy,
            typed_total=self._typed_total,
            correct_keystrokes=self._correct_keystrokes,
            wrong_keystrokes=self._wrong_keystrokes,
            typed_final=typed_final,
            correct_final=correct_final,
            incorrect_final=incorrect_final,
            target_length=len(self._target),
            progress=progress,
        )


def format_clock(seconds: float | int) -> str:
    """Format a countdown or duration as M:SS (rounding partial seconds up)."""
    total = max(0, int(math.ceil(float(seconds))))
    minutes, remainder = divmod(total, 60)
    return f"{minutes}:{remainder:02d}"


def format_elapsed(seconds: float) -> str:
    """Format measured elapsed time with tenths of a second as M:SS.s."""
    tenths = max(0, int(round(float(seconds) * 10.0)))
    minutes, remainder = divmod(tenths, 600)
    whole_seconds, fraction = divmod(remainder, 10)
    return f"{minutes}:{whole_seconds:02d}.{fraction}"


def format_cpm(value: float) -> str:
    """Format a CPM value with one decimal place."""
    return f"{value:.1f}"


def format_accuracy(value: float) -> str:
    """Format an accuracy percentage with one decimal place."""
    return f"{value:.1f}%"
