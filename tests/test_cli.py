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
    assert args.language is None
    assert not hasattr(args, "input_pane")


def test_parse_args_accepts_valid_overrides() -> None:
    args = parse_args(["--time", "2", "--lang", " RU ", "--url", " https://example.com/text "])
    assert args.time == 120
    assert args.language == "ru"
    assert args.url == "https://example.com/text"


def test_parse_args_accepts_short_aliases() -> None:
    args = parse_args(["-t", "3", "-l", "ru", "-u", "https://example.com/text"])
    assert args.time == 180
    assert args.language == "ru"
    assert args.url == "https://example.com/text"


@pytest.mark.parametrize("flag", ["-i", "--input-pane"])
def test_removed_input_pane_option_is_rejected(
    flag: str, capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit) as exc_info:
        parse_args([flag])
    assert exc_info.value.code == 2
    assert flag in capsys.readouterr().err


@pytest.mark.parametrize("value", ["1", "3", "10"])
def test_parse_args_converts_minutes_to_seconds(value: str) -> None:
    assert parse_args(["--time", value]).time == int(value) * 60


def test_parse_args_accepts_language_alias() -> None:
    args = parse_args(["--language", " EN "])
    assert args.language == "en"


@pytest.mark.parametrize("value", ["0", "11", "15", "45", "630", "abc", "1.5", "-1"])
def test_parse_args_rejects_invalid_time(value: str, capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exc_info:
        parse_args(["--time", value])
    assert exc_info.value.code == 2
    assert "длительность" in capsys.readouterr().err.lower()


@pytest.mark.parametrize("value", ["", "e", "русский", "en us", "../ru", "e1"])
def test_parse_args_rejects_invalid_language(
    value: str, capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit) as exc_info:
        parse_args(["--lang", value])
    assert exc_info.value.code == 2
    assert "язык" in capsys.readouterr().err.lower()


@pytest.mark.parametrize("url", ["ftp://example.com/text", "example.com", "http://"])
def test_parse_args_rejects_invalid_url(url: str, capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exc_info:
        parse_args(["--url", url])
    assert exc_info.value.code == 2
    assert "http" in capsys.readouterr().err.lower()


@pytest.mark.parametrize("flag", ["-v", "--version"])
def test_version_option(flag: str, capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exc_info:
        parse_args([flag])
    assert exc_info.value.code == 0
    assert capsys.readouterr().out.strip() == f"Typspeed {__version__}"


def test_help_option_lists_flags(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exc_info:
        parse_args(["--help"])
    assert exc_info.value.code == 0
    output = capsys.readouterr().out
    for flag in (
        "-u",
        "--url",
        "-t",
        "--time",
        "-l",
        "--lang",
        "--language",
        "-v",
        "--version",
    ):
        assert flag in output
    assert "--input-pane" not in output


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

    language_only = apply_cli_overrides(stored, language=" RU ")
    assert language_only == AppConfig(60, "wikipedia", "https://saved.example/text", "ru")

    both = apply_cli_overrides(
        stored,
        url="https://cli.example/text",
        duration=120,
        language="ru",
    )
    assert both == AppConfig(120, "url", "https://cli.example/text", "ru")
    assert stored == AppConfig(60, "wikipedia", "https://saved.example/text")


def test_apply_cli_overrides_rejects_invalid_duration() -> None:
    with pytest.raises(ValueError):
        apply_cli_overrides(AppConfig(), duration=45)


def test_apply_cli_overrides_rejects_invalid_language() -> None:
    with pytest.raises(ValueError):
        apply_cli_overrides(AppConfig(), language="russian language")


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

    assert (
        main(
            ["--time", "2", "--lang", "ru", "--url", "https://cli.example/text"],
            config_path=path,
        )
        == 0
    )
    assert captured["ran"] is True
    assert captured["config"] == AppConfig(120, "url", "https://cli.example/text", "ru")
    assert captured["saved_config"] == stored
    assert captured["config_path"] == path
    assert "show_input_pane" not in captured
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
    assert "show_input_pane" not in captured
    assert captured["ran"] is True
