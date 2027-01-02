"""Сторож: справжню програму закривають примусово, вона повертається. Запускається під Linux (у Windows — check_kit.py)."""
import json
import os
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(root))
home = tempfile.mkdtemp()
os.environ.update(HOME=home, PCCLASS_WATCH="1")
import classroom
import pc_class as app

folder = app.settings_path().parent
key = classroom.teacher_key(Path(home) / "teacher")
app.save_settings({"lang": "uk", "theme": "light", "teacher_pub": classroom.public_text(key), "control": True})
mark = folder / "running.json"
pid = lambda: json.loads(mark.read_text())["pid"] if mark.exists() else 0


def wait(check, seconds=25):
    end = time.time() + seconds
    while time.time() < end:
        if check():
            return
        time.sleep(0.1)
    raise AssertionError("не дочекались")


def watchers():
    out = subprocess.run(["ps", "-eo", "pid,stat,args"], capture_output=True, text=True).stdout.splitlines()
    return [int(x.split()[0]) for x in out if "--watch" in x and str(root) in x and " Z" not in x and "xvfb" not in x]


main = subprocess.Popen([sys.executable, str(root / "pc_class.py")])
events = []
remote = classroom.Remote("127.0.0.1", key, lambda kind, host, **d: events.append((kind, d)))
remote.start()
try:
    wait(lambda: remote.online and len(watchers()) == 1)
    # закрили лише сторожа: з'являється новий
    old = watchers()
    os.kill(old[0], signal.SIGKILL)
    wait(lambda: watchers() and watchers() != old)
    first = pid()
    assert first == main.pid
    os.kill(first, signal.SIGKILL)
    wait(lambda: [d for k, d in events if k == "state" and d.get("error") in ("row_lost", "row_killed")])
    wait(lambda: [d for k, d in events if k == "note" and d["note"] == "note_closed"])
    wait(lambda: pid() not in (0, first) and len(watchers()) == 1)
    print([d for k, d in events if k != "shot"])
finally:
    remote.close()
    main.poll()
    second = pid()
    mark.unlink(missing_ok=True)  # як під час звичайного виходу
    for p in [second, *watchers()]:
        if p:
            os.kill(p, signal.SIGKILL)
time.sleep(4)
assert not watchers() and not mark.exists(), "без позначки програма не повертається"
print("OK")
