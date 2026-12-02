"""Open only successfully published files, independently of generation success."""
from __future__ import annotations

import os
from pathlib import Path


AUTO_OPEN_MODES = ("none", "pdf", "dwg", "both")


def generated_files_to_open(result, mode: str) -> list[Path]:
    if mode not in AUTO_OPEN_MODES:
        raise ValueError(f"Unknown automatic opening mode: {mode}")
    paths = []
    if mode in {"pdf", "both"} and result.pdf_path:
        paths.append(Path(result.pdf_path))
    if mode in {"dwg", "both"}:
        paths.extend(Path(sheet.files["dwg"]) for sheet in result.sheets if sheet.files.get("dwg"))
    # Preserve sheet order, and open a combined PDF only once.
    return list(dict.fromkeys(paths))


def open_generated_files(result, mode: str) -> list[str]:
    failures = []
    for path in generated_files_to_open(result, mode):
        try:
            os.startfile(str(path))
        except OSError as exc:
            failures.append(f"{path}: {exc}")
    return failures
