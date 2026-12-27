"""Command-line interface for Typspeed."""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path

from . import __version__
from .config import AppConfig, default_config_path, load_config
from .texts import SourceError, validate_url
from .typing import (
    DEFAULT_DURATION_SECONDS,
    DURATION_STEP_SECONDS,
    MAX_DURATION_SECONDS,
    MIN_DURATION_SECONDS,
    validate_duration,
)


def _duration_argument(value: str) -> int:
    try:
        seconds = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("длительность должна быть целым числом секунд") from exc
    try:
        return validate_duration(seconds)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(str(exc)) from exc


def _url_argument(value: str) -> str:
    try:
        return validate_url(value)
    except SourceError as exc:
        raise argparse.ArgumentTypeError(str(exc)) from exc


def build_parser() -> argparse.ArgumentParser:
    """Create the Typspeed argument parser."""
    parser = argparse.ArgumentParser(
        prog="typspeed",
        description="Typspeed — тренажёр скорости печати в терминале (символы в минуту).",
        epilog=(
            "Примеры: typspeed | typspeed --time 90 | typspeed --url https://example.com/article"
        ),
    )
    parser.add_argument(
        "--url",
        metavar="URL",
        type=_url_argument,
        default=None,
        help="загрузить текст по http(s)-адресу на этот запуск",
    )
    parser.add_argument(
        "--time",
        metavar="СЕК",
        type=_duration_argument,
        default=None,
        help=(
            f"длительность теста на этот запуск: от {MIN_DURATION_SECONDS} до "
            f"{MAX_DURATION_SECONDS} секунд, шаг {DURATION_STEP_SECONDS}"
        ),
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"Typspeed {__version__}",
        help="показать версию и выйти",
    )
    return parser


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    """Parse command-line arguments."""
    return build_parser().parse_args(argv)


def apply_cli_overrides(
    stored: AppConfig,
    *,
    url: str | None = None,
    duration: int | None = None,
) -> AppConfig:
    """Apply one-run CLI overrides on top of the stored configuration."""
    effective = replace(stored)
    if duration is not None:
        effective.duration_seconds = validate_duration(duration)
    if url is not None:
        effective.source_mode = "url"
        effective.custom_url = url
    return effective


def main(argv: Sequence[str] | None = None, *, config_path: Path | None = None) -> int:
    """Run Typspeed with optional one-run CLI overrides."""
    args = parse_args(argv)
    path = config_path if config_path is not None else default_config_path()
    stored = load_config(path)
    effective = apply_cli_overrides(stored, url=args.url, duration=args.time)

    from .app import TypspeedApp

    app = TypspeedApp(config=effective, saved_config=stored, config_path=path)
    app.run()
    return 0


__all__ = [
    "DEFAULT_DURATION_SECONDS",
    "apply_cli_overrides",
    "build_parser",
    "main",
    "parse_args",
]
