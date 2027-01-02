"""Create and remove desktop shortcuts for the optional Typspeed GUI."""

from __future__ import annotations

import contextlib
import os
import platform
import shlex
import shutil
import subprocess
import sys
from collections.abc import Sequence
from importlib import resources
from pathlib import Path

from .. import __version__
from ..localization import translate

LINUX_DESKTOP_FILE = "typspeed.desktop"
LINUX_ICON_FILE = "typspeed.svg"
MACOS_APP_NAME = "Typspeed.app"
WINDOWS_SHORTCUT_NAME = "Typspeed.lnk"

_RESERVED_EXEC_CHARS = set(" \t\n\"'\\><~|&;$*?#()`")


def _icon_svg() -> str:
    return (
        resources.files("typspeed.gui")
        .joinpath("assets")
        .joinpath(LINUX_ICON_FILE)
        .read_text(encoding="utf-8")
    )


def _linux_data_home(home: Path) -> Path:
    configured = os.environ.get("XDG_DATA_HOME")
    if configured and Path(configured).is_absolute():
        return Path(configured)
    return home / ".local" / "share"


def _linux_config_home(home: Path) -> Path:
    configured = os.environ.get("XDG_CONFIG_HOME")
    if configured and Path(configured).is_absolute():
        return Path(configured)
    return home / ".config"


def _linux_desktop_dir(home: Path) -> Path | None:
    configured = os.environ.get("XDG_DESKTOP_DIR")
    if configured:
        candidate = Path(configured).expanduser()
        return candidate if candidate.is_dir() else None

    user_dirs = _linux_config_home(home) / "user-dirs.dirs"
    if user_dirs.is_file():
        for raw_line in user_dirs.read_text(encoding="utf-8", errors="ignore").splitlines():
            line = raw_line.strip()
            if not line.startswith("XDG_DESKTOP_DIR="):
                continue
            value = line.split("=", 1)[1].strip().strip('"').strip("'")
            value = value.replace("${HOME}", str(home)).replace("$HOME", str(home))
            candidate = Path(value).expanduser()
            if candidate.is_dir():
                return candidate
            break

    fallback = home / "Desktop"
    return fallback if fallback.is_dir() else None


def _desktop_exec_arg(arg: str) -> str:
    escaped = arg.replace("%", "%%")
    if escaped and not any(char in _RESERVED_EXEC_CHARS for char in escaped):
        return escaped
    escaped = (
        escaped.replace("\\", "\\\\").replace('"', '\\"').replace("`", "\\`").replace("$", "\\$")
    )
    return f'"{escaped}"'


def _desktop_entry(
    executable: str,
    icon_path: Path,
    *,
    arguments: Sequence[str] = ("-m", "typspeed.gui"),
) -> str:
    exec_line = " ".join(_desktop_exec_arg(part) for part in (executable, *arguments))
    comment_en = translate("en", "gui.description").replace("\n", " ")
    comment_ru = translate("ru", "gui.description").replace("\n", " ")
    lines = [
        "[Desktop Entry]",
        "Type=Application",
        "Version=1.0",
        "Name=Typspeed",
        f"Comment={comment_en}",
        f"Comment[ru]={comment_ru}",
        f"Exec={exec_line}",
        f"Icon={icon_path}",
        "Terminal=false",
        "Categories=Education;Utility;",
        "Keywords=typing;keyboard;speed;trainer;",
        "StartupNotify=true",
    ]
    return "\n".join(lines) + "\n"


def _mark_desktop_trusted(path: Path) -> None:
    gio = shutil.which("gio")
    if gio is None:
        return
    with contextlib.suppress(OSError, subprocess.SubprocessError):
        subprocess.run(
            [gio, "set", str(path), "metadata::trusted", "true"],
            check=False,
            capture_output=True,
            timeout=5,
        )


def _refresh_desktop_database(apps_dir: Path) -> None:
    tool = shutil.which("update-desktop-database")
    if tool is None or not apps_dir.is_dir():
        return
    with contextlib.suppress(OSError, subprocess.SubprocessError):
        subprocess.run(
            [tool, str(apps_dir)],
            check=False,
            capture_output=True,
            timeout=10,
        )


