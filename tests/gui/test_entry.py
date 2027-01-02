"""Tests for the ``typspeed-gui`` entry point without importing Qt."""

from __future__ import annotations

import builtins
from pathlib import Path

import pytest

from typspeed import __version__
from typspeed.config import AppConfig, load_config, save_config
from typspeed.gui import __main__ as gui_main
from typspeed.gui import runtime as gui_runtime
from typspeed.gui import shortcut as gui_shortcut
from typspeed.localization import translate


def set_config_dir(monkeypatch: pytest.MonkeyPatch, directory: Path) -> Path:
    monkeypatch.setenv("TYPSPEED_CONFIG_DIR", str(directory))
    return directory / "config.toml"


def block_qt_imports(monkeypatch: pytest.MonkeyPatch) -> None:
    """Simulate an installation without the optional PySide6 dependency."""
    real_import = builtins.__import__

    def blocked_import(name, globals=None, locals=None, fromlist=(), level=0):
        root = name.split(".")[0]
        if root in {"PySide6", "shiboken6"}:
            raise ModuleNotFoundError(f"No module named '{root}'", name=root)
        return real_import(name, globals, locals, fromlist, level)

    monkeypatch.setattr(builtins, "__import__", blocked_import)


def test_help_and_version_work_without_qt(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    set_config_dir(monkeypatch, tmp_path)
    # Even when the GUI dependencies cannot be imported, these flags must exit cleanly.
    block_qt_imports(monkeypatch)

    with pytest.raises(SystemExit) as version_exit:
        gui_main.main(["--version"])
    assert version_exit.value.code == 0
    assert capsys.readouterr().out.strip() == f"Typspeed {__version__}"

    with pytest.raises(SystemExit) as help_exit:
        gui_main.main(["--help"])
    assert help_exit.value.code == 0
    help_text = capsys.readouterr().out
    assert "typspeed-gui" in help_text
    for flag in (
        "--url",
        "-u",
        "--file",
        "-f",
        "--time",
        "-t",
        "--lang",
        "-l",
        "--version",
        "--install-shortcut",
        "--remove-shortcut",
    ):
        assert flag in help_text
    assert "--help" in help_text
    assert "--input-pane" not in help_text
    assert "typspeed-gui -t 2" in help_text


@pytest.mark.parametrize("ui_language", ["ru", "en"])
def test_missing_dependency_prints_localized_hint_without_traceback(
    ui_language: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    config_path = set_config_dir(monkeypatch, tmp_path)
    save_config(AppConfig(ui_language=ui_language), config_path)
    block_qt_imports(monkeypatch)

    exit_code = gui_main.main([])

    assert exit_code == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err.strip() == translate(ui_language, "gui.missing_dependency")
    assert "Traceback" not in captured.err


def test_cli_overrides_are_passed_once_without_persisting(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config_path = set_config_dir(monkeypatch, tmp_path)
    stored = AppConfig(
        duration_seconds=60,
        source_mode="wikipedia",
        custom_url="https://saved.example/article",
        language="en",
        custom_file="",
        ui_language="ru",
    )
    save_config(stored, config_path)
    captured: dict[str, object] = {}

    def fake_run_gui(*, effective, stored, config_path):
        captured["effective"] = effective
        captured["stored"] = stored
        captured["config_path"] = config_path
        return 0

    monkeypatch.setattr(gui_runtime, "run_gui", fake_run_gui)

    exit_code = gui_main.main(
        [
            "--time",
            "2",
            "--lang",
            "de",
            "--url",
            "https://cli.example/text",
        ]
    )

    assert exit_code == 0
    assert captured["effective"] == AppConfig(
        duration_seconds=120,
        source_mode="url",
        custom_url="https://cli.example/text",
        language="de",
        custom_file="",
        ui_language="ru",
    )
    assert captured["stored"] == stored
    assert captured["config_path"] == config_path
    assert load_config(config_path) == stored


def test_file_override_without_existing_config_does_not_create_it(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config_path = set_config_dir(monkeypatch, tmp_path)
    sample = tmp_path / "sample.txt"
    sample.write_text("sample text", encoding="utf-8")
    captured: dict[str, object] = {}

    def fake_run_gui(*, effective, stored, config_path):
        captured["effective"] = effective
        captured["stored"] = stored
        captured["config_path"] = config_path
        return 0

    monkeypatch.setattr(gui_runtime, "run_gui", fake_run_gui)

    assert gui_main.main(["-t", "1", "-l", "ru", "-f", str(sample)]) == 0
    effective = captured["effective"]
    assert isinstance(effective, AppConfig)
    assert effective.duration_seconds == 60
    assert effective.language == "ru"
    assert effective.source_mode == "file"
    assert effective.custom_file == str(sample)
    assert not config_path.exists()
    assert captured["config_path"] == config_path


def test_install_shortcut_flag_creates_shortcut_without_launching_gui(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    config_path = set_config_dir(monkeypatch, tmp_path)
    save_config(AppConfig(ui_language="ru"), config_path)
    calls: list[object] = []
    shortcut_path = tmp_path / "Typspeed.desktop"

    def fake_install(*, ui_language: object = "auto") -> list[Path]:
        calls.append(("install", ui_language))
        return [shortcut_path]

    def unexpected_run_gui(**kwargs: object) -> int:
        calls.append(("run_gui", kwargs))
        return 0

    monkeypatch.setattr(gui_main, "_qt_available", lambda: True)
    monkeypatch.setattr(gui_shortcut, "install_shortcut", fake_install)
    monkeypatch.setattr(gui_runtime, "run_gui", unexpected_run_gui)

    assert gui_main.main(["--install-shortcut"]) == 0

    assert calls == [("install", "ru")]
    captured = capsys.readouterr()
    assert captured.out.strip() == translate(
        "ru",
        "gui.shortcut.created",
        paths=str(shortcut_path),
    )
    assert captured.err == ""


def test_remove_shortcut_flag_reports_removed_and_missing_shortcuts(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    config_path = set_config_dir(monkeypatch, tmp_path)
    save_config(AppConfig(ui_language="en"), config_path)
    shortcut_path = tmp_path / "Typspeed.lnk"
    removals: list[object] = []
    result: dict[str, list[Path]] = {"paths": [shortcut_path]}
    monkeypatch.setattr(gui_main, "_qt_available", lambda: True)
    monkeypatch.setattr(
        gui_shortcut,
        "remove_shortcut",
        lambda: removals.append(("remove",)) or result["paths"],
    )

    assert gui_main.main(["--remove-shortcut"]) == 0
    assert len(removals) == 1
    captured = capsys.readouterr()
    assert captured.out.strip() == translate(
        "en",
        "gui.shortcut.removed",
        paths=str(shortcut_path),
    )

    result["paths"] = []
    assert gui_main.main(["--remove-shortcut"]) == 0
    assert len(removals) == 2
    assert capsys.readouterr().out.strip() == translate("en", "gui.shortcut.none")


def test_shortcut_flags_require_qt_and_report_errors(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    config_path = set_config_dir(monkeypatch, tmp_path)
    save_config(AppConfig(ui_language="ru"), config_path)

    monkeypatch.setattr(gui_main, "_qt_available", lambda: False)
    assert gui_main.main(["--install-shortcut"]) == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err.strip() == translate("ru", "gui.missing_dependency")

    monkeypatch.setattr(gui_main, "_qt_available", lambda: True)

    def failing_install(*, ui_language: object = "auto") -> list[Path]:
        raise OSError("permission denied")

    monkeypatch.setattr(gui_shortcut, "install_shortcut", failing_install)
    assert gui_main.main(["--install-shortcut"]) == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err.strip() == translate(
        "ru",
        "gui.shortcut.error",
        error="permission denied",
    )


def test_shortcut_flags_are_mutually_exclusive(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    set_config_dir(monkeypatch, tmp_path)
    monkeypatch.setattr(gui_main, "_qt_available", lambda: True)

    with pytest.raises(SystemExit) as error:
        gui_main.main(["--install-shortcut", "--remove-shortcut"])

    assert error.value.code == 2
    assert "not allowed with argument" in capsys.readouterr().err


def test_invalid_arguments_exit_with_usage_error(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    set_config_dir(monkeypatch, tmp_path)
    called: list[object] = []
    monkeypatch.setattr(
        gui_runtime,
        "run_gui",
        lambda **kwargs: called.append(kwargs) or 0,
    )

    with pytest.raises(SystemExit) as error:
        gui_main.main(["--time", "99"])
    assert error.value.code == 2
    assert called == []
    assert "typspeed-gui" in capsys.readouterr().err
