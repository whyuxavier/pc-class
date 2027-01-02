"""Перетворює системну помилку на зрозуміле пояснення. Без інтерфейсу.

key(e) → ключ тексту з STRINGS (pc_class.py): «що сталося. Що зробити».
details(e) → технічний опис для «Подробиць»: його варто надіслати, якщо порада не допомогла.
"""

import errno
import ssl
import urllib.error

# коди Windows (e.winerror) і мережі (WSA…)
WINDOWS = {
    2: "why_missing", 3: "why_missing", 5: "why_access", 32: "why_in_use", 33: "why_in_use",
    19: "why_readonly", 21: "why_drive", 23: "why_drive", 55: "why_drive", 433: "why_drive", 1117: "why_drive",
    1167: "why_drive", 1392: "why_drive", 1393: "why_drive",
    39: "why_disk", 112: "why_disk", 1295: "why_disk", 206: "why_long", 111: "why_long",
    193: "why_broken", 216: "why_broken", 1223: "why_declined",
    225: "why_antivirus", 226: "why_antivirus",
    577: "why_policy", 1260: "why_policy", 4551: "why_policy",
    53: "why_timeout", 64: "why_lost", 67: "why_timeout", 121: "why_timeout",
    10013: "why_port", 10048: "why_port", 10050: "why_network", 10051: "why_network", 10065: "why_network",
    10052: "why_lost", 10053: "why_lost", 10054: "why_lost", 10058: "why_lost",
    10060: "why_timeout", 10061: "why_refused", 11001: "why_network", 11002: "why_network",
}
POSIX = {
    errno.ENOENT: "why_missing", errno.EACCES: "why_access", errno.EPERM: "why_access", errno.EBUSY: "why_in_use",
    errno.EROFS: "why_readonly", errno.EIO: "why_drive", errno.ENODEV: "why_drive",
    errno.ENOSPC: "why_disk", errno.ENAMETOOLONG: "why_long",
    errno.EADDRINUSE: "why_port", errno.ENETUNREACH: "why_network", errno.EHOSTUNREACH: "why_network",
    errno.ENETDOWN: "why_network", errno.ECONNREFUSED: "why_refused", errno.ETIMEDOUT: "why_timeout",
    errno.ECONNRESET: "why_lost", errno.ECONNABORTED: "why_lost", errno.EPIPE: "why_lost",
}


def key(e):
    """Ключ пояснення. Невідома помилка → "why_unknown"."""
    if isinstance(e, urllib.error.HTTPError):  # GitHub відповів, але файлу не дав
        return "why_github_busy" if e.code in (403, 429) else "why_github"
    if isinstance(e, ssl.SSLCertVerificationError):
        return "why_clock"
    if isinstance(e, urllib.error.URLError):
        inner = e.reason
        if isinstance(inner, ssl.SSLCertVerificationError):
            return "why_clock"
        return "why_internet"
    found = WINDOWS.get(getattr(e, "winerror", None)) or POSIX.get(getattr(e, "errno", None))
    if found:
        return found
    if isinstance(e, TimeoutError) or e.__class__.__name__ == "timeout":  # socket.timeout у Python 3.8
        return "why_timeout"
    if isinstance(e, ConnectionError):
        return "why_lost"
    if isinstance(e, MemoryError):
        return "why_memory"
    if isinstance(e, (ValueError, KeyError)):
        return "why_data"
    return "why_unknown"


def download_key(e):
    """Те саме для завантаження з інтернету: обірваний зв'язок тут означає інтернет, а не інший ПК."""
    found = key(e)
    return "why_internet" if found in ("why_timeout", "why_lost", "why_refused", "why_network") else found


def details(e):
    name, text = e.__class__.__name__, " ".join(str(e).split())
    return f"{name}: {text}"[:400] if text else name
