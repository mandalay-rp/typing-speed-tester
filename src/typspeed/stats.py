"""Persistent typing statistics, summaries, and formatting helpers."""

from __future__ import annotations

import contextlib
import math
import os
import sys
import tempfile
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timezone, tzinfo
from pathlib import Path
from typing import Any

import tomli_w

from .config import config_dir
from .localization import resolve_ui_language, translate

if sys.version_info >= (3, 11):
    import tomllib
else:  # pragma: no cover - exercised on Python 3.10
    import tomli as tomllib

STATS_FILENAME = "stats.toml"
STATS_VERSION = 1
MAX_STORED_ATTEMPTS = 500


class StatsError(Exception):
    """Raised when statistics cannot be written."""


@dataclass(frozen=True)
class AttemptRecord:
    """One completed typing test stored in the local history."""

    completed_at: str
    source: str
    finish_reason: str
    duration_seconds: int
    elapsed_seconds: float
    net_cpm: float
    gross_cpm: float
    accuracy: float
    typed_total: int
    correct_final: int
    typed_final: int
    target_length: int


@dataclass(frozen=True)
class StatsSummary:
    """Aggregated statistics calculated from stored attempts."""

    count: int
    total_seconds: float
    total_typed: int
    average_net_cpm: float
    best_net_cpm: float
    average_gross_cpm: float
    average_accuracy: float
    best_accuracy: float
    latest_net_cpm: float | None
    previous_net_cpm: float | None
    first_net_cpm: float | None

    @property
    def net_cpm_change_previous(self) -> float | None:
        """Difference between the latest and previous Net CPM, if both exist."""
        if self.latest_net_cpm is None or self.previous_net_cpm is None:
            return None
        return self.latest_net_cpm - self.previous_net_cpm

    @property
    def net_cpm_change_first(self) -> float | None:
        """Difference between the latest and first Net CPM, if both exist."""
        if self.latest_net_cpm is None or self.first_net_cpm is None:
            return None
        return self.latest_net_cpm - self.first_net_cpm


def default_stats_path() -> Path:
    """Default path of the TOML statistics file."""
    return config_dir() / STATS_FILENAME


def stats_path_for_config(config_path: Path) -> Path:
    """Return the statistics path kept alongside a configuration file."""
    try:
        return config_path.with_name(STATS_FILENAME)
    except ValueError:  # pragma: no cover - defensive for unusual path objects
        return default_stats_path()


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _non_negative_int(value: Any) -> int | None:
    if not _is_int(value) or value < 0:
        return None
    return int(value)


def _non_negative_float(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    converted = float(value)
    if not math.isfinite(converted) or converted < 0.0:
        return None
    return converted


def _sanitize_attempt(raw: Any) -> AttemptRecord | None:
    if not isinstance(raw, dict):
        return None

    duration = raw.get("duration_seconds")
    if not _is_int(duration) or duration <= 0:
        return None

    elapsed = _non_negative_float(raw.get("elapsed_seconds"))
    net_cpm = _non_negative_float(raw.get("net_cpm"))
    gross_cpm = _non_negative_float(raw.get("gross_cpm"))
    accuracy = _non_negative_float(raw.get("accuracy"))
    if elapsed is None or net_cpm is None or gross_cpm is None or accuracy is None:
        return None
    if accuracy > 100.0:
        return None

    typed_total = _non_negative_int(raw.get("typed_total"))
    correct_final = _non_negative_int(raw.get("correct_final"))
    typed_final = _non_negative_int(raw.get("typed_final"))
    target_length = _non_negative_int(raw.get("target_length"))
    if typed_total is None or correct_final is None or typed_final is None or target_length is None:
        return None

    completed_at = raw.get("completed_at", "")
    source = raw.get("source", "")
    finish_reason = raw.get("finish_reason", "")
    return AttemptRecord(
        completed_at=completed_at if isinstance(completed_at, str) else "",
        source=source if isinstance(source, str) else "",
        finish_reason=finish_reason if isinstance(finish_reason, str) else "",
        duration_seconds=int(duration),
        elapsed_seconds=elapsed,
        net_cpm=net_cpm,
        gross_cpm=gross_cpm,
        accuracy=accuracy,
        typed_total=typed_total,
        correct_final=correct_final,
        typed_final=typed_final,
        target_length=target_length,
    )


def _attempt_payload(attempt: AttemptRecord) -> dict[str, object]:
    return {
        "completed_at": attempt.completed_at,
        "source": attempt.source,
        "finish_reason": attempt.finish_reason,
        "duration_seconds": attempt.duration_seconds,
        "elapsed_seconds": attempt.elapsed_seconds,
        "net_cpm": attempt.net_cpm,
        "gross_cpm": attempt.gross_cpm,
        "accuracy": attempt.accuracy,
        "typed_total": attempt.typed_total,
        "correct_final": attempt.correct_final,
        "typed_final": attempt.typed_final,
        "target_length": attempt.target_length,
    }


def load_stats(path: Path | None = None) -> tuple[AttemptRecord, ...]:
    """Load stored attempts, skipping malformed entries and returning oldest first."""
    stats_path = path if path is not None else default_stats_path()
    try:
        raw = stats_path.read_text(encoding="utf-8")
        data: Any = tomllib.loads(raw)
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError):
        return ()
    if not isinstance(data, dict):
        return ()
    raw_attempts = data.get("attempts", [])
    if not isinstance(raw_attempts, list):
        return ()

    attempts: list[AttemptRecord] = []
    for item in raw_attempts:
        attempt = _sanitize_attempt(item)
        if attempt is not None:
            attempts.append(attempt)
    return tuple(attempts[-MAX_STORED_ATTEMPTS:])


