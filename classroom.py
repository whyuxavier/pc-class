"""Режим «Кабінет»: екрани учнівських ПК і прості команди. Без інтерфейсу.

Agent   — працює на учнівському ПК, лише якщо це ввімкнено шаблоном кабінету.
Remote  — з'єднання вчителя з одним ПК.

Захист. У вчителя є закритий ключ (Ed25519), у шаблон потрапляє тільки відкритий. Кожне з'єднання
починається з підпису вчителя під одноразовими ключами й адресою ПК, далі все шифрується
(X25519 + ChaCha20-Poly1305). PIN-код для керування не використовується.
"""

import base64
import hashlib
import io
import json
import os
import queue
import re
import select
import socket
import stat
import struct
import subprocess
import sys
import threading
import time
from pathlib import Path

from cryptography.exceptions import InvalidSignature, InvalidTag
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey, X25519PublicKey
from cryptography.hazmat.primitives.ciphers.aead import ChaCha20Poly1305
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

import errors
import internet

PORT = 50507  # TCP — керування, UDP — пошук
FIND_MSG = b"PCCLASS_FIND_V1"
MAGIC = b"PCCLASS1"
MAX_FRAME = 16 * 1024 * 1024
MAX_SESSIONS = 4
WATCH_SECONDS = 6      # скільки після останнього знімка показувати позначку «вчитель бачить екран»
LOCK_GRACE = 10        # через скільки секунд після втрати зв'язку екран розблокується сам
SHOW_GRACE = 3         # так само для показу екрана вчителя
SHOW_WIDTH, SHOW_TICK = 1920, 0.12  # найбільша ширина екрана вчителя і пауза між знімками
BLOCK = 240            # екран учителя ділиться на квадрати: надсилаються лише ті, що змінилися
MAX_TIMER = 5 * 3600
NO_WINDOW = 0x08000000


class ControlError(Exception):
    """Текст — ключ перекладу."""


class Goodbye(ConnectionError):
    """ПК попередив, що йде: "exit" — вийшли за PIN, "off" — Windows вимикається, "update" — оновлення."""


# ---------------------------------------------------------------- ключі

def _raw_public(key):
    return key.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)


def teacher_key(folder):
    """Закритий ключ учителя; створюється під час першого використання."""
    path = Path(folder) / "teacher.key"
    try:
        return key_from_text(path.read_text())
    except FileNotFoundError:
        pass
    key = Ed25519PrivateKey.generate()
    raw = key.private_bytes(serialization.Encoding.Raw, serialization.PrivateFormat.Raw,
                            serialization.NoEncryption())
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(base64.b64encode(raw).decode())
    return key


def key_from_text(text):
    return Ed25519PrivateKey.from_private_bytes(base64.b64decode(text.strip(), validate=True))


def replace_key(folder, text):
    """Ставить ключ із файлу. Попередній лишається поруч як teacher.key.old."""
    path = Path(folder) / "teacher.key"
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name("teacher.key.new")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(text.strip())
    if path.exists():
        os.replace(path, path.with_name("teacher.key.old"))
    os.replace(tmp, path)


def public_text(key):
    return base64.b64encode(_raw_public(key.public_key())).decode()


def load_public(text):
    """Відкритий ключ із налаштувань або None."""
    try:
        return Ed25519PublicKey.from_public_bytes(base64.b64decode(text, validate=True))
    except (ValueError, TypeError):
        return None


# ---------------------------------------------------------------- захищений канал

def _recv_exact(sock, n):
    buf = bytearray()
    while len(buf) < n:
        part = sock.recv(min(65536, n - len(buf)))
        if not part:
            raise ConnectionError("closed")
        buf += part
    return bytes(buf)


def _signed_part(eph_agent, nonce, eph_teacher, host):
    return b"PC Class control v1\0" + eph_agent + nonce + eph_teacher + host.encode()


class Channel:
    """Повідомлення: JSON і необов'язкові двійкові дані (знімок)."""

    def __init__(self, sock, shared, nonce, is_teacher):
        keys = HKDF(hashes.SHA256(), 64, nonce, b"PC Class keys v1").derive(shared)
        to_agent, to_teacher = ChaCha20Poly1305(keys[:32]), ChaCha20Poly1305(keys[32:])
        self.sock = sock
        self.tx, self.rx = (to_agent, to_teacher) if is_teacher else (to_teacher, to_agent)
        self.n_tx = self.n_rx = 0
        self.guard = threading.Lock()

    def send(self, obj, data=b""):
        head = json.dumps(obj, ensure_ascii=False).encode()
        with self.guard:  # прощання надсилає інший потік
            body = self.tx.encrypt(self.n_tx.to_bytes(12, "big"), struct.pack("!I", len(head)) + head + data, None)
            self.n_tx += 1
            self.sock.sendall(struct.pack("!I", len(body)) + body)

    def recv(self):
        size = struct.unpack("!I", _recv_exact(self.sock, 4))[0]
        if not 20 <= size <= MAX_FRAME:
            raise ConnectionError("bad frame")
        body = self.rx.decrypt(self.n_rx.to_bytes(12, "big"), _recv_exact(self.sock, size), None)
        self.n_rx += 1
        head = struct.unpack("!I", body[:4])[0]
        obj = json.loads(body[4:4 + head].decode())
        if not isinstance(obj, dict):
            raise ConnectionError("bad message")
        if "bye" in obj:
            raise Goodbye(str(obj["bye"]))
        return obj, body[4 + head:]


