"""Пояснення помилок: кожен код Windows має зрозумілий текст обома мовами, без шифрів на екрані."""
import errno
import os
import re
import socket
import sys
import tempfile
import threading
import urllib.error
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
os.environ["APPDATA"] = os.environ["HOME"] = tempfile.mkdtemp()
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import classroom
import errors
import pc_class as app

# усі ключі, які може повернути програма, мають переклад
source = "".join((Path(app.__file__).with_name(n)).read_text(encoding="utf-8")
                 for n in ("errors.py", "classroom.py", "pc_class.py"))
keys = set(re.findall(r'"((?:why|row|err|upd|net|warn|bat|collect|clean)_[a-z_0-9]+)"', source))
keys -= {"net_job", "err_"}
missing = sorted(k for k in keys if k not in app.STRINGS and not k.endswith("_"))
assert not missing, missing
why = sorted(k for k in app.STRINGS if k.startswith("why_"))
for k in why:
    for text in app.STRINGS[k]:
        assert len(app.brief(text)) <= 60 and app.brief(text) != text.rstrip("."), (k, "що сталося + що зробити")
        assert not re.search(r"\d{3}|WinError|Errno|Error", text), text


def win(code, posix=errno.EACCES):
    e = PermissionError(posix, "Access is denied")
    if sys.platform != "win32":
        e.winerror = code
        return e
    return OSError(posix, "x", None, code)


for code, key in ((5, "why_access"), (32, "why_in_use"), (112, "why_disk"), (225, "why_antivirus"), (4551, "why_policy"),
                  (10048, "why_port"), (10054, "why_lost"), (10060, "why_timeout"), (10061, "why_refused")):
    assert errors.key(win(code)) == key, (code, errors.key(win(code)))
assert errors.key(socket.timeout()) == "why_timeout" and errors.key(ConnectionError("closed")) == "why_lost"
assert errors.key(RuntimeError("?")) == "why_unknown"
assert errors.key(urllib.error.URLError(socket.gaierror(11001, "x"))) == "why_internet"
assert errors.key(urllib.error.HTTPError("u", 403, "x", {}, None)) == "why_github_busy"
assert errors.key(urllib.error.HTTPError("u", 502, "x", {}, None)) == "why_github"
assert errors.download_key(ConnectionResetError()) == "why_internet"
assert errors.download_key(OSError(errno.ENOSPC, "x")) == "why_disk"
text, more = app.problem(win(32))
assert "Errno" not in text and "WinError" not in text and "PermissionError" in more
assert app.problem(classroom.ControlError("err_no_folder")) == (app.t("err_no_folder"), "")

# справжня відмова: на іншому ПК програму не запущено
free = socket.socket()
free.bind(("127.0.0.1", 0))
port = free.getsockname()[1]
free.close()
states = []
app.deliver([f"127.0.0.1:{port}"], ("P", "1234"), [], 0, None, lambda h, s, **kw: states.append((s, kw)), threading.Event())
assert states[0][0] == "error" and states[0][1]["msg"] == app.t("err_connect") and states[0][1]["details"]
seen = []
remote = classroom.Remote("127.0.0.1", classroom.teacher_key(tempfile.mkdtemp()), lambda k, h, **d: seen.append(d), port)
remote.start()
while not seen:
    pass
remote.close()
assert seen[0]["error"] == "row_refused", seen

# недокачаний інсталятор не запускається
import http.server


class Half(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Length", "1000")
        self.end_headers()
        self.wfile.write(b"x" * 10)

    def log_message(self, *a):
        pass


server = http.server.HTTPServer(("127.0.0.1", 0), Half)
threading.Thread(target=server.serve_forever, daemon=True).start()
os.environ["no_proxy"] = "127.0.0.1"
try:
    app.download_file(f"http://127.0.0.1:{server.server_port}/", Path(tempfile.mkdtemp()) / "a.exe", lambda pct: None)
    raise AssertionError("файл неповний")
except Exception as e:
    assert errors.download_key(e) == "why_internet", repr(e)

# вимкнення ПК посеред запису не псує налаштування
app.save_settings({"group_code": "2468"})
real, app.os.replace = app.os.replace, lambda a, b: (_ for _ in ()).throw(OSError(errno.ENOSPC, "x"))
app.save_settings({"group_code": "0000"})
app.os.replace = real
assert app.load_settings()["group_code"] == "2468" and errors.key(app.unsaved.pop()) == "why_disk"

# файли шаблону
folder = Path(tempfile.mkdtemp())
app.write_kit(folder, app.make_template("1234", {}, True, True))
bat, script = (folder / "install.bat").read_bytes(), (folder / "help.ps1").read_bytes()
bat.decode("ascii")
assert script.startswith(b"\xef\xbb\xbf") and b"title = '" in script
for name in re.findall(rb'set "NOTE=(\w+)"|:explain (\w+) 0', bat):
    assert (name[0] or name[1]) + b" = '" in script, name
print("OK")
