"""Перевіряє ПК після install.bat: налаштування, автозапуск, брандмауер і прийом файлів."""
import ctypes
import io
import os
import subprocess
import sys
import threading
import time
import winreg
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import classroom
import internet
import monster
import pc_class as app
from PIL import Image

template = app.settings_path().with_name("template.json")
for _ in range(60):  # перший запуск .exe може тривати довго
    if app.load_settings().get("group_code") and not template.exists():
        break
    time.sleep(1)
settings = app.load_settings()
print(settings)
assert settings["group_code"] == "2468" and settings["locked"] and settings["autostart"]
assert settings["recv_dest"] == r"C:\Lesson in"
assert not template.exists()

with winreg.OpenKey(winreg.HKEY_CURRENT_USER, app.RUN_KEY) as key:
    command = winreg.QueryValueEx(key, app.RUN_NAME)[0]
print(command)
assert command.endswith("--receive")

rule = subprocess.run(["netsh", "advfirewall", "firewall", "show", "rule",
                       f"name=PcTransfer {os.environ['USERNAME']}", "verbose"], capture_output=True, text=True)
print(rule.stdout)
assert command.split('"')[1].lower() in rule.stdout.lower()

blocked = subprocess.run(["netsh", "advfirewall", "firewall", "show", "rule", "name=pc-transfer.exe"],
                         capture_output=True, text=True)
assert blocked.returncode, "лишилося правило, яке блокує програму"

src = Path("lesson.txt")
src.write_text("hello", encoding="utf-8")
items = [{"rel": "Lesson/lesson.txt", "path": str(src), "size": 5, "mtime": time.time(), "std": None}]


def send(code, path=r"C:\Lesson in"):
    """PIN — лише в папку прийому; None — учитель зі своїм ключем, у будь-яку папку."""
    states = []
    app.deliver_class(["127.0.0.1"], None if code else classroom.teacher_key("teacher"), code, items, 5,
                      {"kind": "path", "path": path},
                      lambda host, state, **kw: states.append((state, kw)), threading.Event())
    return states[-1]


for _ in range(30):
    result = send("2468")
    if result[0] == "ok":
        break
    time.sleep(1)
print(result)
assert result[0] == "ok" and Path(r"C:\Lesson in\Lesson\lesson.txt").read_text() == "hello"
startup = os.path.join(os.environ["APPDATA"], r"Microsoft\Windows\Start Menu\Programs\Startup")
assert send("2468", startup)[0] == "error" and not Path(startup, "Lesson").exists()
assert send("", r"C:\Lesson")[0] == "ok" and Path(r"C:\Lesson\Lesson\lesson.txt").read_text() == "hello"
assert send("1234")[0] == "error"

# керування: справжня встановлена програма, справжній екран
events = []
remote = classroom.Remote("127.0.0.1", classroom.teacher_key("teacher"), lambda kind, host, **d: events.append((kind, d)))
remote.start()


def wait(kind, check=lambda d: True, seconds=30):
    end = time.time() + seconds
    while time.time() < end:
        for k, d in events:
            if k == kind and check(d):
                events.clear()
                return d
        time.sleep(0.1)
    raise AssertionError(f"{kind}: {events}")


print(wait("state", lambda d: d["online"]))
remote.set_view((1280, 0.5))
shot = Image.open(io.BytesIO(wait("shot", lambda d: "data" in d)["data"]))
shot.save("screen.png")
print("screen", shot.size)
time.sleep(1.5)
events.clear()

remote.do("apps")
apps = wait("result")["reply"]["apps"]
print(len(apps), apps[:8])
assert apps
remote.do("open", kind="app", value="notepad")
assert wait("result")["error"] is None
time.sleep(3)
assert "notepad" in subprocess.run(["tasklist"], capture_output=True, text=True).stdout.lower()


def keep_only_notepad():
    """Ховає решту вікон: серед них консоль самого GitHub Actions, її закривати не можна."""
    user = ctypes.windll.user32

    @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    def look(hwnd, _):
        title, cls = ctypes.create_unicode_buffer(99), ctypes.create_unicode_buffer(99)
        user.GetWindowTextW(ctypes.c_void_p(hwnd), title, 99)
        user.GetClassNameW(ctypes.c_void_p(hwnd), cls, 99)
        if user.IsWindowVisible(ctypes.c_void_p(hwnd)) and cls.value not in classroom.SHELL_WINDOWS:
            print("window", cls.value, title.value)
            if cls.value != "Notepad":
                user.ShowWindow(ctypes.c_void_p(hwnd), 0)
        return True
    user.EnumWindows(look, None)


keep_only_notepad()
remote.do("close")
print("closed", wait("result")["reply"])
time.sleep(3)
assert "notepad" not in subprocess.run(["tasklist"], capture_output=True, text=True).stdout.lower()
remote.do("wake", macs=["aa-bb-cc-dd-ee-ff"])
assert wait("result")["error"] is None
works = Path("works")
result = app.collect_works("127.0.0.1", classroom.teacher_key("teacher"), {"kind": "path", "path": r"C:\Lesson"},
                           True, works, lambda n: None, threading.Event())
print("collected", result, list(works.rglob("*")))
assert result == (1, 0, 0) and next(works.rglob("lesson*.txt")).read_text() == "hello"
again = app.collect_works("127.0.0.1", classroom.teacher_key("teacher"), {"kind": "path", "path": r"C:\Lesson"},
                          True, works / "again", lambda n: None, threading.Event(), erase=True)
print("erased", again)
assert again == (1, 0, 0) and not list(Path(r"C:\Lesson").rglob("lesson*.txt"))

