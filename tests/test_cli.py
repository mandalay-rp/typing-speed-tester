"""Tests for the command-line interface."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from typspeed import __version__
from typspeed.cli import apply_cli_overrides, build_parser, main, parse_args
from typspeed.config import AppConfig, load_config, save_config


def test_parse_args_defaults() -> None:
    args = parse_args([])
    assert args.url is None
    assert args.time is None


def test_parse_args_accepts_valid_overrides() -> None:
    args = parse_args(["--time", "90", "--url", " https://example.com/text "])
    assert args.time == 90
    assert args.url == "https://example.com/text"


@pytest.mark.parametrize("value", ["45", "15", "630", "abc", "60.5", "-30"])
def test_parse_args_rejects_invalid_time(value: str, capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exc_info:
        parse_args(["--time", value])
    assert exc_info.value.code == 2
    assert "длительность" in capsys.readouterr().err.lower()


@pytest.mark.parametrize("url", ["ftp://example.com/text", "example.com", "http://"])
def test_parse_args_rejects_invalid_url(url: str, capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exc_info:
        parse_args(["--url", url])
    assert exc_info.value.code == 2
    assert "http" in capsys.readouterr().err.lower()


def test_version_option(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exc_info:
        parse_args(["--version"])
    assert exc_info.value.code == 0
    assert capsys.readouterr().out.strip() == f"Typspeed {__version__}"


def test_help_option_lists_flags(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exc_info:
        parse_args(["--help"])
    assert exc_info.value.code == 0
    output = capsys.readouterr().out
    for flag in ("--url", "--time", "--version"):
        assert flag in output


def test_parser_metadata() -> None:
    parser = build_parser()
    assert parser.prog == "typspeed"
    assert parser.description


def test_apply_cli_overrides_only_changes_requested_fields() -> None:
    stored = AppConfig(60, "wikipedia", "https://saved.example/text")
    unchanged = apply_cli_overrides(stored)
    assert unchanged == stored
    assert unchanged is not stored

    duration_only = apply_cli_overrides(stored, duration=90)
    assert duration_only == AppConfig(90, "wikipedia", "https://saved.example/text")

    url_only = apply_cli_overrides(stored, url="https://cli.example/text")
    assert url_only == AppConfig(60, "url", "https://cli.example/text")

    both = apply_cli_overrides(stored, url="https://cli.example/text", duration=120)
    assert both == AppConfig(120, "url", "https://cli.example/text")
    assert stored == AppConfig(60, "wikipedia", "https://saved.example/text")


def test_apply_cli_overrides_rejects_invalid_duration() -> None:
    with pytest.raises(ValueError):
        apply_cli_overrides(AppConfig(), duration=45)


def test_main_applies_overrides_without_persisting_them(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "config.toml"
    stored = AppConfig(60, "wikipedia", "https://saved.example/text")
    save_config(stored, path)

    captured: dict[str, Any] = {}

    class FakeApp:
        def __init__(self, **kwargs: Any) -> None:
            captured.update(kwargs)

        def run(self) -> None:
            captured["ran"] = True

    monkeypatch.setattr("typspeed.app.TypspeedApp", FakeApp)

    assert main(["--time", "90", "--url", "https://cli.example/text"], config_path=path) == 0
    assert captured["ran"] is True
    assert captured["config"] == AppConfig(90, "url", "https://cli.example/text")
    assert captured["saved_config"] == stored
    assert captured["config_path"] == path
    # No UI changes were made during startup, so the stored file is untouched.
    assert load_config(path) == stored


def test_main_without_overrides_uses_stored_config(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "config.toml"
    stored = AppConfig(120, "wikipedia", "https://saved.example/text")
    save_config(stored, path)
    captured: dict[str, Any] = {}

    class FakeApp:
        def __init__(self, **kwargs: Any) -> None:
            captured.update(kwargs)

        def run(self) -> None:
            captured["ran"] = True

    monkeypatch.setattr("typspeed.app.TypspeedApp", FakeApp)

    assert main([], config_path=path) == 0
    assert captured["config"] == stored
    assert captured["saved_config"] == stored
    assert captured["ran"] is True
