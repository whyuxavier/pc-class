"""Вікна учня (екран учителя, таймер, повідомлення) і назви та порядок ПК в учителя. Усе в одному процесі."""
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
from PIL import Image

app.TIMER_OVER_SHOW = 1
assert all(len(pair) == len(app.LANGS) and all(pair) for pair in app.STRINGS.values()), "немає перекладу"

key = classroom.teacher_key(app.settings_path().parent)
app.save_settings({"lang": "uk", "theme": "light", "teacher_pub": classroom.public_text(key), "control": True})
root = app.App()
root.geometry("+0+0")


def pump(check, seconds=10):
    end = time.time() + seconds
    while time.time() < end:
        root.update()
        if check():
            return
        time.sleep(0.01)
    real_grab().save("screen.png")
    print("show:", root.show_win and (root.show_win.full, root.show_win.geometry()), "agent:", root.agent,
          "online:", remote.online, "size:", presenter.size, "shows:", root.agent and root.agent.shows, pink(), results)
    raise AssertionError("не дочекались")


def pause(seconds):
    end = time.time() + seconds
    pump(lambda: time.time() > end, seconds + 5)


results = []
remote = classroom.Remote("127.0.0.1", key, lambda kind, host, **d: kind == "result" and results.append(d), classroom.PORT)
remote.start()
real_grab = classroom.grab_screen
classroom.grab_screen = lambda: Image.new("RGB", (1600, 900), "#ff00aa")
presenter = classroom.Presenter()
presenter.start()


def pink():
    img = real_grab().convert("RGB")
    points = [(img.width * x // 10, img.height * y // 10) for x in (3, 5, 9) for y in (3, 4)]
    return [all(abs(a - b) < 12 for a, b in zip(img.getpixel(p), (255, 0, 170))) for p in points]


# на весь екран, поверх нього — блокування
remote.set_show((presenter, True))
pump(lambda: root.show_win and root.show_win.full and all(pink()))
real_grab().save("shared.png")
remote.do("lock", on=True, look={"style": "color", "color": "#111111"})
pump(lambda: root.lock_win and not any(pink()))
pause(1)
assert not any(pink()), "блокування лишається зверху"
remote.do("lock", on=False)
pump(lambda: not root.lock_win and all(pink()))

# у вікні: закрити не можна, лише згорнути
remote.set_show((presenter, False))
pump(lambda: root.show_win and not root.show_win.full and any(pink()) and not all(pink()))
real_grab().save("shared-window.png")

# таймер і повідомлення
remote.do("timer", seconds=3)
remote.do("say", text="Збережіть роботу")
pump(lambda: root.timer_win and root.say_win)
label = root.timer_win.winfo_children()[0]
pump(lambda: label.cget("text") == "0:02")
real_grab().save("timer.png")
pump(lambda: label.cget("text") == app.t("timer_over"))
pump(lambda: root.timer_win is None)
remote.do("timer", seconds=300)
pump(lambda: root.timer_win)
remote.do("timer", seconds=0)
pump(lambda: root.timer_win is None)
root.say_win.destroy()
root.say_win = None
remote.set_show(None)
pump(lambda: root.show_win is None)
assert not [r for r in results if r["error"]], results

# показ зникає сам, коли зв'язок із учителем пропав
remote.set_show((presenter, True))
pump(lambda: root.show_win)
remote.close()
pump(lambda: root.show_win is None)
presenter.close()
classroom.grab_screen = real_grab

if sys.platform == "win32":  # панель учителя не потрапляє на знімок (потрібен Windows 10 2004+)
    bar = app.tk.Toplevel(root, bg="#ff00aa")
    bar.overrideredirect(True)
    bar.attributes("-topmost", True)
    bar.geometry("400x400+100+100")
    pause(0.5)
    before = real_grab().convert("RGB").getpixel((300, 300))
    app.hide_from_capture(bar)
    pause(0.5)
    after = real_grab().convert("RGB").getpixel((300, 300))
    print("bar:", before, "→", after)
    assert before[:3] == (255, 0, 170) and after != before
    bar.destroy()

# учитель: назви й порядок
root.agent.close()
root.agent = None
root.settings.pop("teacher_pub")
root._class_connect = lambda host: None
root._build("class")
root._class_find = lambda manual=True: None
root._class_add_hosts([("10.0.0.1", "PC-A"), ("10.0.0.2", "PC-B"), ("10.0.0.3", "PC-C")])
tile = root.tiles["10.0.0.2"]
tile.rename("Оля")
root._class_remember(tile)
root._class_swap("10.0.0.1", "10.0.0.3")
order = lambda: [(h, x.title) for h, x in root.tiles.items()]
assert order() == [("10.0.0.3", "PC-C"), ("10.0.0.2", "Оля"), ("10.0.0.1", "PC-A")]
root._class_found({"10.0.0.9": "PC-B"}, False)  # нова адреса того самого ПК
assert order() == [("10.0.0.3", "PC-C"), ("10.0.0.9", "Оля"), ("10.0.0.1", "PC-A")]
root._class_event("state", {"host": "10.0.0.9", "online": True, "name": "PC-A"})  # ПК помінялися адресами
root._class_event("state", {"host": "10.0.0.1", "online": True, "name": "PC-B"})
assert order() == [("10.0.0.3", "PC-C"), ("10.0.0.9", "PC-A"), ("10.0.0.1", "Оля")]
root._build("class")  # після зміни мови чи теми, як і після перезапуску
assert order() == [("10.0.0.3", "PC-C"), ("10.0.0.9", "PC-A"), ("10.0.0.1", "Оля")]
assert app.load_settings()["class_hosts"][2]["alias"] == "Оля"

# увімкнення: адреса карти запам'ятовується, вмикаються лише вимкнені ПК
sent, menus = [], []
classroom.send_wake = lambda macs, ips, hosts: sent.append((macs, hosts))
root._class_popup = lambda button, items: menus.append([i and (i[0], bool(i[2])) for i in items])
root._class_event("state", {"host": "10.0.0.3", "online": True, "name": "PC-C", "mac": "aa-bb-cc-dd-ee-03"})
assert app.load_settings()["class_hosts"][0]["mac"] == "aa-bb-cc-dd-ee-03"
root._class_event("state", {"host": "10.0.0.3", "online": False})
root._build("class")
assert root.c_buttons["power"].instate(["!disabled"]) and root.c_buttons["files"].instate(["disabled"])
root._class_power()
assert menus[-1][0] == (app.t("class_wake", n=3), True) and not any(i[1] for i in menus[-1][1:] if i)
root.tiles["10.0.0.3"].select(True)
root._class_wake()
pump(lambda: sent)
assert sent == [(["aa-bb-cc-dd-ee-03"], ["10.0.0.3"])]
root.tiles["10.0.0.3"].select(False)
root._class_wake()
assert "PC-A" in root.c_status.cget("text")
root._class_event("state", {"host": "10.0.0.3", "online": True, "name": "PC-D"})  # інший ПК, адреса карти невідома
assert root.tiles["10.0.0.3"].mac == ""

# рядок кнопок завжди вміщається
for lang in app.LANGS:
    app.LANG = lang
    root._build("class")
    for width in (740, 960):
        root.geometry(f"{width}x700")
        pump(lambda: abs(root.winfo_width() - width) < 3)
        pause(0.2)
        kids = root.c_bar.winfo_children()
        assert sum(w.winfo_reqwidth() for w in kids) <= root.c_bar.winfo_width(), (lang, width)
        print(lang, width, [b.cget("text") for b in (root.c_find, *root.c_buttons.values())])
root.destroy()
print("OK")