def save_stats(
    attempts: Sequence[AttemptRecord],
    path: Path | None = None,
    *,
    ui_language: object = "auto",
) -> None:
    """Atomically write attempts to the local TOML statistics file."""
    stats_path = path if path is not None else default_stats_path()
    stored = list(attempts)[-MAX_STORED_ATTEMPTS:]
    payload = {
        "version": STATS_VERSION,
        "attempts": [_attempt_payload(attempt) for attempt in stored],
    }
    text = tomli_w.dumps(payload)
    temporary_name: str | None = None
    try:
        stats_path.parent.mkdir(parents=True, exist_ok=True)
        descriptor, temporary_name = tempfile.mkstemp(
            prefix=".stats-", suffix=".tmp", dir=str(stats_path.parent), text=True
        )
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            handle.write(text)
        os.replace(temporary_name, stats_path)
        temporary_name = None
    except OSError as exc:
        raise StatsError(
            translate(
                ui_language,
                "stats.save_failed",
                path=stats_path,
                error=exc,
            )
        ) from exc
    finally:
        if temporary_name is not None:
            with contextlib.suppress(OSError):
                os.unlink(temporary_name)


def append_attempt(
    attempts: Sequence[AttemptRecord],
    attempt: AttemptRecord,
) -> tuple[AttemptRecord, ...]:
    """Append one attempt and keep only the newest stored entries."""
    return (*tuple(attempts), attempt)[-MAX_STORED_ATTEMPTS:]


def summarize_attempts(attempts: Sequence[AttemptRecord]) -> StatsSummary:
    """Calculate aggregate statistics and progress deltas for stored attempts."""
    if not attempts:
        return StatsSummary(
            count=0,
            total_seconds=0.0,
            total_typed=0,
            average_net_cpm=0.0,
            best_net_cpm=0.0,
            average_gross_cpm=0.0,
            average_accuracy=0.0,
            best_accuracy=0.0,
            latest_net_cpm=None,
            previous_net_cpm=None,
            first_net_cpm=None,
        )
    count = len(attempts)
    net_values = [attempt.net_cpm for attempt in attempts]
    gross_values = [attempt.gross_cpm for attempt in attempts]
    accuracy_values = [attempt.accuracy for attempt in attempts]
    return StatsSummary(
        count=count,
        total_seconds=sum(attempt.elapsed_seconds for attempt in attempts),
        total_typed=sum(attempt.typed_total for attempt in attempts),
        average_net_cpm=sum(net_values) / count,
        best_net_cpm=max(net_values),
        average_gross_cpm=sum(gross_values) / count,
        average_accuracy=sum(accuracy_values) / count,
        best_accuracy=max(accuracy_values),
        latest_net_cpm=net_values[-1],
        previous_net_cpm=net_values[-2] if count >= 2 else None,
        first_net_cpm=net_values[0],
    )


def utc_timestamp(now: datetime | None = None) -> str:
    """Return an ISO-8601 UTC timestamp for storing an attempt."""
    current = now if now is not None else datetime.now(timezone.utc)
    if current.tzinfo is None:
        current = current.replace(tzinfo=timezone.utc)
    return current.astimezone(timezone.utc).isoformat(timespec="seconds")


def format_total_time(seconds: float, *, ui_language: object = "auto") -> str:
    """Format accumulated practice time in a compact localized form."""
    language = resolve_ui_language(ui_language)
    hour_unit = translate(language, "time.hour")
    minute_unit = translate(language, "time.minute")
    second_unit = translate(language, "time.second")
    total = max(0, int(round(float(seconds))))
    hours, remainder = divmod(total, 3600)
    minutes, secs = divmod(remainder, 60)
    if hours:
        return f"{hours} {hour_unit} {minutes} {minute_unit}" if minutes else f"{hours} {hour_unit}"
    if minutes:
        return (
            f"{minutes} {minute_unit} {secs} {second_unit}" if secs else f"{minutes} {minute_unit}"
        )
    return f"{secs} {second_unit}"


def format_attempt_time(value: str, *, tz: tzinfo | None = None) -> str:
    """Format a stored ISO timestamp as local ``DD.MM HH:MM`` or a dash."""
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return "—"
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    local = parsed.astimezone(tz) if tz is not None else parsed.astimezone()
    return local.strftime("%d.%m %H:%M")


def format_cpm_delta(value: float | None) -> str:
    """Format a Net CPM change with an explicit sign."""
    if value is None:
        return "—"
    rounded = round(float(value), 1)
    if rounded == 0:
        return "0.0 CPM"
    sign = "+" if rounded > 0 else ""
    return f"{sign}{rounded:.1f} CPM"


__all__ = [
    "MAX_STORED_ATTEMPTS",
    "STATS_FILENAME",
    "STATS_VERSION",
    "AttemptRecord",
    "StatsError",
    "StatsSummary",
    "append_attempt",
    "default_stats_path",
    "format_attempt_time",
    "format_cpm_delta",
    "format_total_time",
    "load_stats",
    "save_stats",
    "stats_path_for_config",
    "summarize_attempts",
    "utc_timestamp",
]