def open_as_teacher(sock, key):
    sock.sendall(MAGIC)
    hello = _recv_exact(sock, 64)
    eph = X25519PrivateKey.generate()
    mine = _raw_public(eph.public_key())
    host = sock.getpeername()[0]
    sock.sendall(mine + key.sign(_signed_part(hello[:32], hello[32:], mine, host)))
    shared = eph.exchange(X25519PublicKey.from_public_bytes(hello[:32]))
    return Channel(sock, shared, hello[32:], True)


def open_as_agent(sock, teacher_public):
    if _recv_exact(sock, len(MAGIC)) != MAGIC:
        raise ConnectionError("bad magic")
    eph = X25519PrivateKey.generate()
    mine, nonce = _raw_public(eph.public_key()), os.urandom(32)
    sock.sendall(mine + nonce)
    answer = _recv_exact(sock, 96)
    # адреса в підписі не дає іншому ПК переслати чуже з'єднання сюди
    teacher_public.verify(answer[32:], _signed_part(mine, nonce, answer[:32], sock.getsockname()[0]))
    return Channel(sock, eph.exchange(X25519PublicKey.from_public_bytes(answer[:32])), nonce, False)


# ---------------------------------------------------------------- дії на учнівському ПК

def grab_screen():
    from PIL import ImageGrab
    return ImageGrab.grab()


def make_shot(width, quality):
    """Знімок головного екрана у JPEG."""
    from PIL import Image
    try:
        img = grab_screen()
    except OSError:  # вікно входу або запит прав адміністратора Windows показувати не дає
        raise ControlError("err_screen")
    img = img.convert("RGB")
    if img.width > width:
        img = img.resize((width, max(1, round(img.height * width / img.width))), Image.BILINEAR, reducing_gap=2.0)
    out = io.BytesIO()
    img.save(out, "JPEG", quality=quality)
    return out.getvalue()


SKIP_APPS = re.compile(r"uninstall|видал|деінстал|readme|help|довідка|website|release notes|documentation", re.I)


def list_apps():
    """Програми з меню «Пуск»: назва → ярлик."""
    apps = {}
    for var in ("ProgramData", "APPDATA"):
        base = os.environ.get(var)
        if not base:
            continue
        root = Path(base) / "Microsoft" / "Windows" / "Start Menu" / "Programs"
        for link in root.rglob("*.lnk"):
            if not SKIP_APPS.search(link.stem):
                apps.setdefault(link.stem, str(link))
    return apps


LOOK_STYLES = ("monster", "text", "color")
LOOK_COLORS = ("#1f3a68", "#1e6b4a", "#a83232", "#5b3a8c", "#c4661f", "#111111")


def clean_look(look):
    """Вигляд екрана блокування від учителя: лише відомі значення."""
    look = look if isinstance(look, dict) else {}
    style = look.get("style") if look.get("style") in LOOK_STYLES else "monster"
    color = str(look.get("color") or "")
    color = color if re.fullmatch(r"#[0-9a-fA-F]{6}", color) else LOOK_COLORS[0]
    text = " ".join(str(look.get("text") or "").split())[:80]
    return {"style": style, "color": color, "text": text}


def find_browser():
    """Chrome, а якщо його немає — Edge. None, якщо не знайдено жодного."""
    if sys.platform != "win32":
        return None
    import winreg
    places = {
        "chrome.exe": [r"Google\Chrome\Application\chrome.exe"],
        "msedge.exe": [r"Microsoft\Edge\Application\msedge.exe"],
    }
    roots = [os.environ.get(k) for k in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA")]
    for exe, tails in places.items():
        for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
            try:
                with winreg.OpenKey(hive, "SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\App Paths\\" + exe) as k:
                    path = winreg.QueryValue(k, None).strip('"')
                if path and Path(path).is_file():
                    return path
            except OSError:
                pass
        for root in filter(None, roots):
            for tail in tails:
                path = Path(root) / tail
                if path.is_file():
                    return str(path)
    return None


def _browser_windows(exe_name):
    """Видимі вікна браузера згори вниз."""
    import ctypes
    from ctypes import wintypes
    user32, kernel32 = ctypes.windll.user32, ctypes.windll.kernel32
    found = []

    def exe_of(hwnd):
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        handle = kernel32.OpenProcess(0x1000, False, pid.value)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return ""
        try:
            buf, size = ctypes.create_unicode_buffer(1024), wintypes.DWORD(1024)
            if kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):
                return os.path.basename(buf.value).lower()
            return ""
        finally:
            kernel32.CloseHandle(handle)

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def each(hwnd, _):
        if user32.IsWindowVisible(hwnd) and user32.GetWindowTextLengthW(hwnd) and exe_of(hwnd) == exe_name:
            found.append(hwnd)
        return True
    user32.EnumWindows(each, 0)
    return found


def bring_to_front(hwnd):
    """Виводить вікно поверх усіх і робить активним, навіть якщо програма працює у фоні."""
    import ctypes
    user32 = ctypes.windll.user32
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, 9)  # SW_RESTORE
    user32.keybd_event(0x12, 0, 0, 0)  # коротке натискання Alt дозволяє фоновій програмі змінити активне вікно
    user32.keybd_event(0x12, 0, 2, 0)
    flags = 0x0001 | 0x0002 | 0x0040  # SWP_NOSIZE | SWP_NOMOVE | SWP_SHOWWINDOW
    user32.SetWindowPos(hwnd, -1, 0, 0, 0, 0, flags)  # HWND_TOPMOST
    user32.SetWindowPos(hwnd, -2, 0, 0, 0, 0, flags)  # і назад, щоб вікно не висіло над усім назавжди
    user32.SetForegroundWindow(hwnd)


