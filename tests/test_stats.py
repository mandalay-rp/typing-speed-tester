"""Tests for persistent statistics, summaries, and formatting helpers."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from typspeed.config import CONFIG_ENV_VAR
from typspeed.stats import (
    MAX_STORED_ATTEMPTS,
    AttemptRecord,
    StatsError,
    append_attempt,
    default_stats_path,
    format_attempt_time,
    format_cpm_delta,
    format_total_time,
    load_stats,
    save_stats,
    stats_path_for_config,
    summarize_attempts,
    utc_timestamp,
)


def make_attempt(**overrides: object) -> AttemptRecord:
    values: dict[str, object] = {
        "completed_at": "2026-12-28T10:00:00+00:00",
        "source": "Wikipedia EN · «Test»",
        "finish_reason": "time",
        "duration_seconds": 60,
        "elapsed_seconds": 60.0,
        "net_cpm": 180.0,
        "gross_cpm": 190.0,
        "accuracy": 95.0,
        "typed_total": 190,
        "correct_final": 180,
        "typed_final": 180,
        "target_length": 900,
    }
    values.update(overrides)
    return AttemptRecord(**values)  # type: ignore[arg-type]


def test_save_and_load_stats_roundtrip(tmp_path: Path) -> None:
    path = tmp_path / "nested" / "stats.toml"
    first = make_attempt()
    second = make_attempt(
        completed_at="2026-12-28T10:05:00+00:00",
        source="Файл · sample.txt",
        finish_reason="manual",
        duration_seconds=90,
        elapsed_seconds=12.5,
        net_cpm=240.5,
        gross_cpm=260.0,
        accuracy=98.5,
        typed_total=54,
        correct_final=50,
        typed_final=50,
        target_length=1350,
    )

    save_stats((first, second), path)
    assert load_stats(path) == (first, second)
    content = path.read_text(encoding="utf-8")
    assert "version = 1" in content
    assert "[[attempts]]" in content
    assert 'source = "Файл · sample.txt"' in content
    assert list(path.parent.glob(".stats-*.tmp")) == []


def test_load_stats_returns_empty_for_missing_or_corrupt_files(tmp_path: Path) -> None:
    path = tmp_path / "stats.toml"
    assert load_stats(path) == ()

    path.write_text("not valid toml [[[", encoding="utf-8")
    assert load_stats(path) == ()

    path.write_text('attempts = "not a list"\n', encoding="utf-8")
    assert load_stats(path) == ()


def test_load_stats_skips_malformed_entries_and_keeps_valid_ones(tmp_path: Path) -> None:
    valid = make_attempt(source="Wikipedia EN")
    path = tmp_path / "stats.toml"
    path.write_text(
        "\n".join(
            [
                "version = 1",
                "[[attempts]]",
                'completed_at = "2026-12-28T10:00:00+00:00"',
                'source = "Wikipedia EN"',
                'finish_reason = "time"',
                "duration_seconds = 60",
                "elapsed_seconds = 60.0",
                "net_cpm = 180.0",
                "gross_cpm = 190.0",
                "accuracy = 95.0",
                "typed_total = 190",
                "correct_final = 180",
                "typed_final = 180",
                "target_length = 900",
                "[[attempts]]",
                "duration_seconds = true",
                "[[attempts]]",
                "duration_seconds = 60",
                "elapsed_seconds = 60.0",
                "net_cpm = 180.0",
                "gross_cpm = 190.0",
                "accuracy = 150.0",
                "typed_total = 190",
                "correct_final = 180",
                "typed_final = 180",
                "target_length = 900",
                "[[attempts]]",
                'source = "missing numeric fields"',
            ]
        ),
        encoding="utf-8",
    )
    assert load_stats(path) == (valid,)


def test_save_stats_failure_raises_without_leaving_temp_files(tmp_path: Path) -> None:
    target_directory = tmp_path / "as-directory"
    target_directory.mkdir()
    with pytest.raises(StatsError):
        save_stats((make_attempt(),), target_directory)
    assert list(tmp_path.glob(".stats-*.tmp")) == []


def test_save_stats_failure_message_uses_ui_language(tmp_path: Path) -> None:
    target_directory = tmp_path / "as-directory"
    target_directory.mkdir()

    with pytest.raises(StatsError, match="Не удалось сохранить статистику"):
        save_stats((make_attempt(),), target_directory, ui_language="ru")
    with pytest.raises(StatsError, match="Could not save statistics") as exc_info:
        save_stats((make_attempt(),), target_directory, ui_language="en")
    assert str(target_directory) in str(exc_info.value)
    assert list(tmp_path.glob(".stats-*.tmp")) == []


def test_append_attempt_keeps_latest_entries(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("typspeed.stats.MAX_STORED_ATTEMPTS", 2)
    first = make_attempt(net_cpm=100.0)
    second = make_attempt(net_cpm=200.0)
    third = make_attempt(net_cpm=300.0)

    assert append_attempt((), first) == (first,)
    assert append_attempt((first, second), third) == (second, third)


def test_summarize_attempts_empty() -> None:
    summary = summarize_attempts(())
    assert summary.count == 0
    assert summary.total_seconds == 0.0
    assert summary.total_typed == 0
    assert summary.average_net_cpm == 0.0
    assert summary.best_net_cpm == 0.0
    assert summary.average_accuracy == 0.0
    assert summary.latest_net_cpm is None
    assert summary.net_cpm_change_previous is None
    assert summary.net_cpm_change_first is None


def test_summarize_attempts_averages_best_and_progress() -> None:
    attempts = (
        make_attempt(
            elapsed_seconds=30.0,
            net_cpm=100.0,
            gross_cpm=110.0,
            accuracy=90.0,
            typed_total=50,
        ),
        make_attempt(
            elapsed_seconds=60.0,
            net_cpm=150.0,
            gross_cpm=160.0,
            accuracy=95.0,
            typed_total=150,
        ),
        make_attempt(
            elapsed_seconds=90.0,
            net_cpm=120.0,
            gross_cpm=140.0,
            accuracy=100.0,
            typed_total=200,
        ),
    )
    summary = summarize_attempts(attempts)
    assert summary.count == 3
    assert summary.total_seconds == 180.0
    assert summary.total_typed == 400
    assert summary.average_net_cpm == pytest.approx(370.0 / 3)
    assert summary.best_net_cpm == 150.0
    assert summary.average_gross_cpm == pytest.approx(410.0 / 3)
    assert summary.average_accuracy == pytest.approx(95.0)
    assert summary.best_accuracy == 100.0
    assert summary.first_net_cpm == 100.0
    assert summary.previous_net_cpm == 150.0
    assert summary.latest_net_cpm == 120.0
    assert summary.net_cpm_change_previous == pytest.approx(-30.0)
    assert summary.net_cpm_change_first == pytest.approx(20.0)


def test_summarize_single_attempt_has_no_progress_delta() -> None:
    summary = summarize_attempts((make_attempt(net_cpm=123.4),))
    assert summary.count == 1
    assert summary.latest_net_cpm == 123.4
    assert summary.net_cpm_change_previous is None
    assert summary.net_cpm_change_first == 0.0


def test_utc_timestamp_normalizes_naive_and_aware_values() -> None:
    naive = datetime(2026, 12, 28, 12, 30, 15)
    assert utc_timestamp(naive) == "2026-12-28T12:30:15+00:00"
    aware = datetime(
        2026,
        12,
        28,
        15,
        30,
        15,
        tzinfo=timezone(timedelta(hours=3)),
    )
    assert utc_timestamp(aware) == "2026-12-28T12:30:15+00:00"


@pytest.mark.parametrize(
    ("seconds", "expected"),
    [
        (0, "0 с"),
        (45.4, "45 с"),
        (60, "1 мин"),
        (90, "1 мин 30 с"),
        (3599, "59 мин 59 с"),
        (3600, "1 ч"),
        (3900, "1 ч 5 мин"),
        (7385, "2 ч 3 мин"),
    ],
)
def test_format_total_time(seconds: float, expected: str) -> None:
    assert format_total_time(seconds, ui_language="ru") == expected


@pytest.mark.parametrize(
    ("seconds", "expected"),
    [
        (0, "0 s"),
        (45.4, "45 s"),
        (60, "1 min"),
        (90, "1 min 30 s"),
        (3599, "59 min 59 s"),
        (3600, "1 h"),
        (3900, "1 h 5 min"),
        (7385, "2 h 3 min"),
    ],
)
def test_format_total_time_english(seconds: float, expected: str) -> None:
    assert format_total_time(seconds, ui_language="en") == expected


def test_format_attempt_time_uses_requested_timezone_and_handles_bad_values() -> None:
    utc = timezone.utc
    plus_three = timezone(timedelta(hours=3))
    assert format_attempt_time("2026-12-28T10:05:00+00:00", tz=utc) == "28.12 10:05"
    assert format_attempt_time("2026-12-28T10:05:00+00:00", tz=plus_three) == "28.12 13:05"
    assert format_attempt_time("2026-12-28T10:05:00Z", tz=utc) == "28.12 10:05"
    assert format_attempt_time("2026-12-28T10:05:00", tz=utc) == "28.12 10:05"
    assert format_attempt_time("not a date", tz=utc) == "—"


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (None, "—"),
        (0.0, "0.0 CPM"),
        (0.04, "0.0 CPM"),
        (-0.04, "0.0 CPM"),
        (12.34, "+12.3 CPM"),
        (-5.67, "-5.7 CPM"),
    ],
)
def test_format_cpm_delta(value: float | None, expected: str) -> None:
    assert format_cpm_delta(value) == expected


def test_stats_paths_follow_config_directory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(CONFIG_ENV_VAR, str(tmp_path))
    assert default_stats_path() == tmp_path / "stats.toml"
    assert stats_path_for_config(tmp_path / "config.toml") == tmp_path / "stats.toml"


def test_max_stored_attempts_is_positive() -> None:
    assert MAX_STORED_ATTEMPTS > 0
