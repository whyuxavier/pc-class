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
c.close_apps = lambda: 3

folder = Path(tempfile.mkdtemp())
works = folder / "works"
key = c.teacher_key(folder)
assert c.public_text(c.teacher_key(folder)) == c.public_text(key), "ключ зберігається"
assert c.load_public("сміття") is None and c.load_public(None) is None and c.load_public("AAAA") is None

seen, looks, extra = [], [], []
agent = c.Agent(c.load_public(c.public_text(key)),
                lambda kind, on, look=None, **d: (seen.append((kind, on)), look and looks.append(look),
                                                  d and extra.append((kind, d))), PORT, "127.0.0.1", place=lambda place: works if place == {"kind": "std", "key": "Desktop"} else 1 / 0)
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

# закрити програми й увімкнути інші ПК
before = len(of("result"))
woken = []
real_wake, c.send_wake = c.send_wake, lambda macs, ips: woken.append(macs)
remote.do("close")
remote.do("wake", macs=["AA-BB-CC-DD-EE-FF", "сміття", "ff-ff-ff-ff-ff-ff", 5])
wait(lambda: len(of("result")) == before + 2 and woken)
assert of("result")[-2]["reply"] == {"n": 3} and woken == [["aa-bb-cc-dd-ee-ff"]]
c.send_wake = real_wake
events[:] = [e for e in events if e[0] != "result"] + [e for e in events if e[0] == "result"][:before]
ear = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
ear.bind(("", 0))
ear.settimeout(5)
real_send = c.magic_packet("aa-bb-cc-dd-ee-ff")
assert len(real_send) == 102 and real_send[:6] == b"\xff" * 6 and real_send[-6:] == bytes.fromhex("aabbccddeeff")
if sys.platform != "win32":
    c.send_wake(["aa-bb-cc-dd-ee-ff"], ["127.0.0.1"], port=ear.getsockname()[1])
    assert ear.recv(200) == real_send
ear.close()

# адреса карти у виводі ipconfig: дві карти, українська Windows, інша адреса з тим самим початком
text = """
Wireless LAN adapter Wi-Fi:

   Physical Address. . . . . . . . . : 11-22-33-44-55-66
   IPv4 Address. . . . . . . . . . . : 192.168.1.25(Preferred)
   DHCPv6 Client DUID. . . . . . . . : 00-01-00-01-2C-11-22-33-44-55-66-77-88-99

Адаптер Ethernet Ethernet:

   Фізична адреса. . . . . . . . . . : D8-BB-C1-00-11-22
   IPv4-адреса . . . . . . . . . . . : 192.168.1.2(основна)
"""
assert c.mac_in_ipconfig(text, "192.168.1.2") == "d8-bb-c1-00-11-22"
assert c.mac_in_ipconfig(text, "192.168.1.25") == "11-22-33-44-55-66"
assert c.mac_in_ipconfig(text, "192.168.1.9") == ""

# роботи учнів
import os
import pc_class as app
desktop = {"kind": "std", "key": "Desktop"}
pull = lambda place, today, out: app.collect_works("127.0.0.1", key, place, today, out, sizes_got.append,
                                                   threading.Event(), PORT)
sizes_got = []


def fails(error, *args):
    try:
        pull(*args)
        raise AssertionError(error)
    except c.ControlError as e:
        assert str(e) == error, e


fails("err_no_folder", desktop, True, folder / "out")
fails("err_no_folder", {"kind": "path", "path": "C:/"}, True, folder / "out")
(works / "Проєкт").mkdir(parents=True)
big = os.urandom(2 * c.COLLECT_CHUNK + 17)
(works / "Проєкт" / "гра.sb3").write_bytes(big)
(works / "рівно.bin").write_bytes(big[:c.COLLECT_CHUNK])
(works / "порожній.txt").write_bytes(b"")
for skip in ("Chrome.lnk", "desktop.ini", "~$текст.docx"):
    (works / skip).write_bytes(b"x")
old = works / "старий.txt"
old.write_bytes(b"old")
os.utime(old, (1, 1))
assert pull(desktop, False, folder / "all") == (4, 0, 0)
assert (folder / "all" / "Проєкт" / "гра.sb3").read_bytes() == big and sum(sizes_got) == len(big) + c.COLLECT_CHUNK + 3
assert (folder / "all" / "рівно.bin").stat().st_size == c.COLLECT_CHUNK
assert not list((folder / "all").rglob("*.part")) and not (folder / "all" / "Chrome.lnk").exists()
listed = c.list_works(works, True)
assert {f[0] for f in listed} >= {"Проєкт/гра.sb3", "рівно.bin", "порожній.txt"}
for bad in ("../teacher.key", "Проєкт/../../teacher.key", str(folder / "teacher.key"), "", "нема.txt"):
    try:
        c.read_work(works, bad, 0)
        raise AssertionError(bad)
    except c.ControlError:
        pass

# прибрати зібране: лише точну копію, у Кошик
import hashlib
trash = []
real_trash, c.to_trash = c.to_trash, lambda path: (trash.append(path.name), path.unlink())
sha = lambda data: hashlib.sha256(data).hexdigest()
for rel, size, digest, error in (("рівно.bin", 5, sha(b"x"), "err_changed"),
                                 ("рівно.bin", c.COLLECT_CHUNK, sha(b"x"), "err_changed"),
                                 ("../teacher.key", 1, sha(b"x"), "err_read"), ("нема.txt", 1, "", "err_gone")):
    try:
        c.erase_work(works, rel, size, digest)
        raise AssertionError(rel)
    except c.ControlError as e:
        assert str(e) == error, (rel, e)
