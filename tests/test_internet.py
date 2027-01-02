"""Обмеження інтернету: дозволені сайти, проксі, час, збій і повернення налаштувань."""
import http.server
import os
import socket
import sys
import tempfile
import threading
import time
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import classroom
import internet

assert internet.clean_site(" https://www.Naurok.com.ua/test/1?x=2 ") == "naurok.com.ua"
assert internet.clean_site("kahoot.it:443/") == "kahoot.it" and internet.clean_site("приклад.укр") == "xn--80aikifvh.xn--j1amh"
assert not any(internet.clean_site(x) for x in ("", "naurok", "a b.com", "http://", "..", "*"))
assert internet.clean_sites(["a.com", "https://a.com/x", 5, None, "b.ua"]) == ["a.com", "b.ua"]
sites = internet.with_needs(["naurok.com.ua"])
for host, ok in (("naurok.com.ua", 1), ("cdn.naurok.com.ua", 1), ("NAUROK.com.ua.", 1), ("notnaurok.com.ua", 0),
                 ("naurok.com.ua.evil.com", 0), ("chatgpt.com", 0), ("fonts.gstatic.com", 1)):
    assert internet.allowed(host, sites) == bool(ok), host
assert internet.with_needs([]) == () and not internet.allowed("fonts.gstatic.com", ())

real_read, real_write = internet.read_state, internet.write_state
if sys.platform == "win32":
    start_state = real_read()
    print(start_state)
else:
    start_state = {"flags": 9, "server": "", "bypass": "", "pac": ""}
    box = [dict(start_state)]
    internet.read_state = lambda: dict(box[0])
    internet.write_state = lambda state: box.__setitem__(0, dict(state))
same = lambda a, b: a["server"] == b["server"] and a["pac"] == b["pac"] and a["flags"] & 7 == b["flags"] & 7


class Site(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def do_GET(self):
        got.append((self.path, self.headers["Host"], self.headers.get("Proxy-Connection")))
        self.send_response(200)
        self.send_header("Content-Length", "5")
        self.end_headers()
        self.wfile.write(b"hello")

    def log_message(self, *a):
        pass


got = []
server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Site)
threading.Thread(target=server.serve_forever, daemon=True).start()
web = server.server_port
real_connect = socket.create_connection
socket.create_connection = lambda address, *a, **kw: real_connect(
    ("127.0.0.1", web) if address[0].endswith(".test") else address, *a, **kw)


def ask(port, data):
    with real_connect(("127.0.0.1", port), timeout=5) as s:
        s.sendall(data)
        out = b""
        while part := s.recv(4096):
            out += part
        return out


def wait(check, seconds=8):
    end = time.time() + seconds
    while time.time() < end:
        if check():
            return
        time.sleep(0.02)
    raise AssertionError("не дочекались")


folder, said = Path(tempfile.mkdtemp()), []
limiter = internet.Limiter(folder, lambda on, seconds, sites: said.append((on, seconds, sites)))
try:
    limiter.start(["good.test"], 60)
    state, port = internet.read_state(), limiter.proxy.port
    assert state["server"] == f"127.0.0.1:{port}" and "192.168.*" in state["bypass"] and limiter.active
    page = ask(port, b"GET http://good.test/a?b HTTP/1.1\r\nHost: good.test\r\nProxy-Connection: keep-alive\r\n\r\n")
    assert page.endswith(b"hello") and got == [("/a?b", "good.test", None)], (page, got)
    blocked = ask(port, b"GET http://bad.test/ HTTP/1.1\r\nHost: good.test\r\n\r\n")
    assert blocked.startswith(b"HTTP/1.1 403") and "Учитель обмежив" in blocked.decode() and len(got) == 1
    assert ask(port, b"CONNECT bad.test:443 HTTP/1.1\r\n\r\n").startswith(b"HTTP/1.1 403")
    assert ask(port, "сміття\r\n\r\n".encode()) == b""
    tunnel = real_connect(("127.0.0.1", port), timeout=5)
    tunnel.sendall(b"CONNECT sub.good.test:443 HTTP/1.1\r\n\r\n")
    assert b"200" in tunnel.recv(200)
    tunnel.sendall(b"GET /t HTTP/1.1\r\nHost: x\r\n\r\n")
    wait(lambda: len(got) == 2)

    # друге запущене вікно програми не знімає чинне обмеження
    assert not internet.restore_if_dead(folder) and limiter.active
    # учень вимкнув проксі в параметрах Windows
    internet.CHECK_EVERY = 0.3
    time.sleep(0.5)
    internet.write_state(start_state)
    wait(lambda: internet.read_state()["server"] == f"127.0.0.1:{port}", 6)
    # учитель вимкнув інтернет повністю: відкриті з'єднання теж рвуться
    limiter.start([], 60)
    tunnel.settimeout(5)
    while tunnel.recv(4096):
        pass
    assert ask(port, b"GET http://good.test/ HTTP/1.1\r\n\r\n").startswith(b"HTTP/1.1 403")
    # час вийшов
    limiter.start([], 1)
    wait(lambda: not limiter.active)
    assert same(internet.read_state(), start_state) and said[-1] == (False, 0, [])
    assert not list(folder.iterdir())

    # програма зникла посеред уроку: наступний запуск повертає інтернет
    limiter.start(["good.test"], 60)
    limiter.turn += 1  # потік, що стежить, зупинився разом із програмою
    limiter.proxy.close()
    wait(lambda: internet.restore_if_dead(folder))
    assert same(internet.read_state(), start_state)

    # чужий проксі не чіпаємо
    internet.write_state({"flags": 3, "server": "10.0.0.1:8080", "bypass": "", "pac": ""})
    try:
        internet.Limiter(folder, print).start([], 5)
        raise AssertionError("проксі школи")
    except internet.Busy:
        pass
    assert internet.read_state()["server"] == "10.0.0.1:8080"
finally:
    internet.write_state(start_state)

# команда вчителя від початку до кінця; після розриву зв'язку обмеження триває
key, events, seen = classroom.teacher_key(folder), [], []
agent = classroom.Agent(classroom.load_public(classroom.public_text(key)), lambda kind, **d: seen.append((kind, d)), 50931,
                        "127.0.0.1", folder=folder / "pc", version="9")
agent.start()
remote = classroom.Remote("127.0.0.1", key, lambda kind, host, **d: events.append((kind, d)), 50931)
remote.start()
try:
    wait(lambda: remote.online)
    remote.do("net", mode="sites", sites=["https://good.test/x"], seconds=120)
    wait(lambda: agent.net.active)
    assert seen[-1] == ("net", {"on": True, "seconds": 120, "sites": ["good.test"]})
    again = classroom.Remote("127.0.0.1", key, lambda *a, **d: None, 50931)
    again.take_over(remote)
    remote.close()
    agent.net.stop()  # ПК перезавантажили
    again.start()
    wait(lambda: agent.net.active)
    assert 110 <= seen[-1][1]["seconds"] <= 120
    again.do("net", mode="on")
    wait(lambda: not agent.net.active)
    agent.note = "why_disk"
    notes = []
    again.ui = lambda kind, host, **d: kind == "note" and notes.append(d["note"])
    again.set_view(None)
    wait(lambda: notes == ["why_disk"], 12)
    again.close()
finally:
    agent.close()
    assert same(internet.read_state(), start_state)
print("OK")
