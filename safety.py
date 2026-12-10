"""Silme işlemlerinden önce çalışan güvenlik kontrolleri.

Hiçbir silme işlemi bu kontrollerden geçmeden yapılmaz. Amaç, bir hata ya da
yanlış eşleşme durumunda bile sistem klasörlerinin ve kritik kayıt defteri
anahtarlarının silinmesini engellemektir.
"""
import os

SEP = os.sep


def _n(path):
    return os.path.normcase(os.path.normpath(path))


def _env(name):
    return os.environ.get(name, "") or ""


def _join(base, *parts):
    return os.path.join(base, *parts) if base else ""


def _user_roots():
    roots = []
    for name in ("USERPROFILE", "ONEDRIVE", "ONEDRIVECONSUMER", "ONEDRIVECOMMERCIAL"):
        v = _env(name)
        if v:
            roots.append(v)
    home = os.path.expanduser("~")
    if home and home != "~":
        roots.append(home)
    return roots


def _protected_exact():
    """Kendisi silinemeyen (ama içindekiler silinebilen) yollar ve üstleri."""
    paths = []
    roots = _user_roots()
    paths.extend(roots)
    for r in roots:
        paths.append(os.path.dirname(os.path.normpath(r)))  # C:\Users
        for sub in ("Desktop", "Documents", "Downloads", "Pictures", "Videos",
                    "Music", "Masaüstü", "Belgeler", "İndirilenler", "Resimler"):
            paths.append(os.path.join(r, sub))

    appdata, local = _env("APPDATA"), _env("LOCALAPPDATA")
    pdata = _env("PROGRAMDATA")
    pf = [_env("PROGRAMFILES"), _env("PROGRAMFILES(X86)"), _env("PROGRAMW6432")]

    paths.extend([appdata, local, pdata, _env("TEMP"), _env("TMP")])
    paths.extend(pf)
    paths.extend([
        _join(appdata, "Microsoft"),
        _join(local, "Microsoft"),
        _join(pdata, "Microsoft"),
        _join(local, "Programs"),
        _join(local, "Temp"),
    ])
    sysdrive = _env("SYSTEMDRIVE")
    if sysdrive:
        paths.append(sysdrive + SEP)
    return {_n(p) for p in paths if p}


def _protected_trees():
    """Kendisi ve altındaki her şey korunan yollar."""
    paths = []
    for name in ("WINDIR", "SYSTEMROOT"):
        paths.append(_env(name))

    appdata, local = _env("APPDATA"), _env("LOCALAPPDATA")
    pdata = _env("PROGRAMDATA")

    pf_protected = [
        "WindowsApps", "Common Files", "Windows Defender", "Windows Mail",
        "Windows Media Player", "Windows NT", "Windows Photo Viewer",
        "Windows Security", "Windows Defender Advanced Threat Protection",
        "WindowsPowerShell", "Internet Explorer", "Microsoft.NET", "dotnet",
        "Reference Assemblies", "ModifiableWindowsApps", "Uninstall Information",
    ]
    for base in (_env("PROGRAMFILES"), _env("PROGRAMFILES(X86)"), _env("PROGRAMW6432")):
        for name in pf_protected:
            paths.append(_join(base, name))

    paths.append(_join(local, "Packages"))
    for base in (appdata, local, pdata):
        paths.append(_join(base, "Microsoft", "Windows"))
    for name in ("Credentials", "Crypto", "Protect", "SystemCertificates", "Vault"):
        paths.append(_join(appdata, "Microsoft", name))
        paths.append(_join(local, "Microsoft", name))
    paths.append(_join(pdata, "Microsoft", "Crypto"))
    paths.append(_join(pdata, "Microsoft", "Windows Defender"))
    paths.append(_join(pdata, "Package Cache"))

    for r in _user_roots():
        paths.append(os.path.join(r, ".ssh"))

    sysdrive = _env("SYSTEMDRIVE")
    if sysdrive:
        for name in ("System Volume Information", "$Recycle.Bin", "Recovery", "Boot"):
            paths.append(os.path.join(sysdrive + SEP, name))
    return {_n(p) for p in paths if p}


def _is_junction(path):
    fn = getattr(os.path, "isjunction", None)
    return bool(fn and fn(path))


def check_path_deletable(path):
    """(ok, neden) döndürür. ok False ise yol ASLA silinmemelidir."""
    if not path or not isinstance(path, str):
        return False, "Boş yol"
    if not os.path.isabs(path):
        return False, "Mutlak yol değil"

    p = _n(path)
    if os.path.dirname(p) == p:
        return False, "Disk kökü silinemez"

    try:
        if os.path.islink(path) or _is_junction(path):
            return False, "Sembolik bağlantı/junction atlandı"
    except OSError:
        pass

    for e in _protected_exact():
        if p == e or e.startswith(p + SEP):
            return False, "Korumalı sistem/kullanıcı klasörü"
    for t in _protected_trees():
        if p == t or p.startswith(t + SEP):
            return False, "Korumalı sistem klasörü"
    return True, ""


# ---------------------------------------------------------------- Kayıt defteri

# SOFTWARE (ya da WOW6432Node) altında doğrudan silinemeyecek anahtarlar.
PROTECTED_REG_KEYS = frozenset({
    "microsoft", "classes", "clients", "policies", "registeredapplications",
    "wow6432node", "odbc", "windows", "intel", "nvidia corporation", "amd",
    "ati technologies", "realtek", "khronos", "dolby", "oem", "partner",
    "hewlett-packard", "hp", "dell", "lenovo", "asus", "acer", "javasoft",
    "mumycleaner",
})


def split_registry_path(full_path):
    root, _, rest = full_path.partition("\\")
    return root.upper(), rest


def check_registry_deletable(full_path):
    """(ok, neden). Yalnızca HKCU/HKLM\\SOFTWARE\\<Anahtar> biçimine izin verir."""
    if not full_path or not isinstance(full_path, str):
        return False, "Boş anahtar yolu"
    if "\\\\" in full_path or full_path.endswith("\\"):
        return False, "Geçersiz anahtar yolu"

    root, rest = split_registry_path(full_path)
    if root not in ("HKCU", "HKLM"):
        return False, "Yalnızca HKCU ve HKLM desteklenir"

    parts = [p for p in rest.split("\\") if p]
    if not parts or parts[0].lower() != "software":
        return False, "Yalnızca SOFTWARE altındaki anahtarlar silinebilir"

    rest_parts = parts[1:]
    if rest_parts and rest_parts[0].lower() == "wow6432node":
        rest_parts = rest_parts[1:]
    if not rest_parts:
        return False, "Kök anahtar silinemez"
    if rest_parts[0].lower() in PROTECTED_REG_KEYS:
        return False, "Korumalı kayıt defteri anahtarı"
    return True, ""