def open_in_browser(url):
    """Відкриває посилання в новому вікні Chrome (або Edge) поверх усіх програм."""
    path = find_browser()
    if not path:
        return False
    exe = os.path.basename(path).lower()
    try:
        before = set(_browser_windows(exe))
        subprocess.Popen([path, "--new-window", url], close_fds=True)
    except Exception:
        return False

    def raise_window():
        try:
            for _ in range(40):
                time.sleep(0.25)
                new = [h for h in _browser_windows(exe) if h not in before]
                if new:
                    time.sleep(0.3)
                    return bring_to_front(new[0])
            windows = _browser_windows(exe)
            if windows:
                bring_to_front(windows[0])
        except Exception:
            pass
    threading.Thread(target=raise_window, daemon=True).start()
    return True


def open_target(kind, value):
    value = str(value or "").strip()
    if not value or len(value) > 2000:
        raise ControlError("err_open")
    if kind == "url":
        if not re.match(r"https?://[^\s]+$", value, re.I):
            raise ControlError("err_open")
        if open_in_browser(value):
            return
        target = value
    else:
        by_name = {name.casefold(): path for name, path in list_apps().items()}
        target = by_name.get(value.casefold(), value)
    try:
        os.startfile(target)
    except (OSError, AttributeError) as e:
        why = errors.key(e)
        raise ControlError(why if why in ("why_policy", "why_antivirus", "why_declined") else "err_open")


def clean_message(text):
    """Повідомлення учням: до 6 рядків і 300 символів."""
    lines = [" ".join(line.split()) for line in str(text or "").strip().splitlines()]
    return "\n".join(lines[:6])[:300].strip()


# ---------------------------------------------------------------- екран учителя

def cursor_at():
    """Вказівник миші на головному екрані: його немає на знімку, тому він передається окремо."""
    if sys.platform != "win32":
        return None
    import ctypes
    from ctypes import wintypes
    point, user32 = wintypes.POINT(), ctypes.windll.user32
    if not user32.GetCursorPos(ctypes.byref(point)):
        return None
    x, y = point.x / max(1, user32.GetSystemMetrics(0)), point.y / max(1, user32.GetSystemMetrics(1))
    return [round(x, 4), round(y, 4)] if 0 <= x < 1 and 0 <= y < 1 else None


class Presenter(threading.Thread):
    """Знімає екран учителя один раз для всіх ПК і пам'ятає, коли змінився кожен квадрат."""

    def __init__(self):
        super().__init__(daemon=True)
        self.guard = threading.Lock()
        self.stopped = threading.Event()
        self.size, self.blocks, self.seq, self.cursor = None, {}, 0, None

    def close(self):
        self.stopped.set()

    def run(self):
        while not self.stopped.is_set():
            start = time.monotonic()
            try:
                self._tick()
            except Exception:  # вікно входу або запит прав адміністратора: лишається попередній кадр
                pass
            self.stopped.wait(max(0.03, SHOW_TICK - (time.monotonic() - start)))

    def _tick(self):
        from PIL import Image
        cursor = cursor_at()
        img = grab_screen().convert("RGB")
        if img.width > SHOW_WIDTH:
            img = img.resize((SHOW_WIDTH, max(1, round(img.height * SHOW_WIDTH / img.width))), Image.BILINEAR)
        same_size = img.size == self.size
        fresh = {}
        for y in range(0, img.height, BLOCK):
            for x in range(0, img.width, BLOCK):
                part = img.crop((x, y, min(x + BLOCK, img.width), min(y + BLOCK, img.height)))
                raw = part.tobytes()
                old = self.blocks.get((x, y)) if same_size else None
                if old and old[1] == raw:
                    continue
                out = io.BytesIO()
                part.save(out, "JPEG", quality=75)
                fresh[x, y] = (self.seq + 1, raw, out.getvalue())
        with self.guard:
            self.cursor = cursor
            if fresh:
                self.seq += 1
                self.blocks = {**(self.blocks if same_size else {}), **fresh}
                self.size = img.size

    def since(self, seq):
        """Усе, що змінилося після кадру seq → (кадр, розмір, [[x, y, байтів]…], дані, вказівник)."""
        with self.guard:
            changed = [(xy, b[2]) for xy, b in self.blocks.items() if b[0] > seq]
            return (self.seq, self.size, [[x, y, len(data)] for (x, y), data in changed],
                    b"".join(data for _, data in changed), self.cursor)


def power(action):
    flag = {"shutdown": "/s", "restart": "/r"}.get(action)
    if not flag:
        raise ControlError("err_command")
    exe = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "shutdown.exe"
    subprocess.Popen([str(exe), flag, "/t", "3"], creationflags=NO_WINDOW if sys.platform == "win32" else 0)


# ---------------------------------------------------------------- увімкнення через мережу (Wake-on-LAN)

MAC = re.compile(r"[0-9a-f]{2}(?:-[0-9a-f]{2}){5}")


