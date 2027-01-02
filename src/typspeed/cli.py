"""Command-line interface for Typspeed."""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from dataclasses import replace
from functools import partial
from pathlib import Path

from . import __version__
from .config import AppConfig, default_config_path, load_config
from .localization import resolve_ui_language, translate
from .texts import (
    DEFAULT_LANGUAGE,
    SourceError,
    validate_language,
    validate_local_file,
    validate_url,
)
from .typing import (
    DEFAULT_DURATION_SECONDS,
    MAX_DURATION_SECONDS,
    MIN_DURATION_SECONDS,
    validate_duration,
)

MIN_TIME_MINUTES = (MIN_DURATION_SECONDS + 59) // 60
MAX_TIME_MINUTES = MAX_DURATION_SECONDS // 60


def _duration_argument(value: str, *, ui_language: object = "auto") -> int:
    try:
        minutes = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(translate(ui_language, "cli.error.duration_int")) from exc
    if not MIN_TIME_MINUTES <= minutes <= MAX_TIME_MINUTES:
        raise argparse.ArgumentTypeError(
            translate(
                ui_language,
                "cli.error.duration_range",
                min=MIN_TIME_MINUTES,
                max=MAX_TIME_MINUTES,
            )
        )
    return validate_duration(minutes * 60, ui_language=ui_language)


def _language_argument(value: str, *, ui_language: object = "auto") -> str:
    try:
        return validate_language(value, ui_language=ui_language)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(str(exc)) from exc


def _url_argument(value: str, *, ui_language: object = "auto") -> str:
    try:
        return validate_url(value, ui_language=ui_language)
    except SourceError as exc:
        raise argparse.ArgumentTypeError(str(exc)) from exc


def _file_argument(value: str, *, ui_language: object = "auto") -> str:
    try:
        return validate_local_file(value, ui_language=ui_language)
    except SourceError as exc:
        raise argparse.ArgumentTypeError(str(exc)) from exc


def build_parser(
    ui_language: object = "auto",
    *,
    prog: str = "typspeed",
    description_key: str = "cli.description",
    epilog_key: str = "cli.epilog",
) -> argparse.ArgumentParser:
    """Create the Typspeed argument parser.

    ``prog`` and the ``*_key`` arguments let other front ends (for example the
    desktop GUI entry point) reuse the same flags with their own help texts.
    """
    language = resolve_ui_language(ui_language)

    def text(key: str, /, **values: object) -> str:
        return translate(language, key, **values)

    parser = argparse.ArgumentParser(
        prog=prog,
        description=text(description_key),
        epilog=text(epilog_key),
    )
    source_group = parser.add_mutually_exclusive_group()
    source_group.add_argument(
        "-u",
        "--url",
        metavar="URL",
        type=partial(_url_argument, ui_language=language),
        default=None,
        help=text("cli.url_help"),
    )
    source_group.add_argument(
        "-f",
        "--file",
        metavar=text("cli.metavar.file"),
        type=partial(_file_argument, ui_language=language),
        default=None,
        help=text("cli.file_help"),
    )
    parser.add_argument(
        "-t",
        "--time",
        metavar=text("cli.metavar.time"),
        type=partial(_duration_argument, ui_language=language),
        default=None,
        help=text(
            "cli.time_help",
            min=MIN_TIME_MINUTES,
            max=MAX_TIME_MINUTES,
        ),
    )
    parser.add_argument(
        "-l",
        "--lang",
        "--language",
        dest="language",
        metavar=text("cli.metavar.language"),
        type=partial(_language_argument, ui_language=language),
        default=None,
        help=text("cli.lang_help", default=DEFAULT_LANGUAGE),
    )
    parser.add_argument(
        "-v",
        "--version",
        action="version",
        version=f"Typspeed {__version__}",
        help=text("cli.version_help"),
    )
    return parser


def parse_args(
    argv: Sequence[str] | None = None,
    *,
    ui_language: object = "auto",
) -> argparse.Namespace:
    """Parse command-line arguments."""
    return build_parser(ui_language=ui_language).parse_args(argv)


def apply_cli_overrides(
    stored: AppConfig,
    *,
    url: str | None = None,
    file_path: str | None = None,
    duration: int | None = None,
    language: str | None = None,
    ui_language: object = "auto",
) -> AppConfig:
    """Apply one-run CLI overrides on top of the stored configuration."""
    resolved_ui_language = resolve_ui_language(ui_language)
    if url is not None and file_path is not None:
        raise ValueError(translate(resolved_ui_language, "cli.error.url_and_file"))
    effective = replace(stored)
    if duration is not None:
        effective.duration_seconds = validate_duration(
            duration,
            ui_language=resolved_ui_language,
        )
    if language is not None:
        effective.language = validate_language(
            language,
            ui_language=resolved_ui_language,
        )
    if url is not None:
        effective.source_mode = "url"
        effective.custom_url = validate_url(url, ui_language=resolved_ui_language)
    if file_path is not None:
        effective.source_mode = "file"
        effective.custom_file = validate_local_file(
            file_path,
            ui_language=resolved_ui_language,
        )
    return effective


def main(argv: Sequence[str] | None = None, *, config_path: Path | None = None) -> int:
    """Run Typspeed with optional one-run CLI overrides."""
    path = config_path if config_path is not None else default_config_path()
    stored = load_config(path)
    args = build_parser(ui_language=stored.ui_language).parse_args(argv)
    effective = apply_cli_overrides(
        stored,
        url=args.url,
        file_path=args.file,
        duration=args.time,
        language=args.language,
        ui_language=stored.ui_language,
    )

    from .app import TypspeedApp

    app = TypspeedApp(
        config=effective,
        saved_config=stored,
        config_path=path,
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
