"""Меню ліворуч: усі екрани, покроковий початок, збір робіт, захист PIN-кодом, вузьке вікно, ПК учня."""
import os
import sys
import tempfile
import time
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
os.environ["APPDATA"] = os.environ["HOME"] = tempfile.mkdtemp()
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import classroom
import pc_class as app
from PIL import ImageGrab

app.App.report_callback_exception = lambda self, *e: errors.append(e)
app.App._auto_check_updates = lambda self: None
app.App._class_connect = lambda self, host: None
app.discover = lambda *a, **kw: {}
errors = []


def run(root, seconds=0.3):
    end = time.time() + seconds
    while time.time() < end:
        root.update()
        time.sleep(0.01)


def check_fit(root, where):
    """Головна кнопка екрана видна повністю, і нічого не ширше за вікно."""
    f = root.screens[root.current]
    assert f.winfo_reqwidth() <= f.winfo_width() + 2, (where, root.current, f.winfo_reqwidth(), f.winfo_width())
    button = {"group": root.g_btn, "send": root.send_btn, "collect": root.w_btn, "kit": root.kit_btn}.get(root.current)
    if button:
        bottom = button.winfo_rooty() + button.winfo_reqheight()
        assert button.winfo_ismapped() and bottom <= root.winfo_rooty() + root.winfo_height(), (where, root.current, bottom)
        assert button.winfo_height() >= button.winfo_reqheight(), (where, root.current)


# мова, якої вже немає, не ламає запуск
app.save_settings({"lang": "pl", "theme": "light", "mode": "files"})
root = app.App()
root.geometry("+0+0")
root.attributes("-topmost", True)
run(root)
assert app.LANG in app.LANGS and root.current == "class", (app.LANG, root.current)
assert list(root.nav) == ["class", "files", "collect", "recv", "kit", "guide", "settings"]
assert root.c_empty.winfo_ismapped() and not root.c_bar.winfo_ismapped()

for lang in app.LANGS:
    for theme in ("light", "dark"):
        app.LANG = lang
        root.settings["theme"] = theme
        root._build(None)
        for size in ("1100x720", "740x640"):
            root.geometry(size)
            run(root)
            assert root.side_small[0] == size.startswith("740"), size
            for name in ("class", "files", "send", "group", "collect", "recv", "kit", "guide"):
                root._go(root.file_tab if name == "files" else name)
                run(root, 0.1)
                active = [k for k, item in root.nav.items() if item.active]
                assert active == ["files" if name in ("files", "send", "group") else name], (name, active)
                check_fit(root, (lang, theme, size))
                if (lang, theme, size) == ("uk", "light", "1100x720"):
                    run(root)
                    box = (root.winfo_rootx(), root.winfo_rooty())
                    ImageGrab.grab(box + (box[0] + root.winfo_width(), box[1] + root.winfo_height())).save(f"menu-{name}.png")

# згортання меню запам'ятовується
root.geometry("1100x720")
run(root)
wide = root.side.winfo_width()
root._side_toggle()
run(root)
assert root.side.winfo_width() < wide and app.load_settings()["menu_small"]
root._side_toggle()
run(root)
assert root.side.winfo_width() == wide

# ПК додано: з'являються команди, «Як почати» позначає кроки, у «Зібрати роботи» той самий список
root._go("class")
root._class_add_hosts([("10.0.0.1", "PC-A"), ("10.0.0.2", "PC-B")])
run(root)
assert root.c_bar.winfo_ismapped() and not root.c_empty.winfo_ismapped()
root._class_event("state", {"host": "10.0.0.1", "online": True, "name": "PC-A"})
root.remotes["10.0.0.1"] = type("R", (), {"online": True, "locked": False, "show": None, "close": lambda s: None,
                                         "set_view": lambda s, v: None})()
root.tiles["10.0.0.1"].select(True)
root._class_collect()
run(root)
assert root.current == "collect" and root.w_hosts.checked() == ["10.0.0.1"]
started = []
root._collect_start = lambda hosts, *a: started.append(hosts)
root.w_btn.invoke()
assert started == [["10.0.0.1"]]
root._go("class")
root._class_remove(["10.0.0.1", "10.0.0.2"])
run(root)
root._go("collect")
assert not root.w_hosts.rows
root._go("class")
run(root)
assert root.c_empty.winfo_ismapped()

# шаблон захищено PIN-кодом
root.settings.update(locked=True, group_code="2468")
asked = []
app.simpledialog.askstring = lambda *a, **kw: asked.append(1)
root._go("kit")
assert asked and root.current == "class"
app.simpledialog.askstring = lambda *a, **kw: "2468"
root._go("kit")
assert root.current == "kit" and root.kit_code.get() == "2468"

# шаблон створюється
folder = tempfile.mkdtemp()
app.filedialog.askdirectory = lambda **kw: folder
app.fetch_kit_setup = lambda folder, progress: True
app.open_folder = lambda path: None
root.kit_btn.invoke()
run(root, 0.6)
assert (Path(folder) / "PC Class" / "install.bat").exists() and root.settings["kit_made"]
assert root.kit_lbl.cget("text") == app.t("kit_done")
root._settings_dialog()
run(root)
root.settings_win.destroy()

# ПК учня: без «Кабінету», шаблону та інструкції
root.settings["teacher_pub"] = classroom.public_text(root._teacher_key())
root._build(None)
run(root)
assert list(root.nav) == ["files", "recv", "settings"] and root.current == "send"
root.destroy()
assert not errors, errors
print("OK")
