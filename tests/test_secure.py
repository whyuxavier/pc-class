"""Захист файлів: PIN, ключ учителя, запрошення, пауза після помилок, дозволені папки, старі версії."""
import os
import socket
import struct
import sys
import tempfile
import threading
import time
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
home = Path(tempfile.mkdtemp())
os.environ["APPDATA"] = os.environ["HOME"] = os.environ["USERPROFILE"] = str(home)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import classroom
import pc_class as app
import secure

# точка з Elligator 2 завжди на кривій, а не на її скруті (перший рядок — вектор RFC 9380, curve25519_XMD:SHA-512_ELL2_NU_)
p = 2 ** 255 - 19
for n in range(50):
    u = int.from_bytes(secure._to_curve(os.urandom(32)), "little")
    assert pow((u ** 3 + 486662 * u * u + u) % p, (p - 1) // 2, p) in (0, 1)
u = 0x608d892b641f0328523802a6603427c26e55e6f27e71a91a478148d45b5093cd
q = 0x51125222da5e763d97f3c10fcc92ea6860b9ccbbd2eb1285728f566721c1e65b
assert int.from_bytes(secure._to_curve(u.to_bytes(32, "little")), "little") == q

now = [0.0]
guard = secure.Guard(lambda: now[0])
assert [guard.begin("a") for _ in range(6)] == [True] * 5 + [False] and guard.begin("b")
now[0] = 61
assert [guard.begin("a") for _ in range(6)] == [True] * 5 + [False]
now[0] = 61 + 100
assert not guard.begin("a"), "друга пауза вдвічі довша"
now[0] = 61 + 121
assert guard.begin("a")
guard.good("a")
assert all(guard.begin("a") for _ in range(5))

app._folder_cache.update({k: home / k for k in ("Desktop", "Documents", "Downloads")})
key, alien = classroom.teacher_key(home / "t"), classroom.teacher_key(home / "x")
public = classroom.load_public(classroom.public_text(key))
base, pcs, logs = 50960, {}, []
# усі «ПК» працюють на одному комп'ютері, тож кожен пише у свою папку через власне місце
for n in range(6):
    logs.append([])
    pcs[n] = app.ReceiverServer(lambda kind, n=n, **d: logs[n].append((kind, d)), lambda n=n: home / f"in{n}", lambda: False,
                                code="4821", port=base + n, public=public if n < 5 else None)
    pcs[n].start()
host = lambda n: f"127.0.0.1:{base + n}"
src = home / "урок.bin"
data = os.urandom(3 * 1024 * 1024 + 11)
src.write_bytes(data)
items = [{"rel": "Урок/урок.bin", "path": str(src), "size": len(data), "mtime": 1e9, "std": None},
         {"rel": "a.txt", "data": b"", "size": 0, "mtime": 1e9, "std": None}]
quiet = lambda *a, **kw: None


def refused(error, call):
    try:
        call()
    except (app.TransferError, secure.Refused) as e:
        assert app.problem(e)[0] == app.t(error), (error, e)
        return
    raise AssertionError(error)


def one(n, code="", k=None):
    return app.send_files(host(n), code, items, len(data), quiet, threading.Event(), k)


def many(hosts, k, code, place):
    got = {}
    app.deliver_class(hosts, k, code, items, len(data), place,
                      lambda h, state, **kw: state != "progress" and got.__setitem__(h, (state, kw.get("msg", ""))),
                      threading.Event())
    return got


# один ПК: за PIN, за ключем без PIN, чужим ключем
assert one(0, "4821")[0] == 2
name = app.clean_name(socket.gethostname())
assert (home / "in0" / name / "Урок" / "урок.bin").read_bytes() == data
assert one(1, "", key)[0] == 2
refused("err_need_code", lambda: one(1, "", alien))
assert one(5, "4821", key)[0] == 2, "ПК без ключа приймає за PIN"

# розсилка: за PIN лише в безпечні папки
startup = {"kind": "path", "path": str(home / "Startup")}
got = many([host(0)], None, "4821", startup)
assert got[host(0)] == ("error", app.t("err_place_pin")) and not (home / "Startup").exists(), got
assert many([host(0)], None, "4821", {"kind": "path", "path": str(home / "in0" / "x" / ".." / ".." / "Startup")})[host(0)][0] == "error"
assert many([host(0)], None, "4821", {"kind": "path", "path": str(home / "in0" / "клас")})[host(0)][0] == "ok"
assert many([host(0)], None, "4821", {"kind": "std", "key": "Desktop"})[host(0)][0] == "ok"
assert many([host(0)], None, "4821", {"kind": "std", "key": "Downloads"})[host(0)][0] == "error"

# усі «ПК» тут мають спільний диск: кожному прийому — своя підпапка, щоб файли не стикалися
turns, real_place = iter(range(1000)), app.resolve_place
app.resolve_place = lambda place: real_place(place) / f"пк{next(turns)}"
# учитель з ключем: дерево пересилань через запрошення, у будь-яку папку, PIN не потрібен
got = many([host(n) for n in range(5)], key, "", {"kind": "path", "path": str(home / "Урок")})
assert got == {host(n): ("ok", "") for n in range(5)}, got
copies = list((home / "Урок").glob("*/Урок/урок.bin"))
assert len(copies) == 5 and all(c.read_bytes() == data for c in copies)
assert any("status" == k for k, d in logs[0]), "перший ПК пересилав далі"
time.sleep(0.5)
assert not any(pc.invites.items for pc in pcs.values()), "запрошення одноразове"
# змішаний клас: один ПК ключа не знає
got = many([host(4), host(5), "127.0.0.1:1"], key, "4821", {"kind": "std", "key": "Documents"})
assert got[host(4)][0] == got[host(5)][0] == "ok" and got["127.0.0.1:1"] == ("error", app.t("err_connect")), got
assert many([host(5)], key, "", {"kind": "std", "key": "Desktop"})[host(5)] == ("error", app.t("err_need_code"))

# невідомий секрет, і запрошення без ключа вчителя
refused("err_no_key", lambda: app._connect(host(2), {}, "x", ("G", bytes(32))))
refused("err_rejected", lambda: app._connect(host(2), {"app": "pcmove", "mode": "invite", "secret": "00" * 32, "place": startup},
                                             "x", ("P", "4821")))

# PIN і дані не йдуть мережею відкрито; зіпсований блок не приймається
wire = []
real = socket.socket.sendall


class Spy(socket.socket):
    def sendall(self, part):
        wire.append(bytes(part))
        return super().sendall(part)


raw = Spy()
raw.connect(("127.0.0.1", base + 3))
sock = secure.connect(raw, "P", "4821")
app.send_msg(sock, {"app": "pcmove", "name": "СЕКРЕТ"})
assert app.recv_msg(sock) == {"ok": True}
assert b"4821" not in b"".join(wire) and "СЕКРЕТ".encode() not in b"".join(wire)
raw.sendall(struct.pack("!I", 40) + bytes(40))
time.sleep(0.5)
assert logs[3][-1][0] == "error" and not pcs[3].busy
raw.close()

# старі версії
with socket.create_connection(("127.0.0.1", base + 3)) as s:
    app.send_msg(s, {"app": "pcmove", "v": 1, "code": "4821"})
    assert app.recv_msg(s) == {"ok": False, "error": app.t("err_old_sender")}
old = socket.create_server(("127.0.0.1", 0))
threading.Thread(target=lambda: old.accept()[0].close(), daemon=True).start()
refused("err_old_files", lambda: app._connect(f"127.0.0.1:{old.getsockname()[1]}", {}, "x", ("P", "4821")))

# сміття не заважає, перебір PIN зупиняється
for junk in (b"", b"GET / HTTP/1.1\r\n\r\n", secure.MAGIC + b"Z", secure.MAGIC + b"P" + bytes(80), b"\0\0\0\0"):
    with socket.create_connection(("127.0.0.1", base + 2)) as s:
        s.sendall(junk)
time.sleep(0.3)
pcs[2].guard = secure.Guard()
errors_seen = []
for n in range(8):
    try:
        one(2, f"{n:04d}")
    except secure.Refused as e:
        errors_seen.append(str(e))
assert errors_seen == ["err_bad_code"] * 5 + ["err_pause"] * 3, errors_seen
refused("err_pause", lambda: one(2, "4821"))
assert one(2, "", key)[0] == 2, "учителю з ключем пауза не заважає"

# швидкість: шифрування не має бути вузьким місцем
src.write_bytes(os.urandom(100 * 1024 * 1024))
items[0]["size"] = 100 * 1024 * 1024
start = time.time()
one(1, "", key)
print(f"{100 / (time.time() - start):.0f} МБ/с")
for pc in pcs.values():
    pc.close()
print("OK")
