"""Перевіряє ПК після install.bat: налаштування, автозапуск, брандмауер і прийом файлів."""
import os
import subprocess
import sys
import threading
import time
import winreg
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import pc_transfer as app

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
print("OK")
