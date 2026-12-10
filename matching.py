"""Program, yayıncı ve klasör adı eşleştirme yardımcıları.

Bu modül yalnızca saf Python içerir (winreg / tkinter yok), bu yüzden her
platformda test edilebilir.

Temel fikir: bir klasör ya da kayıt defteri anahtarının "kalıntı" sayılması için
KESİN olarak ilgili programa ait olması, başka kurulu bir programa ait
OLMAMASI gerekir. Şüphe varsa öğe kalıntı sayılmaz.
"""
import re

_TOKEN_RE = re.compile(r"[0-9A-Za-zçğıöşüÇĞİÖŞÜ]+")
_VERSION_RE = re.compile(r"\b[vV]?\d+(?:\.\d+)+\b")
_BRACKET_RE = re.compile(r"\(.*?\)|\[.*?\]")

# Tek başına eşleşme için yeterince ayırt edici OLMAYAN kelimeler.
GENERIC_WORDS = frozenset({
    "windows", "microsoft", "software", "setup", "installer", "update",
    "updates", "driver", "drivers", "player", "manager", "studio", "visual",
    "tools", "editor", "launcher", "client", "server", "desktop", "system",
    "service", "services", "runtime", "redistributable", "framework",
    "library", "package", "application", "applications", "premium",
    "ultimate", "professional", "enterprise", "community", "edition",
    "version", "preview", "helper", "agent", "suite", "media", "video",
    "audio", "music", "games", "browser", "office", "standard", "common",
    "shared", "program", "programs", "data", "files", "cache", "temp",
    "resources", "support", "extension", "plugin", "plugins", "addon",
})

# Yayıncı adından atılacak şirket ekleri.
PUBLISHER_SUFFIXES = frozenset({
    "inc", "llc", "ltd", "corp", "corporation", "co", "gmbh", "sa", "limited",
    "company", "foundation", "org", "team", "the", "technologies",
    "technology", "software", "systems", "group", "as", "ag", "bv", "oy",
    "plc", "lp", "and", "ve",
})


def normalize(text):
    """Küçük harfe çevirir, harf/rakam dışındaki her şeyi atar."""
    if not text:
        return ""
    text = str(text).replace("İ", "i")
    return "".join(t.lower() for t in _TOKEN_RE.findall(text))


def tokens(text):
    if not text:
        return []
    text = str(text).replace("İ", "i")
    return [t.lower() for t in _TOKEN_RE.findall(text)]


def base_name(name):
    """'Python 3.12.1 (64-bit)' -> 'Python' gibi sürüm/parantez temizliği."""
    if not name:
        return ""
    name = _BRACKET_RE.sub(" ", str(name))
    name = _VERSION_RE.sub(" ", name)
    return " ".join(name.split())


def clean_publisher(publisher):
    """'Google LLC' -> 'google'"""
    parts = [t for t in tokens(publisher) if t not in PUBLISHER_SUFFIXES]
    return "".join(parts)


def significant_tokens(name):
    """Program adındaki ayırt edici kelimeler (>=5 harf, genel olmayan)."""
    result = []
    for t in tokens(base_name(name)):
        if len(t) >= 5 and not t.isdigit() and t not in GENERIC_WORDS:
            result.append(t)
    return result


# Sistem taramasında asla kalıntı sayılmayacak klasör adları.
_SYSTEM_FOLDER_DISPLAY = [
    "Microsoft", "Packages", "Programs", "Temp", "Tmp",
    "ConnectedDevicesPlatform", "D3DSCache", "History", "Publishers",
    "VirtualStore", "CrashDumps", "Comms", "PlaceholderTileLogoFolder",
    "Package Cache", "SoftwareDistribution", "USOPrivate", "USOShared",
    "WER", "ssh", "NVIDIA", "NVIDIA Corporation", "Intel", "AMD", "ATI",
    "Realtek", "regid", "Application Data", "Desktop", "Documents",
    "Start Menu", "Templates", "Local", "LocalLow", "Roaming", "Low",
    "Windows", "Common Files", "Dell", "HP", "Lenovo", "ASUS", "Acer",
    "Packages", "Apple Computer", "MumyCleaner", "OneDrive", "Temporary Internet Files",
    "Diagnostics", "Sun", "Oracle",
]
SYSTEM_FOLDER_KEYS = frozenset(normalize(n) for n in _SYSTEM_FOLDER_DISPLAY)


def is_system_folder_name(name):
    return normalize(name) in SYSTEM_FOLDER_KEYS


class ProgramIndex:
    """Kurulu programların adlarından/yayıncılarından oluşan arama dizini."""

    def __init__(self, programs):
        self.names = set()
        self.publishers = set()
        self.tokens = set()
        for p in programs or []:
            base = normalize(base_name(p.get("name", "")))
            if len(base) >= 3:
                self.names.add(base)
            pub = clean_publisher(p.get("publisher", ""))
            if len(pub) >= 3:
                self.publishers.add(pub)
            self.tokens.update(significant_tokens(p.get("name", "")))

    def matches(self, folder_name):
        """True: klasör bir kurulu programa ait olabilir (ya da emin değiliz)."""
        fn = normalize(folder_name)
        if len(fn) < 3:
            return True  # çok kısa adlara karar verme
        for n in self.names:
            if fn == n:
                return True
            if len(fn) >= 4 and fn in n:
                return True
            if len(n) >= 4 and n in fn:
                return True
        for pub in self.publishers:
            if fn == pub:
                return True
            if len(pub) >= 4 and pub in fn:
                return True
            if len(fn) >= 4 and fn in pub:
                return True
        for t in self.tokens:
            if fn == t:
                return True
            if len(t) >= 5 and t in fn:
                return True
            if len(fn) >= 5 and fn in t:
                return True
        return False


class ProgramMatcher:
    """Seçili programa ait klasör/anahtarları bulur, başkalarına dokunmaz."""

    def __init__(self, program, other_programs=()):
        name = program.get("name", "")
        self.base = normalize(base_name(name))
        self.tokens = significant_tokens(name)
        self.publisher = clean_publisher(program.get("publisher", ""))
        self.others = ProgramIndex(other_programs)

    def matches(self, folder_name):
        fn = normalize(folder_name)
        if len(fn) < 4:
            return False

        hit = False
        if len(self.base) >= 4:
            if fn == self.base:
                hit = True
            elif len(self.base) >= 6 and self.base in fn:
                hit = True
            elif len(fn) >= 6 and fn in self.base and fn not in GENERIC_WORDS:
                hit = True
        if not hit:
            hit = fn in self.tokens
        if not hit and len(self.publisher) >= 4 and fn == self.publisher:
            hit = True
        if not hit:
            return False

        # Başka bir kurulu programın da klasörü olabilir mi? (örn. Google)
        return not self.others.matches(fn)
