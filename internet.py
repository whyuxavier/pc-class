"""Обмеження інтернету на учнівському ПК: повністю або лише дозволені сайти. Без інтерфейсу.

Права адміністратора не потрібні. На час обмеження у Windows користувача вказується проксі на самому ПК:
браузери питають сторінки в нього, а він пропускає лише дозволені сайти. Локальна мережа (і PC Class) працює
далі. Програми, які не зважають на проксі Windows, це не зупиняє.

Попередні налаштування записуються у файл до того, як щось змінити. Тому інтернет повертається і після
завершення часу, і після збою чи перезавантаження: restore() викликається під час кожного запуску програми.
"""

import json
import os
import re
import select
import socket
import threading
import time
from pathlib import Path

MAX_SECONDS = 5 * 3600
MAX_SITES = 100
CHECK_EVERY = 3        # як часто перевіряти, чи не змінили проксі вручну
BYPASS = ("<local>;localhost;127.*;10.*;192.168.*;169.254.*;"
          + ";".join(f"172.{n}.*" for n in range(16, 32)))
FLAG_DIRECT, FLAG_PROXY, FLAG_PAC, FLAG_AUTO = 1, 2, 4, 8

# спільні сховища шрифтів і скриптів: без них дозволені сайти виглядають зламаними
COMMON = ("gstatic.com", "fonts.googleapis.com", "ajax.googleapis.com", "cdnjs.cloudflare.com",
          "cdn.jsdelivr.net", "challenges.cloudflare.com", "recaptcha.net")
# додаткові адреси, без яких самі сайти не працюють
NEEDS = {
    "naurok.com.ua": ("naurok.ua", "digitaloceanspaces.com"),
    "naurok.ua": ("naurok.com.ua", "digitaloceanspaces.com"),
    "docs.google.com": ("forms.gle", "accounts.google.com", "googleusercontent.com", "googleapis.com",
                        "apis.google.com"),
    "forms.gle": ("docs.google.com", "accounts.google.com", "googleusercontent.com", "googleapis.com",
                  "apis.google.com"),
    "kahoot.it": ("kahoot.com",),
    "kahoot.com": ("kahoot.it",),
}
limited = False        # чи діє обмеження зараз (для власних звернень програми до GitHub)
_HOST = re.compile(r"(?=.{1,253}$)([a-z0-9_]([a-z0-9_-]{0,61}[a-z0-9])?\.)+[a-z0-9-]{2,63}")


def clean_site(text):
    """Адреса чи посилання → домен або None: «https://naurok.com.ua/test/1» → «naurok.com.ua»."""
    text = str(text).strip().lower()
    text = re.sub(r"^[a-z][a-z0-9+.-]*://", "", text)
    text = re.split(r"[/?#]", text, maxsplit=1)[0].rsplit("@", 1)[-1]
    text = re.sub(r":\d+$", "", text).strip(".")
    text = re.sub(r"^(www|\*)\.", "", text)
    try:
        text = text.encode("idna").decode("ascii")
    except UnicodeError:
        return None
    return text if _HOST.fullmatch(text) else None


def clean_sites(items):
    out = []
    for item in items if isinstance(items, (list, tuple)) else []:
        site = clean_site(item)
        if site and site not in out:
            out.append(site)
    return out[:MAX_SITES]


def with_needs(sites):
    """Дозволені сайти разом з адресами, від яких вони залежать."""
    if not sites:
        return ()
    found = list(sites)
    for site in sites:
        found += NEEDS.get(site, ())
    return tuple(dict.fromkeys(found + list(COMMON)))


def allowed(host, sites):
    """Дозволений домен відкриває і свої піддомени, але не схожі назви."""
    host = host.lower().rstrip(".")
    return any(host == s or host.endswith("." + s) for s in sites)


# ---------------------------------------------------------------- проксі на цьому ПК

PAGE = """<!doctype html><html lang="uk"><meta charset="utf-8"><title>PC Class</title>
<body style="font:20px 'Segoe UI',sans-serif;text-align:center;margin-top:20vh;color:#111827">
<h1 style="font-size:32px">Учитель обмежив інтернет</h1><p>Цей сайт зараз недоступний.</p></body></html>"""


def _answer(code, body=""):
    data = body.encode("utf-8")
    return (f"HTTP/1.1 {code}\r\nContent-Type: text/html; charset=utf-8\r\nContent-Length: {len(data)}\r\n"
            "Cache-Control: no-store\r\nConnection: close\r\n\r\n").encode() + data


