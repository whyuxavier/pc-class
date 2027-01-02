"""Ключ учителя у файлі: другий ноутбук працює з тими самими ПК."""
import json
import os
import sys
import tempfile
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
home = tempfile.mkdtemp()
os.environ["APPDATA"] = os.environ["HOME"] = home
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import classroom
import pc_class as app

app.App._auto_check_updates = lambda self: None
app.App._class_connect = lambda self, host: None
app.discover = lambda *a, **kw: {}
said = []
for name in ("showwarning", "showinfo"):
    setattr(app.messagebox, name, lambda title, text, **kw: said.append(text))
file = str(Path(home) / "ключ.pcclass")
app.filedialog.asksaveasfilename = lambda **kw: file
app.filedialog.askopenfilename = lambda **kw: file


def laptop(name):
    os.environ["APPDATA"] = os.environ["HOME"] = str(Path(home) / name)
    app.save_settings({"lang": "uk", "theme": "light"})
    app._icon_cache.clear()
    root = app.App()
    root.update()
    return root


one = laptop("one")
one.settings.update(group_code="2468", class_names={"PC-A": "Оля"},
                    class_hosts=[{"host": "10.0.0.1", "name": "PC-A", "alias": "Оля", "mac": "aa"}])
one._key_save(app.tk.Toplevel(one))
mine = classroom.public_text(one._teacher_key())
assert said == [app.t("key_saved")]
one.destroy()

two = laptop("two")
assert classroom.public_text(two._teacher_key()) != mine
two.settings["class_hosts"] = [{"host": "10.0.0.9", "name": "PC-Z", "alias": "", "mac": ""}]
two._build("class")
asked = []
app.messagebox.askyesno = lambda title, text, **kw: asked.append(text)
two._key_load(app.tk.Toplevel(two))  # «Ні»: нічого не змінюється
assert asked and classroom.public_text(two._teacher_key()) != mine and list(two.tiles) == ["10.0.0.9"]
app.messagebox.askyesno = lambda *a, **kw: True
two._key_load(app.tk.Toplevel(two))
two.update()
assert classroom.public_text(two._teacher_key()) == mine
assert {h: x.title for h, x in two.tiles.items()} == {"10.0.0.9": "PC-Z", "10.0.0.1": "Оля"}
assert app.load_settings()["group_code"] == "2468" and (app.settings_path().parent / "teacher.key.old").exists()
for junk in ("", "{}", "[]", json.dumps({"app": "pc-class-key", "key": "AAAA"}), json.dumps({"app": "pc-class-key", "key": 5})):
    Path(file).write_text(junk)
    said.clear()
    two._key_load(app.tk.Toplevel(two))
    assert said == [app.t("key_bad")], (junk, said)
assert classroom.public_text(two._teacher_key()) == mine
two._settings_dialog("key")
two.update()
print("висота налаштувань:", two.settings_win.winfo_height())
two.settings_win.destroy()
two._settings_dialog()
two.update()
assert two.settings_win.winfo_height() < 690, "має вміститися на 1366x768"
two.settings_win.destroy()
two._settings_dialog("key")
from PIL import ImageGrab
two.settings_win.geometry("+0+0")
two.settings_win.lift()
for _ in range(50):
    two.update()
    two.after(10)
ImageGrab.grab((0, 0, 560, min(1000, two.settings_win.winfo_height() + 40))).save(os.environ.get("SHOT", str(Path(home) / "s.png")))
two.destroy()
print("OK")
