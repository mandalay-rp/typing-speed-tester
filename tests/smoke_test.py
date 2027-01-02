"""Smoke test executed against an installed wheel or source distribution.

Run in an isolated environment, for example:
    uv run --isolated --no-project --with dist/*.whl tests/smoke_test.py
"""

from __future__ import annotations

import importlib.resources
import importlib.util
import os
import subprocess
import sys
import tempfile
from importlib.metadata import entry_points
from pathlib import Path


def _run_module(
    module: str,
    *args: str,
    env: dict[str, str],
    check: bool = False,
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", module, *args],
        check=check,
        capture_output=True,
        text=True,
        env=env,
    )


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

    gui_main = importlib.resources.files("typspeed.gui").joinpath("__main__.py")
    assert gui_main.is_file(), "the optional GUI subpackage must be packaged"
    for icon_name in ("typspeed.svg", "typspeed.png", "typspeed.ico", "typspeed.icns"):
        gui_icon = importlib.resources.files("typspeed.gui").joinpath("assets", icon_name)
        assert gui_icon.is_file(), f"the GUI icon {icon_name} must be packaged"
    console_scripts = entry_points(group="console_scripts")
    gui_scripts = [script for script in console_scripts if script.name == "typspeed-gui"]
    assert len(gui_scripts) == 1, "typspeed-gui console script must be installed"
    assert gui_scripts[0].value == "typspeed.gui.__main__:main"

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

    with tempfile.TemporaryDirectory() as config_dir:
        env = os.environ.copy()
        env["TYPSPEED_CONFIG_DIR"] = str(Path(config_dir))
        gui_version = _run_module("typspeed.gui", "--version", env=env, check=True)
        assert gui_version.stdout.strip() == f"Typspeed {typspeed.__version__}"
        gui_help = _run_module("typspeed.gui", "--help", env=env, check=True)
        assert "typspeed-gui" in gui_help.stdout
        for flag in (
            "--url",
            "--file",
            "--time",
            "--lang",
            "--language",
            "--version",
            "--install-shortcut",
            "--remove-shortcut",
            "-u",
            "-f",
            "-t",
            "-l",
            "-v",
            "-h",
        ):
            assert flag in gui_help.stdout, f"{flag} missing from typspeed-gui --help"
        assert "--input-pane" not in gui_help.stdout
        assert "typspeed-gui -t 2" in gui_help.stdout

        # The wheel itself does not install the optional PySide6 dependency, so the
        # bare GUI entry point must print the localized installation hint instead of
        # crashing with a traceback. Skip the check when the extra is installed.
        if importlib.util.find_spec("PySide6") is None:
            missing = _run_module("typspeed.gui", env=env)
            assert missing.returncode == 2
            assert missing.stdout == ""
            assert "typing-speed-tester[gui]" in missing.stderr
            assert "Traceback" not in missing.stderr
            missing_shortcut = _run_module("typspeed.gui", "--install-shortcut", env=env)
            assert missing_shortcut.returncode == 2
            assert missing_shortcut.stdout == ""
            assert "typing-speed-tester[gui]" in missing_shortcut.stderr
            assert "Traceback" not in missing_shortcut.stderr

    print(f"Smoke test passed for Typspeed {typspeed.__version__}")


if __name__ == "__main__":
    main()