assert not trash and (folder / "teacher.key").exists()


def busy(path):
    if path.name == "старий.txt":
        raise c.ControlError("err_in_use")  # відкритий у програмі
    trash.append(path.name)
    path.unlink()


c.to_trash = busy
result = app.collect_works("127.0.0.1", key, desktop, False, folder / "moved", sizes_got.append, threading.Event(),
                           PORT, erase=True)
assert result == (4, 0, 1) and sorted(trash) == sorted(["гра.sb3", "рівно.bin", "порожній.txt"]), (result, trash)
assert (folder / "moved" / "Проєкт" / "гра.sb3").read_bytes() == big
assert not (works / "Проєкт").exists() and old.exists() and (works / "Chrome.lnk").exists() and works.is_dir()
c.to_trash = real_trash

# повідомлення й таймер
remote.do("say", text="  Здаємо   роботи \n\n" + "я" * 500)
remote.do("say", text="   ")
remote.do("timer", seconds=300)
wait(lambda: len(of("result")) == 7)
assert extra[0][0] == "say" and extra[0][1]["text"].startswith("Здаємо роботи\n") and len(extra[0][1]["text"]) == 300
assert extra[1:] == [("timer", {"seconds": 300})], "порожнє повідомлення не показується"
remote.do("timer", seconds=0)
wait(lambda: seen[-1] == ("timer", False))

# екран учителя: спершу весь, далі лише квадрати, що змінилися
from PIL import ImageDraw
desk = [Image.new("RGB", (2560, 1440), "#204060")]
student_grab, c.grab_screen = c.grab_screen, lambda: desk[0]
mouse = [[0.5, 0.5]]
c.cursor_at = lambda: mouse[0]
presenter = c.Presenter()
presenter.start()
wait(lambda: presenter.size)
sizes, since = [], presenter.since
presenter.since = lambda seq: (lambda r: (r[2] and sizes.append(len(r[2])), r)[1])(since(seq))
remote.set_show((presenter, True))
wait(lambda: ("show", True) in seen)
assert extra[-1] == ("show", {"full": True})
got = []


def newest():
    frame = agent.take_frame()
    if frame:
        got.append(frame)
    return got


wait(newest)
assert got[-1][0].size == (1920, 1080) and got[-1][1] == [0.5, 0.5]
assert all(abs(a - b) < 6 for a, b in zip(got[-1][0].getpixel((1900, 1070)), (0x20, 0x40, 0x60)))
changed = desk[0].copy()
ImageDraw.Draw(changed).rectangle((10, 10, 60, 60), fill="#ffffff")
desk[0], n = changed, len(got)
wait(lambda: len(newest()) > n)
assert got[-1][0].getpixel((25, 25))[0] > 240 and len(sizes) == 2 and sizes[0] == 40 and sizes[1] == 1, sizes
n, mouse[0] = len(got), [0.25, 0.75]
wait(lambda: len(newest()) > n)
assert got[-1][1] == [0.25, 0.75] and len(sizes) == 2, "рух миші не пересилає зображення"
desk[0], n = Image.new("RGB", (1280, 1024), "#ffffff"), len(got)  # учитель змінив роздільність
wait(lambda: len(newest()) > n)
assert got[-1][0].size == (1280, 1024)
remote.set_show((presenter, False))  # у вікні
wait(lambda: extra[-1] == ("show", {"full": False}))
remote.set_show(None)
wait(lambda: seen[-1] == ("show", False))
presenter.close()
c.grab_screen = student_grab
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
remote.look, remote.timer_end = {"style": "text", "text": "Знову", "color": "#111111"}, time.monotonic() + 60
again.take_over(remote)
again.start()
wait(lambda: looks[-1]["text"] == "Знову")
wait(lambda: extra[-1][0] == "timer" and 58 <= extra[-1][1]["seconds"] <= 60)  # таймер триває
seen[:] = [("lock", True)]
remote.close()
time.sleep(2.5)  # LOCK_GRACE = 1: старе з'єднання зникло, а екран лишився заблокованим
assert seen[-1] == ("lock", True)
remote = again
remote.close()  # вчитель зник: екран не лишається заблокованим
wait(lambda: seen[-1] == ("lock", False), 15)

# ПК попереджає, чому зникає; без попередження вчитель бачить, що зв'язок обірвався
for why, error in (("exit", "row_exit"), ("off", "row_off"), ("update", "row_update"), ("", "row_killed")):
    port = PORT + 20
    pc = c.Agent(c.load_public(c.public_text(key)), lambda *a, **d: None, port, "127.0.0.1", version="9")
    pc.start()
    states = []
    eye = c.Remote("127.0.0.1", key, lambda k, h, **d: k == "state" and states.append(d), port)
    eye.start()
    wait(lambda: eye.online)
    if why:
        pc.close(why)
    else:
        pc.close()
        for channel in list(pc.channels):
            channel.sock.shutdown(socket.SHUT_RDWR)
        wait(lambda: states[-1].get("error") in ("row_lost", "row_killed"), 3)
    wait(lambda: states[-1].get("error") == error, 12)
    assert len(states[-1]["at"]) == 5, states
    eye.close()
    time.sleep(0.6)

# чужий ключ
other = []
stranger = c.Remote("127.0.0.1", c.Ed25519PrivateKey.generate(), lambda k, h, **d: other.append((k, d)), PORT)
stranger.start()
wait(lambda: other)
assert other[0] == ("state", {"online": False, "error": "row_denied", "details": "", "at": ""})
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
