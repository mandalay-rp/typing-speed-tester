"""Entry point for the optional Typspeed desktop GUI."""

from __future__ import annotations

import sys
from collections.abc import Sequence

from ..cli import apply_cli_overrides, build_parser
from ..config import default_config_path, load_config
from ..localization import translate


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
    args = parser.parse_args(argv)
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
