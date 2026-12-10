"""Silme işlemleri.

Güvenlik ilkeleri:
  * Her yol / anahtar silinmeden önce safety.py kontrolünden geçer.
  * Dosya ve klasörler varsayılan olarak Geri Dönüşüm Kutusu'na gönderilir.
  * Kayıt defteri anahtarları silinmeden önce .reg dosyasına yedeklenir;
    yedek alınamazsa anahtar SİLİNMEZ.
  * Yapılan her işlem yedek klasöründeki islem.log dosyasına yazılır.
"""
import ctypes
import os
import re
import shutil
import stat
import subprocess
import sys
from datetime import datetime

try:
    import winreg
except ImportError:  # Windows dışı sistemlerde (ör. testler)
    winreg = None

try:
    from send2trash import send2trash
except ImportError:
    send2trash = None

from safety import check_path_deletable, check_registry_deletable, split_registry_path

_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


# ------------------------------------------------------------------ Yardımcılar

def is_admin():
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def get_backup_root():
    base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    return os.path.join(base, "MumyCleaner", "yedekler")


def open_path(path):
    """Klasörü/dosyayı Windows Gezgini'nde açar."""
    if sys.platform == "win32":
        os.startfile(path)  # noqa: S606 (kullanıcı tıklamasıyla çalışır)


def _remove_readonly(func, path, _exc):
    os.chmod(path, stat.S_IWRITE)
    func(path)


def delete_permanently(path):
    """Kalıcı siler (Geri Dönüşüm Kutusu'na gitmez). Hata olursa istisna fırlatır."""
    if os.path.isdir(path) and not os.path.islink(path):
        if sys.version_info >= (3, 12):
            shutil.rmtree(path, onexc=_remove_readonly)
        else:
            shutil.rmtree(path, onerror=_remove_readonly)
    else:
        try:
            os.remove(path)
        except PermissionError:
            os.chmod(path, stat.S_IWRITE)
            os.remove(path)


def delete_path(path, permanent=False):
    """Güvenlik kontrolünden sonra siler. Sonuç ya başarı ya da istisnadır."""
    ok, reason = check_path_deletable(path)
    if not ok:
        raise PermissionError(f"Güvenlik kontrolü: {reason}")
    if not os.path.lexists(path):
        return
    if permanent:
        delete_permanently(path)
    else:
        if send2trash is None:
            raise RuntimeError("send2trash kurulu değil (pip install send2trash)")
        send2trash(os.path.normpath(path))
    if os.path.lexists(path):
        raise OSError("Silme tamamlanamadı, öğe hâlâ duruyor (kilitli olabilir)")


def _new_results():
    return {"success": 0, "failed": 0, "errors": [], "deleted_paths": []}


# -------------------------------------------------------------- Kayıt defteri

def _root_handle(root_name):
    return {"HKCU": winreg.HKEY_CURRENT_USER, "HKLM": winreg.HKEY_LOCAL_MACHINE}[root_name]


def registry_key_exists(root, subkey):
    try:
        key = winreg.OpenKey(root, subkey, 0, winreg.KEY_READ | winreg.KEY_WOW64_64KEY)
    except FileNotFoundError:
        return False
    key.Close()
    return True


def export_registry_key(full_path, out_file):
    """Anahtarı .reg olarak yedekler. Başarısızsa istisna fırlatır."""
    result = subprocess.run(
        ["reg", "export", full_path, out_file, "/y"],
        capture_output=True, text=True, errors="replace",
        timeout=120, creationflags=_NO_WINDOW,
    )
    if result.returncode != 0 or not os.path.exists(out_file):
        detail = (result.stderr or result.stdout or "").strip()
        raise RuntimeError(f"Yedek alınamadı: {detail}")


def delete_registry_tree(root, subkey):
    """Anahtarı ve tüm alt anahtarlarını siler (hataları yutmaz).

    Önce alt anahtar adları toplanır, sonra silinir; silme sırasında
    indeksle gezmek anahtarları atlatır."""
    access = winreg.KEY_ALL_ACCESS | winreg.KEY_WOW64_64KEY
    with winreg.OpenKey(root, subkey, 0, access) as key:
        children = []
        index = 0
        while True:
            try:
                children.append(winreg.EnumKey(key, index))
                index += 1
            except OSError:
                break
    for child in children:
        delete_registry_tree(root, f"{subkey}\\{child}")
    winreg.DeleteKeyEx(root, subkey, winreg.KEY_WOW64_64KEY, 0)