# інтернет: справжні налаштування проксі Windows змінюються й повертаються
before = internet.read_state()
remote.do("net", mode="sites", sites=["github.com"], seconds=120)
assert wait("result")["error"] is None
state = internet.read_state()
print("proxy", before, state)
assert state["server"].startswith("127.0.0.1:") and state["flags"] & internet.FLAG_PROXY


def page(url):
    return subprocess.run(["curl.exe", "-s", "-o", "NUL", "-w", "%{http_code} %{http_connect}", "-x", state["server"], url],
                          capture_output=True, text=True).stdout.split()


assert page("https://github.com")[1] == "200" and page("https://example.com")[1] == "403"
remote.do("net", mode="on")
assert wait("result")["error"] is None
after = internet.read_state()
assert after["server"] == before["server"] and after["flags"] & 3 == before["flags"] & 3, after
remote.do("open", kind="app", value="no-such-program-42")
assert wait("result")["error"] == "err_open"

remote.set_view((640, 0.5))
wait("shot", lambda d: "data" in d)
remote.do("lock", on=True)
wait("result")


def is_lock(d):
    if "data" not in d:
        return False
    image = Image.open(io.BytesIO(d["data"])).convert("RGB")
    image.save("locked.png")
    corners = [image.getpixel(p) for p in ((5, 5), (image.width - 6, 5), (5, image.height - 6))]
    return any(all(abs(v - int(bg[i:i + 2], 16)) < 8 for c in corners for v, i in zip(c, (1, 3, 5)))
               for *_, bg in monster.COLORS)


wait("shot", is_lock)
remote.do("lock", on=False)
wait("shot", lambda d: "data" in d and not is_lock(d))
print("lock ok")
remote.close()
found = app.discover(1.5, classroom.FIND_MSG, classroom.PORT)
print("found", found)


# робота у фоні: вікно сховане, другий запуск його показує, хрестик ховає знову
def window():
    """→ (вікно, чи видиме) програми PC Class."""
    user, result = ctypes.windll.user32, []

    @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    def look(hwnd, _):
        title, cls = ctypes.create_unicode_buffer(99), ctypes.create_unicode_buffer(99)
        user.GetWindowTextW(ctypes.c_void_p(hwnd), title, 99)
        user.GetClassNameW(ctypes.c_void_p(hwnd), cls, 99)
        if title.value == "PC Class" and cls.value == "TkTopLevel":
            result.append((hwnd, bool(user.IsWindowVisible(ctypes.c_void_p(hwnd)))))
        return True
    user.EnumWindows(look, None)
    return result


def expect(visible):
    for _ in range(40):
        state = window()
        if len(state) == 1 and state[0][1] == visible:
            return state[0][0]
        time.sleep(0.5)
    raise AssertionError((visible, window()))


exe = command.split('"')[1]
expect(False)
subprocess.run([exe], timeout=60)  # другий запуск одразу завершується
hwnd = expect(True)
print("shown")
ctypes.windll.user32.PostMessageW(ctypes.c_void_p(hwnd), 0x0010, 0, 0)  # хрестик
expect(False)
assert send("2468")[0] == "ok", "у фоні файли приймаються"
print("tray ok")


# програму закрили через Диспетчер завдань: вона повертається, а вчитель бачить, що сталося
def owner():
    pid = ctypes.c_ulong()
    ctypes.windll.user32.GetWindowThreadProcessId(ctypes.c_void_p(expect(False)), ctypes.byref(pid))
    return pid.value


events.clear()
remote = classroom.Remote("127.0.0.1", classroom.teacher_key("teacher"), lambda kind, host, **d: events.append((kind, d)))
remote.start()
wait("state", lambda d: d["online"])
time.sleep(5)  # сторож розпаковується
first = owner()
subprocess.run(["taskkill", "/F", "/PID", str(first)], check=True)
print("killed", wait("state", lambda d: d.get("error") in ("row_lost", "row_killed"), 10))
print("back", wait("note", lambda d: d["note"] == "note_closed", 60))
assert owner() != first
remote.close()


# програма потрібної збірки: 32-бітна для старих Windows або звичайна
data = Path(exe).read_bytes()[:4096]
machine = int.from_bytes(data[int.from_bytes(data[60:64], "little") + 4:][:2], "little")
assert machine == (0x14C if "legacy" in sys.argv else 0x8664), hex(machine)

# підготовка до ввімкнення через мережу
with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\Session Manager\Power") as key:
    assert winreg.QueryValueEx(key, "HiberbootEnabled")[0] == 0
ip = app.local_ip()
mac = classroom.own_mac(ip)
print("mac", ip, mac)
assert classroom.clean_macs([mac]) == [mac]

# встановлення поверх програми, яка працює у фоні
setup = Path("kit/PC-Class-Setup.exe").resolve()
legacy = ["/LEGACY=1"] if "legacy" in sys.argv else []
assert subprocess.run([str(setup), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/SP-", *legacy], timeout=180).returncode == 0
for _ in range(60):
    try:
        if send("2468")[0] == "ok":
            break
    except OSError:
        pass
    time.sleep(1)
else:
    raise AssertionError("після оновлення програма не запустилася")
# файл програми не можна замінити (його тримає «антивірус»): код 7 або 8, попередня версія на місці
kernel = ctypes.windll.kernel32
kernel.CreateFileW.restype = ctypes.c_void_p
held = kernel.CreateFileW(exe, 0x80000000, 1, None, 3, 0, None)  # читання без дозволу видаляти й перейменовувати
code = subprocess.run([str(setup), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/SP-", *legacy], timeout=300).returncode
kernel.CloseHandle(ctypes.c_void_p(held))
print("held", code)
assert code in (7, 8) and Path(exe).exists()

links = [p.name for p in Path(os.environ["APPDATA"], "Microsoft/Windows/Start Menu/Programs").glob("PC Class*")]
assert links, "немає ярлика"
print("OK")
