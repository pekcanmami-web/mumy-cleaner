import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from safety import check_path_deletable, check_registry_deletable  # noqa: E402


class PathSafetyTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.home = os.path.join(self.tmp, "Users", "ali")
        self.appdata = os.path.join(self.home, "AppData", "Roaming")
        self.local = os.path.join(self.home, "AppData", "Local")
        self.pdata = os.path.join(self.tmp, "ProgramData")
        self.pf = os.path.join(self.tmp, "Program Files")
        self.win = os.path.join(self.tmp, "Windows")
        for p in (self.appdata, self.local, self.pdata, self.pf, self.win):
            os.makedirs(p)
        env = {
            "USERPROFILE": self.home, "APPDATA": self.appdata, "LOCALAPPDATA": self.local,
            "PROGRAMDATA": self.pdata, "PROGRAMFILES": self.pf, "WINDIR": self.win,
            "SYSTEMROOT": self.win, "TEMP": os.path.join(self.local, "Temp"),
        }
        patcher = mock.patch.dict(os.environ, env)
        patcher.start()
        self.addCleanup(patcher.stop)

    def ok(self, path):
        return check_path_deletable(path)[0]

    def test_app_folder_is_deletable(self):
        self.assertTrue(self.ok(os.path.join(self.appdata, "EskiProgram")))
        self.assertTrue(self.ok(os.path.join(self.pf, "EskiProgram")))
        self.assertTrue(self.ok(os.path.join(self.local, "Programs", "Foo")))

    def test_roots_are_protected(self):
        for p in (self.home, self.appdata, self.local, self.pdata, self.pf, self.win,
                  os.path.dirname(self.home), os.path.join(self.home, "Desktop"),
                  os.path.join(self.local, "Microsoft"), os.path.join(self.local, "Packages")):
            self.assertFalse(self.ok(p), p)

    def test_ancestors_of_protected_are_protected(self):
        self.assertFalse(self.ok(os.path.join(self.home, "AppData")))
        self.assertFalse(self.ok(self.tmp))  # USERPROFILE'ın üstü

    def test_inside_windows_is_protected(self):
        self.assertFalse(self.ok(os.path.join(self.win, "System32")))
        self.assertFalse(self.ok(os.path.join(self.pf, "WindowsApps", "x")))
        self.assertFalse(self.ok(os.path.join(self.local, "Packages", "Foo")))
        self.assertFalse(self.ok(os.path.join(self.appdata, "Microsoft", "Credentials")))

    def test_microsoft_product_folders_are_allowed(self):
        self.assertTrue(self.ok(os.path.join(self.local, "Microsoft", "VisualStudio")))

    def test_filesystem_root_and_relative(self):
        self.assertFalse(self.ok(os.path.abspath(os.sep)))
        self.assertFalse(self.ok("relative/path"))
        self.assertFalse(self.ok(""))

    @unittest.skipUnless(hasattr(os, "symlink") and os.name != "nt", "symlink testi POSIX için")
    def test_symlink_is_refused(self):
        target = os.path.join(self.appdata, "gercek")
        os.makedirs(target)
        link = os.path.join(self.appdata, "baglanti")
        os.symlink(target, link)
        self.assertFalse(self.ok(link))


class RegistrySafetyTests(unittest.TestCase):
    def test_allowed(self):
        for p in ("HKCU\\SOFTWARE\\EskiProgram", "HKLM\\SOFTWARE\\EskiProgram",
                  "HKLM\\SOFTWARE\\WOW6432Node\\EskiProgram", "hkcu\\software\\Foo\\Bar"):
            self.assertTrue(check_registry_deletable(p)[0], p)

    def test_roots_and_protected_keys(self):
        for p in ("HKCU\\SOFTWARE", "HKLM\\SOFTWARE", "HKLM\\SOFTWARE\\WOW6432Node",
                  "HKLM\\SOFTWARE\\Microsoft", "HKCU\\SOFTWARE\\Classes\\Foo",
                  "HKLM\\SOFTWARE\\WOW6432Node\\Microsoft\\Windows",
                  "HKLM\\SOFTWARE\\RegisteredApplications", "HKLM\\SOFTWARE\\Clients",
                  "HKLM\\SOFTWARE\\Policies", "HKLM\\SYSTEM\\CurrentControlSet",
                  "HKCR\\Foo", "HKCU", "", "HKCU\\SOFTWARE\\\\Foo", "HKCU\\SOFTWARE\\Foo\\"):
            self.assertFalse(check_registry_deletable(p)[0], p)


if __name__ == "__main__":
    unittest.main()