class RemnantCleaner:
    def __init__(self, remnants, permanent=False, backup_root=None, progress_callback=None):
        self.remnants = remnants
        self.permanent = permanent
        self.backup_root = backup_root or get_backup_root()
        self.progress_callback = progress_callback
        self.backup_dir = None
        self.results = _new_results()
        self.results["backup_dir"] = None

    # ---- yedek / günlük -------------------------------------------------

    def _ensure_backup_dir(self):
        if self.backup_dir is None:
            stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
            self.backup_dir = os.path.join(self.backup_root, stamp)
            os.makedirs(self.backup_dir, exist_ok=True)
            self.results["backup_dir"] = self.backup_dir
        return self.backup_dir

    def _log(self, text):
        try:
            directory = self._ensure_backup_dir()
            with open(os.path.join(directory, "islem.log"), "a", encoding="utf-8") as f:
                f.write(f"{datetime.now():%Y-%m-%d %H:%M:%S}  {text}\n")
        except OSError:
            pass

    # ---- ana döngü ------------------------------------------------------

    def clean_all(self):
        total = len(self.remnants)
        for i, remnant in enumerate(self.remnants):
            kind = remnant.get("type", "")
            path = remnant.get("path", "")
            if kind in ("Klasör", "Önbellek"):
                self._delete_folder(path)
            elif kind == "Kayıt Defteri":
                self._delete_registry_key(path, i)
            else:
                self._fail(f"Bilinmeyen tür ({kind}): {path}")
            if self.progress_callback and total:
                self.progress_callback(int((i + 1) * 100 / total))
        return self.results

    def _ok(self, path, action):
        self.results["success"] += 1
        self.results["deleted_paths"].append(path)
        self._log(f"{action}: {path}")

    def _fail(self, message):
        self.results["failed"] += 1
        self.results["errors"].append(message)
        self._log(f"HATA: {message}")

    # ---- klasör ---------------------------------------------------------

    def _delete_folder(self, path):
        try:
            existed = os.path.lexists(path)
            delete_path(path, permanent=self.permanent)
            self._ok(path, "KALICI SİLİNDİ" if self.permanent and existed else
                     ("Geri Dönüşüm Kutusu'na gönderildi" if existed else "Zaten yoktu"))
        except Exception as e:
            self._fail(f"Silinemedi: {path} - {e}")

    # ---- kayıt defteri --------------------------------------------------

    def _delete_registry_key(self, full_path, number):
        ok, reason = check_registry_deletable(full_path)
        if not ok:
            self._fail(f"Atlandı ({reason}): {full_path}")
            return
        if winreg is None:
            self._fail(f"Kayıt defteri yalnızca Windows'ta silinebilir: {full_path}")
            return

        root_name, rest = split_registry_path(full_path)
        root = _root_handle(root_name)
        try:
            if not registry_key_exists(root, rest):
                self._ok(full_path, "Anahtar zaten yoktu")
                return

            safe = re.sub(r"[^\w.-]+", "_", full_path)[-80:]
            backup_file = os.path.join(self._ensure_backup_dir(), f"{number:03d}_{safe}.reg")
            export_registry_key(full_path, backup_file)

            delete_registry_tree(root, rest)
            if registry_key_exists(root, rest):
                raise OSError("Anahtar silinemedi (izin yok ya da kilitli)")
            self._ok(full_path, f"Anahtar silindi (yedek: {os.path.basename(backup_file)})")
        except Exception as e:
            self._fail(f"Kayıt defteri anahtarı silinemedi: {full_path} - {e}")


# ------------------------------------------------------------------- Dosya Sil

