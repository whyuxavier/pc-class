"""Посилання від учителя відкривається в Chrome (або Edge) поверх усіх вікон. Лише для Windows."""
import ctypes
import os
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import classroom as c

path = c.find_browser()
print("браузер:", path)
assert path and Path(path).is_file(), "Chrome чи Edge не знайдено"
exe = os.path.basename(path).lower()

# спершу інше вікно на передньому плані, як у учня на уроці
note = subprocess.Popen(["notepad.exe"])
time.sleep(2)

c.open_target("url", "https://example.com")
end = time.time() + 20
while time.time() < end and not c._browser_windows(exe):
    time.sleep(0.5)
windows = c._browser_windows(exe)
assert windows, "вікно браузера не з'явилось"
time.sleep(4)  # дати підняти вікно

user32 = ctypes.windll.user32
front = user32.GetForegroundWindow()
print("вікна браузера:", windows, "активне:", front)
on_top = front in c._browser_windows(exe)
print("браузер поверх усіх:", on_top)
subprocess.run(["powershell", "-NoProfile", "-Command",
                "Add-Type -AssemblyName System.Windows.Forms,System.Drawing;"
                "$b=[System.Windows.Forms.Screen]::PrimaryScreen.Bounds;"
                "$i=New-Object System.Drawing.Bitmap $b.Width,$b.Height;"
                "[System.Drawing.Graphics]::FromImage($i).CopyFromScreen($b.Location,[System.Drawing.Point]::Empty,$b.Size);"
                "$i.Save('browser.png')"])
note.kill()
subprocess.run(["taskkill", "/f", "/im", exe], capture_output=True)
assert on_top, "браузер відкрився, але не поверх інших вікон"
print("OK")
