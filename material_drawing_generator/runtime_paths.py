from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path


APP_DATA_FOLDER = "MaterialDrawingGenerator"


def resource_root() -> Path:
    bundled = getattr(sys, "_MEIPASS", "")
    if bundled:
        return Path(bundled)
    return Path(__file__).resolve().parents[1]


def dwg_tools_available() -> bool:
    base = resource_root()
    for name in ("libredwg-0.14.8594-win64", "libredwg-0.14-win64"):
        if all((base / name / file).is_file() for file in ("dwgwrite.exe", "dwg2dxf.exe", "dwgread.exe")):
            return True
    return False


def user_data_root() -> Path:
    """Per-user frame cache, pre-portable settings and read-only fallback."""
    app_folder = APP_DATA_FOLDER
    base = os.environ.get("LOCALAPPDATA") or os.environ.get("APPDATA")
    if base:
        root = Path(base) / app_folder
    else:
        root = Path.home() / f".{app_folder}"
    try:
        root.mkdir(parents=True, exist_ok=True)
    except OSError:
        root = Path(tempfile.gettempdir()) / app_folder
        root.mkdir(parents=True, exist_ok=True)
    return root


def writable_directory(name: str) -> Path:
    """Resolve against the program, never the current or drawing directory."""
    override = os.environ.get("PARTLIST_DATA_DIR")
    base = Path(override).resolve() if override else resource_root()
    path = base / name
    try:
        path.mkdir(parents=True, exist_ok=True)
        # A directory can already exist but be read-only on a company share.
        with tempfile.TemporaryFile(dir=path):
            pass
    except OSError:
        if override:
            raise
        path = user_data_root() / name
        path.mkdir(parents=True, exist_ok=True)
    return path


def app_data_root() -> Path:
    """Keep user settings with this installation. Never replace a local copy."""
    target = writable_directory("settings")
    if os.environ.get("PARTLIST_DATA_DIR"):
        return target
    legacy = user_data_root()
    for name in ("settings.json", "site_templates.json", "site_templates_zh.json", "site_templates_ja.json"):
        source, destination = legacy / name, target / name
        if destination.exists() or not source.is_file():
            continue
        # Copy verbatim so that invalid stores are still diagnosed on load.
        data = source.read_bytes()
        try:
            with destination.open("xb") as stream:
                stream.write(data)
        except FileExistsError:
            pass
    return target
