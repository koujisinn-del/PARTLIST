import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from material_drawing_generator import runtime_paths
from material_drawing_generator.app_logging import log_directory
from material_drawing_generator.settings import UserSettings
from material_drawing_generator.site_template_store import SiteTemplateStore


class LocalStorageTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.program = self.root / "program"
        self.enterContext(patch.object(runtime_paths, "resource_root", return_value=self.program))
        self.enterContext(patch.dict(os.environ, {"LOCALAPPDATA": str(self.root / "profile"), "PARTLIST_DATA_DIR": ""}))
        self.legacy = runtime_paths.user_data_root()

    def test_keep_local_settings_and_import_only_missing_preferences(self):
        old = self.legacy / "settings.json"
        old.write_text('{"language":"ja"}', encoding="utf-8")
        (self.legacy / "site_templates_ja.json").write_text('{"templates":{"A":{}}}', encoding="utf-8")
        (self.legacy / "unrelated.txt").write_text("ignore")
        self.assertEqual(UserSettings.load().language, "ja")
        self.assertEqual(UserSettings.path(), self.program / "settings" / "settings.json")
        self.assertIn("A", SiteTemplateStore("zh").names())
        self.assertTrue((self.program / "settings" / "site_templates.json").exists())
        self.assertFalse((self.program / "settings" / "unrelated.txt").exists())
        UserSettings(language="zh").save()
        self.assertEqual(UserSettings.load().language, "zh")
        self.assertEqual(old.read_text(), '{"language":"ja"}')
        self.assertEqual(log_directory(), self.program / "logs")

    def test_unwritable_installation_uses_profile(self):
        self.program.write_text("not a writable directory")
        self.assertEqual(log_directory(), self.legacy / "logs")
        self.assertEqual(UserSettings().save(), self.legacy / "settings" / "settings.json")

    def test_override_does_not_import_real_user_settings(self):
        (self.legacy / "settings.json").write_text('{"language":"ja"}')
        with patch.dict(os.environ, {"PARTLIST_DATA_DIR": str(self.root / "isolated")}):
            self.assertEqual(UserSettings.load().language, "")
            self.assertEqual(log_directory(), self.root / "isolated" / "logs")
