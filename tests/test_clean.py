"""«Прибрати з ПК учнів»: збір, перевірка, а потім у Кошик ідуть саме зібрані файли."""
import os
import sys
import tempfile
import time
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
home = Path(tempfile.mkdtemp())
os.environ["APPDATA"] = os.environ["HOME"] = str(home)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import classroom
import pc_class as app

app.App._auto_check_updates = lambda self: None
app.App._class_connect = lambda self, host: None
app.discover = lambda *a, **kw: {}
app.open_folder = lambda path: None
trash = []


def to_trash(path):
    if path.name == "відкритий.docx":
        raise classroom.ControlError("err_in_use")
    trash.append(path.name)
    path.unlink()


classroom.to_trash = to_trash
app.save_settings({"lang": "uk", "theme": "light"})
root = app.App()
root.geometry("740x640+0+0")
key = root._teacher_key()
works = home / "works"
works.mkdir()
for name in ("робота.txt", "змінений.txt", "відкритий.docx", "зник.txt"):
    (works / name).write_text(name, encoding="utf-8")
agent = classroom.Agent(classroom.load_public(classroom.public_text(key)), lambda *a, **d: None, bind="127.0.0.1",
                        place=lambda place: works)
agent.start()
root._class_add_hosts([("127.0.0.1", "PC-A"), ("10.0.0.9", "PC-B")])
root._class_event("state", {"host": "127.0.0.1", "online": True, "name": "PC-A"})


def run(check, seconds=15):
    end = time.time() + seconds
    while time.time() < end:
        root.update()
        if check():
            return
        time.sleep(0.01)
    raise AssertionError("не дочекались")


root._go("collect")
root.update()
assert not root.w_clean.winfo_ismapped()
place = {"kind": "std", "key": "Desktop"}
root._collect_start(["127.0.0.1"], place, False, str(home / "мої"))
run(lambda: not root.collecting)
assert not trash and len(list(works.iterdir())) == 4, "під час збору нічого не зникає"
run(root.w_clean.winfo_ismapped)
history = app.load_history()
assert len(history) == 1 and len(history[0]["pcs"][0]["files"]) == 4
edge = root.w_clean.winfo_rootx()
assert edge >= root.screens["collect"].winfo_rootx() and root.w_status.winfo_width() > 100, "кнопки вміщаються у вузьке вікно"
# другий ПК того дня був увімкнений, а зараз — ні
history[0]["pcs"].append({"host": "10.0.0.9", "name": "PC-B", "title": "Оля", "files": [["a.txt", 1, "00"]]})
app.save_history(history)

(works / "змінений.txt").write_text("учень дописав", encoding="utf-8")
(works / "зник.txt").unlink()
(works / "новий.txt").write_text("з'явився після збору", encoding="utf-8")
# адреса ПК змінилася: його знаходять за ім'ям
history = app.load_history()
history[0]["pcs"][0]["host"] = "10.0.0.77"
app.save_history(history)
win = root._clean_dialog()
root.update()
if os.environ.get("SHOT"):
    from PIL import ImageGrab
    win.geometry("+40+200")
    run(lambda: False) if False else [(root.update(), time.sleep(0.02)) for _ in range(30)]
    ImageGrab.grab((0, 0, 760, 680)).save(os.environ["SHOT"])
win.go()
run(lambda: not root.collecting)
assert trash == ["робота.txt"]
assert sorted(p.name for p in works.iterdir()) == ["відкритий.docx", "змінений.txt", "новий.txt"]
text = root.w_status.cget("text")
assert app.t("clean_done", n=2) in text and app.t("clean_left", n=2) in text and "Оля" in text, text
left = {pc["title"]: [f[0] for f in pc["files"]] for pc in app.load_history()[0]["pcs"]}
assert sorted(left["PC-A"]) == ["відкритий.docx", "змінений.txt"] and left["Оля"] == ["a.txt"], left
copy = next((home / "мої").rglob("змінений.txt"))
assert copy.read_text(encoding="utf-8") == "змінений.txt", "копія вчителя ціла"

# копії вчителя вже немає: програма перепитує
import shutil
shutil.rmtree(home / "мої")
asked = []
app.messagebox.askyesno = lambda *a, **kw: asked.append(1)
win = root._clean_dialog()
win.go()
assert asked and not root.collecting
win.destroy()
# «у Кошик одразу» в історію не потрапляє, крім тих, що лишилися
app.save_history([])
root._collect_start(["127.0.0.1"], place, False, str(home / "мої"), True)
run(lambda: not root.collecting)
assert [f[0] for f in app.load_history()[0]["pcs"][0]["files"]] == ["відкритий.docx"]
agent.close()
root.destroy()
print("OK")