def _install_linux(home: Path, executable: str, *, frozen: bool = False) -> list[Path]:
    data_home = _linux_data_home(home)
    icon_path = data_home / "icons" / "hicolor" / "scalable" / "apps" / LINUX_ICON_FILE
    icon_path.parent.mkdir(parents=True, exist_ok=True)
    icon_path.write_text(_icon_svg(), encoding="utf-8")

    arguments: tuple[str, ...] = () if frozen else ("-m", "typspeed.gui")
    content = _desktop_entry(executable, icon_path, arguments=arguments)
    app_entry = data_home / "applications" / LINUX_DESKTOP_FILE
    app_entry.parent.mkdir(parents=True, exist_ok=True)
    app_entry.write_text(content, encoding="utf-8")
    created = [app_entry]

    desktop_dir = _linux_desktop_dir(home)
    if desktop_dir is not None:
        desktop_entry = desktop_dir / LINUX_DESKTOP_FILE
        if desktop_entry != app_entry:
            desktop_entry.write_text(content, encoding="utf-8")
            desktop_entry.chmod(0o755)
            _mark_desktop_trusted(desktop_entry)
            created.append(desktop_entry)

    _refresh_desktop_database(app_entry.parent)
    return created


def _remove_linux(home: Path) -> list[Path]:
    data_home = _linux_data_home(home)
    apps_entry = data_home / "applications" / LINUX_DESKTOP_FILE
    icon_path = data_home / "icons" / "hicolor" / "scalable" / "apps" / LINUX_ICON_FILE
    candidates = [apps_entry]
    desktop_dir = _linux_desktop_dir(home)
    if desktop_dir is not None:
        desktop_entry = desktop_dir / LINUX_DESKTOP_FILE
        if desktop_entry != apps_entry:
            candidates.append(desktop_entry)

    removed: list[Path] = []
    for path in candidates:
        if path.is_file() or path.is_symlink():
            path.unlink()
            removed.append(path)
    if icon_path.is_file() or icon_path.is_symlink():
        icon_path.unlink()
    _refresh_desktop_database(apps_entry.parent)
    return removed


def _frozen_macos_bundle(executable: str) -> Path | None:
    candidate = Path(executable).resolve()
    for parent in candidate.parents:
        if parent.suffix == ".app" and (parent / "Contents").is_dir():
            return parent
    return None


def _install_macos(home: Path, executable: str, *, frozen: bool = False) -> list[Path]:
    app = home / "Applications" / MACOS_APP_NAME
    if frozen:
        bundle = _frozen_macos_bundle(executable)
        if bundle is not None:
            if bundle.resolve() == app.resolve():
                return [app]
            app.parent.mkdir(parents=True, exist_ok=True)
            if app.is_symlink() or app.is_file():
                app.unlink()
            elif app.is_dir():
                shutil.rmtree(app)
            shutil.copytree(bundle, app, symlinks=True)
            return [app]

    contents = app / "Contents"
    macos = contents / "MacOS"
    resource_dir = contents / "Resources"
    macos.mkdir(parents=True, exist_ok=True)
    resource_dir.mkdir(parents=True, exist_ok=True)

    launcher = macos / "Typspeed"
    module_args = "" if frozen else " -m typspeed.gui"
    launcher.write_text(
        f'#!/bin/sh\nexec {shlex.quote(executable)}{module_args} "$@"\n',
        encoding="utf-8",
    )
    launcher.chmod(0o755)
    (resource_dir / LINUX_ICON_FILE).write_text(_icon_svg(), encoding="utf-8")
    plist = f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "https://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleName</key><string>Typspeed</string>
  <key>CFBundleDisplayName</key><string>Typspeed</string>
  <key>CFBundleIdentifier</key><string>com.mandalay.typspeed</string>
  <key>CFBundleExecutable</key><string>Typspeed</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleShortVersionString</key><string>{__version__}</string>
  <key>CFBundleVersion</key><string>{__version__}</string>
  <key>LSMinimumSystemVersion</key><string>10.15</string>
  <key>NSHighResolutionCapable</key><true/>
