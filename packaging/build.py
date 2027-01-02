"""Build native Typspeed GUI packages for the current operating system.

The script is intentionally dependency-light: PyInstaller is expected to be
installed in the active environment (for example via
``uv run --extra gui --with pyinstaller python packaging/build.py``).
"""

from __future__ import annotations

import argparse
import os
import platform
import re
import shutil
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

PACKAGING_DIR = Path(__file__).resolve().parent
APPIMAGETOOL_URL = (
    "https://github.com/AppImage/appimagetool/releases/download/continuous/"
    "appimagetool-x86_64.AppImage"
)


def _run(command: list[str], *, cwd: Path | None = None, env: dict[str, str] | None = None) -> None:
    print("+", " ".join(command), flush=True)
    subprocess.run(command, check=True, cwd=cwd, env=env)


def _project_version(source: Path) -> str:
    pyproject = (source / "pyproject.toml").read_text(encoding="utf-8")
    match = re.search(r'^version\s*=\s*"([^"]+)"', pyproject, re.MULTILINE)
    if match is None:
        raise SystemExit(f"No project version found in {pyproject}")
    return match.group(1)


def _asset(source: Path, name: str) -> Path:
    return source / "src" / "typspeed" / "gui" / "assets" / name


def _ensure_executable(path: Path) -> None:
    path.chmod(0o755)


def _copy_tree(source: Path, destination: Path) -> None:
    if destination.exists():
        shutil.rmtree(destination)
    shutil.copytree(source, destination, symlinks=True)


def _run_pyinstaller(
    source: Path,
    version: str,
    build_dir: Path,
) -> Path:
    dist_dir = build_dir / "pyinstaller-dist"
    work_dir = build_dir / "pyinstaller-work"
    if dist_dir.exists():
        shutil.rmtree(dist_dir)
    env = os.environ.copy()
    env["TYPSPEED_SOURCE"] = str(source)
    env["TYPSPEED_VERSION"] = version
    if sys.platform == "win32":
        version_file = build_dir / "windows-version-info.txt"
        version_file.write_text(_windows_version_info(version), encoding="utf-8")
        env["TYPSPEED_VERSION_FILE"] = str(version_file)
    _run(
        [
            sys.executable,
            "-m",
            "PyInstaller",
            "--noconfirm",
            "--clean",
            "--distpath",
            str(dist_dir),
            "--workpath",
            str(work_dir),
            str(PACKAGING_DIR / "typspeed.spec"),
        ],
        env=env,
    )
    return dist_dir


def _windows_version_info(version: str) -> str:
    numeric = [int(part) for part in re.findall(r"\d+", version)[:3]]
    while len(numeric) < 3:
        numeric.append(0)
    file_version = f"({numeric[0]}, {numeric[1]}, {numeric[2]}, 0)"
    return f"""VSVersionInfo(
  ffi=FixedFileInfo(
    filevers={file_version},
    prodvers={file_version},
    mask=0x3f,
    flags=0x0,
    OS=0x40004,
    fileType=0x1,
    subtype=0x0,
    date=(0, 0)
  ),
  kids=[
    StringFileInfo(
      [
        StringTable(
          '040904B0',
          [
            StringStruct('CompanyName', 'mandalay-rp'),
            StringStruct('FileDescription', 'Typspeed typing speed tester'),
            StringStruct('FileVersion', '{version}'),
            StringStruct('InternalName', 'Typspeed'),
            StringStruct('OriginalFilename', 'Typspeed.exe'),
            StringStruct('ProductName', 'Typspeed'),
            StringStruct('ProductVersion', '{version}')
          ]
        )
      ]
    ),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])
  ]
)
"""


def _desktop_entry(executable: str, *, icon: str = "typspeed") -> str:
    from typspeed.localization import translate

    comment_en = translate("en", "gui.description").replace("\n", " ")
    comment_ru = translate("ru", "gui.description").replace("\n", " ")
    return (
        "\n".join(
            [
                "[Desktop Entry]",
                "Type=Application",
                "Version=1.0",
                "Name=Typspeed",
                f"Comment={comment_en}",
                f"Comment[ru]={comment_ru}",
                f"Exec={executable}",
                f"Icon={icon}",
                "Terminal=false",
                "Categories=Education;Utility;",
                "Keywords=typing;keyboard;speed;trainer;",
                "StartupNotify=true",
                "StartupWMClass=Typspeed",
            ]
        )
        + "\n"
    )


