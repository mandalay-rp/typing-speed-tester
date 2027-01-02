"""Tests for desktop shortcut creation and removal."""

from __future__ import annotations

import subprocess
from importlib import resources
from pathlib import Path

import pytest

from typspeed.gui import shortcut
from typspeed.localization import translate


@pytest.fixture(autouse=True)
def isolated_desktop_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    for variable in ("XDG_DATA_HOME", "XDG_CONFIG_HOME", "XDG_DESKTOP_DIR"):
        monkeypatch.delenv(variable, raising=False)
    monkeypatch.setattr(shortcut.shutil, "which", lambda name: None)


@pytest.mark.parametrize(
    ("name", "magic"),
    [
        ("typspeed.svg", b"<svg"),
        ("typspeed.png", b"\x89PNG\r\n\x1a\n"),
        ("typspeed.ico", b"\x00\x00\x01\x00"),
        ("typspeed.icns", b"icns"),
    ],
)
def test_icon_assets_are_packaged(name: str, magic: bytes) -> None:
    icon = resources.files("typspeed.gui").joinpath("assets", name)
    assert icon.is_file()
    assert icon.read_bytes().startswith(magic)


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("/usr/bin/python3", "/usr/bin/python3"),
        ("/opt/My App/python", '"/opt/My App/python"'),
        ("/tmp/100%/python", "/tmp/100%%/python"),
        ('/tmp/a"b$/python', r'"/tmp/a\"b\$/python"'),
    ],
)
def test_desktop_exec_arg_quoting(value: str, expected: str) -> None:
    assert shortcut._desktop_exec_arg(value) == expected


def test_install_and_remove_linux_shortcut(tmp_path: Path) -> None:
    home = tmp_path / "home"
    desktop = home / "Desktop"
    desktop.mkdir(parents=True)

    created = shortcut.install_shortcut(
        home=home,
        executable="/opt/My App/python",
        system="Linux",
        ui_language="ru",
    )

    apps_entry = home / ".local" / "share" / "applications" / "typspeed.desktop"
    desktop_entry = desktop / "typspeed.desktop"
    icon = home / ".local" / "share" / "icons" / "hicolor" / "scalable" / "apps" / "typspeed.svg"
    assert created == [apps_entry, desktop_entry]
    assert icon.is_file()
    assert "<svg" in icon.read_text(encoding="utf-8")
    content = apps_entry.read_text(encoding="utf-8")
    assert desktop_entry.read_text(encoding="utf-8") == content
    assert content.startswith("[Desktop Entry]\n")
    assert 'Exec="/opt/My App/python" -m typspeed.gui\n' in content
    assert f"Icon={icon}\n" in content
    assert "Terminal=false\n" in content
    assert f"Comment={translate('en', 'gui.description')}\n" in content
    assert f"Comment[ru]={translate('ru', 'gui.description')}\n" in content
    assert desktop_entry.stat().st_mode & 0o111

    removed = shortcut.remove_shortcut(home=home, system="Linux")
    assert removed == [apps_entry, desktop_entry]
    assert not apps_entry.exists()
    assert not desktop_entry.exists()
    assert not icon.exists()
    assert shortcut.remove_shortcut(home=home, system="Linux") == []


