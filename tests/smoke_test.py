"""Smoke test executed against an installed wheel or source distribution.

Run in an isolated environment, for example:
    uv run --isolated --no-project --with dist/*.whl tests/smoke_test.py
"""

from __future__ import annotations

import importlib.resources
import subprocess
import sys


def main() -> None:
    import typspeed
    from typspeed.app import TypspeedApp
    from typspeed.cli import build_parser
    from typspeed.stats import load_stats, save_stats

    assert typspeed.__version__, "package version must be available"
    assert TypspeedApp.TITLE == "Typspeed"
    parser = build_parser()
    assert parser.prog == "typspeed"

    resource = importlib.resources.files("typspeed").joinpath("typspeed.tcss")
    assert resource.is_file(), "typspeed.tcss must be packaged"
    css = resource.read_text(encoding="utf-8")
    assert "TypingWorkspace" in css
    assert "ResultScreen" in css
    assert "StatsScreen" in css
    assert "#input_pane" not in css
    assert "two-panes" not in css
    assert callable(load_stats)
    assert callable(save_stats)

    version_result = subprocess.run(
        [sys.executable, "-m", "typspeed", "--version"],
        check=True,
        capture_output=True,
        text=True,
    )
    assert version_result.stdout.strip() == f"Typspeed {typspeed.__version__}"

    help_result = subprocess.run(
        [sys.executable, "-m", "typspeed", "--help"],
        check=True,
        capture_output=True,
        text=True,
    )
    for flag in ("--url", "--file", "--time", "--lang", "--version"):
        assert flag in help_result.stdout
    for flag in ("-u", "-f", "-t", "-l", "-v"):
        assert flag in help_result.stdout
    for flag in ("--input-pane", "-i"):
        assert flag not in help_result.stdout
    print(f"Smoke test passed for Typspeed {typspeed.__version__}")


if __name__ == "__main__":
    main()
