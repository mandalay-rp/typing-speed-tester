"""Shared pytest fixtures for Typspeed tests."""

from __future__ import annotations

from collections.abc import Callable

import pytest


class FakeClock:
    """Controllable monotonic clock for deterministic timer tests."""

    def __init__(self, start: float = 1000.0) -> None:
        self.now = float(start)

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> float:
        self.now += seconds
        return self.now


@pytest.fixture
def fake_clock() -> Callable[[], FakeClock]:
    def factory(start: float = 1000.0) -> FakeClock:
        return FakeClock(start)

    return factory


@pytest.fixture(autouse=True)
def deterministic_ui_locale(monkeypatch: pytest.MonkeyPatch) -> None:
    """Default tests to a Russian system locale unless a test overrides it."""
    for variable in ("LC_ALL", "LC_MESSAGES", "LANGUAGE"):
        monkeypatch.delenv(variable, raising=False)
    monkeypatch.setenv("LANG", "ru_RU.UTF-8")