def test_linux_shortcut_without_desktop_directory_and_custom_xdg_data_home(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    home = tmp_path / "home"
    home.mkdir()
    data_home = tmp_path / "custom-data"
    monkeypatch.setenv("XDG_DATA_HOME", str(data_home))

    created = shortcut.install_shortcut(home=home, executable="/usr/bin/python3", system="Linux")

    app_entry = data_home / "applications" / "typspeed.desktop"
    icon = data_home / "icons" / "hicolor" / "scalable" / "apps" / "typspeed.svg"
    assert created == [app_entry]
    assert icon.is_file()
    content = app_entry.read_text(encoding="utf-8")
    assert "Exec=/usr/bin/python3 -m typspeed.gui\n" in content

    assert shortcut.remove_shortcut(home=home, system="Linux") == [app_entry]
    assert not icon.exists()


def test_linux_shortcut_uses_localized_desktop_from_user_dirs(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    home = tmp_path / "home"
    localized_desktop = home / "Рабочий стол"
    localized_desktop.mkdir(parents=True)
    config_home = tmp_path / "config"
    config_home.mkdir()
    (config_home / "user-dirs.dirs").write_text(
        'XDG_DESKTOP_DIR="$HOME/Рабочий стол"\n',
        encoding="utf-8",
    )
    monkeypatch.setenv("XDG_CONFIG_HOME", str(config_home))

    created = shortcut.install_shortcut(home=home, executable="/usr/bin/python3", system="Linux")

    desktop_entry = localized_desktop / "typspeed.desktop"
    assert created[-1] == desktop_entry
    assert desktop_entry.is_file()
    assert desktop_entry.stat().st_mode & 0o111

    removed = shortcut.remove_shortcut(home=home, system="Linux")
    assert desktop_entry in removed
    assert not desktop_entry.exists()


def test_linux_desktop_helpers_use_gio_and_update_desktop_database(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    home = tmp_path / "home"
    desktop = home / "Desktop"
    desktop.mkdir(parents=True)
    calls: list[list[str]] = []

    def fake_run(command, **kwargs):
        calls.append(list(command))
        return subprocess.CompletedProcess(command, 0)

    def fake_which(name: str) -> str | None:
        if name in {"gio", "update-desktop-database"}:
            return name
        return None

    monkeypatch.setattr(shortcut.shutil, "which", fake_which)
    monkeypatch.setattr(shortcut.subprocess, "run", fake_run)

    created = shortcut.install_shortcut(home=home, executable="/usr/bin/python3", system="Linux")
    desktop_entry = desktop / "typspeed.desktop"
    apps_dir = home / ".local" / "share" / "applications"
    assert created[-1] == desktop_entry
    assert ["gio", "set", str(desktop_entry), "metadata::trusted", "true"] in calls
    assert ["update-desktop-database", str(apps_dir)] in calls

    calls.clear()
    shortcut.remove_shortcut(home=home, system="Linux")
    assert calls == [["update-desktop-database", str(apps_dir)]]


def test_install_and_remove_macos_app_bundle(tmp_path: Path) -> None:
    home = tmp_path / "home"
    created = shortcut.install_shortcut(
        home=home,
        executable="/opt/Tools/Python 3/bin/python3",
        system="Darwin",
    )

    app = home / "Applications" / "Typspeed.app"
    launcher = app / "Contents" / "MacOS" / "Typspeed"
    plist = app / "Contents" / "Info.plist"
    icon = app / "Contents" / "Resources" / "typspeed.svg"
    assert created == [app]
    assert launcher.read_text(encoding="utf-8") == (
        "#!/bin/sh\nexec '/opt/Tools/Python 3/bin/python3' -m typspeed.gui \"$@\"\n"
    )
    assert launcher.stat().st_mode & 0o111
    assert "<string>Typspeed</string>" in plist.read_text(encoding="utf-8")
    assert "<string>com.mandalay.typspeed</string>" in plist.read_text(encoding="utf-8")
    assert icon.is_file()

    assert shortcut.remove_shortcut(home=home, system="Darwin") == [app]
    assert not app.exists()
    assert shortcut.remove_shortcut(home=home, system="Darwin") == []


def test_install_and_remove_windows_shortcut(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    home = tmp_path / "home"
    executable_dir = tmp_path / "python-env"
    executable_dir.mkdir()
    python = executable_dir / "python.exe"
    python.write_text("", encoding="utf-8")
    pythonw = executable_dir / "pythonw.exe"
    pythonw.write_text("", encoding="utf-8")

    captured: dict[str, object] = {}

    def fake_run(command, **kwargs):
        env = kwargs["env"]
        captured["command"] = list(command)
        captured["env"] = dict(env)
        assert env["TYPSPEED_SHORTCUT_TARGET"] == str(pythonw)
        assert env["TYPSPEED_SHORTCUT_ARGS"] == "-m typspeed.gui"
        assert env["TYPSPEED_SHORTCUT_WORKDIR"] == str(home)
        Path(env["TYPSPEED_SHORTCUT_PATH"]).write_text("shortcut", encoding="utf-8")
        return subprocess.CompletedProcess(command, 0, "", "")

    monkeypatch.setattr(
        shortcut.shutil,
        "which",
        lambda name: "powershell" if name == "powershell" else None,
    )
    monkeypatch.setattr(shortcut.subprocess, "run", fake_run)

    created = shortcut.install_shortcut(
        home=home,
        executable=str(python),
        system="Windows",
        ui_language="ru",
    )

    link = home / "Desktop" / "Typspeed.lnk"
    assert created == [link]
    assert link.read_text(encoding="utf-8") == "shortcut"
    assert captured["command"][:4] == [
        "powershell",
        "-NoProfile",
        "-NonInteractive",
        "-Command",
    ]
    script = captured["command"][-1]
    assert "CreateShortcut" in script
    assert captured["env"]["TYPSPEED_SHORTCUT_DESCRIPTION"] == translate(
        "ru",
        "gui.description",
    )

    assert shortcut.remove_shortcut(home=home, system="Windows") == [link]
    assert not link.exists()
    assert shortcut.remove_shortcut(home=home, system="Windows") == []


def test_windows_shortcut_falls_back_without_pythonw(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    home = tmp_path / "home"
    python = tmp_path / "python.exe"
    python.write_text("", encoding="utf-8")
    captured: dict[str, object] = {}

    def fake_run(command, **kwargs):
        env = kwargs["env"]
        captured["target"] = env["TYPSPEED_SHORTCUT_TARGET"]
        Path(env["TYPSPEED_SHORTCUT_PATH"]).write_text("shortcut", encoding="utf-8")
        return subprocess.CompletedProcess(command, 0, "", "")

    monkeypatch.setattr(shortcut.shutil, "which", lambda name: name if name == "pwsh" else None)
    monkeypatch.setattr(shortcut.subprocess, "run", fake_run)

    created = shortcut.install_shortcut(home=home, executable=str(python), system="Windows")

    assert created == [home / "Desktop" / "Typspeed.lnk"]
    assert captured["target"] == str(python)


def test_windows_shortcut_errors(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    home = tmp_path / "home"
    python = tmp_path / "python.exe"
    python.write_text("", encoding="utf-8")

    with pytest.raises(OSError, match="PowerShell is required"):
        shortcut.install_shortcut(home=home, executable=str(python), system="Windows")

    monkeypatch.setattr(
        shortcut.shutil,
        "which",
        lambda name: "powershell" if name == "powershell" else None,
    )
    monkeypatch.setattr(
        shortcut.subprocess,
        "run",
        lambda command, **kwargs: subprocess.CompletedProcess(command, 1, "", "access denied"),
    )
    with pytest.raises(OSError, match="access denied"):
        shortcut.install_shortcut(home=home, executable=str(python), system="Windows")

    monkeypatch.setattr(
        shortcut.subprocess,
        "run",
        lambda command, **kwargs: subprocess.CompletedProcess(command, 0, "", ""),
    )
    with pytest.raises(OSError, match="did not create the shortcut"):
        shortcut.install_shortcut(home=home, executable=str(python), system="Windows")


def test_unsupported_platform_raises(tmp_path: Path) -> None:
    with pytest.raises(OSError, match="Unsupported platform"):
        shortcut.install_shortcut(home=tmp_path, executable="/usr/bin/python3", system="Plan9")
    with pytest.raises(OSError, match="Unsupported platform"):
        shortcut.remove_shortcut(home=tmp_path, system="Plan9")


def test_frozen_linux_shortcut_launches_executable_directly(tmp_path: Path) -> None:
    home = tmp_path / "home"
    home.mkdir()

    created = shortcut.install_shortcut(
        home=home,
        executable="/opt/Typspeed/Typspeed",
        system="Linux",
        frozen=True,
    )

    app_entry = home / ".local" / "share" / "applications" / "typspeed.desktop"
    assert created == [app_entry]
    content = app_entry.read_text(encoding="utf-8")
    assert "Exec=/opt/Typspeed/Typspeed\n" in content
    assert "-m typspeed.gui" not in content


def test_frozen_appimage_shortcut_uses_appimage_path(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    home = tmp_path / "home"
    home.mkdir()
    appimage = tmp_path / "Typspeed-0.4.1-linux-x86_64.AppImage"
    monkeypatch.setenv("APPIMAGE", str(appimage))

    shortcut.install_shortcut(home=home, system="Linux", frozen=True)

    app_entry = home / ".local" / "share" / "applications" / "typspeed.desktop"
    assert f"Exec={appimage}\n" in app_entry.read_text(encoding="utf-8")


def test_frozen_windows_shortcut_targets_executable_directly(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    home = tmp_path / "home"
    home.mkdir()
    captured: dict[str, str] = {}

    def fake_run(command, **kwargs):
        env = kwargs["env"]
        captured["target"] = env["TYPSPEED_SHORTCUT_TARGET"]
        captured["arguments"] = env["TYPSPEED_SHORTCUT_ARGS"]
        Path(env["TYPSPEED_SHORTCUT_PATH"]).write_text("shortcut", encoding="utf-8")
        return subprocess.CompletedProcess(command, 0, "", "")

    monkeypatch.setattr(
        shortcut.shutil,
        "which",
        lambda name: "powershell" if name == "powershell" else None,
    )
    monkeypatch.setattr(shortcut.subprocess, "run", fake_run)

    created = shortcut.install_shortcut(
        home=home,
        executable=r"C:\Apps\Typspeed\Typspeed.exe",
        system="Windows",
        frozen=True,
    )

    assert created == [home / "Desktop" / "Typspeed.lnk"]
    assert captured["target"] == r"C:\Apps\Typspeed\Typspeed.exe"
    assert captured["arguments"] == ""


def test_frozen_macos_shortcut_copies_app_bundle(tmp_path: Path) -> None:
    home = tmp_path / "home"
    home.mkdir()
    source_app = tmp_path / "Mounted" / "Typspeed.app"
    launcher = source_app / "Contents" / "MacOS" / "Typspeed"
    launcher.parent.mkdir(parents=True)
    launcher.write_text("binary", encoding="utf-8")
    (source_app / "Contents" / "Info.plist").write_text("plist", encoding="utf-8")

    created = shortcut.install_shortcut(
        home=home,
        executable=str(launcher),
        system="Darwin",
        frozen=True,
    )

    installed = home / "Applications" / "Typspeed.app"
    assert created == [installed]
    assert (installed / "Contents" / "MacOS" / "Typspeed").read_text(encoding="utf-8") == "binary"
    assert (installed / "Contents" / "Info.plist").is_file()

    # Installing from the already installed bundle is a no-op instead of deleting itself.
    assert shortcut.install_shortcut(
        home=home,
        executable=str(installed / "Contents" / "MacOS" / "Typspeed"),
        system="Darwin",
        frozen=True,
    ) == [installed]
    assert (installed / "Contents" / "MacOS" / "Typspeed").is_file()
