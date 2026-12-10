import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))

import fake_winreg  # noqa: E402
import cleaner  # noqa: E402


class CleanerBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.home = os.path.join(self.tmp, "Users", "ali")
        self.appdata = os.path.join(self.home, "AppData", "Roaming")
        self.local = os.path.join(self.home, "AppData", "Local")
        os.makedirs(self.appdata)
        os.makedirs(self.local)
        env = {"USERPROFILE": self.home, "APPDATA": self.appdata, "LOCALAPPDATA": self.local,
               "PROGRAMDATA": os.path.join(self.tmp, "ProgramData"), "WINDIR": os.path.join(self.tmp, "Windows")}
        patcher = mock.patch.dict(os.environ, env)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.backup_root = os.path.join(self.tmp, "yedekler")

    def make_folder(self, name="EskiProgram"):
        path = os.path.join(self.appdata, name)
        os.makedirs(os.path.join(path, "alt"))
        with open(os.path.join(path, "alt", "a.txt"), "w") as f:
            f.write("x")
        return path


class FolderCleaningTests(CleanerBase):
    def test_permanent_delete(self):
        path = self.make_folder()
        c = cleaner.RemnantCleaner([{"type": "Klasör", "path": path}], permanent=True, backup_root=self.backup_root)
        r = c.clean_all()
        self.assertEqual((r["success"], r["failed"]), (1, 0))
        self.assertFalse(os.path.exists(path))
        self.assertIn(path, r["deleted_paths"])

    def test_default_sends_to_trash_function(self):
        path = self.make_folder()
        with mock.patch.object(cleaner, "send2trash") as trash:
            trash.side_effect = lambda p: cleaner.delete_permanently(p)
            r = cleaner.RemnantCleaner([{"type": "Klasör", "path": path}], backup_root=self.backup_root).clean_all()
        trash.assert_called_once()
        self.assertEqual(r["success"], 1)

    def test_without_send2trash_nothing_is_deleted(self):
        path = self.make_folder()
        with mock.patch.object(cleaner, "send2trash", None):
            r = cleaner.RemnantCleaner([{"type": "Klasör", "path": path}], backup_root=self.backup_root).clean_all()
        self.assertEqual((r["success"], r["failed"]), (0, 1))
        self.assertTrue(os.path.exists(path))

    def test_protected_paths_are_refused(self):
        for path in (self.appdata, self.home, os.path.join(self.appdata, "Microsoft", "Credentials")):
            os.makedirs(path, exist_ok=True)
            r = cleaner.RemnantCleaner([{"type": "Klasör", "path": path}], permanent=True,
                                       backup_root=self.backup_root).clean_all()
            self.assertEqual(r["failed"], 1, path)
            self.assertTrue(os.path.exists(path), path)

    def test_log_is_written(self):
        path = self.make_folder()
        c = cleaner.RemnantCleaner([{"type": "Klasör", "path": path}], permanent=True, backup_root=self.backup_root)
        r = c.clean_all()
        log = os.path.join(r["backup_dir"], "islem.log")
        self.assertTrue(os.path.exists(log))
        with open(log, encoding="utf-8") as f:
            self.assertIn(path, f.read())


class FileCleanerTests(CleanerBase):
    def test_deletes_selected_and_reports_missing(self):
        folder = self.make_folder()
        r = cleaner.FileCleaner([folder, os.path.join(self.appdata, "yok")], permanent=True).delete_all()
        self.assertEqual((r["success"], r["failed"]), (1, 1))
        self.assertEqual(r["deleted_paths"], [folder])

    def test_refuses_protected(self):
        r = cleaner.FileCleaner([self.appdata], permanent=True).delete_all()
        self.assertEqual(r["failed"], 1)
        self.assertTrue(os.path.exists(self.appdata))


class RegistryCleaningTests(CleanerBase):
    def setUp(self):
        super().setUp()
        fake_winreg.reset()
        patcher = mock.patch.object(cleaner, "winreg", fake_winreg)
        patcher.start()
        self.addCleanup(patcher.stop)

    def fake_export(self, full_path, out_file):
        with open(out_file, "w") as f:
            f.write("Windows Registry Editor Version 5.00\n")

    def test_deep_tree_is_fully_deleted(self):
        # Eski kodda alt anahtarların yarısı atlanıyordu.
        base = "SOFTWARE\\EskiProgram"
        for name in ("a", "b", "c", "d", "e"):
            fake_winreg.add_key("HKCU", f"{base}\\{name}\\derin")
        with mock.patch.object(cleaner, "export_registry_key", self.fake_export):
            r = cleaner.RemnantCleaner([{"type": "Kayıt Defteri", "path": "HKCU\\" + base}],
                                       backup_root=self.backup_root).clean_all()
        self.assertEqual((r["success"], r["failed"]), (1, 0), r["errors"])
        self.assertFalse(fake_winreg.key_exists("HKCU", base))
        self.assertFalse(fake_winreg.key_exists("HKCU", base + "\\c\\derin"))

    def test_no_backup_means_no_delete(self):
        fake_winreg.add_key("HKCU", "SOFTWARE\\EskiProgram")
        with mock.patch.object(cleaner, "export_registry_key", side_effect=RuntimeError("yedek yok")):
            r = cleaner.RemnantCleaner([{"type": "Kayıt Defteri", "path": "HKCU\\SOFTWARE\\EskiProgram"}],
                                       backup_root=self.backup_root).clean_all()
        self.assertEqual(r["failed"], 1)
        self.assertTrue(fake_winreg.key_exists("HKCU", "SOFTWARE\\EskiProgram"))

    def test_protected_key_is_refused(self):
        fake_winreg.add_key("HKLM", "SOFTWARE\\Microsoft")
        with mock.patch.object(cleaner, "export_registry_key", self.fake_export):
            r = cleaner.RemnantCleaner([{"type": "Kayıt Defteri", "path": "HKLM\\SOFTWARE\\Microsoft"}],
                                       backup_root=self.backup_root).clean_all()
        self.assertEqual(r["failed"], 1)
        self.assertTrue(fake_winreg.key_exists("HKLM", "SOFTWARE\\Microsoft"))


if __name__ == "__main__":
    unittest.main()
