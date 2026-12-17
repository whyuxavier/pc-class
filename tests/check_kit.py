"""Перевіряє ПК після install.bat: налаштування, автозапуск, брандмауер і прийом файлів."""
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
import monster
import pc_transfer as app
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

src = Path("lesson.txt")
src.write_text("hello", encoding="utf-8")
items = [{"rel": "Lesson/lesson.txt", "path": str(src), "size": 5, "mtime": time.time(), "std": None}]


def send(code):
    states = []
    app.deliver(["127.0.0.1"], code, items, 5, {"kind": "path", "path": r"C:\Lesson"},
                lambda host, state, **kw: states.append((state, kw)), threading.Event())
    return states[-1]


for _ in range(30):
    result = send("2468")
    if result[0] == "ok":
        break
    time.sleep(1)
print(result)
assert result[0] == "ok" and Path(r"C:\Lesson\Lesson\lesson.txt").read_text() == "hello"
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
links = [p.name for p in Path(os.environ["APPDATA"], "Microsoft/Windows/Start Menu/Programs").glob("PC Class*")]
assert links, "немає ярлика"
print("OK")
