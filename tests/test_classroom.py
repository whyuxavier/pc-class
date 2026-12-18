"""Режим «Кабінет»: ключі, шифрування, команди, блокування. Працює на одному ПК."""
import io
import socket
import sys
import tempfile
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import classroom as c
from PIL import Image

PORT = 50917
c.LOCK_GRACE = 1
c.WATCH_SECONDS = 2
shade = [40]
c.grab_screen = lambda: Image.new("RGB", (1920, 1080), (shade[0], 90, 160))
opened, powered = [], []
c.open_target = lambda kind, value: opened.append((kind, value))
c.power = powered.append

folder = Path(tempfile.mkdtemp())
key = c.teacher_key(folder)
assert c.public_text(c.teacher_key(folder)) == c.public_text(key), "ключ зберігається"
assert c.load_public("сміття") is None and c.load_public(None) is None and c.load_public("AAAA") is None

seen, looks = [], []
agent = c.Agent(c.load_public(c.public_text(key)),
                lambda kind, on, look=None: (seen.append((kind, on)), look and looks.append(look)), PORT, "127.0.0.1")
agent.start()


def wait(check, seconds=8):
    end = time.time() + seconds
    while time.time() < end:
        if check():
            return
        time.sleep(0.02)
    raise AssertionError("не дочекались")


events = []
remote = c.Remote("127.0.0.1", key, lambda kind, host, **d: events.append((kind, d)), PORT)
of = lambda kind: [d for k, d in events if k == kind]
remote.start()
wait(lambda: of("state"))
assert of("state")[0] == {"online": True, "name": socket.gethostname()}
assert ("watch", True) not in seen, "без запиту екран не знімається"

remote.set_view((320, 0.1))
wait(lambda: of("shot"))
image = Image.open(io.BytesIO(of("shot")[0]["data"]))
assert image.size == (320, 180)
time.sleep(0.5)
assert len(of("shot")) == 1, "однаковий екран не надсилається вдруге"
shade[0] = 200
wait(lambda: len(of("shot")) == 2)
assert ("watch", True) in seen
remote.set_view((1920, 0.1))
wait(lambda: Image.open(io.BytesIO(of("shot")[-1]["data"])).size == (1920, 1080))

remote.do("open", kind="url", value="https://example.com")
remote.do("power", action="restart")
remote.do("нема", x=1)
remote.do("update")
wait(lambda: len(of("result")) == 4)
assert ("update", True) in seen
assert opened == [("url", "https://example.com")] and powered == ["restart"]
assert [d["error"] for d in of("result")] == [None, None, "err_command", None]

remote.set_view(None)
wait(lambda: seen[-1] == ("watch", False))
assert c.clean_look({"style": "x", "color": "red", "text": "a" * 200}) == \
    {"style": "monster", "color": c.LOOK_COLORS[0], "text": "a" * 80}
remote.do("lock", on=True, look={"style": "text", "text": "  Стоп,   руки  вгору ", "color": "#a83232"})
wait(lambda: seen[-1] == ("lock", True))
assert looks[-1] == {"style": "text", "text": "Стоп, руки вгору", "color": "#a83232"}
remote.do("lock", on=True, look={"style": "color", "color": "#1e6b4a"})  # учитель змінив вигляд
wait(lambda: looks[-1]["style"] == "color")
assert looks[-1]["color"] == "#1e6b4a"

# «Оновити»: нове з'єднання замість старого, блокування й вигляд зберігаються
again = c.Remote("127.0.0.1", key, lambda kind, host, **d: None, PORT)
again.locked, again.look = True, {"style": "text", "text": "Знову", "color": "#111111"}
again.start()
wait(lambda: looks[-1]["text"] == "Знову")
remote.close()
time.sleep(2.5)  # LOCK_GRACE = 1: старе з'єднання зникло, а екран лишився заблокованим
assert seen[-1] == ("lock", True)
remote = again
remote.close()  # вчитель зник: екран не лишається заблокованим
wait(lambda: seen[-1] == ("lock", False), 15)

# чужий ключ
other = []
stranger = c.Remote("127.0.0.1", c.Ed25519PrivateKey.generate(), lambda k, h, **d: other.append((k, d)), PORT)
stranger.start()
wait(lambda: other)
assert other[0] == ("state", {"online": False, "error": "row_denied"})
stranger.close()

# чужий ПК пересилає сюди справжнє з'єднання вчителя: адреса в підписі не збігається
relay = socket.create_server(("127.0.0.2", PORT + 1))


def forward():
    a, _ = relay.accept()
    b = socket.create_connection(("127.0.0.1", PORT))
    for x, y in ((a, b), (b, a)):
        def pump(x=x, y=y):
            try:
                while data := x.recv(4096):
                    y.sendall(data)
            except OSError:
                pass
            for end in (x, y):
                try:
                    end.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass
        threading.Thread(target=pump, daemon=True).start()


threading.Thread(target=forward, daemon=True).start()
fooled = []
victim = c.Remote("127.0.0.2", key, lambda k, h, **d: fooled.append((k, d)), PORT + 1)
victim.start()
wait(lambda: fooled)
assert fooled[0][1]["online"] is False
victim.close()

# сміття замість рукостискання не заважає працювати
for junk in (b"", b"GET / HTTP/1.1\r\n\r\n", c.MAGIC + b"\0" * 96):
    with socket.create_connection(("127.0.0.1", PORT)) as s:
        s.sendall(junk)
wait(lambda: agent.sessions == 0)
agent.close()

# справжні перевірки open_target (без запуску)
import importlib
importlib.reload(c)
for bad in ("file:///C:/Windows", "javascript:alert(1)", "https://a b", "", "ftp://x"):
    try:
        c.open_target("url", bad)
        raise AssertionError(bad)
    except c.ControlError:
        pass
print("OK")