def _console(*args):
    """Вивід системної команди. Літери можуть зіпсуватися, адреси — ні."""
    exe = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / args[0]
    return subprocess.run([str(exe), *args[1:]], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                          stdin=subprocess.DEVNULL, timeout=10, creationflags=NO_WINDOW).stdout.decode("ascii", "replace")


def mac_in_ipconfig(text, ip):
    """Адреса мережевої карти, яка має цей IP. Мова Windows не важлива."""
    mac = ""
    for line in text.splitlines():
        if line[:1].strip():  # назва наступної карти
            mac = ""
        value = line.split(": ", 1)[-1].strip().lower()
        if MAC.fullmatch(value):
            mac = value
        elif re.match(re.escape(ip) + r"(?![\d.])", value):
            return mac
    return ""


_macs = {}


def own_mac(ip):
    """MAC-адреса цього ПК у мережі, з якої під'єднався вчитель."""
    if sys.platform != "win32" or ip.startswith("127."):
        return ""
    if not _macs.get(ip):
        try:
            _macs[ip] = mac_in_ipconfig(_console("ipconfig.exe", "/all"), ip)
        except (OSError, subprocess.SubprocessError):
            return ""
    return _macs[ip]


def neighbour_mac(ip):
    """MAC-адреса ввімкненого ПК у тій самій мережі: для ПК зі старою версією програми."""
    if sys.platform != "win32" or ip.startswith("127."):
        return ""
    try:
        text = _console("arp.exe", "-a", ip)
    except (OSError, subprocess.SubprocessError):
        return ""
    for line in text.splitlines():
        parts = line.lower().split()
        if len(parts) > 1 and parts[0] == ip and MAC.fullmatch(parts[1]):
            return parts[1]
    return ""


def clean_macs(macs):
    macs = [str(m).lower() for m in macs] if isinstance(macs, list) else []
    return [m for m in macs if MAC.fullmatch(m) and m not in ("00-00-00-00-00-00", "ff-ff-ff-ff-ff-ff")][:300]


def own_ips():
    try:
        return [ip for ip in socket.gethostbyname_ex(socket.gethostname())[2] if not ip.startswith("127.")]
    except OSError:
        return []


def magic_packet(mac):
    return b"\xff" * 6 + bytes.fromhex(mac.replace("-", "")) * 16


def send_wake(macs, ips=(), hosts=(), port=9):
    """Просить мережеві карти ввімкнути свої ПК. Через усі мережі цього ПК, тричі: пакет може загубитися."""
    nets = {h.rsplit(".", 1)[0] + ".255" for h in (*ips, *hosts) if re.fullmatch(r"\d+(\.\d+){3}", h)}
    socks = []
    for ip in ips or [""]:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            s.bind((ip, 0))
            socks.append(s)
        except OSError:
            s.close()
    for n in range(3):
        for s in socks:
            for mac in clean_macs(list(macs)):
                for target in ("255.255.255.255", *sorted(nets)):
                    try:
                        s.sendto(magic_packet(mac), (target, port))
                    except OSError:
                        pass
        if n < 2:
            time.sleep(0.3)
    for s in socks:
        s.close()


# ---------------------------------------------------------------- закрити програми

SHELL_WINDOWS = {"Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd", "Windows.UI.Core.CoreWindow"}


def close_apps():
    """Просить усі відкриті програми закритися, як хрестиком: про незбережене кожна спитає сама. → кількість."""
    if sys.platform != "win32":
        raise ControlError("err_command")
    import ctypes
    from ctypes import wintypes
    user32 = ctypes.WinDLL("user32")  # окремий екземпляр: типи аргументів не заважають решті коду
    user32.GetWindow.restype = wintypes.HWND
    user32.GetWindow.argtypes = [wintypes.HWND, wintypes.UINT]
    user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
    found = []

    def cloaked(hwnd):
        value = wintypes.DWORD()
        try:
            ctypes.windll.dwmapi.DwmGetWindowAttribute(wintypes.HWND(hwnd), 14, ctypes.byref(value), 4)
        except (OSError, AttributeError):
            return False
        return bool(value.value)

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def each(hwnd, _):
        pid, cls = wintypes.DWORD(), ctypes.create_unicode_buffer(256)
        user32.GetWindowThreadProcessId(wintypes.HWND(hwnd), ctypes.byref(pid))
        user32.GetClassNameW(wintypes.HWND(hwnd), cls, 256)
        if (user32.IsWindowVisible(wintypes.HWND(hwnd)) and user32.GetWindowTextLengthW(wintypes.HWND(hwnd))
                and pid.value != os.getpid() and cls.value not in SHELL_WINDOWS
                and not user32.GetWindow(hwnd, 4)               # GW_OWNER: діалоги закриє їхня програма
                and not user32.GetWindowLongW(hwnd, -20) & 0x80  # WS_EX_TOOLWINDOW
                and not cloaked(hwnd)):
            found.append(hwnd)
        return True
    user32.EnumWindows(each, 0)
    for hwnd in found:
        user32.PostMessageW(hwnd, 0x0010, 0, 0)  # WM_CLOSE
    return len(found)


# ---------------------------------------------------------------- роботи учнів

COLLECT_CHUNK = 1024 * 1024
COLLECT_FILES = 5000
COLLECT_SKIP = {"desktop.ini", "thumbs.db"}


def _is_link(path):
    try:
        st = os.lstat(path)
    except OSError:
        return True
    return stat.S_ISLNK(st.st_mode) or getattr(st, "st_reparse_tag", 0) == 0xA0000003  # MOUNT_POINT


