"""Command-line interface for Typspeed."""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path

from . import __version__
from .config import AppConfig, default_config_path, load_config
from .texts import DEFAULT_LANGUAGE, SourceError, validate_language, validate_url
from .typing import (
    DEFAULT_DURATION_SECONDS,
    MAX_DURATION_SECONDS,
    MIN_DURATION_SECONDS,
    validate_duration,
)

MIN_TIME_MINUTES = (MIN_DURATION_SECONDS + 59) // 60
MAX_TIME_MINUTES = MAX_DURATION_SECONDS // 60


def _duration_argument(value: str) -> int:
    try:
        minutes = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("длительность должна быть целым числом минут") from exc
    if not MIN_TIME_MINUTES <= minutes <= MAX_TIME_MINUTES:
        raise argparse.ArgumentTypeError(
            f"длительность должна быть от {MIN_TIME_MINUTES} до {MAX_TIME_MINUTES} минут"
        )
    return validate_duration(minutes * 60)


def _language_argument(value: str) -> str:
    try:
        return validate_language(value)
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
            "Примеры: typspeed | typspeed -t 2 | typspeed -l ru | "
            "typspeed -u https://example.com/article | typspeed -i"
        ),
    )
    parser.add_argument(
        "-u",
        "--url",
        metavar="URL",
        type=_url_argument,
        default=None,
        help="загрузить текст по http(s)-адресу на этот запуск",
    )
    parser.add_argument(
        "-t",
        "--time",
        metavar="МИН",
        type=_duration_argument,
        default=None,
        help=(
            f"длительность теста на этот запуск в минутах: целое число от "
            f"{MIN_TIME_MINUTES} до {MAX_TIME_MINUTES}"
        ),
    )
    parser.add_argument(
        "-l",
        "--lang",
        "--language",
        dest="language",
        metavar="КОД",
        type=_language_argument,
        default=None,
        help=(f"код языка текста Википедии (например, en или ru; по умолчанию {DEFAULT_LANGUAGE})"),
    )
    parser.add_argument(
        "-i",
        "--input-pane",
        dest="input_pane",
        action="store_true",
        default=False,
        help="показывать второе окно «Ваш ввод»",
    )
    parser.add_argument(
        "-v",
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
    language: str | None = None,
) -> AppConfig:
    """Apply one-run CLI overrides on top of the stored configuration."""
    effective = replace(stored)
    if duration is not None:
        effective.duration_seconds = validate_duration(duration)
    if language is not None:
        effective.language = validate_language(language)
    if url is not None:
        effective.source_mode = "url"
        effective.custom_url = url
    return effective


def main(argv: Sequence[str] | None = None, *, config_path: Path | None = None) -> int:
    """Run Typspeed with optional one-run CLI overrides."""
    args = parse_args(argv)
    path = config_path if config_path is not None else default_config_path()
    stored = load_config(path)
    effective = apply_cli_overrides(
        stored,
        url=args.url,
        duration=args.time,
        language=args.language,
    )

    from .app import TypspeedApp

    app = TypspeedApp(
        config=effective,
        saved_config=stored,
        config_path=path,
        show_input_pane=args.input_pane,
    )
    app.run()
    return 0


__all__ = [
    "DEFAULT_DURATION_SECONDS",
    "apply_cli_overrides",
    "build_parser",
    "main",
    "parse_args",
]