def _download_appimagetool(build_dir: Path) -> Path:
    configured = os.environ.get("APPIMAGETOOL")
    if configured:
        tool = Path(configured)
        if tool.is_file():
            _ensure_executable(tool)
            return tool
        raise SystemExit(f"APPIMAGETOOL points to a missing file: {tool}")
    found = shutil.which("appimagetool")
    if found:
        return Path(found)
    tool = build_dir / "appimagetool-x86_64.AppImage"
    if not tool.is_file():
        print(f"Downloading {APPIMAGETOOL_URL}", flush=True)
        urllib.request.urlretrieve(APPIMAGETOOL_URL, tool)
    _ensure_executable(tool)
    return tool


def _build_linux(
    source: Path, version: str, dist_dir: Path, build_dir: Path, output_dir: Path
) -> list[Path]:
    bundle = dist_dir / "Typspeed"
    if not (bundle / "Typspeed").is_file():
        raise SystemExit(f"PyInstaller did not produce {bundle / 'Typspeed'}")
    artifacts: list[Path] = []

    appdir = build_dir / "Typspeed.AppDir"
    if appdir.exists():
        shutil.rmtree(appdir)
    bin_dir = appdir / "usr" / "bin"
    bin_dir.mkdir(parents=True)
    _copy_tree(bundle, bin_dir / "Typspeed")
    apprun = appdir / "AppRun"
    apprun.write_text(
        '#!/bin/sh\nHERE="$(dirname "$(readlink -f "$0")")"\n'
        'exec "$HERE/usr/bin/Typspeed/Typspeed" "$@"\n',
        encoding="utf-8",
    )
    _ensure_executable(apprun)
    shutil.copy2(_asset(source, "typspeed.png"), appdir / "typspeed.png")
    shutil.copy2(_asset(source, "typspeed.svg"), appdir / "typspeed.svg")
    dir_icon = appdir / ".DirIcon"
    dir_icon.symlink_to("typspeed.png")
    (appdir / "typspeed.desktop").write_text(
        _desktop_entry("Typspeed"),
        encoding="utf-8",
    )

    appimage_tool = _download_appimagetool(build_dir)
    appimage = output_dir / f"Typspeed-{version}-linux-x86_64.AppImage"
    env = os.environ.copy()
    env["ARCH"] = "x86_64"
    env["APPIMAGE_EXTRACT_AND_RUN"] = "1"
    env["NO_STRIP"] = "1"
    _run(
        [str(appimage_tool), "--no-appstream", str(appdir), str(appimage)],
        env=env,
    )
    _ensure_executable(appimage)
    artifacts.append(appimage)

    deb_root = build_dir / "deb"
    if deb_root.exists():
        shutil.rmtree(deb_root)
    _copy_tree(bundle, deb_root / "opt" / "typspeed")
    linux_bin = deb_root / "usr" / "bin"
    linux_bin.mkdir(parents=True)
    (linux_bin / "typspeed-gui").symlink_to("/opt/typspeed/Typspeed")
    applications = deb_root / "usr" / "share" / "applications"
    applications.mkdir(parents=True)
    (applications / "typspeed.desktop").write_text(
        _desktop_entry("/opt/typspeed/Typspeed"),
        encoding="utf-8",
    )
    icons = deb_root / "usr" / "share" / "icons" / "hicolor"
    png_icon = icons / "256x256" / "apps" / "typspeed.png"
    png_icon.parent.mkdir(parents=True)
    shutil.copy2(_asset(source, "typspeed.png"), png_icon)
    svg_icon = icons / "scalable" / "apps" / "typspeed.svg"
    svg_icon.parent.mkdir(parents=True)
    shutil.copy2(_asset(source, "typspeed.svg"), svg_icon)
    doc_dir = deb_root / "usr" / "share" / "doc" / "typspeed"
    doc_dir.mkdir(parents=True)
    shutil.copy2(source / "LICENSE", doc_dir / "copyright")

    installed_size = (
        sum(
            path.stat().st_size
            for path in deb_root.rglob("*")
            if path.is_file() and not path.is_symlink()
        )
        // 1024
    )
    control_dir = deb_root / "DEBIAN"
    control_dir.mkdir()
    (control_dir / "control").write_text(
        "\n".join(
            [
                "Package: typspeed",
                f"Version: {version}",
                "Section: utils",
                "Priority: optional",
                "Architecture: amd64",
                "Depends: libc6, libgl1, libegl1, libxkbcommon0, libfontconfig1, libdbus-1-3",
                "Recommends: xdg-utils",
                f"Installed-Size: {installed_size}",
                "Maintainer: Alex Jurow <teletoo51@yahoo.com>",
                "Homepage: https://github.com/mandalay-rp/typing-speed-tester",
                "Description: Typspeed typing speed tester with a desktop GUI",
                " Typing speed tester with Wikipedia, URL, and local-file sources,",
                " live Net/Gross CPM, accuracy, statistics, and Russian/English UI.",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    deb = output_dir / f"Typspeed-{version}-linux-amd64.deb"
    _run(["dpkg-deb", "--build", "--root-owner-group", str(deb_root), str(deb)])
    artifacts.append(deb)

    return artifacts


def _build_macos(
    source: Path, version: str, dist_dir: Path, build_dir: Path, output_dir: Path
) -> list[Path]:
    app = dist_dir / "Typspeed.app"
    if not app.is_dir():
        raise SystemExit(f"PyInstaller did not produce {app}")
    _run(["codesign", "--force", "--deep", "--sign", "-", str(app)])
    _run(["codesign", "--verify", "--deep", "--strict", str(app)])

    stage = build_dir / "dmg"
    if stage.exists():
        shutil.rmtree(stage)
    stage.mkdir(parents=True)
    _copy_tree(app, stage / "Typspeed.app")
    (stage / "Applications").symlink_to("/Applications")
    architecture = platform.machine().lower()
    if architecture in {"aarch64", "arm64"}:
        architecture = "arm64"
    dmg = output_dir / f"Typspeed-{version}-macos-{architecture}.dmg"
    _run(
        [
            "hdiutil",
            "create",
            "-volname",
            "Typspeed",
            "-srcfolder",
            str(stage),
            "-ov",
            "-format",
            "UDZO",
            str(dmg),
        ]
    )
    return [dmg]


def _find_iscc() -> Path:
    candidates: list[Path] = []
    configured = os.environ.get("ISCC")
    if configured:
        candidates.append(Path(configured))
    for name in ("iscc", "ISCC"):
        found = shutil.which(name)
        if found:
            candidates.append(Path(found))
    for variable in ("ProgramFiles(x86)", "ProgramFiles"):
        base = os.environ.get(variable)
        if base:
            candidates.append(Path(base) / "Inno Setup 6" / "ISCC.exe")
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    raise SystemExit(
        "Inno Setup 6 (ISCC.exe) is required to build the Windows installer. "
        "Install Inno Setup or set the ISCC environment variable."
    )


def _build_windows(
    source: Path, version: str, dist_dir: Path, build_dir: Path, output_dir: Path
) -> list[Path]:
    bundle = dist_dir / "Typspeed"
    if not (bundle / "Typspeed.exe").is_file():
        raise SystemExit(f"PyInstaller did not produce {bundle / 'Typspeed.exe'}")
    stage = build_dir / "zip"
    if stage.exists():
        shutil.rmtree(stage)
    swappable = stage / "Typspeed"
    _copy_tree(bundle, swappable)
    shutil.copy2(source / "LICENSE", swappable / "LICENSE")
    archive = output_dir / f"Typspeed-{version}-windows-x64-portable.zip"
    with zipfile.ZipFile(
        archive, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6
    ) as zip_file:
        for path in sorted(swappable.rglob("*")):
            if path.is_file():
                zip_file.write(path, path.relative_to(stage).as_posix())

    installer = output_dir / f"Typspeed-{version}-windows-x64-setup.exe"
    _run(
        [
            str(_find_iscc()),
            f"/DAppVersion={version}",
            f"/DSourceDir={bundle}",
            f"/DOutputDir={output_dir}",
            f"/DIconFile={_asset(source, 'typspeed.ico')}",
            f"/DLicenseFile={source / 'LICENSE'}",
            str(PACKAGING_DIR / "typspeed.iss"),
        ]
    )
    if not installer.is_file():
        raise SystemExit(f"Inno Setup did not produce {installer}")
    return [archive, installer]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=PACKAGING_DIR.parent)
    parser.add_argument("--output-dir", type=Path, default=None)
    parser.add_argument("--build-dir", type=Path, default=None)
    args = parser.parse_args()

    source = args.source.resolve()
    version = _project_version(source)
    output_dir = (args.output_dir or source / "dist").resolve()
    build_dir = (args.build_dir or source / "build" / "package").resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    build_dir.mkdir(parents=True, exist_ok=True)

    dist_dir = _run_pyinstaller(source, version, build_dir)
    if sys.platform.startswith("linux"):
        artifacts = _build_linux(source, version, dist_dir, build_dir, output_dir)
    elif sys.platform == "darwin":
        artifacts = _build_macos(source, version, dist_dir, build_dir, output_dir)
    elif sys.platform == "win32":
        artifacts = _build_windows(source, version, dist_dir, build_dir, output_dir)
    else:
        raise SystemExit(f"Unsupported build platform: {sys.platform}")

    for artifact in artifacts:
        size = artifact.stat().st_size / (1024 * 1024)
        print(f"Built {artifact} ({size:.1f} MiB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
