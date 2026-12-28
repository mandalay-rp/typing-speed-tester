"""Persistent TOML configuration for Typspeed."""

from __future__ import annotations

import contextlib
import os
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import tomli_w
from platformdirs import user_config_dir

if sys.version_info >= (3, 11):
    import tomllib
else:  # pragma: no cover - exercised on Python 3.10
    import tomli as tomllib

from .localization import (
    DEFAULT_UI_LANGUAGE,
    normalize_ui_language,
    translate,
)
from .texts import (
    DEFAULT_LANGUAGE,
    SourceError,
    validate_file_path,
    validate_language,
    validate_url,
)
from .typing import DEFAULT_DURATION_SECONDS, validate_duration

CONFIG_ENV_VAR = "TYPSPEED_CONFIG_DIR"
CONFIG_FILENAME = "config.toml"
SOURCE_MODES = ("wikipedia", "url", "file")


class ConfigError(Exception):
    """Raised when configuration cannot be written."""


@dataclass
class AppConfig:
    """User-adjustable Typspeed settings."""

    duration_seconds: int = DEFAULT_DURATION_SECONDS
    source_mode: str = "wikipedia"
    custom_url: str = ""
    language: str = DEFAULT_LANGUAGE
    custom_file: str = ""
    ui_language: str = DEFAULT_UI_LANGUAGE


def sanitize_config(config: AppConfig) -> AppConfig:
    """Return a safe copy of a configuration, falling back to defaults per field."""
    try:
        duration = validate_duration(config.duration_seconds)
    except ValueError:
        duration = DEFAULT_DURATION_SECONDS
    try:
        language = validate_language(config.language)
    except ValueError:
        language = DEFAULT_LANGUAGE

    mode = config.source_mode if config.source_mode in SOURCE_MODES else "wikipedia"
    custom_url = config.custom_url.strip() if isinstance(config.custom_url, str) else ""
    custom_file = config.custom_file.strip() if isinstance(config.custom_file, str) else ""
    if mode == "url":
        try:
            custom_url = validate_url(custom_url)
        except SourceError:
            mode = "wikipedia"
    elif mode == "file":
        try:
            custom_file = validate_file_path(custom_file)
        except SourceError:
            mode = "wikipedia"
    ui_language = normalize_ui_language(config.ui_language)
    return AppConfig(
        duration_seconds=duration,
        source_mode=mode,
        custom_url=custom_url,
        language=language,
        custom_file=custom_file,
        ui_language=ui_language,
    )


def config_dir() -> Path:
    """Directory containing the Typspeed configuration file."""
    override = os.environ.get(CONFIG_ENV_VAR, "").strip()
    if override:
        return Path(override).expanduser()
    return Path(user_config_dir("typspeed", appauthor=False))


def default_config_path() -> Path:
    """Default path of the TOML configuration file."""
    return config_dir() / CONFIG_FILENAME


def load_config(path: Path | None = None) -> AppConfig:
    """Load configuration, returning defaults for missing or invalid values."""
    config_path = path if path is not None else default_config_path()
    try:
        raw = config_path.read_text(encoding="utf-8")
        data: Any = tomllib.loads(raw)
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError):
        return AppConfig()
    if not isinstance(data, dict):
        return AppConfig()

    raw_duration = data.get("duration_seconds", DEFAULT_DURATION_SECONDS)
    duration = (
        raw_duration
        if isinstance(raw_duration, int) and not isinstance(raw_duration, bool)
        else DEFAULT_DURATION_SECONDS
    )
    raw_mode = data.get("source_mode", "wikipedia")
    mode = raw_mode if isinstance(raw_mode, str) else "wikipedia"
    raw_url = data.get("custom_url", "")
    custom_url = raw_url if isinstance(raw_url, str) else ""
    raw_language = data.get("language", DEFAULT_LANGUAGE)
    language = raw_language if isinstance(raw_language, str) else DEFAULT_LANGUAGE
    raw_file = data.get("custom_file", "")
    custom_file = raw_file if isinstance(raw_file, str) else ""
    raw_ui_language = data.get("ui_language", DEFAULT_UI_LANGUAGE)
    ui_language = raw_ui_language if isinstance(raw_ui_language, str) else DEFAULT_UI_LANGUAGE
    return sanitize_config(
        AppConfig(
            duration_seconds=duration,
            source_mode=mode,
            custom_url=custom_url,
            language=language,
            custom_file=custom_file,
            ui_language=ui_language,
        )
    )


def save_config(config: AppConfig, path: Path | None = None) -> None:
    """Atomically write configuration to disk."""
    config_path = path if path is not None else default_config_path()
    sanitized = sanitize_config(config)
    payload = {
        "duration_seconds": sanitized.duration_seconds,
        "source_mode": sanitized.source_mode,
        "custom_url": sanitized.custom_url,
        "custom_file": sanitized.custom_file,
        "language": sanitized.language,
        "ui_language": sanitized.ui_language,
    }
    text = tomli_w.dumps(payload)
    temporary_name: str | None = None
    try:
        config_path.parent.mkdir(parents=True, exist_ok=True)
        descriptor, temporary_name = tempfile.mkstemp(
            prefix=".config-", suffix=".tmp", dir=str(config_path.parent), text=True
        )
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            handle.write(text)
        os.replace(temporary_name, config_path)
        temporary_name = None
    except OSError as exc:
        raise ConfigError(
            translate(
                sanitized.ui_language,
                "config.save_failed",
                path=config_path,
                error=exc,
            )
        ) from exc
    finally:
        if temporary_name is not None:
            with contextlib.suppress(OSError):
                os.unlink(temporary_name)