def list_works(root, today):
    """Файли з папки: [[відносний шлях, розмір, час зміни]…]. today — лише змінені сьогодні за годинником цього ПК."""
    root = Path(root)
    if not root.is_dir():
        raise ControlError("err_no_folder")
    now = time.localtime()
    since = time.mktime((now.tm_year, now.tm_mon, now.tm_mday, 0, 0, 0, 0, 0, -1)) if today else None
    files = []
    for folder, dirs, names in os.walk(str(root), onerror=lambda e: None):
        dirs[:] = [d for d in dirs if not _is_link(os.path.join(folder, d))]
        for name in names:
            low, full = name.lower(), os.path.join(folder, name)
            if low in COLLECT_SKIP or low.startswith("~$") or low.endswith((".lnk", ".url")) or _is_link(full):
                continue
            try:
                st = os.stat(full)
            except OSError:
                continue
            # час створення: щойно скопійований файл має стару дату зміни
            if since is not None and max(st.st_mtime, st.st_ctime) < since:
                continue
            files.append([os.path.relpath(full, str(root)).replace(os.sep, "/"), st.st_size, st.st_mtime])
            if len(files) > COLLECT_FILES:
                raise ControlError("err_many_files")
    return files


def _work_path(root, rel):
    """Файл учня. Шлях не може вийти за межі папки."""
    base = Path(root).resolve()
    path = (base / str(rel)).resolve()
    if base not in path.parents or not path.is_file():
        raise ControlError("err_read")
    return base, path


def read_work(root, rel, at):
    """Частина файлу."""
    path = _work_path(root, rel)[1]
    if at < 0:
        raise ControlError("err_command")
    try:
        with open(path, "rb") as f:
            f.seek(at)
            return f.read(COLLECT_CHUNK)
    except OSError:
        raise ControlError("err_read")


def to_trash(path):
    """Переносить файл у Кошик Windows. Відкритий у програмі файл лишається на місці."""
    if sys.platform != "win32":
        raise ControlError("err_command")
    import ctypes
    from ctypes import wintypes

    class Operation(ctypes.Structure):  # SHFILEOPSTRUCTW; у 32-бітній Windows поля йдуть без проміжків
        _pack_ = 1 if ctypes.sizeof(ctypes.c_void_p) == 4 else 8
        _fields_ = [("hwnd", wintypes.HWND), ("func", wintypes.UINT), ("source", ctypes.c_void_p),
                    ("target", ctypes.c_void_p), ("flags", ctypes.c_ushort), ("aborted", wintypes.BOOL),
                    ("names", ctypes.c_void_p), ("title", ctypes.c_void_p)]
    names = ctypes.create_unicode_buffer(str(path) + "\0")  # список шляхів закінчується двома нулями
    # FO_DELETE; ALLOWUNDO (Кошик), NOCONFIRMATION, SILENT, NOERRORUI
    op = Operation(None, 3, ctypes.cast(names, ctypes.c_void_p).value, None, 0x40 | 0x10 | 0x4 | 0x400)
    code = ctypes.WinDLL("shell32").SHFileOperationW(ctypes.byref(op))
    if code or op.aborted or os.path.exists(str(path)):
        raise ControlError("err_in_use")


def erase_work(root, rel, size, digest):
    """Прибирає зібраний файл у Кошик, але лише якщо в учителя точно така сама копія."""
    if not os.path.lexists(str(Path(root) / str(rel))):
        raise ControlError("err_gone")
    base, path = _work_path(root, rel)
    if _is_link(str(Path(root) / str(rel))):
        raise ControlError("err_read")
    have = hashlib.sha256()
    try:
        if path.stat().st_size != size:
            raise ControlError("err_changed")
        with open(path, "rb") as f:
            for part in iter(lambda: f.read(COLLECT_CHUNK), b""):
                have.update(part)
    except OSError:
        raise ControlError("err_read")
    if have.hexdigest() != digest:
        raise ControlError("err_changed")
    to_trash(path)
    for folder in path.parents:  # папка, яка спорожніла після збору, теж не потрібна
        if folder == base:
            break
        try:
            folder.rmdir()
        except OSError:
            break


