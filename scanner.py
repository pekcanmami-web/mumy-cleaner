"""Kurulu programları ve kalıntıları tarayan modül.

Tarama SADECE okur, hiçbir şeyi silmez. Silme işlemi cleaner.py'dedir.
"""
import os
import re

try:
    import winreg
except ImportError:  # Windows dışı sistemlerde (ör. testler) winreg yoktur
    winreg = None

from matching import (
    ProgramIndex,
    ProgramMatcher,
    is_system_folder_name,
)
from safety import check_path_deletable, check_registry_deletable


def format_size(size_bytes):
    size = float(size_bytes)
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024.0:
            return f"{size:.2f} {unit}"
        size /= 1024.0
    return f"{size:.2f} TB"


def folder_size(path):
    total = 0
    for dirpath, _dirs, files in os.walk(path):
        for name in files:
            try:
                total += os.path.getsize(os.path.join(dirpath, name))
            except OSError:
                pass
    return total


def _is_system_attr(path):
    """Windows 'Sistem' özniteliği taşıyan klasörleri atlamak için."""
    try:
        return bool(os.stat(path).st_file_attributes & 0x4)
    except (AttributeError, OSError):
        return False


# ------------------------------------------------------------------ Programlar

class ProgramScanner:
    def __init__(self):
        self.programs = []

    def get_installed_programs(self):
        self.programs = []
        if winreg is None:
            return []

        base = r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"
        wow = r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"
        roots = [
            (winreg.HKEY_LOCAL_MACHINE, base, "HKLM"),
            (winreg.HKEY_LOCAL_MACHINE, wow, "HKLM"),
            (winreg.HKEY_CURRENT_USER, base, "HKCU"),
        ]
        seen = set()
        for root, subkey, scope in roots:
            self._scan_uninstall_key(root, subkey, scope, seen)
        return sorted(self.programs, key=lambda p: p.get("name", "").lower())

    def _access(self):
        return winreg.KEY_READ | winreg.KEY_WOW64_64KEY

    def _scan_uninstall_key(self, root, subkey, scope, seen):
        try:
            key = winreg.OpenKey(root, subkey, 0, self._access())
        except OSError:
            return
        with key:
            index = 0
            while True:
                try:
                    name = winreg.EnumKey(key, index)
                except OSError:
                    break
                index += 1
                self._read_program(root, f"{subkey}\\{name}", scope, seen)

    def _read_program(self, root, subkey, scope, seen):
        try:
            key = winreg.OpenKey(root, subkey, 0, self._access())
        except OSError:
            return
        with key:
            name = self._value(key, "DisplayName")
            if not name or not isinstance(name, str):
                return
            if self._value(key, "SystemComponent", 0) == 1:
                return
            if self._value(key, "ParentKeyName"):  # Windows güncellemeleri
                return

            version = str(self._value(key, "DisplayVersion") or "")
            ident = (name.lower(), version)
            if ident in seen:
                return
            seen.add(ident)

            location = self._value(key, "InstallLocation")
            if isinstance(location, str):
                location = location.strip().strip('"')
            else:
                location = ""

            self.programs.append({
                "name": name,
                "version": version,
                "publisher": str(self._value(key, "Publisher") or ""),
                "install_location": location,
                "uninstall_string": str(self._value(key, "UninstallString") or ""),
                "quiet_uninstall_string": str(self._value(key, "QuietUninstallString") or ""),
                "scope": scope,
            })

    @staticmethod
    def _value(key, value_name, default=""):
        try:
            value, _ = winreg.QueryValueEx(key, value_name)
            return value
        except OSError:
            return default


# -------------------------------------------------------------------- Kalıntılar

CACHE_DIR_RE = re.compile(r"^(cache\d*|caches|temp|tmp|.*cache)$", re.IGNORECASE)


