"""Tests for the command-line interface."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from typspeed import __version__
from typspeed.cli import apply_cli_overrides, build_parser, main, parse_args
from typspeed.config import AppConfig, load_config, save_config
from typspeed.texts import SourceError


def test_parse_args_defaults() -> None:
    args = parse_args([])
    assert args.url is None
    assert args.file is None
    assert args.time is None
    assert args.language is None
    assert not hasattr(args, "input_pane")


def test_parse_args_accepts_valid_overrides() -> None:
    args = parse_args(["--time", "2", "--lang", " RU ", "--url", " https://example.com/text "])
    assert args.time == 120
    assert args.language == "ru"
    assert args.url == "https://example.com/text"
    assert args.file is None


def test_parse_args_accepts_local_file(tmp_path: Path) -> None:
    sample = tmp_path / "sample.txt"
    sample.write_text("Текст для набора", encoding="utf-8")

    args = parse_args(["--file", f"  {sample}  "])
    assert args.file == str(sample)
    assert args.url is None

    short = parse_args(["-f", str(sample)])
    assert short.file == str(sample)


def test_parse_args_accepts_short_aliases() -> None:
    args = parse_args(["-t", "3", "-l", "ru", "-u", "https://example.com/text"])
    assert args.time == 180
    assert args.language == "ru"
    assert args.url == "https://example.com/text"


def test_parse_args_rejects_url_and_file_together(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    sample = tmp_path / "sample.txt"
    sample.write_text("Текст для набора", encoding="utf-8")

    with pytest.raises(SystemExit) as exc_info:
        parse_args(["--url", "https://example.com/text", "--file", str(sample)])
    assert exc_info.value.code == 2
    assert "not allowed" in capsys.readouterr().err


@pytest.mark.parametrize("value", ["", "   "])
def test_parse_args_rejects_empty_file(value: str, capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exc_info:
        parse_args(["--file", value])
    assert exc_info.value.code == 2
    assert "путь" in capsys.readouterr().err.lower()


def test_parse_args_rejects_missing_file_and_directory(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit) as exc_info:
        parse_args(["--file", str(tmp_path / "missing.txt")])
    assert exc_info.value.code == 2
    assert "не найден" in capsys.readouterr().err.lower()

    with pytest.raises(SystemExit) as exc_info:
        parse_args(["--file", str(tmp_path)])
    assert exc_info.value.code == 2
    assert "не на файл" in capsys.readouterr().err.lower()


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
        "-f",
        "--file",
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


def test_parser_and_help_support_english_override(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exc_info:
        parse_args(["--help"], ui_language="en")
    assert exc_info.value.code == 0
    output = capsys.readouterr().out
    assert "terminal typing speed trainer" in output
    assert "load text from an http(s) URL" in output
    assert "show version and exit" in output
    assert "тренажёр" not in output
    assert "--url" in output and "--file" in output and "--lang" in output


@pytest.mark.parametrize(
    ("argv", "expected_message"),
    [
        (["--time", "0"], "duration must be from 1 to 10 minutes"),
        (["--time", "abc"], "duration must be a whole number of minutes"),
        (["--lang", ""], "Enter a language code"),
        (["--lang", "en us"], "Invalid language code"),
        (["--url", "ftp://example.com/text"], "URL must start with http:// or https://"),
        (["--file", "   "], "Enter a local file path"),
    ],
)
def test_cli_errors_are_localized_in_english(
    argv: list[str],
    expected_message: str,
    capsys: pytest.CaptureFixture[str],
) -> None:
    with pytest.raises(SystemExit) as exc_info:
        parse_args(argv, ui_language="en")
    assert exc_info.value.code == 2
    assert expected_message in capsys.readouterr().err


def test_apply_cli_overrides_errors_are_localized() -> None:
    with pytest.raises(ValueError, match="Cannot specify both a URL and a local file"):
        apply_cli_overrides(
            AppConfig(),
            url="https://example.com/text",
            file_path="/tmp/example.txt",
            ui_language="en",
        )
    with pytest.raises(ValueError, match="Duration must be"):
        apply_cli_overrides(AppConfig(), duration=45, ui_language="en")
    with pytest.raises(ValueError, match="Invalid language code"):
        apply_cli_overrides(AppConfig(), language="en us", ui_language="en")


def test_main_uses_configured_ui_language_for_cli_help(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    path = tmp_path / "config.toml"
    save_config(AppConfig(ui_language="en"), path)

    with pytest.raises(SystemExit) as exc_info:
        main(["--help"], config_path=path)
    assert exc_info.value.code == 0
    output = capsys.readouterr().out
    assert "terminal typing speed trainer" in output
    assert "тренажёр" not in output


def test_parse_args_auto_ui_language_follows_system_locale(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv("LANG", "en_US.UTF-8")
    with pytest.raises(SystemExit) as exc_info:
        parse_args(["--time", "0"])
    assert exc_info.value.code == 2
    assert "duration must be from" in capsys.readouterr().err


def test_apply_cli_overrides_only_changes_requested_fields() -> None:
    stored = AppConfig(60, "wikipedia", "https://saved.example/text")
    unchanged = apply_cli_overrides(stored)
    assert unchanged == stored
    assert unchanged is not stored

    duration_only = apply_cli_overrides(stored, duration=90)
    assert duration_only == AppConfig(90, "wikipedia", "https://saved.example/text")

    url_only = apply_cli_overrides(stored, url=" https://cli.example/text ")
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


def test_apply_cli_overrides_supports_local_file(tmp_path: Path) -> None:
    sample = tmp_path / "sample.txt"
    sample.write_text("Текст для набора", encoding="utf-8")
    stored = AppConfig(60, "wikipedia", "https://saved.example/text")

    effective = apply_cli_overrides(stored, file_path=str(sample))

    assert effective == AppConfig(
        duration_seconds=60,
        source_mode="file",
        custom_url="https://saved.example/text",
        language="en",
        custom_file=str(sample),
    )
    assert stored == AppConfig(60, "wikipedia", "https://saved.example/text")

    with pytest.raises(ValueError):
        apply_cli_overrides(
            stored,
            url="https://cli.example/text",
            file_path=str(sample),
        )


def test_apply_cli_overrides_rejects_invalid_duration() -> None:
    with pytest.raises(ValueError):
        apply_cli_overrides(AppConfig(), duration=45)


def test_apply_cli_overrides_rejects_invalid_language() -> None:
    with pytest.raises(ValueError):
        apply_cli_overrides(AppConfig(), language="russian language")


def test_apply_cli_overrides_rejects_invalid_direct_url() -> None:
    with pytest.raises(SourceError, match="URL must start with http:// or https://"):
        apply_cli_overrides(AppConfig(), url="ftp://example.com/text", ui_language="en")
    with pytest.raises(SourceError, match="Введите URL"):
        apply_cli_overrides(AppConfig(), url="   ", ui_language="ru")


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


def test_main_applies_file_override_without_persisting_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "config.toml"
    sample = tmp_path / "sample.txt"
    sample.write_text("Текст для набора", encoding="utf-8")
    stored = AppConfig(60, "wikipedia", "https://saved.example/text")
    save_config(stored, path)

    captured: dict[str, Any] = {}

    class FakeApp:
        def __init__(self, **kwargs: Any) -> None:
            captured.update(kwargs)

        def run(self) -> None:
            captured["ran"] = True

    monkeypatch.setattr("typspeed.app.TypspeedApp", FakeApp)

    assert main(["--time", "2", "--file", str(sample)], config_path=path) == 0
    assert captured["ran"] is True
    assert captured["config"] == AppConfig(
        duration_seconds=120,
        source_mode="file",
        custom_url="https://saved.example/text",
        language="en",
        custom_file=str(sample),
    )
    assert captured["saved_config"] == stored
    assert captured["config_path"] == path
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