class Agent:
    """Приймає команди вчителя.

    ui(kind, **d): "watch" on=…, "lock" on=…, look=…, "show" on=…, full=…, "say" text=…, "timer" seconds=…, "net" on=…, seconds=…, sites=…, "update".
    note — ключ тексту, який учитель побачить біля цього ПК (наприклад, чому не вдалося оновитися).
    """

    def __init__(self, teacher_public, ui, port=PORT, bind="", place=None, folder=None, version=""):
        self.public, self.ui, self.port, self.bind = teacher_public, ui, port, bind
        self.place = place     # місце з команди вчителя → папка на цьому ПК
        self.version, self.note, self.note_at = version, "", ""
        self.channels = set()
        self.net = internet.Limiter(folder, lambda on, seconds, sites: ui(
            "net", on=on, seconds=seconds, sites=sites)) if folder else None
        self.stop = threading.Event()
        self.guard = threading.Lock()
        self.sessions = 0
        self.locks = set()
        self.look = clean_look(None)
        self.last_shot = 0.0
        self.shows = {}        # з'єднання → чи на весь екран
        self.frame = self.frame_cursor = None
        self.frame_new = False
        self.shown = {"watch": False, "lock": False, "show": False}
        self.tcp = self.udp = None

    def start(self):
        self.tcp = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        if sys.platform != "win32":
            self.tcp.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            self.tcp.bind((self.bind, self.port))
        except OSError:
            self.tcp.close()
            raise
        self.tcp.listen(8)
        self.tcp.settimeout(0.5)
        threading.Thread(target=self._accept, daemon=True).start()
        threading.Thread(target=self._refresh_loop, daemon=True).start()
        try:
            self.udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            self.udp.bind((self.bind, self.port))
            self.udp.settimeout(0.5)
            threading.Thread(target=self._answer_find, daemon=True).start()
        except OSError:
            self.udp = None

    def close(self, why=""):
        """why — причина для вчителя (див. Goodbye), щоб він не подумав, що програму закрив учень."""
        self.stop.set()
        for channel in list(self.channels) if why else ():
            try:
                channel.sock.settimeout(1)
                channel.send({"bye": why})
            except OSError:
                pass
        if self.net:
            try:
                self.net.stop()
            except OSError:  # поверне наступний запуск програми
                pass
        for s in (self.tcp, self.udp):
            if s:
                try:
                    s.close()
                except OSError:
                    pass

    def _answer_find(self):
        reply = json.dumps({"name": socket.gethostname()}, ensure_ascii=False).encode()
        while not self.stop.is_set():
            try:
                data, addr = self.udp.recvfrom(256)
                if data == FIND_MSG:
                    self.udp.sendto(reply, addr)
            except socket.timeout:
                continue
            except OSError:
                if self.stop.wait(0.2):  # Windows повертає помилку, якщо відправник уже закрив порт
                    break

    def _accept(self):
        while not self.stop.is_set():
            try:
                conn, _addr = self.tcp.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            with self.guard:
                busy = self.sessions >= MAX_SESSIONS
                self.sessions += not busy
            if busy:
                conn.close()
            else:
                threading.Thread(target=self._session, args=(conn,), daemon=True).start()

    def _session(self, conn):
        sid, channel = object(), None
        try:
            with conn:
                conn.settimeout(5)
                channel = open_as_agent(conn, self.public)
                self.channels.add(channel)
                channel.send({"name": socket.gethostname(), "mac": own_mac(conn.getsockname()[0]),
                              "version": self.version})
                conn.settimeout(30)
                while not self.stop.is_set():
                    request, sent = channel.recv()
                    try:
                        reply, data = self._run(request, sid, sent)
                    except ControlError as e:
                        reply, data = {"error": str(e)}, b""
                    except OSError as e:
                        reply, data = {"error": errors.key(e), "details": errors.details(e)}, b""
                    except Exception as e:
                        reply, data = {"error": "err_command", "details": errors.details(e)}, b""
                    if self.note and request.get("cmd") in ("shot", "ping"):
                        reply.update(note=self.note, at=self.note_at)
                    channel.send(reply, data)
        except (OSError, ValueError, InvalidSignature, InvalidTag):
            pass
        finally:
            self.channels.discard(channel)
            with self.guard:
                self.sessions -= 1
            if sid in self.locks:
                threading.Timer(LOCK_GRACE, self._unlock, (sid,)).start()
            if sid in self.shows:
                threading.Timer(SHOW_GRACE, self._unshow, (sid,)).start()

    def _unlock(self, sid):
        self.locks.discard(sid)
        self._refresh()

    def _unshow(self, sid):
        self.shows.pop(sid, None)
        self._refresh()

    def _show(self, request, data):
        """Домальовує до екрана вчителя квадрати, що змінилися."""
        from PIL import Image
        w, h = (int(v) for v in request["size"])
        if not (0 < w <= 3840 and 0 < h <= 2400):
            raise ControlError("err_command")
        parts, at = [], 0
        for x, y, size in request.get("blocks", []):
            part = Image.open(io.BytesIO(data[at:at + size]), formats=("JPEG",))
            if part.width > BLOCK * 4 or part.height > BLOCK * 4:
                raise ControlError("err_command")
            parts.append((part.convert("RGB"), (int(x), int(y))))
            at += size
        cursor = request.get("cursor")
        with self.guard:
            if self.frame is None or self.frame.size != (w, h):
                self.frame = Image.new("RGB", (w, h))
            for part, place in parts:
                self.frame.paste(part, place)
            self.frame_cursor = [float(v) for v in cursor[:2]] if cursor else None
            self.frame_new = True

    def take_frame(self, first=False):
        """Найновіший екран учителя → (зображення, вказівник) або None, якщо нічого не змінилося."""
        with self.guard:
            if self.frame is None or not (self.frame_new or first):
                return None
            self.frame_new = False
            return self.frame.copy(), self.frame_cursor

    def _run(self, request, sid, sent=b""):
        cmd = request.get("cmd")
        if cmd == "shot":
            width = max(120, min(int(request.get("width", 400)), 3840))
            data = make_shot(width, max(30, min(int(request.get("quality", 60)), 90)))
            self.last_shot = time.monotonic()
            self._refresh()
            digest = hashlib.sha256(data).hexdigest()[:16]
            if digest == request.get("have"):
                return {"same": True}, b""
            return {"digest": digest}, data
        if cmd == "ping":
            return {}, b""
        if cmd == "apps":
            return {"apps": sorted(list_apps(), key=str.casefold)}, b""
        if cmd == "open":
            open_target(request.get("kind"), request.get("value"))
            return {}, b""
        if cmd == "lock":
            if request.get("on") and "look" in request:
                self.look = clean_look(request["look"])
            (self.locks.add if request.get("on") else self.locks.discard)(sid)
            self._refresh()
            return {}, b""
        if cmd == "show":
            if request.get("on"):
                self._show(request, sent)
                self.shows[sid] = bool(request.get("full"))
                self._refresh()
            else:
                self._unshow(sid)
            return {}, b""
        if cmd == "say":
            text = clean_message(request.get("text"))
            if text:
                self.ui("say", on=True, text=text)
            return {}, b""
        if cmd == "timer":
            seconds = max(0, min(int(request.get("seconds") or 0), MAX_TIMER))
            self.ui("timer", on=seconds > 0, seconds=seconds)
            return {}, b""
        if cmd == "net":
            return self._net(request), b""
        if cmd == "update":
            self.ui("update", on=True)
            return {}, b""
        if cmd == "power":
            power(request.get("action"))
            return {}, b""
        if cmd == "close":
            return {"n": close_apps()}, b""
        if cmd == "wake":  # учитель у Wi-Fi: пакет надсилає ПК, що підключений кабелем
            macs = clean_macs(request.get("macs"))
            threading.Thread(target=send_wake, args=(macs, own_ips()), daemon=True).start()
            return {}, b""
        if cmd in ("list", "read", "erase"):
            try:
                root = self.place(request.get("place"))
            except Exception:
                raise ControlError("err_no_folder")
            if cmd == "list":
                return {"files": list_works(root, bool(request.get("today")))}, b""
            if cmd == "erase":
                erase_work(root, request.get("path"), int(request.get("size", -1)), str(request.get("sha256")))
                return {}, b""
            return {}, read_work(root, request.get("path"), int(request.get("at", 0)))
        raise ControlError("err_command")

    def _net(self, request):
        """Обмеження інтернету: mode "off" — вимкнути, "sites" — лише дозволені сайти, "on" — повернути."""
        mode = request.get("mode")
        if not self.net or mode not in ("off", "sites", "on"):
            raise ControlError("err_command")
        if mode == "on":
            self.net.stop()
            return {}
        sites = internet.clean_sites(request.get("sites")) if mode == "sites" else []
        if mode == "sites" and not sites:
            raise ControlError("err_command")
        try:
            self.net.start(sites, int(request.get("seconds") or 0))
        except internet.Busy:
            raise ControlError("err_proxy")
        return {}

    def _refresh_loop(self):
        while not self.stop.wait(1):
            self._refresh()

    def _refresh(self):
        now = {"watch": bool(self.last_shot) and time.monotonic() - self.last_shot < WATCH_SECONDS,
               "lock": dict(self.look) if self.locks else False,
               "show": {"full": any(list(self.shows.values()))} if self.shows else False}
        with self.guard:
            changed = [k for k in now if now[k] != self.shown[k]]
            self.shown = now
        for k in changed:
            if k == "lock" and now[k]:
                self.ui(k, on=True, look=now[k])
            elif k == "show" and now[k]:
                self.ui(k, on=True, full=now[k]["full"])
            else:
                self.ui(k, on=bool(now[k]))