</dict>
</plist>
"""
    (contents / "Info.plist").write_text(plist, encoding="utf-8")
    return [app]


def _remove_macos(home: Path) -> list[Path]:
    app = home / "Applications" / MACOS_APP_NAME
    if app.is_dir():
        shutil.rmtree(app)
        return [app]
    return []


def _windows_target(executable: str) -> str:
    path = Path(executable)
    pythonw = path.with_name("pythonw.exe")
    if pythonw.is_file():
        return str(pythonw)
    return executable


def _install_windows(
    home: Path,
    executable: str,
    ui_language: object,
    *,
    frozen: bool = False,
) -> list[Path]:
    powershell = shutil.which("powershell") or shutil.which("pwsh")
    if powershell is None:
        raise OSError("PowerShell is required to create a Windows shortcut.")

    shortcut = home / "Desktop" / WINDOWS_SHORTCUT_NAME
    shortcut.parent.mkdir(parents=True, exist_ok=True)
    target = executable if frozen else _windows_target(executable)
    arguments = "" if frozen else "-m typspeed.gui"
    environment = os.environ.copy()
    environment.update(
        {
            "TYPSPEED_SHORTCUT_PATH": str(shortcut),
            "TYPSPEED_SHORTCUT_TARGET": target,
            "TYPSPEED_SHORTCUT_ARGS": arguments,
            "TYPSPEED_SHORTCUT_WORKDIR": str(home),
            "TYPSPEED_SHORTCUT_DESCRIPTION": translate(ui_language, "gui.description"),
        }
    )
    script = (
        "$ws = New-Object -ComObject WScript.Shell\n"
        "$s = $ws.CreateShortcut($env:TYPSPEED_SHORTCUT_PATH)\n"
        "$s.TargetPath = $env:TYPSPEED_SHORTCUT_TARGET\n"
        "$s.Arguments = $env:TYPSPEED_SHORTCUT_ARGS\n"
        "$s.WorkingDirectory = $env:TYPSPEED_SHORTCUT_WORKDIR\n"
        "$s.Description = $env:TYPSPEED_SHORTCUT_DESCRIPTION\n"
        "$s.Save()\n"
    )
    try:
        result = subprocess.run(
            [powershell, "-NoProfile", "-NonInteractive", "-Command", script],
            check=False,
            capture_output=True,
            text=True,
            timeout=30,
            env=environment,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise OSError(str(exc)) from exc
    if result.returncode != 0:
        message = (
            result.stderr or ""
        ).strip() or f"PowerShell exited with code {result.returncode}"
        raise OSError(message)
    if not shortcut.is_file():
        raise OSError("PowerShell did not create the shortcut file.")
    return [shortcut]


def _remove_windows(home: Path) -> list[Path]:
    shortcut = home / "Desktop" / WINDOWS_SHORTCUT_NAME
    if shortcut.is_file() or shortcut.is_symlink():
        shortcut.unlink()
        return [shortcut]
    return []


def install_shortcut(
    *,
    home: Path | None = None,
    executable: str | None = None,
    system: str | None = None,
    ui_language: object = "auto",
    frozen: bool | None = None,
) -> list[Path]:
    """Create a desktop shortcut and return the created launcher paths.

    In a frozen (PyInstaller) build the shortcut launches the executable
    directly instead of passing ``-m typspeed.gui``; inside an AppImage the
    shortcut targets the ``$APPIMAGE`` file itself so it survives the temporary
    mount.
    """
    home_dir = home if home is not None else Path.home()
    frozen_flag = bool(getattr(sys, "frozen", False)) if frozen is None else frozen
    if executable is not None:
        executable_path = executable
    else:
        executable_path = sys.executable
        if frozen_flag:
            appimage = os.environ.get("APPIMAGE")
            if appimage:
                executable_path = appimage
    platform_name = system if system is not None else platform.system()
    if platform_name == "Linux":
        return _install_linux(home_dir, executable_path, frozen=frozen_flag)
    if platform_name == "Darwin":
        return _install_macos(home_dir, executable_path, frozen=frozen_flag)
    if platform_name == "Windows":
        return _install_windows(home_dir, executable_path, ui_language, frozen=frozen_flag)
    raise OSError(f"Unsupported platform: {platform_name}")


def remove_shortcut(
    *,
    home: Path | None = None,
    system: str | None = None,
) -> list[Path]:
    """Remove installed shortcuts and return the launcher paths that existed."""
    home_dir = home if home is not None else Path.home()
    platform_name = system if system is not None else platform.system()
    if platform_name == "Linux":
        return _remove_linux(home_dir)
    if platform_name == "Darwin":
        return _remove_macos(home_dir)
    if platform_name == "Windows":
        return _remove_windows(home_dir)
    raise OSError(f"Unsupported platform: {platform_name}")


__all__ = ["install_shortcut", "remove_shortcut"]
