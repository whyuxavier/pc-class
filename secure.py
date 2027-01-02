"""Захищене з'єднання для файлів. Без інтерфейсу.

Сторони впізнають одна одну одним із трьох способів, далі все шифрується (ChaCha20-Poly1305):
  K — ключ учителя: вчитель підписує одноразові ключі з'єднання, а ПК знає відкритий ключ із шаблону;
  P — PIN: протокол CPace на X25519. PIN мережею не передається, і записана розмова не дає його підібрати:
      одне з'єднання — одна спроба, а спроби рахує Guard;
  G — запрошення: випадковий секрет, який учитель перед розсилкою дав кожному ПК через K. Ним ПК пересилають
      файли один одному.
"""

import hashlib
import hmac
import os
import struct
import threading
import time

from cryptography.exceptions import InvalidSignature, InvalidTag
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey, X25519PublicKey
from cryptography.hazmat.primitives.ciphers.aead import ChaCha20Poly1305
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

MAGIC = b"PCFILES3"
FRAME = 256 * 1024
TRIES, PAUSE, MAX_PAUSE = 5, 60, 3600
OK, WAIT, NO_KEY, BAD = b"\0", b"\1", b"\2", b"\3"


class Refused(Exception):
    """Інший ПК не впізнав нас. Текст — ключ перекладу."""


class OldVersion(Exception):
    """Співрозмовник працює за старим протоколом. data — уже прочитаний початок."""

    def __init__(self, data):
        super().__init__("old protocol")
        self.data = data


def _raw(key):
    return key.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)


def _read(sock, n):
    buf = bytearray()
    while len(buf) < n:
        part = sock.recv(n - len(buf))
        if not part:
            raise ConnectionError("closed")
        buf += part
    return bytes(buf)


# ---------------------------------------------------------------- CPace

_P, _A = 2 ** 255 - 19, 486662


