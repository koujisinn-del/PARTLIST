import os
import json
import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from unittest.mock import patch

from material_drawing_generator.i18n import TEXT, localize_error, translator
from material_drawing_generator.settings import UserSettings
from material_drawing_generator.site_template_store import SiteTemplateStore, SiteTemplateStoreError


class LanguagePresentationTests(unittest.TestCase):
    def test_settings_load_uses_defaults_for_non_object_json_roots(self):
        with tempfile.TemporaryDirectory() as directory, patch(
            "material_drawing_generator.settings.app_data_root", return_value=Path(directory)
        ), patch("material_drawing_generator.settings.dwg_tools_available", return_value=False):
            settings_path = Path(directory) / "settings.json"
            for payload in ('["language"]', "null", '"language"', "42", "true"):
                with self.subTest(payload=payload):
                    settings_path.write_text(payload, encoding="utf-8")
                    settings = UserSettings.load()
                    self.assertEqual(settings, UserSettings())

            settings_path.write_text('{"excel_path":"legacy.xlsx","language":"ja"}', encoding="utf-8")
            settings = UserSettings.load()
            self.assertEqual(settings.excel_path, "legacy.xlsx")
            self.assertEqual(settings.language, "ja")

    def test_japanese_has_translation_for_every_ui_key(self):
        self.assertEqual(set(TEXT["zh"]) - set(TEXT["ja"]), set())
        self.assertEqual(translator("ja")("language"), "表示言語")

    def test_known_excel_errors_get_japanese_summary_and_keep_raw_diagnostic(self):
        raw = "无法识别部材表的必要表头。缺少：种类。"
        summary, detail = localize_error(ValueError(raw), "ja")
        self.assertIn("必須見出し", summary)
        self.assertEqual(detail, raw)

    def test_invalid_site_store_gets_japanese_summary_and_keeps_path_diagnostic(self):
        error = SiteTemplateStore._invalid_primary_store(Path("C:/app/site_templates.json"), "invalid JSON")
        summary, detail = localize_error(error, "ja")
        self.assertIn("現場テンプレート庫", summary)
        self.assertIn(str(Path("C:/app/site_templates.json")), detail)

    def test_legacy_site_stores_are_merged_into_shared_store(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for lang, name in (("zh", "中文現場"), ("ja", "日本語現場")):
                (root / f"site_templates_{lang}.json").write_text(
                    '{"templates":{"' + name + '":{"layout":{},"ui":{}}}}',
                    encoding="utf-8",
                )
            with patch("material_drawing_generator.site_template_store.app_data_root", return_value=root):
                store = SiteTemplateStore("ja")
                self.assertTrue(store.exists("中文現場"))
                self.assertTrue(store.exists("日本語現場"))
                self.assertEqual(store.path, root / "site_templates.json")

    def test_switch_preserves_user_selections_and_persists_language(self):
        from material_drawing_generator.gui import MaterialDrawingApp

        with tempfile.TemporaryDirectory() as directory, patch.dict(
            os.environ,
            {"TEMP": directory, "TMP": directory, "LOCALAPPDATA": directory, "APPDATA": directory},
        ), patch("material_drawing_generator.settings.app_data_root", return_value=Path(directory)), patch(
            "material_drawing_generator.site_template_store.app_data_root", return_value=Path(directory)
        ):
            try:
                root = tk.Tk()
                root.withdraw()
            except tk.TclError as exc:
                self.skipTest(f"Tk display unavailable: {exc}")
            try:
                app = MaterialDrawingApp(root, language="zh")
                app.excel_var.set("C:/input.xlsx")
                app.output_var.set("C:/output")
                app.frame_dwg_var.set("C:/frame.dwg")
                app.sort_var.set(app.tr("descending"))
                app.pdf_var.set(False)
                app.dxf_var.set(True)
                app.dwg_var.set(True)
                app.cad_output_scale_var.set("250")
                app.auto_text_shrink_var.set(app._auto_text_shrink_label(2))
                app.auto_open_var.set(app.tr("auto_open_both"))
                app.template_name_var.set("未保存入力名")
                app._current_template_data["test_value"] = "kept"
                app.language_var.set(app.tr("language_ja"))
                app._language_selected()

                self.assertEqual(app.language, "ja")
                self.assertEqual(app.excel_var.get(), "C:/input.xlsx")
                self.assertEqual(app.output_var.get(), "C:/output")
                self.assertEqual(app.frame_dwg_var.get(), "C:/frame.dwg")
                self.assertTrue(app.settings.sort_descending)
                self.assertFalse(app.pdf_var.get())
                self.assertTrue(app.dxf_var.get())
                self.assertTrue(app.dwg_var.get())
                self.assertEqual(app.cad_output_scale_var.get(), "250")
                self.assertEqual(app._selected_auto_text_shrink_steps(), 2)
                self.assertEqual(app._selected_auto_open(), "both")
                self.assertEqual(app.template_name_var.get(), "未保存入力名")
                self.assertEqual(app._current_template_data["test_value"], "kept")
                self.assertEqual(UserSettings.load().language, "ja")

                app.language_var.set(app.tr("language_zh"))
                app._language_selected()
                self.assertEqual(app.language, "zh")
                self.assertEqual(app.excel_var.get(), "C:/input.xlsx")
                self.assertTrue(app.settings.sort_descending)
                self.assertEqual(app._selected_auto_text_shrink_steps(), 2)
                self.assertEqual(app._selected_auto_open(), "both")
                self.assertEqual(UserSettings.load().language, "zh")
            finally:
                root.destroy()

    def test_conflicting_legacy_templates_survive_migration_and_reload(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            legacy_bytes = {}
            for lang in ("zh", "ja"):
                source = root / f"site_templates_{lang}.json"
                source.write_text(json.dumps({"templates": {"SITE": {"layout": {"origin": lang}, "ui": {}}}}), encoding="utf-8")
                legacy_bytes[lang] = source.read_bytes()
            with patch("material_drawing_generator.site_template_store.app_data_root", return_value=root):
                first = SiteTemplateStore("ja")
                self.assertEqual(first.get("SITE")["layout"]["origin"], "ja")
                self.assertEqual(first.get("SITE [zh]")["layout"]["origin"], "zh")
                second = SiteTemplateStore("zh")
                self.assertEqual(second._records, first._records)
                second._write()
                self.assertEqual(SiteTemplateStore("ja")._records, first._records)
            for lang in ("zh", "ja"):
                self.assertEqual((root / f"site_templates_{lang}.json").read_bytes(), legacy_bytes[lang])

    def test_invalid_primary_site_store_fails_without_changing_original(self):
        invalid_payloads = (
            "{broken",
            "[]",
            '{"templates": []}',
            '{"templates": {"broken": []}}',
        )
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for index, payload in enumerate(invalid_payloads):
                with self.subTest(payload=payload):
                    primary = root / f"site_templates_{index}.json"
                    primary.write_text(payload, encoding="utf-8")
                    original = primary.read_bytes()
                    with self.assertRaises(SiteTemplateStoreError) as raised:
                        SiteTemplateStore("ja", path=primary)
                    self.assertIn(str(primary), str(raised.exception))
                    self.assertIn("原文件已保留", str(raised.exception))
                    self.assertEqual(primary.read_bytes(), original)

    def test_unreadable_primary_site_store_fails_but_bad_legacy_is_ignored(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            primary = root / "site_templates.json"
            primary.write_text('{"templates":{"kept":{"layout":{},"ui":{}}}}', encoding="utf-8")
            (root / "site_templates_ja.json").write_text("{bad", encoding="utf-8")
            with patch("material_drawing_generator.site_template_store.app_data_root", return_value=root):
                store = SiteTemplateStore("ja")
                self.assertTrue(store.exists("kept"))

            primary.write_text('{"templates":{}}', encoding="utf-8")
            original = primary.read_bytes()
            with patch("material_drawing_generator.site_template_store.app_data_root", return_value=root), patch.object(
                Path, "read_text", side_effect=OSError("access denied")
            ):
                with self.assertRaises(SiteTemplateStoreError) as raised:
                    SiteTemplateStore("ja", path=primary)
                self.assertIn(str(primary), str(raised.exception))
            self.assertEqual(primary.read_bytes(), original)


if __name__ == "__main__":
    unittest.main()
