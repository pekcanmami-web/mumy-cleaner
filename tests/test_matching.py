import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from matching import (  # noqa: E402
    ProgramIndex,
    ProgramMatcher,
    base_name,
    clean_publisher,
    is_system_folder_name,
    normalize,
    significant_tokens,
)


def prog(name, publisher=""):
    return {"name": name, "publisher": publisher}


class NormalizeTests(unittest.TestCase):
    def test_normalize(self):
        self.assertEqual(normalize("Visual Studio Code"), "visualstudiocode")
        self.assertEqual(normalize("7-Zip"), "7zip")

    def test_base_name_strips_version_and_brackets(self):
        self.assertEqual(base_name("Python 3.12.1 (64-bit)"), "Python")
        self.assertEqual(base_name("Mozilla Firefox (x64 tr)"), "Mozilla Firefox")

    def test_publisher_suffixes(self):
        self.assertEqual(clean_publisher("Google LLC"), "google")
        self.assertEqual(clean_publisher("Mozilla Corporation"), "mozilla")

    def test_generic_words_are_not_tokens(self):
        self.assertEqual(significant_tokens("Visual Studio Code"), [])
        self.assertIn("firefox", significant_tokens("Mozilla Firefox"))


class ProgramIndexTests(unittest.TestCase):
    def setUp(self):
        self.index = ProgramIndex([
            prog("Mozilla Firefox (x64 tr)", "Mozilla"),
            prog("Google Chrome", "Google LLC"),
            prog("Discord", "Discord Inc."),
        ])

    def test_installed_folders_are_recognised(self):
        for folder in ("Mozilla", "Firefox", "Google", "Chrome", "Discord"):
            self.assertTrue(self.index.matches(folder), folder)

    def test_unknown_folder_is_orphan(self):
        self.assertFalse(self.index.matches("EskiOyunLauncher"))

    def test_very_short_names_are_never_judged(self):
        self.assertTrue(self.index.matches("ab"))


class ProgramMatcherTests(unittest.TestCase):
    def test_does_not_touch_shared_publisher_folder(self):
        chrome = prog("Google Chrome", "Google LLC")
        drive = prog("Google Drive", "Google LLC")
        matcher = ProgramMatcher(chrome, [drive])
        self.assertTrue(matcher.matches("Chrome"))
        self.assertFalse(matcher.matches("Google"))  # Drive da kullanıyor

    def test_generic_word_does_not_match(self):
        vscode = prog("Visual Studio Code", "Microsoft Corporation")
        matcher = ProgramMatcher(vscode, [])
        self.assertFalse(matcher.matches("Code"))
        self.assertFalse(matcher.matches("Codec"))
        self.assertFalse(matcher.matches("Visual"))
        self.assertTrue(matcher.matches("Visual Studio Code"))

    def test_same_name_other_version_blocks_shared_folder(self):
        py312 = prog("Python 3.12.1", "Python Software Foundation")
        py311 = prog("Python 3.11.5", "Python Software Foundation")
        matcher = ProgramMatcher(py312, [py311])
        self.assertFalse(matcher.matches("Python"))

    def test_unrelated_folder_not_matched(self):
        matcher = ProgramMatcher(prog("Notepad++", "Notepad++ Team"), [])
        self.assertFalse(matcher.matches("Chrome"))


class SystemFolderTests(unittest.TestCase):
    def test_system_names(self):
        for name in ("Microsoft", "Packages", "Temp", "NVIDIA Corporation", "MumyCleaner"):
            self.assertTrue(is_system_folder_name(name), name)
        self.assertFalse(is_system_folder_name("EskiOyunLauncher"))


if __name__ == "__main__":
    unittest.main()