class RemnantScanner:
    """program verilirse o programın kalıntılarını, verilmezse tüm sistemdeki
    "sahipsiz" klasör/anahtarları arar. Hiçbir öğe baştan seçili gelmez."""

    def __init__(self, program=None, all_programs=None, progress_callback=None):
        self.program = program
        self.all_programs = all_programs
        self.progress_callback = progress_callback
        self.remnants = []
        # scan_all() programın hâlâ kurulu olduğunu görürse True olur ve hiçbir şey listelemez.
        self.still_installed = False

    def set_progress_callback(self, callback):
        self.progress_callback = callback

    def _progress(self, current, total):
        if self.progress_callback and total > 0:
            self.progress_callback(min(100, int(current * 100 / total)))

    # ---- yollar ---------------------------------------------------------

    @staticmethod
    def _env(name):
        return os.environ.get(name, "") or ""

    def _folder_bases(self, include_program_files):
        local = self._env("LOCALAPPDATA")
        bases = [
            ("AppData", self._env("APPDATA")),
            ("LocalAppData", local),
            ("LocalAppData\\Programs", os.path.join(local, "Programs") if local else ""),
            ("ProgramData", self._env("PROGRAMDATA")),
        ]
        if include_program_files:
            bases += [
                ("ProgramFiles", self._env("PROGRAMFILES")),
                ("ProgramFiles(x86)", self._env("PROGRAMFILES(X86)")),
                ("ProgramFiles(64)", self._env("PROGRAMW6432")),
            ]
        result, seen = [], set()
        for label, path in bases:
            if not path or not os.path.isdir(path):
                continue
            key = os.path.normcase(os.path.normpath(path))
            if key in seen:
                continue
            seen.add(key)
            result.append((label, path))
        return result

    @staticmethod
    def _registry_bases():
        if winreg is None:
            return []
        return [
            (winreg.HKEY_CURRENT_USER, "SOFTWARE", "HKCU\\SOFTWARE"),
            (winreg.HKEY_LOCAL_MACHINE, "SOFTWARE", "HKLM\\SOFTWARE"),
            (winreg.HKEY_LOCAL_MACHINE, "SOFTWARE\\WOW6432Node", "HKLM\\SOFTWARE\\WOW6432Node"),
        ]

    @staticmethod
    def _list_dirs(base):
        try:
            with os.scandir(base) as it:
                for entry in it:
                    try:
                        if entry.is_dir(follow_symlinks=False):
                            yield entry.name, entry.path
                    except OSError:
                        continue
        except OSError:
            return

    @staticmethod
    def _list_registry_subkeys(root, subkey):
        try:
            key = winreg.OpenKey(root, subkey, 0, winreg.KEY_READ | winreg.KEY_WOW64_64KEY)
        except OSError:
            return
        with key:
            index = 0
            while True:
                try:
                    yield winreg.EnumKey(key, index)
                except OSError:
                    break
                index += 1

    # ---- seçili program -------------------------------------------------

    def _other_programs(self):
        programs = self.all_programs
        if programs is None:
            programs = ProgramScanner().get_installed_programs()
            self.all_programs = programs
        mine = (self.program.get("name"), self.program.get("version"))
        return [p for p in programs if (p.get("name"), p.get("version")) != mine]

    def _matcher(self):
        return ProgramMatcher(self.program, self._other_programs())

    def is_program_installed(self):
        """Seçili program kayıt defterinde (Uninstall) hâlâ görünüyor mu?

        Önbelleğe güvenmez, her seferinde kayıt defterini yeniden okur: liste
        eski kalmış olabilir (program başka bir yerden kaldırılmış olabilir)."""
        if not self.program:
            return False
        name = (self.program.get("name") or "").strip().lower()
        if not name:
            return False
        return any((p.get("name") or "").strip().lower() == name
                   for p in ProgramScanner().get_installed_programs())

    def scan_all(self):
        """Seçili programın klasör ve kayıt defteri kalıntıları.

        Program hâlâ kuruluysa hiçbir şey listelemez: kurulum klasörü ve kayıt
        defteri anahtarları o zaman kalıntı değil, programın kendisidir.
        Bu durumda still_installed = True olur."""
        self.remnants = []
        self.still_installed = False
        if not self.program:
            return self.remnants
        if self.is_program_installed():
            self.still_installed = True
            return self.remnants

        matcher = self._matcher()
        bases = self._folder_bases(include_program_files=True)
        regs = self._registry_bases()
        total = len(bases) + len(regs)
        step = 0
        self._progress(step, total)

        for label, base in bases:
            for name, path in self._list_dirs(base):
                if matcher.matches(name):
                    self._add_folder(path, label, "Klasör")
            step += 1
            self._progress(step, total)

        for root, subkey, display in regs:
            for name in self._list_registry_subkeys(root, subkey):
                if matcher.matches(name):
                    self._add_registry(f"{display}\\{name}")
            step += 1
            self._progress(step, total)

        return self._sorted()

    def scan_cache(self):
        """Seçili programın yalnızca önbellek klasörleri (Cache, GPUCache, ...)."""
        self.remnants = []
        if not self.program:
            return self.remnants

        matcher = self._matcher()
        bases = self._folder_bases(include_program_files=False)
        total = len(bases) + 1
        step = 0
        self._progress(step, total)

        for label, base in bases:
            for name, path in self._list_dirs(base):
                if matcher.matches(name):
                    self._find_cache_dirs(path, label, depth=0)
            step += 1
            self._progress(step, total)

        # %TEMP% içinde programın adını taşıyan öğeler
        temp = self._env("TEMP") or os.path.join(self._env("LOCALAPPDATA"), "Temp")
        if temp and os.path.isdir(temp):
            try:
                for entry in os.scandir(temp):
                    stem = os.path.splitext(entry.name)[0]
                    if matcher.matches(stem):
                        kind = "Önbellek"
                        self._add_item(entry.path, "Temp", kind)
            except OSError:
                pass
        self._progress(total, total)
        return self._sorted()

    def _find_cache_dirs(self, root, label, depth):
        if depth > 3:
            return
        for name, path in self._list_dirs(root):
            if CACHE_DIR_RE.match(name):
                self._add_folder(path, label, "Önbellek")
            else:
                self._find_cache_dirs(path, label, depth + 1)

    # ---- tüm sistem -----------------------------------------------------

    def scan_system_wide(self):
        """Hiçbir kurulu programa ait görünmeyen klasör/anahtarlar.

        Bu tarama tahmine dayanır: sonuçlar mutlaka elle kontrol edilmelidir.
        Program Files taranmaz."""
        self.remnants = []
        installed = ProgramScanner().get_installed_programs()
        index = ProgramIndex(installed)

        bases = self._folder_bases(include_program_files=False)
        regs = self._registry_bases()
        total = len(bases) + len(regs) + 1
        step = 1
        self._progress(step, total)

        for label, base in bases:
            if label.startswith("LocalAppData\\"):
                step += 1
                continue  # Programs alt klasörü yalnızca program taramasında
            for name, path in self._list_dirs(base):
                if is_system_folder_name(name) or _is_system_attr(path):
                    continue
                if index.matches(name):
                    continue
                self._add_folder(path, label, "Klasör")
            step += 1
            self._progress(step, total)

        for root, subkey, display in regs:
            for name in self._list_registry_subkeys(root, subkey):
                if index.matches(name):
                    continue
                self._add_registry(f"{display}\\{name}")
            step += 1
            self._progress(step, total)

        self._progress(total, total)
        return self._sorted()

    # ---- ekleme ---------------------------------------------------------

    def _add_folder(self, path, location, kind):
        ok, _reason = check_path_deletable(path)
        if ok:
            self._add_item(path, location, kind)

    def _add_item(self, path, location, kind):
        ok, _reason = check_path_deletable(path)
        if not ok:
            return
        try:
            if os.path.isdir(path):
                size_bytes = folder_size(path)
            else:
                size_bytes = os.path.getsize(path)
            size = format_size(size_bytes)
        except OSError:
            size_bytes, size = 0, "Hesaplanamadı"
        self.remnants.append({
            "type": kind,
            "path": path,
            "location": location,
            "size": size,
            "size_bytes": size_bytes,
            "selected": False,
        })

    def _add_registry(self, full_path):
        ok, _reason = check_registry_deletable(full_path)
        if not ok:
            return
        self.remnants.append({
            "type": "Kayıt Defteri",
            "path": full_path,
            "location": "Registry",
            "size": "",
            "size_bytes": 0,
            "selected": False,
        })

    def _sorted(self):
        order = {"Klasör": 0, "Önbellek": 1, "Kayıt Defteri": 2}
        self.remnants.sort(key=lambda r: (order.get(r["type"], 9), -r["size_bytes"], r["path"].lower()))
        return self.remnants
