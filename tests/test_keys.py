"""Справжні натискання Ctrl+V/A/C у полі програми за української та англійської розкладок (Windows)."""
import ctypes
import os
import sys
import tempfile
import time
from pathlib import Path

os.environ["APPDATA"] = tempfile.mkdtemp()
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import pc_transfer as app

user = ctypes.windll.user32
user.LoadKeyboardLayoutW.restype = ctypes.c_void_p
root = app.App()
root.attributes("-topmost", True)


def pump(seconds=0.4):
    end = time.time() + seconds
    while time.time() < end:
        root.update()
        time.sleep(0.01)


def ctrl(vk):
    for code, flags in ((0x11, 0), (vk, 0), (vk, 2), (0x11, 2)):
        user.keybd_event(code, user.MapVirtualKeyW(code, 0), flags, 0)
    pump()


win = app.tk.Toplevel(root)  # таке саме окреме вікно, як «Відкрити»
win.geometry("400x80+200+200")
win.attributes("-topmost", True)
field = app.ttk.Entry(win)
field.pack(fill="x", pady=20)
pump(1)
user.SetCursorPos(field.winfo_rootx() + 60, field.winfo_rooty() + 10)
for flag in (2, 4):  # справжній клац дає вікну фокус
    user.mouse_event(flag, 0, 0, 0, 0)
pump(0.5)
print("focus:", win.focus_get() is field, "foreground:", user.GetForegroundWindow())
for layout in ("00000409", "00000422"):
    user.ActivateKeyboardLayout(ctypes.c_void_p(user.LoadKeyboardLayoutW(layout, 1)), 0)
    field.delete(0, "end")
    field.focus_force()
    pump()
    root.clipboard_clear()
    root.clipboard_append("https://scratch.mit.edu")
    ctrl(86)
    assert field.get() == "https://scratch.mit.edu", (layout, field.get())
    ctrl(65)
    assert field.selection_present(), layout
    ctrl(88)
    assert field.get() == "", (layout, field.get())
    ctrl(86)
    assert field.get() == "https://scratch.mit.edu", (layout, field.get())
    print(layout, "ok")
root.destroy()
