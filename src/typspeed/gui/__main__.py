"""Entry point for the optional Typspeed desktop GUI."""

from __future__ import annotations

import importlib.util
import sys
from collections.abc import Sequence

from ..cli import apply_cli_overrides, build_parser
from ..config import default_config_path, load_config
from ..localization import translate


def _qt_available() -> bool:
    return importlib.util.find_spec("PySide6") is not None


def _manage_shortcut(*, install: bool, ui_language: object) -> int:
    if not _qt_available():
        print(translate(ui_language, "gui.missing_dependency"), file=sys.stderr)
        return 2
    from . import shortcut

    try:
        if install:
            paths = shortcut.install_shortcut(ui_language=ui_language)
        else:
            paths = shortcut.remove_shortcut()
    except OSError as exc:
        print(
            translate(ui_language, "gui.shortcut.error", error=str(exc)),
            file=sys.stderr,
        )
        return 1
    if install:
        message = translate(
            ui_language,
            "gui.shortcut.created",
            paths="\n".join(str(path) for path in paths),
        )
    elif paths:
        message = translate(
            ui_language,
            "gui.shortcut.removed",
            paths="\n".join(str(path) for path in paths),
        )
    else:
        message = translate(ui_language, "gui.shortcut.none")
    print(message)
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    """Run the GUI, reusing the TUI command-line flags as one-run overrides."""
    path = default_config_path()
    stored = load_config(path)
    parser = build_parser(
        stored.ui_language,
        prog="typspeed-gui",
        description_key="gui.description",
        epilog_key="gui.epilog",
    )
    shortcut_group = parser.add_mutually_exclusive_group()
    shortcut_group.add_argument(
        "--install-shortcut",
        action="store_true",
        help=translate(stored.ui_language, "gui.shortcut.install_help"),
    )
    shortcut_group.add_argument(
        "--remove-shortcut",
        action="store_true",
        help=translate(stored.ui_language, "gui.shortcut.remove_help"),
    )
    args = parser.parse_args(argv)
    if args.install_shortcut:
        return _manage_shortcut(install=True, ui_language=stored.ui_language)
    if args.remove_shortcut:
        return _manage_shortcut(install=False, ui_language=stored.ui_language)
    effective = apply_cli_overrides(
        stored,
        url=args.url,
        file_path=args.file,
        duration=args.time,
        language=args.language,
        ui_language=stored.ui_language,
    )

    try:
        from .runtime import run_gui

        return run_gui(effective=effective, stored=stored, config_path=path)
    except ModuleNotFoundError as exc:
        root_module = (exc.name or "").split(".")[0]
        if root_module in {"PySide6", "shiboken6"}:
            print(
                translate(stored.ui_language, "gui.missing_dependency"),
                file=sys.stderr,
            )
            return 2
        raise


if __name__ == "__main__":
    raise SystemExit(main())
