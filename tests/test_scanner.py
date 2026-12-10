import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))

import fake_winreg  # noqa: E402
import scanner  # noqa: E402

UNINSTALL = "SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\Uninstall"


class ScannerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.home = os.path.join(self.tmp, "Users", "ali")
        self.appdata = os.path.join(self.home, "AppData", "Roaming")
        self.local = os.path.join(self.home, "AppData", "Local")
        self.pdata = os.path.join(self.tmp, "ProgramData")
        for p in (self.appdata, self.local, self.pdata):
            os.makedirs(p)
        env = {"USERPROFILE": self.home, "APPDATA": self.appdata, "LOCALAPPDATA": self.local,
               "PROGRAMDATA": self.pdata, "WINDIR": os.path.join(self.tmp, "Windows"),
               "TEMP": os.path.join(self.local, "Temp")}
        patcher = mock.patch.dict(os.environ, env)
        patcher.start()
        self.addCleanup(patcher.stop)

        fake_winreg.reset()
        patcher = mock.patch.object(scanner, "winreg", fake_winreg)
        patcher.start()
        self.addCleanup(patcher.stop)

        def add_program(root, key, name, publisher, version="1.0", **extra):
            values = {"DisplayName": name, "Publisher": publisher, "DisplayVersion": version,
                      "UninstallString": "x.exe"}
            values.update(extra)
            fake_winreg.add_key(root, f"{UNINSTALL}\\{key}", values)

        add_program("HKLM", "chrome", "Google Chrome", "Google LLC")
        add_program("HKLM", "drive", "Google Drive", "Google LLC")
        add_program("HKCU", "discord", "Discord", "Discord Inc.")
        add_program("HKLM", "kb", "Güncelleme KB123", "Microsoft", ParentKeyName="Windows")
        add_program("HKLM", "sys", "Gizli Bileşen", "X", SystemComponent=1)

    def mkdir(self, base, name):
        path = os.path.join(base, name)
        os.makedirs(path, exist_ok=True)
        return path

    def test_program_list_filters_updates_and_system_components(self):
        names = [p["name"] for p in scanner.ProgramScanner().get_installed_programs()]
        self.assertEqual(sorted(names), ["Discord", "Google Chrome", "Google Drive"])

    def test_program_scan_leaves_shared_publisher_folder(self):
        self.mkdir(self.local, "Chrome")
        self.mkdir(self.local, "Google")  # Drive da kullanıyor
        self.mkdir(self.local, "Discord")
        fake_winreg.add_key("HKCU", "SOFTWARE\\Google")
        fake_winreg.add_key("HKCU", "SOFTWARE\\Chrome")

        programs = scanner.ProgramScanner().get_installed_programs()
        chrome = next(p for p in programs if p["name"] == "Google Chrome")
        remnants = scanner.RemnantScanner(chrome, all_programs=programs).scan_all()
        paths = [r["path"] for r in remnants]

        self.assertIn(os.path.join(self.local, "Chrome"), paths)
        self.assertIn("HKCU\\SOFTWARE\\Chrome", paths)
        self.assertNotIn(os.path.join(self.local, "Google"), paths)
        self.assertNotIn("HKCU\\SOFTWARE\\Google", paths)
        self.assertNotIn(os.path.join(self.local, "Discord"), paths)

    def test_nothing_is_preselected(self):
        self.mkdir(self.local, "Chrome")
        programs = scanner.ProgramScanner().get_installed_programs()
        chrome = next(p for p in programs if p["name"] == "Google Chrome")
        remnants = scanner.RemnantScanner(chrome, all_programs=programs).scan_all()
        self.assertTrue(remnants)
        self.assertFalse(any(r["selected"] for r in remnants))

    def test_system_wide_skips_installed_and_system_entries(self):
        self.mkdir(self.local, "Discord")                # kurulu program
        self.mkdir(self.local, "Packages")               # sistem
        self.mkdir(self.local, "Microsoft")              # sistem
        self.mkdir(self.local, "Temp")                   # sistem
        orphan = self.mkdir(self.appdata, "EskiOyunLauncher")
        fake_winreg.add_key("HKCU", "SOFTWARE\\Discord")
        fake_winreg.add_key("HKCU", "SOFTWARE\\Microsoft")
        fake_winreg.add_key("HKLM", "SOFTWARE\\WOW6432Node")
        fake_winreg.add_key("HKLM", "SOFTWARE\\RegisteredApplications")
        fake_winreg.add_key("HKLM", "SOFTWARE\\EskiOyunLauncher")

        remnants = scanner.RemnantScanner().scan_system_wide()
        paths = [r["path"] for r in remnants]

        self.assertEqual(sorted(paths), sorted([orphan, "HKLM\\SOFTWARE\\EskiOyunLauncher"]))
        self.assertFalse(any(r["selected"] for r in remnants))

    def test_cache_scan_only_returns_cache_dirs(self):
        base = self.mkdir(self.appdata, "Discord")
        self.mkdir(base, "Cache")
        self.mkdir(base, "GPUCache")
        self.mkdir(base, "Local Storage")  # ayarlar/veri, dokunulmamalı
        programs = scanner.ProgramScanner().get_installed_programs()
        discord = next(p for p in programs if p["name"] == "Discord")

        items = scanner.RemnantScanner(discord, all_programs=programs).scan_cache()
        names = sorted(os.path.basename(r["path"]) for r in items)
        self.assertEqual(names, ["Cache", "GPUCache"])
        self.assertTrue(all(r["type"] == "Önbellek" for r in items))


if __name__ == "__main__":
    unittest.main()