def _to_curve(data):
    """Elligator 2: байти → точка Curve25519 (координата u), логарифм якої нікому не відомий."""
    r = int.from_bytes(data, "little") % _P
    v = -_A * pow(1 + 2 * r * r, _P - 2, _P) % _P
    square = pow((v * v * v + _A * v * v + v) % _P, (_P - 1) // 2, _P) in (0, 1)
    return (v if square else (-v - _A) % _P).to_bytes(32, "little")


def _pack(*parts):
    return b"".join(struct.pack("!I", len(p)) + p for p in parts)


def _start(secret, salt):
    """→ (закритий ключ, відкрита частина) на точці, яка залежить від PIN."""
    base = _to_curve(hashlib.sha512(_pack(b"PC Class CPace v1", secret, salt)).digest()[:32])
    key = X25519PrivateKey.generate()
    return key, key.exchange(X25519PublicKey.from_public_bytes(base))


def _finish(key, other, salt, mine, theirs):
    shared = key.exchange(X25519PublicKey.from_public_bytes(other))  # нульову точку бібліотека відкидає
    keys = HKDF(hashes.SHA256(), 128, hashlib.sha256(_pack(salt, mine, theirs)).digest(), b"PC Class files v3").derive(shared)
    return keys[:64], keys[64:96], keys[96:]


# ---------------------------------------------------------------- шифрування потоку

class SecureSocket:
    """Поводиться як звичайний сокет, але передає зашифровані блоки."""

    def __init__(self, sock, keys, client):
        up, down = ChaCha20Poly1305(keys[:32]), ChaCha20Poly1305(keys[32:64])
        self.sock = sock
        self.tx, self.rx = (up, down) if client else (down, up)
        self.n_tx = self.n_rx = 0
        self.buf, self.at = b"", 0
        self.guard = threading.Lock()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    def close(self):
        self.sock.close()

    def fileno(self):
        return self.sock.fileno()

    def settimeout(self, value):
        self.sock.settimeout(value)

    def pending(self):
        return len(self.buf) - self.at

    def sendall(self, data):
        view = memoryview(data)
        with self.guard:
            for i in range(0, len(view), FRAME):
                body = self.tx.encrypt(self.n_tx.to_bytes(12, "big"), view[i:i + FRAME], None)
                self.n_tx += 1
                self.sock.sendall(struct.pack("!I", len(body)) + body)

    def _fill(self):
        head = self.sock.recv(4)
        if not head:
            raise ConnectionError("closed")
        size = struct.unpack("!I", head + _read(self.sock, 4 - len(head)))[0]
        if not 16 < size <= FRAME + 16:
            raise ConnectionError("bad frame")
        try:
            self.buf = self.rx.decrypt(self.n_rx.to_bytes(12, "big"), _read(self.sock, size), None)
        except InvalidTag:
            raise ConnectionError("damaged frame")
        self.n_rx += 1
        self.at = 0

    def recv(self, n):
        if not self.pending():
            self._fill()
        part = self.buf[self.at:self.at + n]
        self.at += len(part)
        return part

    def recv_into(self, view, n):
        part = self.recv(n)
        view[:len(part)] = part
        return len(part)


# ---------------------------------------------------------------- хто під'єднується

def group_id(secret):
    return hashlib.sha256(b"PC Class invite" + secret).digest()[:16]


def _signed(eph_server, nonce, eph_client, host):
    return _pack(b"PC Class files v3", eph_server, nonce, eph_client, host.encode())


def connect(sock, kind, secret):
    """kind: "K" (закритий ключ учителя), "P" (PIN, текст) або "G" (секрет запрошення)."""
    if kind == "K":
        sock.sendall(MAGIC + b"K")
        _status(sock)
        hello = _read(sock, 64)
        eph = X25519PrivateKey.generate()
        mine, host = _raw(eph.public_key()), sock.getpeername()[0]
        sock.sendall(mine + secret.sign(_signed(hello[:32], hello[32:], mine, host)))
        keys = _finish(eph, hello[:32], hello[32:], mine, hello[:32])[0]
        _status(sock)
        return SecureSocket(sock, keys, True)
    nonce = os.urandom(16)
    if kind == "P":
        secret, first = secret.encode(), b"P"
    else:
        first = b"G" + group_id(secret)
    sock.sendall(MAGIC + first + nonce)
    _status(sock)
    salt = nonce + _read(sock, 16)
    key, mine = _start(secret, salt)
    sock.sendall(mine)
    theirs = _read(sock, 32)
    keys, k_client, k_server = _finish(key, theirs, salt, mine, theirs)
    sock.sendall(hmac.new(k_client, b"client", "sha256").digest())
    _status(sock)
    if not hmac.compare_digest(_read(sock, 32), hmac.new(k_server, b"server", "sha256").digest()):
        raise Refused("err_bad_code")
    return SecureSocket(sock, keys, True)


def _status(sock):
    code = _read(sock, 1)
    if code != OK:
        raise Refused({WAIT: "err_pause", NO_KEY: "err_no_key", BAD: "err_bad_code"}.get(code, "err_rejected"))


def accept(sock, public, pin, invites, guard):
    """→ (захищене з'єднання, спосіб, запрошення або None). public — відкритий ключ учителя або None."""
    start = _read(sock, 4)
    if start != MAGIC[:4]:
        raise OldVersion(start)
    if _read(sock, 4) != MAGIC[4:]:
        raise ConnectionError("bad magic")
    kind, who = _read(sock, 1), sock.getpeername()[0]
    if kind == b"K":
        if public is None:
            sock.sendall(NO_KEY)
            raise Refused("err_no_key")
        eph = X25519PrivateKey.generate()
        mine, nonce = _raw(eph.public_key()), os.urandom(32)
        sock.sendall(OK + mine + nonce)
        answer = _read(sock, 96)
        try:  # адреса в підписі не дає іншому ПК переслати чуже з'єднання сюди
            public.verify(answer[32:], _signed(mine, nonce, answer[:32], sock.getsockname()[0]))
        except InvalidSignature:
            sock.sendall(NO_KEY)
            raise Refused("err_no_key")
        keys = _finish(eph, answer[:32], nonce, answer[:32], mine)[0]
        sock.sendall(OK)
        return SecureSocket(sock, keys, False), "K", None
    if kind not in (b"P", b"G"):
        raise ConnectionError("bad mode")
    invite = None
    if kind == b"G":
        invite = invites.find(_read(sock, 16))
    nonce = _read(sock, 16)
    if kind == b"G" and not invite:
        sock.sendall(NO_KEY)
        raise Refused("err_no_key")
    if kind == b"P" and not guard.begin(who):
        sock.sendall(WAIT)
        raise Refused("err_pause")
    salt = nonce + os.urandom(16)
    sock.sendall(OK + salt[16:])
    key, mine = _start(invite["secret"] if invite else pin.encode(), salt)
    theirs = _read(sock, 32)
    sock.sendall(mine)
    try:
        keys, k_client, k_server = _finish(key, theirs, salt, theirs, mine)
    except ValueError:
        raise ConnectionError("bad point")
    if not hmac.compare_digest(_read(sock, 32), hmac.new(k_client, b"client", "sha256").digest()):
        sock.sendall(BAD)
        raise Refused("err_bad_code")
    if kind == b"P":
        guard.good(who)
    sock.sendall(OK + hmac.new(k_server, b"server", "sha256").digest())
    return SecureSocket(sock, keys, False), kind.decode(), invite


class Guard:
    """Рахує спроби PIN з кожного ПК. Після п'яти невдалих — пауза; щоразу вдвічі довша."""

    def __init__(self, clock=time.monotonic):
        self.clock, self.lock, self.seen = clock, threading.Lock(), {}

    def begin(self, who):
        """Спроба зараховується одразу, а вдала потім знімається: паралельні з'єднання не дають зайвих спроб."""
        with self.lock:
            if who not in self.seen and len(self.seen) > 1000:
                self.seen = {k: v for k, v in self.seen.items() if v[2] > self.clock()}
            count, pause, until = self.seen.get(who, (0, PAUSE, 0.0))
            now = self.clock()
            if now < until:
                return False
            if count >= TRIES:
                count = 0
            count += 1
            if count >= TRIES:
                until, pause = now + pause, min(pause * 2, MAX_PAUSE)
            self.seen[who] = (count, pause, until)
            return True

    def good(self, who):
        with self.lock:
            self.seen.pop(who, None)


class Invites:
    """Дозволи вчителя на одну розсилку: секрет і папка. Діють пів години."""

    def __init__(self):
        self.lock, self.items = threading.Lock(), {}

    def add(self, secret, place):
        now = time.monotonic()
        with self.lock:
            self.items = {k: v for k, v in self.items.items() if v["until"] > now}
            while len(self.items) >= 50:
                self.items.pop(next(iter(self.items)))
            self.items[group_id(secret)] = {"secret": secret, "place": place, "until": now + 1800}

    def find(self, name):
        with self.lock:
            found = self.items.get(name)
            return found if found and found["until"] > time.monotonic() else None

    def used(self, invite):
        with self.lock:
            self.items.pop(group_id(invite["secret"]), None)
