# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller specification for the Typspeed desktop GUI."""

import os
import sys
from pathlib import Path

from PyInstaller.utils.hooks import copy_metadata

packaging_dir = Path(SPECPATH).resolve()
source = Path(os.environ.get("TYPSPEED_SOURCE", packaging_dir.parent)).resolve()
version = os.environ.get("TYPSPEED_VERSION", "0.0.0")
assets = source / "src" / "typspeed" / "gui" / "assets"

datas = [
    (str(source / "src" / "typspeed" / "typspeed.tcss"), "typspeed"),
    (str(assets / "typspeed.svg"), "typspeed/gui/assets"),
    (str(assets / "typspeed.png"), "typspeed/gui/assets"),
    (str(assets / "typspeed.ico"), "typspeed/gui/assets"),
    (str(assets / "typspeed.icns"), "typspeed/gui/assets"),
]
datas += copy_metadata("typing-speed-tester")

hiddenimports = [
    "typspeed.gui.controller",
    "typspeed.gui.dialogs",
    "typspeed.gui.main_window",
    "typspeed.gui.runtime",
    "typspeed.gui.shortcut",
    "typspeed.gui.style",
    "typspeed.gui.typing_view",
]

a = Analysis(
    [str(packaging_dir / "launcher.py")],
    pathex=[str(source / "src")],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tkinter", "textual", "rich", "pytest"],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe_options = {
    "exclude_binaries": True,
    "name": "Typspeed",
    "debug": False,
    "bootloader_ignore_signals": False,
    "strip": False,
    "upx": False,
    "console": False,
}
if sys.platform == "win32":
    exe_options["icon"] = str(assets / "typspeed.ico")
    version_file = os.environ.get("TYPSPEED_VERSION_FILE")
    if version_file:
        exe_options["version"] = version_file
elif sys.platform == "darwin":
    exe_options["icon"] = str(assets / "typspeed.icns")

exe = EXE(pyz, a.scripts, [], **exe_options)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="Typspeed",
)

if sys.platform == "darwin":
    app = BUNDLE(
        coll,
        name="Typspeed.app",
        icon=str(assets / "typspeed.icns"),
        bundle_identifier="com.mandalay.typspeed",
        info_plist={
            "CFBundleDisplayName": "Typspeed",
            "CFBundleName": "Typspeed",
            "CFBundleShortVersionString": version,
            "CFBundleVersion": version,
            "LSMinimumSystemVersion": "10.15",
            "NSHighResolutionCapable": True,
        },
    )