class Proxy:
    """Пропускає лише дозволені сайти. Слухає тільки цей ПК."""

    def __init__(self, sites):
        self.sites = sites
        self.stop = threading.Event()
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            self.sock.bind(("127.0.0.1", 0))
            self.sock.listen(64)
        except OSError:
            self.sock.close()
            raise
        self.sock.settimeout(0.5)
        self.port = self.sock.getsockname()[1]
        threading.Thread(target=self._loop, daemon=True).start()

    def close(self):
        self.stop.set()
        self.sock.close()

    def _loop(self):
        while not self.stop.is_set():
            try:
                conn, _ = self.sock.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            threading.Thread(target=self._client, args=(conn,), daemon=True).start()

    def _client(self, conn):
        try:
            with conn:
                conn.settimeout(20)
                head = b""
                while b"\r\n\r\n" not in head:
                    part = conn.recv(8192)
                    if not part or len(head) > 65536:
                        return
                    head += part
                self._request(conn, head)
        except (OSError, ValueError):
            pass

    def _request(self, conn, head):
        lines, rest = head.split(b"\r\n\r\n", 1)
        lines = lines.split(b"\r\n")
        method, url, version = lines[0].decode("latin-1").split(" ", 2)
        tunnel = method == "CONNECT"
        if tunnel:
            address, path = url, ""
        else:
            found = re.match(r"http://([^/?#]+)(.*)", url, re.I)
            if not found:
                return conn.sendall(_answer("400 Bad Request"))
            address, path = found.group(1).rsplit("@", 1)[-1], found.group(2) or "/"
        host, _, port = address.partition(":")
        port = int(port or (443 if tunnel else 80))
        if not allowed(host, self.sites):
            return conn.sendall(_answer("403 Forbidden", "" if tunnel else PAGE))
        try:
            far = socket.create_connection((host, port), timeout=15)
        except OSError:
            return conn.sendall(_answer("502 Bad Gateway"))
        with far:
            if tunnel:
                conn.sendall(b"HTTP/1.1 200 Connection established\r\n\r\n")
                far.sendall(rest)
            else:  # одне з'єднання — один запит: наступний може бути вже до іншого сайту
                if not path.startswith("/"):
                    path = "/" + path
                keep = [x for x in lines[1:] if x.split(b":")[0].strip().lower() not in
                        (b"connection", b"proxy-connection", b"proxy-authorization", b"host")]
                first = f"{method} {path} {version}".encode("latin-1")
                far.sendall(b"\r\n".join([first, b"Host: " + address.encode("latin-1"), *keep,
                                          b"Connection: close"]) + b"\r\n\r\n" + rest)
            self._pump(conn, far, host)

    def _pump(self, a, b, host):
        a.settimeout(60)
        b.settimeout(60)
        idle = time.monotonic()
        while not self.stop.is_set() and time.monotonic() - idle < 600 and allowed(host, self.sites):
            ready, _, _ = select.select([a, b], [], [], 1.0)
            for x in ready:
                data = x.recv(65536)
                if not data:
                    return
                (b if x is a else a).sendall(data)
                idle = time.monotonic()


# ---------------------------------------------------------------- налаштування проксі Windows

def _wininet():
    """→ (get(), set(flags, server, bypass, pac)) для поточного користувача."""
    import ctypes
    from ctypes import wintypes
    dll = ctypes.WinDLL("wininet", use_last_error=True)

    class Value(ctypes.Union):
        _fields_ = [("number", wintypes.DWORD), ("text", ctypes.c_void_p), ("time", wintypes.FILETIME)]

    class Option(ctypes.Structure):
        _fields_ = [("id", wintypes.DWORD), ("value", Value)]

    class List(ctypes.Structure):
        _fields_ = [("size", wintypes.DWORD), ("connection", ctypes.c_void_p), ("count", wintypes.DWORD),
                    ("error", wintypes.DWORD), ("options", ctypes.POINTER(Option))]
    dll.InternetSetOptionW.argtypes = [ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]
    dll.InternetQueryOptionW.argtypes = [ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p,
                                         ctypes.POINTER(wintypes.DWORD)]
    free = ctypes.windll.kernel32.GlobalFree
    free.argtypes, free.restype = [ctypes.c_void_p], ctypes.c_void_p
    ids = (1, 2, 3, 4)  # FLAGS, PROXY_SERVER, PROXY_BYPASS, AUTOCONFIG_URL

    def bundle():
        options = (Option * len(ids))()
        for option, number in zip(options, ids):
            option.id = number
        return options, List(ctypes.sizeof(List), None, len(ids), 0, options)

    def get():
        options, request = bundle()
        size = wintypes.DWORD(ctypes.sizeof(request))
        if not dll.InternetQueryOptionW(None, 75, ctypes.byref(request), ctypes.byref(size)):
            raise ctypes.WinError(ctypes.get_last_error())
        texts = []
        for option in options[1:]:
            texts.append(ctypes.wstring_at(option.value.text) if option.value.text else "")
            if option.value.text:
                free(option.value.text)
        return {"flags": options[0].value.number, "server": texts[0], "bypass": texts[1], "pac": texts[2]}

    def put(state):
        options, request = bundle()
        options[0].value.number = state["flags"]
        hold = [ctypes.create_unicode_buffer(state[k]) for k in ("server", "bypass", "pac")]
        for option, text in zip(options[1:], hold):
            option.value.text = ctypes.cast(text, ctypes.c_void_p).value if text.value else None
        if not dll.InternetSetOptionW(None, 75, ctypes.byref(request), ctypes.sizeof(request)):
            raise ctypes.WinError(ctypes.get_last_error())
        dll.InternetSetOptionW(None, 39, None, 0)  # SETTINGS_CHANGED: відкриті браузери дізнаються одразу
        dll.InternetSetOptionW(None, 37, None, 0)  # REFRESH
    return get, put


