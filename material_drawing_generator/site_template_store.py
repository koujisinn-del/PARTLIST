from __future__ import annotations

import copy
import json
import os
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any

from .models import natural_sort_key, normalized_text
from .runtime_paths import app_data_root
from .table_layout_policy import DEFAULT_ROW_HEIGHT, DEFAULT_TEXT_HEIGHT
from .template import SiteTemplate, default_template_path


class SiteTemplateStoreError(ValueError):
    pass


class SiteTemplateStore:
    """User-facing named site templates stored in the application's data folder."""

    SCHEMA_VERSION = 1

    def __init__(self, language: str = "zh", path: Path | None = None):
        self.language = language if language in {"zh", "ja"} else "zh"
        root = app_data_root()
        self.path = path or (root / "site_templates.json")
        self._records = self._load_records()
        if path is None and not self.path.exists() and any(
            (root / f"site_templates_{lang}.json").exists() for lang in ("zh", "ja")
        ):
            # Persist the first migration so switching language cannot change
            # which original record keeps a conflicting name.
            self._write()

    @property
    def default_name(self) -> str:
        return "標準現場" if self.language == "ja" else "默认现场"

    def _default_record(self) -> dict[str, Any]:
        template = SiteTemplate.load(default_template_path(self.language))
        layout = copy.deepcopy(template.data)
        # The DWG itself stays outside the template layout; only its local path
        # is saved as a UI preference.
        layout["frame_dwg"] = ""
        return {
            "layout": layout,
            "ui": {
                "output_path": "",
                "frame_dwg_path": "",
                "sort_descending": False,
                "output_pdf": True,
                "output_dxf": True,
                "output_dwg": True,
                "material_symbols": True,
                "auto_open": "none",
            },
            "updated_at": "built-in",
        }

    def _load_records(self) -> dict[str, dict[str, Any]]:
        records = {}
        paths = [(self.path, "shared")]
        if self.path.parent == app_data_root() and self.path.name == "site_templates.json":
            languages = (self.language, "zh" if self.language == "ja" else "ja")
            paths.extend((self.path.parent / f"site_templates_{lang}.json", lang) for lang in languages)
        for source, origin in paths:
            if not source.exists():
                continue
            try:
                payload = json.loads(source.read_text(encoding="utf-8"))
            except (OSError, UnicodeError, json.JSONDecodeError) as exc:
                if source == self.path:
                    raise self._invalid_primary_store(source, str(exc)) from exc
                continue
            if source == self.path:
                if not isinstance(payload, dict):
                    raise self._invalid_primary_store(source, "文件根节点必须是 JSON 对象。")
                stored = payload.get("templates")
                if not isinstance(stored, dict):
                    raise self._invalid_primary_store(source, "templates 必须是 JSON 对象。")
                if any(not isinstance(name, str) or not isinstance(record, dict) for name, record in stored.items()):
                    raise self._invalid_primary_store(source, "templates 中每项都必须是名称对应的 JSON 对象。")
            else:
                stored = payload.get("templates", {}) if isinstance(payload, dict) else {}
            if isinstance(stored, dict):
                for name, record in stored.items():
                    if isinstance(name, str) and isinstance(record, dict):
                        if name not in records:
                            records[name] = record
                        elif records[name] != record:
                            # Never discard a same-name legacy record. Reuse
                            # its stable backup name on repeated migrations.
                            backup = f"{name} [{origin}]"
                            candidate, index = backup, 2
                            while candidate in records and records[candidate] != record:
                                candidate = f"{backup} ({index})"
                                index += 1
                            records.setdefault(candidate, record)
        records.setdefault("默认现场", self._default_record_for("zh"))
        records.setdefault("標準現場", self._default_record_for("ja"))
        return records

    @staticmethod
    def _invalid_primary_store(path: Path, reason: str) -> SiteTemplateStoreError:
        error = SiteTemplateStoreError(
            f"无法读取现场模板库：{path}\n原因：{reason}\n"
            "原文件已保留。请从备份恢复，或先将该文件改名后再启动；请勿直接覆盖原文件。"
        )
        error.code = "site_template_store_invalid"
        return error

    def _default_record_for(self, language: str) -> dict[str, Any]:
        current = self.language
        self.language = language
        try:
            return self._default_record()
        finally:
            self.language = current

    def names(self) -> list[str]:
        return sorted(self._records, key=natural_sort_key)

    def exists(self, name: str) -> bool:
        return normalized_text(name) in self._records

    def get(self, name: str) -> dict[str, Any] | None:
        record = self._records.get(normalized_text(name))
        if record is None:
            return None
        result = copy.deepcopy(record)
        # Saved GUI sites include a snapshot of the built-in layout. Upgrade
        # only former default pairs, without rewriting the user's file.
        layout = result.get("layout")
        grid = layout.get("dynamic_table_layout") if isinstance(layout, dict) else None
        if isinstance(grid, dict) and (grid.get("fixed_text_height"), grid.get("fixed_row_height")) in (
            (1.0, 2.5), (1.3, 3.5),
        ):
            grid.update(fixed_text_height=DEFAULT_TEXT_HEIGHT, fixed_row_height=DEFAULT_ROW_HEIGHT)
        return result

    def save(
        self,
        name: str,
        layout: dict[str, Any],
        ui_settings: dict[str, Any],
    ) -> Path:
        clean_name = normalized_text(name)
        if not clean_name:
            raise SiteTemplateStoreError("请输入现场模板名称。")
        if len(clean_name) > 80:
            raise SiteTemplateStoreError("现场模板名称不能超过 80 个字符。")
        saved_layout = copy.deepcopy(layout)
        saved_layout["name"] = clean_name
        saved_layout["frame_dwg"] = ""
        SiteTemplate(default_template_path(self.language), saved_layout)
        self._records[clean_name] = {
            "layout": saved_layout,
            "ui": copy.deepcopy(ui_settings),
            "updated_at": datetime.now().isoformat(timespec="seconds"),
        }
        self._write()
        return self.path

    def _write(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "schema_version": self.SCHEMA_VERSION,
            "templates": self._records,
        }
        fd, temporary_name = tempfile.mkstemp(
            prefix=".site-templates-",
            suffix=".json",
            dir=self.path.parent,
        )
        os.close(fd)
        temporary = Path(temporary_name)
        try:
            temporary.write_text(
                json.dumps(payload, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            os.replace(temporary, self.path)
        except Exception:
            temporary.unlink(missing_ok=True)
            raise
