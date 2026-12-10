"""Testlerde kullanılan, bellekte çalışan sahte winreg modülü."""

HKEY_CURRENT_USER = "HKCU"
HKEY_LOCAL_MACHINE = "HKLM"
KEY_READ = 1
KEY_ALL_ACCESS = 2
KEY_WOW64_64KEY = 256

# {(root, "yol\\küçük"): {"orijinal_ad": ..., "values": {...}}}
_store = {}


def reset():
    _store.clear()


def add_key(root, path, values=None):
    parts = path.split("\\")
    for i in range(1, len(parts) + 1):
        sub = "\\".join(parts[:i])
        _store.setdefault((root, sub.lower()), {"name": parts[i - 1], "values": {}})
    if values:
        _store[(root, path.lower())]["values"].update(values)


def key_exists(root, path):
    return (root, path.lower()) in _store


class _Key:
    def __init__(self, root, path):
        self.root, self.path = root, path

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def Close(self):
        pass


def OpenKey(root, sub_key, reserved=0, access=KEY_READ):
    if (root, sub_key.lower()) not in _store:
        raise FileNotFoundError(2, "yok", sub_key)
    return _Key(root, sub_key)


def _children(root, path):
    prefix = path.lower() + "\\"
    names = []
    for (r, p), info in _store.items():
        if r == root and p.startswith(prefix) and "\\" not in p[len(prefix):]:
            names.append(info["name"])
    return names


def EnumKey(key, index):
    names = _children(key.root, key.path)
    if index >= len(names):
        raise OSError(259, "no more data")
    return names[index]


def QueryValueEx(key, name):
    values = _store[(key.root, key.path.lower())]["values"]
    if name not in values:
        raise FileNotFoundError(2, "değer yok", name)
    return values[name], 1


def DeleteKeyEx(root, sub_key, access=KEY_WOW64_64KEY, reserved=0):
    if _children(root, sub_key):
        raise OSError(145, "anahtarın alt anahtarları var")
    del _store[(root, sub_key.lower())]
