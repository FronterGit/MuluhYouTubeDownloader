# -*- mode: python ; coding: utf-8 -*-
from pathlib import Path

app = Path(SPECPATH) / "app"
assets = (
    "icon.ico",
    "icon.png",
    "Third-party notices.txt",
    "OpenSans-Regular.ttf",
    "OpenSans-Bold.ttf",
    "OpenSans-OFL.txt",
    "version.ini",
)

analysis = Analysis(
    [str(app / "desktop.py")],
    datas=[(str(app / asset), ".") for asset in assets],
)
pyz = PYZ(analysis.pure)

exe = EXE(
    pyz,
    analysis.scripts,
    analysis.binaries,
    analysis.datas,
    [],
    name="MuluhYouTubeDownloader",
    console=False,
    manifest=str(app / "desktop.manifest"),
    icon=str(app / "icon.ico"),
)
