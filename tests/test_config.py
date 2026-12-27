"""Tests for persistent TOML configuration."""

from __future__ import annotations

from pathlib import Path

import pytest

from typspeed.config import (
    CONFIG_ENV_VAR,
    AppConfig,
    ConfigError,
    config_dir,
    default_config_path,
    load_config,
    sanitize_config,
    save_config,
)
from typspeed.typing import DEFAULT_DURATION_SECONDS


def test_load_config_returns_defaults_when_file_is_missing(tmp_path: Path) -> None:
    config = load_config(tmp_path / "missing.toml")
    assert config == AppConfig(
        duration_seconds=DEFAULT_DURATION_SECONDS,
        source_mode="wikipedia",
        custom_url="",
    )


def test_save_and_load_roundtrip(tmp_path: Path) -> None:
    path = tmp_path / "nested" / "config.toml"
    original = AppConfig(
        duration_seconds=90,
        source_mode="url",
        custom_url="https://example.com/article",
        language="ru",
    )
    save_config(original, path)

    assert path.is_file()
    content = path.read_text(encoding="utf-8")
    assert "duration_seconds = 90" in content
    assert 'source_mode = "url"' in content
    assert 'custom_url = "https://example.com/article"' in content
    assert 'language = "ru"' in content
    assert load_config(path) == original
    assert list(path.parent.glob(".config-*.tmp")) == []


@pytest.mark.parametrize(
    ("content", "expected_url"),
    [
        ("not valid toml [[[", ""),
        ("", ""),
        (
            "duration_seconds = 45\nsource_mode = 'url'\ncustom_url = 'ftp://bad'\n",
            "ftp://bad",
        ),
        ('duration_seconds = "sixty"\nsource_mode = 123\ncustom_url = ["x"]\n', ""),
        ("duration_seconds = true\nsource_mode = 'unknown'\ncustom_url = 42\n", ""),
    ],
)
def test_load_config_sanitizes_invalid_files(
    tmp_path: Path, content: str, expected_url: str
) -> None:
    path = tmp_path / "config.toml"
    path.write_text(content, encoding="utf-8")
    config = load_config(path)
    assert config == AppConfig(
        duration_seconds=DEFAULT_DURATION_SECONDS,
        source_mode="wikipedia",
        custom_url=expected_url,
    )


def test_sanitize_config_validates_each_field() -> None:
    assert sanitize_config(AppConfig(45, "wikipedia", "")) == AppConfig(60, "wikipedia", "")
    assert sanitize_config(AppConfig(90, "unknown", "https://example.com")) == AppConfig(
        90, "wikipedia", "https://example.com"
    )
    assert sanitize_config(AppConfig(60, "url", "ftp://bad")) == AppConfig(
        60, "wikipedia", "ftp://bad"
    )
    assert sanitize_config(AppConfig(60, "url", "  https://example.com/a  ")) == AppConfig(
        60, "url", "https://example.com/a"
    )
    assert sanitize_config(AppConfig(60, "wikipedia", "", " RU ")) == AppConfig(
        60, "wikipedia", "", "ru"
    )
    assert sanitize_config(AppConfig(60, "wikipedia", "", "not a language")) == AppConfig(
        60, "wikipedia", "", "en"
    )


def test_load_config_defaults_language_to_english_and_sanitizes_it(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    path.write_text("duration_seconds = 60\n", encoding="utf-8")
    assert load_config(path).language == "en"

    path.write_text('language = "ru"\n', encoding="utf-8")
    assert load_config(path).language == "ru"

    path.write_text('language = "../bad"\n', encoding="utf-8")
    assert load_config(path).language == "en"


def test_save_and_load_local_file_source_roundtrip(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    sample = tmp_path / "texts" / "sample.txt"
    original = AppConfig(
        duration_seconds=90,
        source_mode="file",
        custom_url="https://example.com/article",
        language="ru",
        custom_file=str(sample),
    )
    save_config(original, path)

    content = path.read_text(encoding="utf-8")
    assert f'custom_file = "{sample}"' in content
    assert load_config(path) == original


def test_sanitize_config_handles_local_file_source(tmp_path: Path) -> None:
    sample = tmp_path / "sample.txt"
    normalized = sanitize_config(
        AppConfig(duration_seconds=60, source_mode="file", custom_file=f"  {sample}  ")
    )
    assert normalized == AppConfig(duration_seconds=60, source_mode="file", custom_file=str(sample))

    assert sanitize_config(AppConfig(source_mode="file", custom_file="   ")) == AppConfig()
    assert (
        sanitize_config(
            AppConfig(source_mode="wikipedia", custom_file="  relative.txt  ")
        ).custom_file
        == "relative.txt"
    )
    unknown = sanitize_config(AppConfig(source_mode="unknown", custom_file=str(sample)))
    assert unknown.source_mode == "wikipedia"
    assert unknown.custom_file == str(sample)


def test_load_config_reads_and_sanitizes_custom_file(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    sample = tmp_path / "sample.txt"
    path.write_text(
        f'source_mode = "file"\ncustom_file = "{sample}"\n',
        encoding="utf-8",
    )
    config = load_config(path)
    assert config.source_mode == "file"
    assert config.custom_file == str(sample)

    path.write_text('source_mode = "file"\ncustom_file = ""\n', encoding="utf-8")
    config = load_config(path)
    assert config.source_mode == "wikipedia"
    assert config.custom_file == ""

    path.write_text('source_mode = "file"\ncustom_file = 42\n', encoding="utf-8")
    config = load_config(path)
    assert config.source_mode == "wikipedia"
    assert config.custom_file == ""


def test_save_config_sanitizes_before_writing(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    save_config(AppConfig(45, "url", "ftp://bad"), path)
    assert load_config(path) == AppConfig(60, "wikipedia", "ftp://bad")


def test_config_dir_respects_environment_override(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    override = tmp_path / "custom-config"
    monkeypatch.setenv(CONFIG_ENV_VAR, str(override))
    assert config_dir() == override
    assert default_config_path() == override / "config.toml"


def test_config_dir_defaults_to_platform_user_directory(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(CONFIG_ENV_VAR, raising=False)
    directory = config_dir()
    assert directory.name == "typspeed"
    assert default_config_path() == directory / "config.toml"


def test_save_config_failure_raises_config_error_without_leaving_temp_files(
    tmp_path: Path,
) -> None:
    target_directory = tmp_path / "as-directory"
    target_directory.mkdir()
    with pytest.raises(ConfigError):
        save_config(AppConfig(), target_directory)
    assert list(tmp_path.glob(".config-*.tmp")) == []