class FileCleaner:
    """Kullanıcının elle eklediği dosya/klasörleri siler."""

    def __init__(self, files, permanent=False, progress_callback=None):
        if isinstance(files, str):
            files = [files]
        self.files = list(files or [])
        self.permanent = permanent
        self.progress_callback = progress_callback
        self.results = _new_results()
        self.results["locked_files"] = []
        self.results["pending_reboot"] = []

    def delete_all(self, force_locked=False):
        total = len(self.files)
        for i, path in enumerate(self.files):
            self._delete_one(path, force_locked)
            if self.progress_callback and total:
                self.progress_callback(int((i + 1) * 100 / total))
        return self.results

    def _delete_one(self, path, force_locked):
        if not os.path.lexists(path):
            self._fail(f"Bulunamadı: {path}")
            return

        ok, reason = check_path_deletable(path)
        if not ok:
            self._fail(f"Atlandı ({reason}): {path}")
            return

        try:
            delete_path(path, permanent=self.permanent)
            self._success(path)
            return
        except (PermissionError, OSError) as first_error:
            self.results["locked_files"].append(path)
            if not force_locked:
                self._fail(f"Silinemedi (kilitli ya da yetki gerekli): {path} - {first_error}")
                return
        except Exception as e:
            self._fail(f"Beklenmeyen hata: {path} - {e}")
            return

        # Zorla: kalıcı silmeyi dene, olmazsa yeniden başlatmada silinmesini planla.
        try:
            delete_permanently(path)
            if not os.path.lexists(path):
                self._success(path)
                return
        except Exception:
            pass

        if os.path.isfile(path) and self._schedule_delete_on_reboot(path):
            self.results["pending_reboot"].append(path)
            self.results["deleted_paths"].append(path)
            return
        self._fail(f"Zorla silme başarısız: {path}")

    @staticmethod
    def _schedule_delete_on_reboot(path):
        try:
            MOVEFILE_DELAY_UNTIL_REBOOT = 0x4
            return bool(ctypes.windll.kernel32.MoveFileExW(path, None, MOVEFILE_DELAY_UNTIL_REBOOT))
        except Exception:
            return False

    def _success(self, path):
        self.results["success"] += 1
        self.results["deleted_paths"].append(path)

    def _fail(self, message):
        self.results["failed"] += 1
        self.results["errors"].append(message)


# ------------------------------------------------------------ Kaldırıcı / Sistem

def run_uninstaller(program, timeout=900):
    """Programın kendi kaldırıcısını çalıştırır. (başarılı_mı, açıklama)"""
    quiet = program.get("quiet_uninstall_string", "")
    command = quiet or program.get("uninstall_string", "")
    if not command:
        return False, "Kaldırma komutu bulunamadı"

    try:
        if "msiexec" in command.lower():
            match = re.search(r"\{[0-9A-Fa-f-]{36}\}", command)
            if not match:
                return False, "MSI ürün kodu bulunamadı"
            result = subprocess.run(
                ["msiexec.exe", "/x", match.group(0), "/qn", "/norestart"],
                timeout=timeout, creationflags=_NO_WINDOW,
            )
        else:
            result = subprocess.run(command, shell=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return False, "Kaldırıcı zaman aşımına uğradı"
    except OSError as e:
        return False, f"Kaldırıcı çalıştırılamadı: {e}"

    ok = result.returncode in (0, 1641, 3010)
    return ok, f"Kaldırıcı çıkış kodu: {result.returncode}"


def create_restore_point(description="Mumy Cleaner"):
    """Windows geri yükleme noktası oluşturur (yönetici gerekir)."""
    if sys.platform != "win32":
        return False, "Yalnızca Windows"
    safe = re.sub(r"[^\w .-]", "", description)
    try:
        result = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command",
             f'Checkpoint-Computer -Description "{safe}" -RestorePointType MODIFY_SETTINGS'],
            capture_output=True, text=True, errors="replace",
            timeout=300, creationflags=_NO_WINDOW,
        )
    except (OSError, subprocess.TimeoutExpired) as e:
        return False, str(e)
    if result.returncode == 0:
        return True, "Geri yükleme noktası oluşturuldu"
    detail = (result.stderr or result.stdout or "").strip().splitlines()
    return False, detail[0] if detail else "Geri yükleme noktası oluşturulamadı"


def empty_recycle_bin():
    """Geri Dönüşüm Kutusu'nu boşaltır. (başarılı_mı, açıklama)"""
    try:
        flags = 0x1 | 0x2  # SHERB_NOCONFIRMATION | SHERB_NOPROGRESSUI
        result = ctypes.windll.shell32.SHEmptyRecycleBinW(None, None, flags)
    except Exception as e:
        return False, str(e)
    # 0 = S_OK; boş kutuda bazı sürümler 0x8000FFFF/ilgili kod döndürebilir.
    if result == 0:
        return True, "Geri Dönüşüm Kutusu boşaltıldı"
    return False, f"Kutu zaten boş olabilir ya da işlem başarısız (kod {result & 0xFFFFFFFF:#x})"