def read_state():
    return _wininet()[0]()


def write_state(state):
    _wininet()[1](state)


def _backup(folder):
    return Path(folder) / "internet.json"


def restore(folder):
    """Повертає налаштування, які були до обмеження. → чи було що повертати."""
    path = _backup(folder)
    try:
        state = json.loads(path.read_text(encoding="utf-8"))
        state = {"flags": int(state["flags"]), **{k: str(state[k]) for k in ("server", "bypass", "pac")}}
    except FileNotFoundError:
        return False
    except (OSError, ValueError, KeyError, TypeError):  # файл пошкоджено: звичайне пряме з'єднання
        state = {"flags": FLAG_DIRECT | FLAG_AUTO, "server": "", "bypass": "", "pac": ""}
    write_state(state)
    try:
        path.unlink()
    except OSError:
        pass
    return True


def restore_if_dead(folder):
    """Те саме, але не чіпає обмеження, яке зараз тримає інша запущена копія програми."""
    if not _backup(folder).exists():
        return False
    port = re.fullmatch(r"127\.0\.0\.1:(\d+)", read_state()["server"])
    if port:
        try:
            socket.create_connection(("127.0.0.1", int(port.group(1))), timeout=2).close()
            return False
        except OSError:
            pass
    return restore(folder)


class Busy(Exception):
    """На ПК уже налаштовано інший проксі: його чіпати не можна."""


class Limiter:
    """Тримає обмеження до кінця часу. ui(on, seconds, sites) — коли воно починається й закінчується."""

    def __init__(self, folder, ui):
        self.folder, self.ui = Path(folder), ui
        self.guard = threading.RLock()
        self.proxy = None
        self.end = 0.0
        self.turn = 0

    @property
    def active(self):
        return self.proxy is not None

    def start(self, sites, seconds):
        """sites порожній — інтернет вимкнено повністю."""
        seconds = max(1, min(int(seconds), MAX_SECONDS))
        with self.guard:
            if self.proxy:
                self.proxy.sites = with_needs(sites)
            else:
                old = read_state()
                if old["flags"] & (FLAG_PROXY | FLAG_PAC) and (old["server"] or old["pac"]):
                    raise Busy
                path = _backup(self.folder)
                path.parent.mkdir(parents=True, exist_ok=True)
                tmp = path.with_suffix(".tmp")
                tmp.write_text(json.dumps(old), encoding="utf-8")
                os.replace(tmp, path)
                proxy = Proxy(with_needs(sites))
                try:
                    self._apply(proxy)
                except Exception:
                    proxy.close()
                    restore(self.folder)
                    raise
                self.proxy = proxy
                self.turn += 1
                threading.Thread(target=self._keep, args=(self.turn,), daemon=True).start()
            self.end = time.monotonic() + seconds
        self.ui(True, seconds, list(sites))

    def _apply(self, proxy):
        write_state({"flags": FLAG_DIRECT | FLAG_PROXY, "server": f"127.0.0.1:{proxy.port}",
                     "bypass": BYPASS, "pac": ""})

    def _keep(self, turn):
        """Стежить за часом і повертає обмеження, якщо проксі вимкнули в параметрах Windows."""
        checked = time.monotonic()
        while True:
            time.sleep(0.2)
            with self.guard:
                if self.turn != turn or not self.proxy:
                    return
                now = time.monotonic()
                if now >= self.end:
                    try:
                        return self.stop()
                    except OSError:  # Windows не дала змінити налаштування: за мить спробувати ще раз
                        continue
                if now - checked >= CHECK_EVERY:
                    checked = now
                    try:
                        state = read_state()
                        if not state["flags"] & FLAG_PROXY or state["server"] != f"127.0.0.1:{self.proxy.port}" \
                                or state["flags"] & FLAG_PAC:
                            self._apply(self.proxy)
                    except OSError:
                        pass

    def stop(self):
        with self.guard:
            if not self.proxy:
                return
            restore(self.folder)
            self.proxy.close()
            self.proxy = None
            self.turn += 1
        self.ui(False, 0, [])

