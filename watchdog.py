"""Повертає PC Class, якщо її закрили через Диспетчер завдань. Без інтерфейсу.

Поруч із програмою на ПК учня працює другий процес тієї самої програми (--watch). Поки програма жива, у файлі
running.json записано її номер. Звичайний вихід, оновлення чи вимкнення ПК цей файл прибирають. Якщо програма
зникла, а файл лишився, її закрили примусово: сторож запускає її знову, а вчитель бачить, коли це сталося.

Повністю заборонити «Завершити завдання» без прав адміністратора Windows не дозволяє.
"""

import json
import os
import subprocess
import sys
import time
from pathlib import Path

WAIT = 3  # інсталятор закриває програму й сторожа разом: пауза дає йому закінчити


def _mark(folder):
    return Path(folder) / "running.json"


def _command(*args):
    if getattr(sys, "frozen", False):
        return [sys.executable, *args]
    return [sys.executable, str(Path(__file__).with_name("pc_class.py")), *args]


def clean_env():
    """Без службових змінних PyInstaller: новий процес розпаковує власну копію, а не шукає вже видалену."""
    env = {k: v for k, v in os.environ.items() if not k.startswith(("_PYI", "_MEI"))}
    if getattr(sys, "frozen", False):
        env.pop("TCL_LIBRARY", None)
        env.pop("TK_LIBRARY", None)
    env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    return env


def _run(*args):
    extra = {"creationflags": 0x00000008 | 0x00000200} if sys.platform == "win32" else {"start_new_session": True}
    return subprocess.Popen(_command(*args), close_fds=True, env=clean_env(), stdin=subprocess.DEVNULL,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **extra)


def ending():
    """Чи завершується зараз сеанс Windows."""
    if sys.platform != "win32":
        return False
    import ctypes
    return bool(ctypes.windll.user32.GetSystemMetrics(0x2000))  # SM_SHUTTINGDOWN


class Watchdog:
    """Тримає сторожа запущеним, доки його не зупинять."""

    def __init__(self, folder):
        self.folder, self.process = folder, None

    def start(self):
        try:
            path = _mark(self.folder)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps({"pid": os.getpid()}), encoding="utf-8")
            self.process = _run("--watch", str(os.getpid()))
        except OSError:  # без сторожа програма працює як раніше
            self.process = None

    def check(self):
        """Сторожа теж могли закрити: запускаємо нового."""
        if self.process and self.process.poll() is not None:
            self.start()

    def stop(self):
        """Звичайне завершення: повертати програму не треба."""
        self.process, process = None, self.process
        try:
            _mark(self.folder).unlink()
        except OSError:
            pass
        if process:
            try:
                process.kill()
            except OSError:
                pass


def _wait_for(pid):
    """Чекає, доки процес зникне. → чи вдалося його знайти."""
    if sys.platform == "win32":
        import ctypes
        kernel = ctypes.windll.kernel32
        kernel.OpenProcess.restype = ctypes.c_void_p
        handle = kernel.OpenProcess(0x00100000, False, pid)  # SYNCHRONIZE
        if not handle:
            return False
        kernel.WaitForSingleObject(ctypes.c_void_p(handle), 0xFFFFFFFF)
        kernel.CloseHandle(ctypes.c_void_p(handle))
        return True
    while True:
        try:
            os.kill(pid, 0)
            if Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[0] == "Z":
                return True
        except OSError:
            return True
        time.sleep(0.2)


def watch(folder, pid):
    """Тіло процесу-сторожа."""
    if not _wait_for(pid) or ending():
        return
    at = time.strftime("%H:%M")
    time.sleep(WAIT)
    try:
        mark = json.loads(_mark(folder).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    if isinstance(mark, dict) and mark.get("pid") == pid and not ending():
        _run("--receive", "--restarted", at)