# ---------------------------------------------------------------- сторона вчителя

class Remote(threading.Thread):
    """Тримає з'єднання з одним ПК. ui(kind, host, **d): "state", "shot", "result"."""

    def __init__(self, host, key, ui, port=PORT):
        super().__init__(daemon=True)
        self.host, self.key, self.ui, self.port = host, key, ui, port
        self.view = None       # (ширина, пауза між знімками) або None, якщо дивитися не треба
        self.locked = False    # після повторного з'єднання блокування відновлюється
        self.look = None       # вигляд екрана блокування
        self.show = None       # (Presenter, чи на весь екран), поки цей ПК бачить екран учителя
        self.timer_end = 0.0   # коли закінчиться таймер (time.monotonic)
        self.net, self.net_end = None, 0.0  # обмеження інтернету ("off" або "sites", сайти) і його кінець
        self.note = ("", "")   # що ПК повідомив про себе і коли
        self.version = ""      # порожня — ПК не вміє попереджати про вимкнення
        self.lost = None       # (причина, час): чому зник зв'язок, що вже був
        self.off_until = 0.0   # учитель сам вимкнув або оновлює цей ПК
        self.online = False
        self.jobs = queue.Queue()
        self.stopped = threading.Event()
        self.wake = threading.Event()
        self.again = threading.Event()

    def set_view(self, view):
        if view != self.view:
            self.view = view
            self.wake.set()

    def do(self, cmd, **args):
        if cmd == "lock":
            self.locked = args["on"]
            if args.get("look"):
                self.look = args["look"]
        elif cmd == "timer":
            self.timer_end = time.monotonic() + args["seconds"]
        elif cmd == "power":
            self.off_until = time.monotonic() + 300
        elif cmd == "net":
            on = args["mode"] != "on"
            self.net = (args["mode"], args.get("sites", [])) if on else None
            self.net_end = time.monotonic() + args["seconds"] if on else 0.0
        self.jobs.put(dict(args, cmd=cmd))
        self.wake.set()

    def set_show(self, show):
        self.show = show
        self.wake.set()

    def take_over(self, old):
        """Нове з'єднання замість старого: блокування, показ, таймер і обмеження інтернету тривають."""
        self.net, self.net_end, self.lost, self.off_until = old.net, old.net_end, old.lost, old.off_until
        self.locked, self.look, self.show, self.timer_end = old.locked, old.look, old.show, old.timer_end

    def retry(self):
        """ПК щойно озвався — під'єднатися без паузи."""
        self.again.set()

    def close(self):
        self.stopped.set()
        self.wake.set()
        self.again.set()

    def run(self):
        while not self.stopped.is_set():
            error, details = "row_offline", ""
            try:
                with socket.create_connection((self.host, self.port), timeout=4) as sock:
                    sock.settimeout(10)
                    channel = open_as_teacher(sock, self.key)
                    try:
                        hello = channel.recv()[0]
                        name = hello.get("name", "")
                    except (OSError, InvalidTag):  # ПК розірвав зв'язок: у нього ключ іншого вчителя
                        error = "row_denied"
                        raise
                    self.online, self.note, self.lost = True, ("", ""), None
                    self.version = str(hello.get("version", ""))
                    error = "row_offline"
                    mac = clean_macs([hello.get("mac") or neighbour_mac(self.host)])
                    self.ui("state", self.host, online=True, name=str(name)[:60], **({"mac": mac[0]} if mac else {}))
                    self._serve(channel)
            except Goodbye as e:
                self.lost = ({"exit": "row_exit", "off": "row_off", "update": "row_update"}.get(str(e), "row_offline"),
                             time.strftime("%H:%M"))
            except (OSError, ValueError, InvalidTag) as e:
                if self.online and self.version:  # зв'язок був і зник без попередження
                    self.lost = ("row_off" if time.monotonic() < self.off_until else "row_lost", time.strftime("%H:%M"))
                if error != "row_denied" and not self.online:  # не вдалося навіть під'єднатися
                    error = {"why_refused": "row_refused", "why_timeout": "row_timeout",
                             "why_network": "row_network"}.get(errors.key(e), "row_offline")
                    details = errors.details(e)
            self.online = False
            if self.stopped.is_set():
                break
            at = ""
            if self.lost and error not in ("row_denied", "row_network"):
                if self.lost[0] == "row_lost" and error == "row_refused":  # ПК відповідає, а програми немає
                    self.lost = ("row_killed", self.lost[1])
                error, at = self.lost
            self.ui("state", self.host, online=False, error=error, details=details, at=at)
            while not self.jobs.empty():  # старі команди після повторного з'єднання не виконуються
                job = self.jobs.get_nowait()
                self.ui("result", self.host, job=job, error="row_offline")
            self.wake.clear()
            self.again.wait(4)
            self.again.clear()

    def _noted(self, reply):
        note = (str(reply.get("note", ""))[:60], str(reply.get("at", ""))[:10])
        if note != self.note:
            self.note = note
            self.ui("note", self.host, note=note[0], at=note[1])

    def _serve(self, channel):
        have, last, last_view = "", 0.0, None
        if self.locked:
            channel.send(dict({"cmd": "lock", "on": True}, **({"look": self.look} if self.look else {})))
            channel.recv()
        left = round(self.timer_end - time.monotonic())
        if left > 0 and self.jobs.empty():  # ПК перезавантажили: таймер триває
            channel.send({"cmd": "timer", "seconds": left})
            channel.recv()
        left = round(self.net_end - time.monotonic())
        if self.net and left > 0 and self.jobs.empty():  # перезавантаження не повертає інтернет раніше
            channel.send({"cmd": "net", "mode": self.net[0], "sites": self.net[1], "seconds": left})
            channel.recv()
        showing, seq, cursor = None, 0, None
        while not self.stopped.is_set():
            while not self.jobs.empty():
                job = self.jobs.get_nowait()
                channel.send(job)
                reply, _ = channel.recv()
                self.ui("result", self.host, job=job, error=reply.get("error"), reply=reply)
            show = self.show
            if show != showing:
                if showing and not show:
                    channel.send({"cmd": "show", "on": False})
                    channel.recv()
                showing, seq, cursor = show, 0, None
            if show:
                new, size, blocks, data, at = show[0].since(seq)
                if size and (blocks or at != cursor):
                    channel.send({"cmd": "show", "on": True, "full": show[1], "size": size, "blocks": blocks,
                                  "cursor": at}, data)
                    reply, _ = channel.recv()
                    seq, cursor = new, at
                    if reply.get("error"):
                        self.show = showing = None
                        self.ui("result", self.host, job={"cmd": "show"}, error=reply["error"], reply=reply)
            view = self.view
            if view != last_view:
                have, last, last_view = "", 0.0, view
            pause = view[1] if view else 5
            left = last + pause - time.monotonic()
            if left > 0:
                self.wake.wait(min(left, 0.1 if show else 0.25))
                self.wake.clear()
                if select.select([channel.sock], [], [], 0)[0]:  # ПК прощається або зник
                    channel.recv()
                continue
            if view:
                channel.send({"cmd": "shot", "width": view[0], "have": have, "quality": 75 if view[0] > 900 else 60})
                reply, data = channel.recv()
                self._noted(reply)
                if reply.get("error"):
                    have = ""
                    self.ui("shot", self.host, error=reply["error"], details=reply.get("details", ""))
                elif data:
                    have = reply.get("digest", "")
                    self.ui("shot", self.host, data=data)
            else:
                channel.send({"cmd": "ping"})
                self._noted(channel.recv()[0])
            last = time.monotonic()
