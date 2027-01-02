#!/usr/bin/env python3
"""PC Class (раніше PC-Transfer) — файли та екрани комп'ютерів кабінету в локальній мережі.

Run: python pc_class.py  (on both computers)
New PC: "Receive" shows a code.  Old PC: "Send" → choose folders, the PC and the code.
Group mode: one folder to many PCs at once, forwarded PC-to-PC over the LAN.
Classroom mode (classroom.py): screens of all PCs and simple commands.
"""

import ctypes
import base64
import hashlib
import io
import json
import os
import platform
import queue
import re
import secrets
import select
import socket
import stat
import struct
import subprocess
import sys
import threading
import time
import webbrowser
import zlib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import tkinter as tk
from tkinter import ttk, filedialog, messagebox, font as tkfont, simpledialog

import errors
import internet
import monster
import watchdog

try:
    import sv_ttk  # вигляд Windows 11
except ImportError:
    sv_ttk = None
try:
    import classroom
    from PIL import Image, ImageTk
except ImportError:  # без Pillow і cryptography працює лише передача файлів
    classroom = None
try:
    import secure
except ImportError:  # без cryptography файли не передаються: незахищеного режиму немає
    secure = None

APP_VERSION = "2.3.2"
LEGACY = sys.maxsize < 2 ** 32  # 32-бітна збірка для Windows 7, 8 і старих ПК
NOTICE_SHOW = 5        # скільки секунд видно напис «Вчитель бачить екран»
NOTICE_EVERY = 45 * 60  # як часто його повторювати
TIMER_OVER_SHOW = 30   # скільки секунд видно «Час вийшов»
DEFAULT_CODE = "1234"  # код, який діє, доки вчитель не встановить свій
TCP_PORT = 50505
UDP_PORT = 50506
DISCOVER_MSG = b"PCMOVE_DISCOVER_V1"
CHUNK = 1024 * 1024
SKIP_FILES = {"desktop.ini", "thumbs.db"}

C = dict(  # значення підставляються з LIGHT або DARK
    bg="#f3f5f9", card="#ffffff", accent="#2563eb", accent_dark="#1d4ed8", accent_off="#a9c0f3",
    text="#111827", muted="#6b7280", border="#e3e7ee", ok="#15803d", err="#dc2626", soft="#e8efff",
    btn="#eef1f6", btn_hover="#e2e7ef", btn_icon="#374151", field="#ffffff", trough="#e4e9f2", log="#f7f9fc",
)
FONT = "Segoe UI"
FONT_CANDIDATES = ["Segoe UI", "Arial", "Calibri", "DejaVu Sans", "Noto Sans", "Liberation Sans"]

# key, назва, GUID папки Windows, запасна назва
STANDARD = [
    ("Desktop", "Робочий стіл", "{B4BFCC3A-DB2C-424C-B029-7FE99A87C641}", "Desktop"),
    ("Documents", "Документи", "{FDD39AD0-238F-46AF-ADB4-6C85480369C7}", "Documents"),
    ("Downloads", "Завантаження", "{374DE290-123F-4565-9164-39C4925E467B}", "Downloads"),
    ("Pictures", "Зображення", "{33E28130-4E1E-4676-835A-98395C3BC3BB}", "Pictures"),
    ("Music", "Музика", "{4BD8D571-6D19-48D3-BE97-422220080E43}", "Music"),
    ("Videos", "Відео", "{18989B1D-99B5-455B-841C-AB7C74E4DDFC}", "Videos"),
]
STD_INFO = {k: (label, guid, fb) for k, label, guid, fb in STANDARD}

# ---------------------------------------------------------------- мови

STRINGS = {
    # мережева частина
    "programs_title": ("Встановлені програми на {host}", "Installed programs on {host}"),
    "programs_only_windows": ("(список доступний лише у Windows)", "(available on Windows only)"),
    "programs_total": ("Усього: {n}", "Total: {n}"),
    "programs_file": ("Встановлені програми.txt", "Installed programs.txt"),
    "size_units": ("Б КБ МБ ГБ ТБ", "B KB MB GB TB"),
    "sec": ("{n} с", "{n} s"),
    "min": ("{n} хв", "{n} min"),
    "hour": ("{h} год {m} хв", "{h} h {m} min"),
    "other_pc": ("Інший ПК", "Other PC"),
    "err_empty_path": ("Порожній шлях файлу", "Empty file path"),
    "err_bad_path": ("Недозволений шлях файлу", "Invalid file path"),
    "err_conn_lost": ("З'єднання розірвано. Перевірте мережу й повторіть.",
                      "The connection was lost. Check the network and try again."),
    "err_bad_data": ("Некоректні дані", "Invalid data"),
    "err_no_reply": ("ПК не відповів. Перевірте, чи він увімкнений, і повторіть.",
                     "The PC did not reply. Check that it is on and try again."),
    "err_rejected": ("Інший ПК відхилив підключення", "The other PC refused the connection"),
    "err_connect_single": ("Не вдалося підключитися. На іншому ПК має бути відкрито «Отримати».",
                           "Could not connect. Open “Receive” on the other PC."),
    "err_connect": ("Не вдалося під'єднатися. Перевірте, чи ПК увімкнений і на ньому працює PC Class.",
                    "Could not connect. Check that the PC is on and PC Class is running on it."),
    "err_place": ("Невідоме місце збереження", "Unknown destination"),
    "err_bad_code": ("Невірний код. Введіть той, що на екрані іншого ПК.",
                     "Wrong code. Enter the one shown on the other PC."),
    "err_busy": ("ПК уже отримує файли від іншого. Зачекайте й повторіть.",
                 "The PC is already receiving files. Wait and try again."),
    "err_no_access": ("Файли сюди не записуються. {err}",
                      "Files cannot be saved here. {err}"),
    "err_not_sent_n": ("Не передано файлів: {n}", "Files not transferred: {n}"),
    "err_recv_cancelled": ("Отримання скасовано.", "Receiving cancelled."),
    "err_interrupted": ("Передачу перервано. {err}",
                        "The transfer was interrupted. {err}"),
    "st_transfer": ("Передача {n} файлів…", "Sending {n} files…"),
    "st_relaying": ("Пересилання на {n} ПК…", "Forwarding to {n} PCs…"),
    "st_relayed": ("Готово. Переслано на {ok} з {n} ПК.", "Done. Forwarded to {ok} of {n} PCs."),
    "log_skipped": ("Пропущено (зайнятий або немає доступу): {name}", "Skipped (in use or access denied): {name}"),
    "log_changed": ("Не передано (файл змінювався): {name}", "Not transferred (file was changing): {name}"),
    "log_bad_code": ("Спроба підключення з невірним кодом ({name})", "Connection attempt with a wrong code ({name})"),
    "files_folder": ("Окремі файли", "Separate files"),
    "std_Desktop": ("Робочий стіл", "Desktop"),
    "std_Documents": ("Документи", "Documents"),
    "std_Downloads": ("Завантаження", "Downloads"),
    "std_Pictures": ("Зображення", "Pictures"),
    "std_Music": ("Музика", "Music"),
    "std_Videos": ("Відео", "Videos"),
    # інтерфейс
    "app_name": ("PC Class", "PC Class"),
    "nav_lesson": ("УРОК", "LESSON"),
    "nav_prep": ("ПІДГОТОВКА", "SETUP"),
    "nav_files": ("Надіслати файли", "Send files"),
    "nav_collect": ("Зібрати роботи", "Collect work"),
    "nav_kit": ("Шаблон для ПК", "PC template"),
    "nav_guide": ("Як почати", "Getting started"),
    "nav_fold": ("Згорнути меню", "Collapse the menu"),
    "nav_unfold": ("Розгорнути меню", "Expand the menu"),
    "tray_open": ("Відкрити", "Open"),
    "edit_cut": ("Вирізати", "Cut"),
    "edit_copy": ("Копіювати", "Copy"),
    "edit_paste": ("Вставити", "Paste"),
    "edit_all": ("Виділити все", "Select all"),
    "class_update": ("Оновити програму", "Update the app"),
    "update_sent": ("Оновлення запущено. ПК ненадовго зникнуть і повернуться.",
                    "Update started. The PCs will go offline for a moment and come back."),
    "tray_quit": ("Вийти", "Quit"),
    "tray_hint": ("Програма працює у фоні. Значок — біля годинника.",
                  "The app keeps running in the background. Its icon is near the clock."),
    "mode_class": ("Кабінет", "Classroom"),
    "class_find": ("Знайти ПК", "Find PCs"),
    "class_add_ip": ("Додати IP", "Add IP"),
    "class_empty": ("Під'єднайте комп'ютери класу", "Connect the classroom PCs"),
    "class_empty_text": ("Якщо PC Class уже встановлено на учнівських ПК, натисніть «Знайти ПК». "
                         "Для першого запуску створіть шаблон на флешці.",
                         "If PC Class is already installed on the students' PCs, press “Find PCs”. "
                         "For the first start, create a template on a USB drive."),
    "class_make_kit": ("Створити шаблон", "Create a template"),
    "class_how": ("Як це працює?", "How does it work?"),
    "guide_1": ("Створіть шаблон на флешці", "Create a template on a USB drive"),
    "guide_1_text": ("Вкажіть PIN-код і папку для файлів. Програма сама покладе на флешку все потрібне.",
                     "Set a PIN and a folder for files. The app puts everything you need on the drive."),
    "guide_2": ("Встановіть PC Class на ПК учнів", "Install PC Class on the students' PCs"),
    "guide_2_text": ("На кожному ПК відкрийте на флешці папку PC Class і запустіть install.bat. "
                     "Першого разу Windows попросить дозвіл адміністратора.",
                     "On every PC open the PC Class folder on the drive and run install.bat. "
                     "The first time, Windows asks for administrator permission."),
    "guide_3": ("Знайдіть комп'ютери", "Find the computers"),
    "guide_3_text": ("Ваш комп'ютер має бути в тій самій мережі, кабелем або через Wi-Fi. Екрани з'являться в «Кабінеті».",
                     "Your computer must be on the same network, by cable or Wi-Fi. The screens appear in Classroom."),
    "guide_4": ("Проведіть урок", "Teach the lesson"),
    "guide_4_text": ("Виберіть екрани клацанням і натисніть потрібну дію: відкрити сайт, показати свій екран, "
                     "роздати файли чи заблокувати.",
                     "Click the screens you need and choose an action: open a site, share your screen, "
                     "send files or lock."),
    "class_open": ("Відкрити", "Open"),
    "class_files": ("Файли", "Files"),
    "class_lock": ("Заблокувати", "Lock"),
    "class_unlock": ("Розблокувати", "Unlock"),
    "class_refresh": ("Оновити", "Refresh"),
    "lock_look": ("Екран блокування в учнів", "Pupils' lock screen"),
    "look_monster": ("Монстрик", "Monster"),
    "look_text": ("Напис", "Text"),
    "look_color": ("Колір", "Colour"),
    "look_default": ("Увага на вчителя", "Eyes on the teacher"),
    "class_power": ("Живлення", "Power"),
    "class_restart": ("Перезавантажити", "Restart"),
    "class_shutdown": ("Вимкнути", "Shut down"),
    "class_wake": ("Увімкнути ({n})", "Turn on ({n})"),
    "class_close": ("Закрити всі програми", "Close all apps"),
    "wake_sent": ("Сигнал увімкнення надіслано: {n}. Запуск може тривати кілька хвилин.",
                  "Wake-up signal sent: {n}. Starting may take a few minutes."),
    "wake_unknown": ("Ці ПК програма ще не запам'ятала: {names}. Увімкніть їх один раз вручну.",
                     "The app does not know these PCs yet: {names}. Turn them on by hand once."),
    "ask_close_apps": ("Закрити всі програми на вибраних ПК ({n})? Якщо робота не збережена, програма спитає учня.",
                       "Close all apps on the selected PCs ({n})? An app with unsaved work will ask the student."),
    "close_sent": ("Програми закриваються: {n} ПК.", "Closing apps: {n} PCs."),
    "files_send": ("Розіслати файли", "Send files"),
    "files_collect": ("Зібрати роботи", "Collect work"),
    "collect_from": ("Звідки на кожному ПК", "Where on each PC"),
    "collect_today": ("Лише сьогоднішні файли", "Only today's files"),
    "collect_to": ("Куди зберегти", "Save to"),
    "collect_dir": ("Роботи учнів", "Student work"),
    "collect_go": ("Зібрати", "Collect"),
    "collect_now": ("Збираю роботи: {ok} з {n} ПК, {size}", "Collecting work: {ok} of {n} PCs, {size}"),
    "collect_done": ("Зібрано файлів: {files}, з ПК: {n}.", "Files collected: {files}, from PCs: {n}."),
    "collect_empty": ("Немає файлів: {names}.", "No files: {names}."),
    "collect_bad": ("Не вдалося прочитати файлів: {n}.", "Files that could not be read: {n}."),
    "err_no_folder": ("Немає такої папки. Перевірте шлях.",
                      "There is no such folder. Check the path."),
    "err_many_files": ("Забагато файлів у папці. Позначте «Лише сьогоднішні файли» або виберіть меншу папку.",
                       "Too many files in the folder. Tick “Only today's files” or choose a smaller folder."),
    "err_read": ("Файл не читається. Закрийте його на ПК учня й повторіть.",
                 "The file cannot be read. Close it on the student's PC and try again."),
    "kit_wake": ("Підготувати ПК до ввімкнення через мережу", "Prepare the PCs to be turned on over the network"),
    "legacy": ("тестова збірка для старих Windows", "test build for older Windows"),
    "class_remove": ("Прибрати зі списку", "Remove from list"),
    "class_add_prompt": ("IP або діапазон, наприклад 192.168.1.21-30:", "IP or range, e.g. 192.168.1.21-30:"),
    "class_selected": ("Вибрано: {n}", "Selected: {n}"),
    "class_hint": ("Клац — вибрати, двічі — відкрити, права кнопка — перейменувати. Екрани можна міняти місцями мишею.",
                   "Click to select, double-click to open, right-click to rename. Drag a screen to swap places."),
    "class_view": ("Відкрити екран", "Open the screen"),
    "class_rename": ("Перейменувати…", "Rename…"),
    "rename_title": ("Назва комп'ютера", "Computer name"),
    "rename_prompt": ("Назву видно лише вам. Порожнє поле поверне «{name}».",
                      "Only you see this name. Leave it empty to restore “{name}”."),
    "class_show": ("Мій екран", "My screen"),
    "class_show_stop": ("Зупинити показ", "Stop sharing"),
    "show_title": ("Показати ваш екран ({n})", "Share your screen ({n})"),
    "show_mode": ("Показ вашого екрана", "Sharing your screen"),
    "show_ask": ("Запитувати", "Ask"),
    "show_full": ("На весь екран", "Full screen"),
    "show_window": ("У вікні", "In a window"),
    "show_full_hint": ("На весь екран: учні лише дивляться", "Full screen: students only watch"),
    "show_window_hint": ("У вікні: учні можуть повторювати за вами", "In a window: students can follow along"),
    "show_never_ask": ("Не запитувати більше (змінити можна в налаштуваннях)",
                       "Don't ask again (you can change this in Settings)"),
    "show_start": ("Показати", "Share"),
    "show_on": ("Учні бачать ваш екран: {n}", "Students see your screen: {n}"),
    "show_stop": ("Зупинити", "Stop"),
    "teacher_screen": ("Екран учителя", "Teacher's screen"),
    "class_say": ("Повідомлення", "Message"),
    "say_title": ("Повідомлення й таймер ({n})", "Message and timer ({n})"),
    "say_text": ("Повідомлення", "Message"),
    "say_timer": ("Таймер, хвилин", "Timer, minutes"),
    "say_sent": ("Надіслано на {n} ПК.", "Sent to {n} PCs."),
    "warn_say": ("Напишіть повідомлення або вкажіть час таймера.", "Type a message or set the timer."),
    "warn_minutes": ("Вкажіть від 0,5 до 300 хвилин.", "Enter 0.5 to 300 minutes."),
    "say_from": ("Повідомлення від учителя", "Message from the teacher"),
    "say_ok": ("Зрозуміло", "Got it"),
    "timer_left": ("Таймер {time}", "Timer {time}"),
    "timer_stop": ("Зупинити таймер", "Stop the timer"),
    "timer_over": ("Час вийшов", "Time is up"),
    "err_old": ("На ПК стара версія PC Class. Оновіть її: «Живлення» → «Оновити програму».",
                "This PC has an old version of PC Class. Update it: Power → Update the app."),
    "ask_restart": ("Перезавантажити вибрані ПК ({n})? Незбережена робота учнів втратиться.",
                    "Restart the selected PCs ({n})? Students' unsaved work will be lost."),
    "ask_shutdown": ("Вимкнути вибрані ПК ({n})? Незбережена робота учнів втратиться.",
                     "Shut down the selected PCs ({n})? Students' unsaved work will be lost."),
    "open_title": ("Відкрити на вибраних ПК ({n})", "Open on the selected PCs ({n})"),
    "open_prompt": ("Посилання або назва програми", "Link or program name"),
    "row_connecting": ("з'єднання…", "connecting…"),
    "row_online": ("на зв'язку", "online"),
    "row_offline": ("Немає зв'язку. Програма під'єднається сама, щойно ПК озветься.",
                    "Offline. The app will reconnect as soon as the PC replies."),
    "row_denied": ("ПК налаштовано під іншого вчителя. Запустіть на ньому install.bat зі своєї флешки.",
                   "This PC is set up for another teacher. Run install.bat from your own USB drive on it."),
    "err_screen": ("Екран недоступний. Можливо, на ПК відкрито вхід у Windows або запит дозволу.",
                   "The screen is unavailable. The PC may be showing the sign-in screen or a permission prompt."),
    "err_open": ("Не вдалося відкрити. Перевірте, чи ця програма є на ПК і чи правильна адреса.",
                 "Could not open it. Check that the PC has this program and the address is right."),
    "err_command": ("Команда не виконалася. Повторіть; якщо не допоможе, оновіть PC Class на цьому ПК.",
                    "The command failed. Try again; if that does not help, update PC Class on this PC."),
    "watching": ("Вчитель бачить екран", "The teacher can see this screen"),
    "control": ("Учитель може бачити екран і керувати цим ПК", "The teacher can see the screen and control this PC"),
    "kit_mode": ("Що дозволити на учнівських ПК", "What to allow on students' PCs"),
    "kit_files_only": ("Лише файли", "Files only"),
    "kit_control": ("Файли й керування", "Files and control"),
    "home_send": ("На один ПК", "To one PC"),
    "home_recv": ("Отримати", "Receive"),
    "home_group": ("На кілька ПК", "To several PCs"),
    "tip_settings": ("Налаштування", "Settings"),
    "what": ("Що переносити", "What to transfer"),
    "programs_list": ("Список встановлених програм", "List of installed programs"),
    "other_items": ("Інші папки й файли", "Other folders and files"),
    "tip_add_folder": ("Додати папку", "Add folder"),
    "tip_add_files": ("Додати файли", "Add files"),
    "tip_remove": ("Прибрати вибране", "Remove selected"),
    "folder_tag": ("[папка]", "[folder]"),
    "where_send": ("Куди надіслати", "Send to"),
    "pc_or_ip": ("Комп'ютер або IP", "Computer or IP"),
    "code": ("Код", "Code"),
    "tip_find": ("Знайти комп'ютери", "Find computers"),
    "btn_send": ("Надіслати", "Send"),
    "btn_cancel": ("Скасувати", "Cancel"),
    "searching": ("Пошук…", "Searching…"),
    "not_found_single": ("Комп'ютер не знайдено — введіть IP вручну.", "No computers found — enter the IP manually."),
    "preparing": ("Підготовка…", "Preparing…"),
    "found_files": ("{n} файлів, {size}. Підключення…", "{n} files, {size}. Connecting…"),
    "sent_done": ("Готово: передано {n} файлів ({size}) за {time}.", "Done: {n} files ({size}) sent in {time}."),
    "skipped_n": (" Пропущено: {n}.", " Skipped: {n}."),
    "send_cancelled": ("Передачу скасовано.", "Transfer cancelled."),
    "conn_broken": ("Передачу перервано. {err}",
                    "The transfer was interrupted. {err}"),
    "warn_pick_pc": ("Виберіть комп'ютер або введіть його IP-адресу.", "Choose a computer or enter its IP address."),
    "warn_code": ("Введіть 4-значний код з екрана іншого ПК.", "Enter the 4-digit code shown on the other PC."),
    "warn_pick_items": ("Виберіть хоча б одну папку або файл.", "Select at least one folder or file."),
    "progress": ("{done} з {total}   ·   {speed}/с   ·   залишилось ~{eta}",
                 "{done} of {total}   ·   {speed}/s   ·   ~{eta} left"),
    "save_to": ("Куди зберігати", "Save to"),
    "tip_change_folder": ("Змінити папку", "Change folder"),
    "spread": ("Розкласти по стандартних папках цього ПК", "Put standard folders into this PC's own folders"),
    "waiting": ("Очікування…", "Waiting…"),
    "port_busy": ("PC Class уже працює на цьому ПК. Закрийте іншу копію або перезавантажте ПК.",
                  "PC Class is already running on this PC. Close the other copy or restart the PC."),
    "receiving": ("Отримання від {name}: {n} файлів, {size}…", "Receiving from {name}: {n} files, {size}…"),
    "recv_done": ("Готово: отримано {n} файлів ({size}) за {time}.", "Done: {n} files ({size}) received in {time}."),
    "dup_n": (" Уже були на цьому ПК: {n}.", " Already on this PC: {n}."),
    "bad_n": (" Не передано: {n}.", " Not transferred: {n}."),
    "tip_open_folder": ("Відкрити папку", "Open folder"),
    "recv_default_dir": ("Перенесені дані", "Transferred data"),
    "what_group": ("Що розіслати", "What to send"),
    "where_group": ("Куди на кожному ПК", "Where on each PC"),
    "other_folder": ("Інша папка", "Other folder"),
    "computers": ("Комп'ютери", "Computers"),
    "tip_select_all": ("Позначити всі", "Select all"),
    "tip_clear": ("Очистити список", "Clear list"),
    "tip_add_ip": ("Додати IP або діапазон (192.168.1.21-30)", "Add IP or range (192.168.1.21-30)"),
    "no_pcs": ("Немає комп'ютерів", "No computers"),
    "btn_group_send": ("Розіслати", "Send"),
    "found_n": ("Знайдено: {n}", "Found: {n}"),
    "not_found_group": ("Комп'ютери не знайдено — додайте IP вручну.", "No computers found — add IPs manually."),
    "warn_ip": ("Введіть IP-адресу або діапазон, наприклад 192.168.1.21-30.",
                "Enter an IP address or range, e.g. 192.168.1.21-30."),
    "warn_add_items": ("Додайте папку або файли.", "Add a folder or files."),
    "warn_path": ("Вкажіть повний шлях до папки, наприклад C:\\Урок.", "Enter a full folder path, e.g. C:\\Lesson."),
    "warn_pick_pcs": ("Позначте хоча б один комп'ютер.", "Select at least one computer."),
    "warn_group_code": ("Введіть 4-значний груповий код.", "Enter the 4-digit group code."),
    "row_waiting": ("очікування", "waiting"),
    "row_done": ("готово", "done"),
    "row_error": ("помилка", "error"),
    "row_cancelled": ("скасовано", "cancelled"),
    "no_files": ("Немає файлів для передачі.", "No files to send."),
    "group_sending": ("{n} файлів, {size}. Розсилка…", "{n} files, {size}. Sending…"),
    "group_progress": ("Готово {ok} з {n}", "Done {ok} of {n}"),
    "group_errors": ("   ·   помилок: {n}", "   ·   errors: {n}"),
    "group_done": ("Розіслано на {ok} з {n} ПК за {time}.", "Sent to {ok} of {n} PCs in {time}."),
    "group_cancelled": ("Розсилку скасовано.", "Sending cancelled."),
    "default_lesson_path": ("C:\\Урок", "C:\\Lesson"),
    "settings": ("Налаштування", "Settings"),
    "language": ("Мова", "Language"),
    "theme": ("Тема", "Theme"),
    "theme_light": ("Світла", "Light"),
    "theme_dark": ("Темна", "Dark"),
    "theme_system": ("Як у системі", "System"),
    "recv_folder": ("Папка для отриманих файлів", "Folder for received files"),
    "group_code": ("Груповий PIN-код", "Group PIN"),
    "default_code_hint": ("1234 — стандартний код, його знають усі. Краще встановити свій.",
                          "1234 is the default code and everyone knows it. Better set your own."),
    "lock": ("Захистити налаштування цим PIN-кодом", "Protect settings with this PIN"),
    "lock_needs_code": ("Щоб захистити налаштування, введіть PIN-код.", "Enter a PIN to protect the settings."),
    "ask_pin": ("Введіть PIN-код:", "Enter the PIN:"),
    "wrong_pin": ("Невірний PIN-код.", "Wrong PIN."),
    "kit_desc": ("Створіть папку на флешці й запустіть install.bat на кожному ПК: програма встановиться "
                 "вже з цими налаштуваннями.",
                 "Create a folder on a USB drive and run install.bat on every PC: the app installs "
                 "with these settings already applied."),
    "kit_create": ("Створити…", "Create…"),
    "kit_pick": ("Куди зберегти шаблон (наприклад, флешка)", "Where to save the template (e.g. a USB drive)"),
    "kit_download": ("Завантаження інсталятора… {pct}%", "Downloading the installer… {pct}%"),
    "kit_done": ("Готово. Запустіть install.bat на кожному ПК.", "Done. Run install.bat on every PC."),
    # вікно, яке install.bat показує, якщо щось пішло не так (HELP_PS1)
    "bat_code": ("Код для довідки", "Code for reference"),
    "bat_title": ("PC Class: встановлення", "PC Class: installation"),
    "bat_nosetup": ("Поруч з install.bat немає файлу PC-Class-Setup.exe.\n\nЗавантажте його зі сторінки програми на "
                    "GitHub і покладіть у цю папку.",
                    "PC-Class-Setup.exe is not next to install.bat.\n\nDownload it from the app page on GitHub and "
                    "put it in this folder."),
    "bat_busy": ("PC Class ще працює у фоні або її перевіряє антивірус.\n\nПерезавантажте цей ПК і запустіть "
                 "install.bat ще раз. Якщо програма вже була встановлена, попередня версія лишилася на місці.",
                 "PC Class is still running in the background, or an antivirus is checking it.\n\nRestart this PC and "
                 "run install.bat again. If the app was already installed, the previous version is still in place."),
    "bat_blocked": ("Захист Windows або антивірус заборонив запуск інсталятора. PC Class не має цифрового підпису, "
                    "тому захист її не знає.\n\nДочекайтеся кінця перевірки антивірусом і запустіть install.bat ще раз. "
                    "Якщо не допоможе, відкрийте на GitHub розділ «Windows або антивірус блокує програму».",
                    "Windows protection or an antivirus blocked the installer. PC Class has no digital signature, so the "
                    "protection does not know it.\n\nWait for the antivirus scan to finish and run install.bat again. "
                    "If that does not help, see “Windows or an antivirus blocks the app” on GitHub."),
    "bat_failed": ("PC Class не встановилася.\n\nПеревірте, чи вистачає місця на диску C, перезавантажте ПК і запустіть "
                   "install.bat ще раз.",
                   "PC Class was not installed.\n\nCheck the free space on drive C, restart the PC and run install.bat "
                   "again."),
    "bat_firewall": ("PC Class встановлено, але дозволу для мережі немає: у вікні Windows не натиснули «Так».\n\n"
                     "Учитель може не побачити цей ПК. Запустіть install.bat ще раз і надайте дозвіл.",
                     "PC Class is installed, but it has no network permission: Yes was not pressed in the Windows "
                     "prompt.\n\nThe teacher may not see this PC. Run install.bat again and allow it."),
    "kit_no_setup": ("Шаблон створено, але без інсталятора. {err} Або покладіть у цю папку PC-Class-Setup.exe версії {v} чи новішої.",
                     "The template is ready, but without the installer. {err} Or put PC-Class-Setup.exe version {v} or newer in this folder."),
    "kit_failed": ("Шаблон не створено. {err}",
                   "The template was not created. {err}"),
    "autostart": ("Запускати прийом разом із Windows", "Start receiving with Windows"),
    "version": ("Версія {v}", "Version {v}"),
    "save": ("Зберегти", "Save"),
    "code_4": ("Код має складатися з 4 цифр.", "The code must be 4 digits."),
    "ask_stop_recv": ("Зупинити отримання?", "Stop receiving?"),
    "ask_close": ("Передача ще триває. Закрити програму?", "A transfer is in progress. Close the app?"),
    "pick_folder": ("Виберіть папку", "Choose a folder"),
    "pick_files": ("Виберіть файли", "Choose files"),
    "pick_dest": ("Куди зберігати отримані файли", "Where to save received files"),
    "tab_settings": ("Налаштування", "Settings"),
    "tab_about": ("Про програму", "About"),
    "about_desc": ("Переносить папки й файли між комп'ютерами локальною мережею та показує екрани "
                   "комп'ютерів кабінету: можна відкрити посилання чи програму, заблокувати екран, вимкнути ПК.",
                   "Moves folders and files between computers on a local network and shows the screens of classroom "
                   "PCs: open a link or a program, lock the screen, shut a PC down."),
    "author": ("Автор", "Author"),
    "author_name": ("Олександр Мрочко", "Oleksandr Mrochko"),
    "github_page": ("Сторінка програми на GitHub", "App page on GitHub"),
    "updates": ("Оновлення", "Updates"),
    "check_updates": ("Перевірити оновлення", "Check for updates"),
    "checking": ("Перевірка…", "Checking…"),
    "up_to_date": ("У вас найновіша версія.", "You have the latest version."),
    "update_available": ("Доступна нова версія {v}", "New version {v} is available"),
    "btn_update": ("Оновити", "Update"),
    "downloading": ("Завантаження оновлення… {pct}%", "Downloading the update… {pct}%"),
    "installing": ("Встановлення… Програма перезапуститься.", "Installing… The app will restart."),
    "update_failed": ("Оновлення не встановлено. {err}",
                      "The update was not installed. {err}"),
    "check_failed": ("Оновлення не перевірено. {err}",
                     "Could not check for updates. {err}"),
    # захист передачі (secure.py)
    "err_pause": ("Забагато невірних PIN-кодів. Зачекайте хвилину й повторіть.",
                  "Too many wrong PINs. Wait a minute and try again."),
    "err_no_key": ("Цей ПК не знає вашого ключа. Введіть PIN або встановіть на ньому свій шаблон.",
                   "This PC does not know your key. Enter the PIN or install your template on it."),
    "err_need_code": ("Потрібен PIN. Цей ПК не знає вашого ключа, тож введіть його код.",
                      "A PIN is needed. This PC does not know your key, so enter its code."),
    "err_old_files": ("ПК не прийняв з'єднання. Найімовірніше, там стара версія PC Class: оновіть її.",
                      "The PC did not accept the connection. It probably has an old version of PC Class: update it."),
    "err_old_sender": ("На вашому ПК стара версія PC Class. Оновіть її, щоб надсилати файли.",
                       "Your PC has an old version of PC Class. Update it to send files."),
    "err_place_pin": ("За PIN файли сюди не приймаються. Виберіть Робочий стіл, Документи або папку прийому. "
                      "В інші папки надсилає лише вчитель зі своїм ключем.",
                      "Files are not accepted here with a PIN. Choose Desktop, Documents or the receiving folder. "
                      "Only a teacher with the key can send to other folders."),
    "err_no_crypto": ("Немає бібліотеки для захисту файлів. Установіть її командою: pip install cryptography",
                      "The library that protects files is missing. Install it with: pip install cryptography"),
    "log_pause": ("Забагато невірних кодів, пауза ({name})", "Too many wrong codes, paused ({name})"),
    "kit_own_code": ("Введіть свій PIN-код: стандартний 1234 знають усі.",
                     "Enter your own PIN: everyone knows the default 1234."),
    # системні помилки (errors.py): перше речення — що сталося, далі — що зробити
    "details": ("Подробиці", "Details"),
    "copy": ("Скопіювати", "Copy"),
    "why_missing": ("Файл або папку не знайдено. Перевірте, чи їх не перемістили й чи флешка вставлена.",
                    "The file or folder was not found. Check that it was not moved and the USB drive is plugged in."),
    "why_access": ("Windows не дозволяє доступ до цієї папки. Виберіть іншу, наприклад «Документи».",
                   "Windows denies access to this folder. Choose another one, such as Documents."),
    "why_in_use": ("Файл зайнятий іншою програмою. Закрийте програму, у якій він відкритий, і повторіть.",
                   "The file is in use by another program. Close that program and try again."),
    "why_readonly": ("Диск захищений від запису. Зніміть захист на флешці або виберіть інше місце.",
                     "The drive is write-protected. Remove the protection or choose another place."),
    "why_drive": ("Диск або флешка не відповідає. Вийміть і вставте флешку ще раз або візьміть іншу.",
                  "The drive is not responding. Plug the USB drive in again or use another one."),
    "why_disk": ("На диску не вистачає місця. Видаліть зайве або виберіть інший диск.",
                 "The disk is full. Free some space or choose another disk."),
    "why_long": ("Назва файлу або шлях задовгі. Скоротіть назви папок або виберіть папку ближче до диска C.",
                 "The file name or path is too long. Shorten the folder names or choose a folder closer to drive C."),
    "why_broken": ("Файл інсталятора пошкоджений. Завантажте його ще раз.",
                   "The installer file is damaged. Download it again."),
    "why_declined": ("Дозвіл адміністратора не надано. Повторіть і натисніть «Так» у вікні Windows.",
                     "Administrator permission was not given. Try again and press Yes in the Windows prompt."),
    "why_antivirus": ("Файл заблокував антивірус. Дочекайтеся кінця перевірки або додайте PC Class до винятків.",
                      "The antivirus blocked the file. Wait for the scan to finish or add PC Class to its exceptions."),
    "why_policy": ("Захист Windows заборонив запуск. На ПК увімкнено керування програмами: зверніться до того, "
                   "хто його обслуговує.",
                   "Windows protection blocked the program. App control is on: ask whoever maintains this PC."),
    "why_port": ("PC Class уже працює на цьому ПК. Закрийте іншу копію, зокрема в іншому обліковому записі Windows, "
                 "або перезавантажте ПК.",
                 "PC Class is already running on this PC. Close the other copy, including one under another Windows "
                 "account, or restart the PC."),
    "why_network": ("ПК не під'єднаний до мережі. Перевірте кабель або Wi-Fi.",
                    "The PC is not connected to a network. Check the cable or Wi-Fi."),
    "why_refused": ("На іншому ПК не запущено PC Class. Відкрийте там програму й повторіть.",
                    "PC Class is not running on the other PC. Open it there and try again."),
    "why_timeout": ("Інший ПК не відповідає. Перевірте, чи він увімкнений і чи в тій самій мережі.",
                    "The other PC is not responding. Check that it is on and in the same network."),
    "why_lost": ("Зв'язок з іншим ПК обірвався. Перевірте мережу й повторіть.",
                 "The connection to the other PC was lost. Check the network and try again."),
    "why_internet": ("Немає зв'язку з інтернетом. Перевірте під'єднання й повторіть.",
                     "No internet connection. Check it and try again."),
    "why_github": ("GitHub зараз не віддає файл. Спробуйте за кілька хвилин.",
                   "GitHub is not serving the file right now. Try again in a few minutes."),
    "why_github_busy": ("GitHub тимчасово обмежив запити з вашої мережі. Спробуйте за годину.",
                        "GitHub is limiting requests from your network. Try again in an hour."),
    "why_clock": ("Безпечне з'єднання не встановлено. Перевірте дату й час на ПК. Якщо вони правильні, "
                  "доступ обмежує мережа закладу.",
                  "A secure connection could not be made. Check the date and time on the PC. If they are right, "
                  "the school network is limiting access."),
    "why_memory": ("ПК не вистачає пам'яті. Закрийте зайві програми й повторіть.",
                   "The PC is out of memory. Close some programs and try again."),
    "why_data": ("Отримано пошкоджені дані. Повторіть; якщо не допоможе, оновіть PC Class на обох ПК.",
                 "The data received is damaged. Try again; if that fails, update PC Class on both PCs."),
    "why_unknown": ("Сталася неочікувана помилка. Повторіть або перезапустіть PC Class.",
                    "Something unexpected happened. Try again or restart PC Class."),
    "why_update": ("Оновлення не встановилося. Попередня версія працює далі. Перезавантажте цей ПК і повторіть.",
                   "The update was not installed. The previous version still works. Restart this PC and try again."),
    "not_saved": ("Налаштування не збереглися. {err}", "The settings were not saved. {err}"),
    "upd_loading": ("Оновлюється", "Updating"),
    "upd_same": ("Найновіша версія", "Latest version"),
    "upd_busy": ("ПК зайнятий передачею файлів. Повторіть оновлення пізніше.",
                 "The PC is busy transferring files. Try the update later."),
    "err_changed": ("Файл змінився під час збору. Зберіть роботи ще раз.",
                    "The file changed while being collected. Collect the work again."),
    "err_in_use": ("Файл відкритий у програмі. Закрийте її на ПК учня.",
                   "The file is open in a program. Close it on the student's PC."),
    "err_proxy": ("На цьому ПК уже налаштовано проксі. Обмежити інтернет через PC Class не можна.",
                  "This PC already uses a proxy, so PC Class cannot limit its internet."),
    "row_refused": ("PC Class не запущено. Відкрийте програму на цьому ПК.",
                    "PC Class is not running. Open it on this PC."),
    "row_timeout": ("ПК не відповідає. Перевірте, чи він увімкнений і в тій самій мережі. Якщо так, запустіть на "
                    "ньому install.bat ще раз: він дозволить PC Class у брандмауері.",
                    "The PC is not responding. Check that it is on and in the same network. If it is, run install.bat "
                    "on it again: it allows PC Class in the firewall."),
    "row_exit": ("З PC Class вийшли за PIN-кодом о {time}. Відкрийте програму на цьому ПК.",
                 "PC Class was closed with the PIN at {time}. Open it on this PC."),
    "row_off": ("ПК вимкнено", "The PC is off"),
    "row_update": ("Оновлюється. ПК повернеться за хвилину-дві.", "Updating. The PC will be back in a minute or two."),
    "row_lost": ("Зв'язок раптово зник о {time}. Перевірте цей ПК: програму могли закрити, або зник кабель чи живлення.",
                 "The connection was suddenly lost at {time}. Check this PC: the app may have been closed, or the cable "
                 "or power is off."),
    "row_killed": ("PC Class закрили о {time}. ПК увімкнений, але програма не працює: запустіть її там.",
                   "PC Class was closed at {time}. The PC is on, but the app is not running: start it there."),
    "note_closed": ("PC Class закрили о {time}. Програма вже працює знову.",
                    "PC Class was closed at {time}. It is already running again."),
    # ключ учителя
    "key_title": ("Ключ учителя", "Teacher's key"),
    "key_hint": ("Для другого ноутбука або другого вчителя: ті самі ПК без нового шаблону.",
                 "For a second laptop or a second teacher: the same PCs without a new template."),
    "key_save": ("Зберегти у файл…", "Save to a file…"),
    "key_load": ("Взяти з файлу…", "Load from a file…"),
    "key_file": ("PC Class ключ", "PC Class key"),
    "key_warn": ("Разом із ключем переносяться PIN і список ПК. Хто має цей файл, керує всім класом, тому не лишайте "
                 "його учням.",
                 "The PIN and the list of PCs move together with the key. Whoever has this file controls the class, so "
                 "keep it away from students."),
    "key_saved": ("Ключ збережено. Відкрийте цей файл на іншому ноутбуці: Налаштування → Ключ учителя → Взяти з файлу.",
                  "The key is saved. Open this file on the other laptop: Settings → Teacher's key → Load from a file."),
    "key_loaded": ("Готово. ПК кабінету під'єднаються самі.", "Done. The classroom PCs will connect by themselves."),
    "key_bad": ("Це не файл ключа PC Class. Виберіть файл, збережений кнопкою «Зберегти у файл».",
                "This is not a PC Class key file. Choose a file saved with “Save to a file”."),
    "key_replace": ("На цьому ноутбуці вже є інший ключ. Після заміни ПК, налаштовані його шаблоном, не під'єднаються. "
                    "Замінити?",
                    "This laptop already has another key. After replacing it, PCs set up with its template will not "
                    "connect. Replace it?"),
    "row_network": ("Немає мережі. Перевірте кабель або Wi-Fi на своєму ПК.",
                    "No network. Check the cable or Wi-Fi on your own PC."),
    # обмеження інтернету
    "class_net": ("Інтернет", "Internet"),
    "net_limit": ("Обмежити інтернет…", "Limit the internet…"),
    "net_back": ("Повернути інтернет", "Restore the internet"),
    "net_title": ("Обмежити інтернет ({n})", "Limit the internet ({n})"),
    "net_sites": ("Лише дозволені сайти", "Allowed sites only"),
    "net_off": ("Вимкнути повністю", "Turn off completely"),
    "net_list": ("Сайти, кожен з нового рядка", "Sites, one per line"),
    "net_time": ("На скільки хвилин", "For how many minutes"),
    "net_go": ("Обмежити", "Limit"),
    "net_done": ("Інтернет обмежено до {time}, ПК: {n}.", "Internet limited until {time}, PCs: {n}."),
    "net_restored": ("Інтернет повернуто, ПК: {n}.", "Internet restored, PCs: {n}."),
    "net_naurok": ("На Урок", "Na Urok"),
    "net_vseosvita": ("Всеосвіта", "Vseosvita"),
    "net_forms": ("Google Форми", "Google Forms"),
    "net_kahoot": ("Kahoot", "Kahoot"),
    "warn_sites": ("Додайте хоча б один сайт, наприклад naurok.com.ua.", "Add at least one site, e.g. naurok.com.ua."),
    "warn_site": ("Не схоже на адресу сайту: {site}", "This does not look like a site address: {site}"),
    "warn_net_minutes": ("Вкажіть від 1 до 300 хвилин.", "Enter 1 to 300 minutes."),
    "net_note_off": ("Учитель вимкнув інтернет до {time}", "The teacher turned the internet off until {time}"),
    "net_note_sites": ("До {time} працюють лише дозволені сайти", "Only allowed sites work until {time}"),
    "net_note_on": ("Інтернет знову працює", "The internet is back"),
    # після збору робіт
    "collect_after": ("Після збору", "Afterwards"),
    "collect_keep": ("Залишити роботи на ПК", "Keep the work on the PCs"),
    "collect_erase": ("Перемістити в Кошик", "Move to Recycle Bin"),
    "ask_erase": ("Після збору файли з папки «{place}» перемістяться в Кошик на вибраних ПК ({n}). "
                  "Файл прибирається лише тоді, коли його копія вже є у вас. Продовжити?",
                  "After collecting, files from “{place}” will go to the Recycle Bin on the selected PCs ({n}). "
                  "A file is removed only when you already have its copy. Continue?"),
    "ask_erase_all": ("Увага: «Лише сьогоднішні файли» вимкнено, тож це стосується всіх файлів у папці.",
                      "Note: “Only today's files” is off, so this applies to every file in the folder."),
    "collect_erased": ("Зібрані файли переміщено в Кошик на ПК учнів.",
                       "The collected files are in the Recycle Bin on the students' PCs."),
    "clean_btn": ("Прибрати з ПК учнів…", "Remove from students' PCs…"),
    "clean_title": ("Прибрати перевірені роботи", "Remove checked work"),
    "clean_text": ("Виберіть збір. Його файли перемістяться в Кошик на ПК учнів, а ваші копії лишаться.",
                   "Choose a collection. Its files will go to the Recycle Bin on the students' PCs; your copies stay."),
    "clean_row": ("{time}   ·   {place}   ·   файлів: {n}   ·   ПК: {pcs}", "{time}   ·   {place}   ·   files: {n}   ·   PCs: {pcs}"),
    "clean_go": ("Перемістити в Кошик", "Move to Recycle Bin"),
    "clean_no_copy": ("Вашої копії цих робіт уже немає в папці:\n{path}\n\nУсе одно прибрати їх з ПК учнів?",
                      "Your copy of this work is no longer in the folder:\n{path}\n\nRemove it from the students' PCs anyway?"),
    "clean_now": ("Прибираю: {ok} з {n} ПК", "Removing: {ok} of {n} PCs"),
    "clean_done": ("Переміщено в Кошик: {n}.", "Moved to the Recycle Bin: {n}."),
    "clean_left": ("Лишилося: {n}. Ці файли відкриті в програмах або змінилися після збору.",
                   "Still there: {n}. These files are open or have changed since they were collected."),
    "clean_off": ("Не на зв'язку: {names}. Їх можна прибрати пізніше.", "Offline: {names}. You can remove these later."),
    "err_gone": ("Файлу вже немає на ПК учня.", "The file is no longer on the student's PC."),
    "collect_kept": ("Лишилося на ПК учнів: {n}. Ці файли відкриті в програмах, змінилися або на ПК стара версія "
                     "PC Class.",
                     "Still on the students' PCs: {n}. These files are open, have changed, or the PC has an old "
                     "version of PC Class."),
    "icons_credit": ("Іконки: Lucide (ISC)", "Icons: Lucide (ISC)"),
    "tip_close": ("Закрити", "Close"),
}
LANGS = ("uk", "en")
LANG = "uk"


def t(key, **kw):
    """Переклад за ключем; невідомий ключ повертається як є (готовий текст)."""
    pair = STRINGS.get(key)
    if pair is None:
        return key
    text = pair[LANGS.index(LANG)] if LANG in LANGS else pair[0]
    return text.format(**kw) if kw else text


def system_language():
    if sys.platform == "win32":
        try:
            lang_id = ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF
            return "uk" if lang_id == 0x22 else "en"
        except Exception:
            return "uk"
    import locale
    loc = (locale.getlocale()[0] or os.environ.get("LANG", "")).lower()
    return "uk" if loc.startswith("uk") else "en"



class Cancelled(Exception):
    pass


class TransferError(Exception):
    """Текст уже зрозумілий користувачеві; details — технічний опис для «Подробиць»."""

    def __init__(self, text, details=""):
        super().__init__(text)
        self.details = details


# ---------------------------------------------------------------- утиліти

_folder_cache = {}


def known_folder(key):
    """Справжній шлях до стандартної папки (враховує OneDrive і перенесення)."""
    if key in _folder_cache:
        return _folder_cache[key]
    _label, guid, fallback = STD_INFO[key]
    path = None
    if sys.platform == "win32":
        try:
            class GUID(ctypes.Structure):
                _fields_ = [("Data1", ctypes.c_ulong), ("Data2", ctypes.c_ushort),
                            ("Data3", ctypes.c_ushort), ("Data4", ctypes.c_ubyte * 8)]
            g = GUID()
            ctypes.oledll.ole32.CLSIDFromString(ctypes.c_wchar_p(guid), ctypes.byref(g))
            p = ctypes.c_wchar_p()
            if ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(g), 0, None, ctypes.byref(p)) == 0:
                path = Path(p.value)
                ctypes.windll.ole32.CoTaskMemFree(p)
        except Exception:
            path = None
    if path is None:
        path = Path.home() / fallback
    _folder_cache[key] = path
    return path


def installed_programs_text():
    lines = [t("programs_title", host=socket.gethostname()), ""]
    if sys.platform != "win32":
        return "\n".join(lines + [t("programs_only_windows")])
    import winreg
    roots = [
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"),
        (winreg.HKEY_CURRENT_USER, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
    ]

    def val(key, name):
        try:
            return winreg.QueryValueEx(key, name)[0]
        except OSError:
            return ""

    found = {}
    for root, path in roots:
        try:
            key = winreg.OpenKey(root, path)
        except OSError:
            continue
        with key:
            for i in range(winreg.QueryInfoKey(key)[0]):
                try:
                    with winreg.OpenKey(key, winreg.EnumKey(key, i)) as sub:
                        name = str(val(sub, "DisplayName")).strip()
                        if not name or val(sub, "SystemComponent") == 1 or val(sub, "ParentKeyName"):
                            continue
                        found[name] = (str(val(sub, "DisplayVersion")), str(val(sub, "Publisher")))
                except OSError:
                    continue
    for name in sorted(found, key=str.lower):
        ver, pub = found[name]
        extra = " · ".join(x for x in (ver, pub) if x)
        lines.append(f"{name}" + (f"  ({extra})" if extra else ""))
    lines += ["", t("programs_total", n=len(found))]
    return "\n".join(lines)


def human_size(n):
    n = float(n)
    units = t("size_units").split()
    for unit in units:
        if n < 1024 or unit == units[-1]:
            return f"{n:.0f} {unit}" if unit == units[0] else f"{n:.1f} {unit}"
        n /= 1024


def human_time(s):
    s = int(s)
    if s < 60:
        return t("sec", n=max(s, 1))
    if s < 3600:
        return t("min", n=s // 60)
    return t("hour", h=s // 3600, m=s % 3600 // 60)


def local_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


def clean_name(name):
    bad = '<>:"/\\|?*'
    name = "".join("_" if ch in bad or ord(ch) < 32 else ch for ch in str(name)).strip(" .")
    return name[:60] or t("other_pc")


def safe_join(base, rel):
    parts = [clean_name(p) for p in str(rel).replace("\\", "/").split("/") if p not in ("", ".", "..")]
    if not parts:
        raise TransferError(t("err_empty_path"))
    target = Path(base).joinpath(*parts)
    if Path(base).resolve() not in target.resolve().parents:
        raise TransferError(t("err_bad_path"))
    return target


def unique_path(p):
    i = 2
    cand = p
    while cand.exists():
        cand = p.with_name(f"{p.stem} ({i}){p.suffix}")
        i += 1
    return cand


def open_folder(path):
    try:
        if sys.platform == "win32":
            os.startfile(path)
        elif sys.platform == "darwin":
            subprocess.Popen(["open", path])
        else:
            subprocess.Popen(["xdg-open", path])
    except Exception:
        pass


# ---------------------------------------------------------------- протокол

def send_msg(sock, obj):
    data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
    sock.sendall(struct.pack("!I", len(data)) + data)


def recv_exact(sock, n):
    buf = bytearray()
    while len(buf) < n:
        chunk = sock.recv(min(n - len(buf), CHUNK))
        if not chunk:
            raise ConnectionError(t("err_conn_lost"))
        buf += chunk
    return bytes(buf)


def recv_msg(sock):
    n = struct.unpack("!I", recv_exact(sock, 4))[0]
    if n > 1_000_000:
        raise TransferError(t("err_bad_data"))
    return json.loads(recv_exact(sock, n).decode("utf-8"))


class Progress:
    def __init__(self, emit, total):
        self.emit, self.total, self.done = emit, max(total, 1), 0
        self.start = time.time()
        self.last = 0.0

    def add(self, n, name=""):
        self.done += n
        now = time.time()
        if now - self.last >= 0.15:
            self.last = now
            speed = self.done / max(now - self.start, 1e-6)
            left = max(self.total - self.done, 0)
            self.emit("progress", done=min(self.done, self.total), total=self.total,
                      speed=speed, eta=left / speed if speed else 0, name=name)


def collect_items(sources, programs_text, cancel, files=()):
    """sources: [(мітка, шлях, std_key або None)], files: [(відносний шлях, шлях)]
    → список файлів і загальний розмір."""
    items, total = [], 0
    for rel, full in files:
        try:
            st = os.stat(full)
        except OSError:
            continue
        if stat.S_ISREG(st.st_mode):
            items.append({"rel": rel, "path": full, "size": st.st_size, "mtime": st.st_mtime, "std": None})
            total += st.st_size
    for label, root, std in sources:
        root = Path(root)
        if not root.is_dir():
            continue
        for dirpath, dirnames, filenames in os.walk(root, onerror=lambda e: None):
            if cancel.is_set():
                raise Cancelled
            dirnames[:] = [d for d in dirnames if not _is_link(os.path.join(dirpath, d))]
            for fn in filenames:
                if fn.lower() in SKIP_FILES:
                    continue
                full = os.path.join(dirpath, fn)
                try:
                    st = os.stat(full)
                except OSError:
                    continue
                if not stat.S_ISREG(st.st_mode):
                    continue
                rel = label + "/" + os.path.relpath(full, root).replace(os.sep, "/")
                items.append({"rel": rel, "path": full, "size": st.st_size, "mtime": st.st_mtime, "std": std})
                total += st.st_size
    if programs_text is not None:
        data = programs_text.encode("utf-8-sig")
        items.append({"rel": t("programs_file"), "data": data, "size": len(data),
                      "mtime": time.time(), "std": None})
        total += len(data)
    return items, total


def _is_link(p):
    try:
        return os.path.islink(p) or (hasattr(os.path, "isjunction") and os.path.isjunction(p))
    except OSError:
        return True


def open_kind(text, apps=()):
    """Посилання чи програма? → ("url" | "app", значення)."""
    if text.casefold() in {a.casefold() for a in apps}:
        return "app", text
    if re.match(r"https?://", text, re.I):
        return "url", text
    if re.match(r"[\w-]+(\.[\w-]+)+(:\d+)?([/?#]\S*)?$", text) and not re.search(r"\.(exe|lnk|bat|msc|cpl)$", text, re.I):
        return "url", "https://" + text
    return "app", text


def parse_host(host):
    """'10.0.0.5' або '10.0.0.5:50600' → (ip, port)."""
    host = str(host).strip()
    if host.count(":") == 1:
        ip, port = host.split(":")
        return ip, int(port)
    return host, TCP_PORT


def expand_hosts(text):
    """'10.0.0.5', '10.0.0.11-20', '10.0.0.11-10.0.0.20' (через кому чи пробіл) → список адрес."""
    out = []
    for part in re.split(r"[,;\s]+", text.strip()):
        if not part:
            continue
        m = re.fullmatch(r"(\d{1,3}\.\d{1,3}\.\d{1,3}\.)(\d{1,3})-(?:\d{1,3}\.\d{1,3}\.\d{1,3}\.)?(\d{1,3})", part)
        if m:
            a, b = sorted((int(m.group(2)), int(m.group(3))))
            out += [f"{m.group(1)}{i}" for i in range(max(a, 1), min(b, 254) + 1)]
        elif re.fullmatch(r"[\w.\-]+(:\d{1,5})?", part):
            out.append(part)
        else:
            raise ValueError(part)
    return out


def problem(e, internet_only=False):
    """Помилка → (що сталося і що зробити, технічні подробиці)."""
    if isinstance(e, TransferError) or (classroom and isinstance(e, classroom.ControlError)) or (
            secure and isinstance(e, secure.Refused)):
        return t(str(e)), getattr(e, "details", "")
    return t((errors.download_key if internet_only else errors.key)(e)), errors.details(e)


def brief(text):
    """Перше речення пояснення: для рядка списку чи маленького екрана."""
    return re.split(r"(?<=[^.])\. ", text, maxsplit=1)[0].rstrip(".")


def recv_msg_waiting(sock, cancel, idle_limit=300):
    """Чекає на наступне повідомлення, не блокуючи скасування."""
    idle = 0.0
    while True:
        if cancel.is_set():
            raise Cancelled
        if sock.pending():
            return recv_msg(sock)
        ready, _, _ = select.select([sock], [], [], 1.0)
        if ready:
            return recv_msg(sock)
        idle += 1
        if idle > idle_limit:
            raise TransferError(t("err_no_reply"))


def _connect(host, hello, fail_text, auth):
    """auth: ("K", ключ учителя), ("P", PIN) або ("G", секрет запрошення) — див. secure.py."""
    if secure is None:
        raise TransferError(t("err_no_crypto"))
    ip, port = parse_host(host)
    try:
        raw = socket.create_connection((ip, port), timeout=6)
    except OSError as e:
        key = errors.key(e)
        raise TransferError(t(key) if key == "why_network" else fail_text, errors.details(e))
    try:
        raw.settimeout(20)
        raw.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 4 * 1024 * 1024)
        try:
            sock = secure.connect(raw, *auth)
        except secure.Refused:
            raise
        except ConnectionError as e:  # старі версії не розуміють нового вітання й одразу кладуть слухавку
            raise TransferError(t("err_old_files"), errors.details(e))
        raw.settimeout(120)
        send_msg(sock, hello)
        reply = recv_msg(sock)
    except Exception:
        raw.close()
        raise
    if not reply.get("ok"):
        sock.close()
        raise TransferError(t(reply.get("error") or "err_rejected"))
    return sock


def _stream_items(sock, items, total, emit, cancel):
    """Надсилає файли у відкрите з'єднання. → (прийнято файлів, пропущено, Progress)."""
    send_msg(sock, {"files": len(items), "bytes": total})
    emit("status", text=t("st_transfer", n=len(items)))
    prog = Progress(emit, total)
    skipped = 0
    for it in items:
        if cancel.is_set():
            raise Cancelled
        header = {"path": it["rel"], "mtime": it["mtime"], "std": it["std"]}
        if "data" in it:
            send_msg(sock, dict(header, size=it["size"]))
            sock.sendall(it["data"] + b"\x01")
            prog.add(it["size"], it["rel"])
            continue
        try:
            f = open(it["path"], "rb")
        except OSError:
            skipped += 1
            prog.add(it["size"])
            emit("log", text=t("log_skipped", name=it["rel"]))
            continue
        with f:
            size = os.fstat(f.fileno()).st_size
            prog.total += size - it["size"]
            send_msg(sock, dict(header, size=size))
            left, ok = size, True
            while left > 0:
                if cancel.is_set():
                    raise Cancelled
                try:
                    chunk = f.read(min(CHUNK, left))
                except OSError:
                    chunk = b""
                if not chunk:  # файл змінився під час читання — доповнюємо, приймач його видалить
                    ok = False
                    chunk = bytes(min(CHUNK, left))
                sock.sendall(chunk)
                left -= len(chunk)
                prog.add(len(chunk), it["rel"])
            sock.sendall(b"\x01" if ok else b"\x00")
            if not ok:
                skipped += 1
    prog.add(0)
    send_msg(sock, {"done": True})
    reply = recv_msg(sock)
    return reply.get("files", 0), skipped, prog


def send_files(host, code, items, total, emit, cancel, key=None):
    """key — ключ учителя: з ним PIN не потрібен. Якщо ПК його не знає, діє PIN."""
    hello = {"app": "pcmove", "v": 3, "name": socket.gethostname()}
    sock = None
    if key:
        try:
            sock = _connect(host, hello, t("err_connect_single"), ("K", key))
        except secure.Refused:
            pass
    if not sock:
        if not valid_code(code):
            raise TransferError(t("err_need_code"))
        sock = _connect(host, hello, t("err_connect_single"), ("P", code))
    with sock:
        files, skipped, prog = _stream_items(sock, items, total, emit, cancel)
        return files, skipped, time.time() - prog.start, total


# ---------------------------------------------------------------- груповий режим
# Учитель надсилає дані першому ПК зі списку разом з рештою адрес (relay).
# Кожен ПК, отримавши файли, ділить свій список навпіл і пересилає двом наступним —
# виходить дерево, і Wi-Fi учителя використовується лише один раз.
# Звіти про стан кожного ПК повертаються тим самим ланцюжком з'єднань до вчителя.

def group_send(host, auth, items, total, place, relay, report, cancel):
    hello = {"app": "pcmove", "v": 3, "mode": "group",
             "name": socket.gethostname(), "place": place, "relay": relay}
    sock = _connect(host, hello, t("err_connect"), auth)
    with sock:
        def emit(kind, **d):
            if kind == "progress":
                report(host, "progress", pct=min(99, int(d["done"] * 100 / max(d["total"], 1))))
        _stream_items(sock, items, total, emit, cancel)
        while True:
            m = recv_msg_waiting(sock, cancel)
            if m.get("end"):
                return
            r = m.get("report")
            if isinstance(r, dict):
                extra = {k: v for k, v in r.items() if k not in ("host", "state")}
                if "msg" in extra:
                    extra["msg"] = t(extra["msg"])
                report(r.get("host") or host, r.get("state"), **extra)


def deliver(hosts, auth, items, total, place, report, cancel):
    """Доставляє файли на hosts через дерево пересилань; збійний ПК обходить. auth — як у _connect."""
    pending = list(hosts)
    while pending:
        if cancel.is_set():
            raise Cancelled
        head, rest = pending[0], pending[1:]
        finished = set()

        def rep(h, state, **kw):
            if state in ("ok", "error"):
                finished.add(h)
            report(h, state, **kw)

        try:
            group_send(head, auth, items, total, place, rest, rep, cancel)
            for h in rest:
                if h not in finished:
                    report(h, "error", msg="err_no_reply")
            return
        except Cancelled:
            raise
        except Exception as e:
            if head not in finished:
                text, more = problem(e)
                rep(head, "error", msg=text, details=more)
            pending = [h for h in rest if h not in finished]


def deliver_class(hosts, key, code, items, total, place, report, cancel):
    """Розсилка вчителя. ПК, які знають його ключ, спершу отримують запрошення й далі пересилають файли
    один одному за ним; решта приймає за PIN."""
    secret, known, others, guard = secrets.token_bytes(32), [], [], threading.Lock()
    hello = {"app": "pcmove", "v": 3, "mode": "invite", "secret": secret.hex(), "place": place}

    def invite(host):
        try:
            _connect(host, hello, t("err_connect"), ("K", key)).close()
            group = known
        except secure.Refused:
            group = others
        except Exception as e:
            text, more = problem(e)
            return report(host, "error", msg=text, details=more)
        with guard:
            group.append(host)
    if key and secure:
        with ThreadPoolExecutor(16) as pool:
            list(pool.map(invite, hosts))
    else:
        others = list(hosts)
    if others and not valid_code(code):
        for host in others:
            report(host, "error", msg=t("err_need_code"))
        others = []
    order = {h: n for n, h in enumerate(hosts)}
    failed = []

    def branch(group, auth):
        try:
            deliver(sorted(group, key=order.get), auth, items, total, place, report, cancel)
        except Exception as e:
            failed.append(e)
    threads = [threading.Thread(target=branch, args=x, daemon=True)
               for x in ((known, ("G", secret)), (others, ("P", code))) if x[0]]
    for th in threads:
        th.start()
    for th in threads:
        th.join()
    if failed:
        raise failed[0]


def check_place(base, allow):
    """За PIN приймаємо лише у безпечні місця: інакше чужий файл міг би потрапити в автозапуск Windows."""
    for root in (allow, known_folder("Desktop"), known_folder("Documents")):
        try:  # Windows однаково розкриває короткі назви (USER~1) лише в тек, які вже існують
            Path(root).mkdir(parents=True, exist_ok=True)
        except OSError:
            continue
        root, place = Path(root).resolve(), Path(base).resolve()
        if place == root or root in place.parents:
            return
    raise TransferError(t("err_place_pin"))


def resolve_place(place):
    if not isinstance(place, dict):
        raise TransferError(t("err_place"))
    if place.get("kind") == "std" and place.get("key") in STD_INFO:
        return known_folder(place["key"])
    if place.get("kind") == "path":
        p = Path(os.path.expandvars(str(place.get("path", "")))).expanduser()
        if p.is_absolute():
            return p
    raise TransferError(t("err_place"))


def collect_works(host, key, place, today, folder, progress, cancel, port=None, erase=False, log=None):
    """Забирає файли з одного ПК окремим з'єднанням, тож екран і блокування працюють далі.
    erase — після збору прибрати файл у Кошик на ПК учня: лише той, що вже цілий на диску вчителя.
    log — сюди додаються [шлях, розмір, SHA-256] файлів, які збережено в учителя й лишилися на ПК учня.
    → (скільки збережено, скільки не прочиталося, скільки не вдалося прибрати)."""
    with socket.create_connection((host, port or classroom.PORT), timeout=6) as sock:
        sock.settimeout(60)
        channel = classroom.open_as_teacher(sock, key)
        channel.recv()

        def ask(**request):
            channel.send(dict(request, place=place))
            reply, data = channel.recv()
            if reply.get("error"):
                raise classroom.ControlError(reply["error"])
            return reply, data
        try:
            files = ask(cmd="list", today=today)[0]["files"]
        except classroom.ControlError as e:
            raise classroom.ControlError("err_old" if str(e) == "err_command" else str(e))
        saved = bad = kept = 0
        for rel, size, mtime in files:
            target = safe_join(folder, rel)
            target.parent.mkdir(parents=True, exist_ok=True)
            target = unique_path(target)
            tmp = target.with_name(target.name + ".part")
            at, whole, digest = 0, False, hashlib.sha256()
            try:
                with open(tmp, "wb") as f:
                    while True:
                        if cancel.is_set():
                            raise Cancelled
                        data = ask(cmd="read", path=rel, at=at)[1]
                        f.write(data)
                        digest.update(data)
                        at += len(data)
                        progress(len(data))
                        if len(data) < classroom.COLLECT_CHUNK:
                            break
                    if erase:  # копія має бути на диску, а не в пам'яті
                        f.flush()
                        os.fsync(f.fileno())
                os.replace(tmp, target)
                whole = True
                os.utime(target, (time.time(), float(mtime)))
            except classroom.ControlError:
                bad += 1
            finally:
                if not whole and tmp.exists():
                    tmp.unlink()
            saved += whole
            left = whole
            if erase and whole:
                try:
                    if target.stat().st_size != at:
                        raise classroom.ControlError("err_changed")
                    ask(cmd="erase", path=rel, size=at, sha256=digest.hexdigest())
                    left = False
                except classroom.ControlError:
                    kept += 1
            if left and log is not None:
                log.append([rel, at, digest.hexdigest()])
        return saved, bad, kept


def erase_works(host, key, place, files, cancel, port=None):
    """Прибирає в Кошик раніше зібрані файли. Змінений після збору файл лишається.
    → (скільки прибрано, файли, що лишилися)."""
    done, left = 0, []
    with socket.create_connection((host, port or classroom.PORT), timeout=6) as sock:
        sock.settimeout(60)
        channel = classroom.open_as_teacher(sock, key)
        channel.recv()
        for n, (rel, size, digest) in enumerate(files):
            if cancel.is_set():
                return done, left + files[n:]
            channel.send({"cmd": "erase", "place": place, "path": rel, "size": size, "sha256": digest})
            error = channel.recv()[0].get("error")
            if error == "err_command":
                raise classroom.ControlError("err_old")
            if error and error != "err_gone":  # файл учень уже видалив сам — теж прибрано
                left.append([rel, size, digest])
            else:
                done += 1
    return done, left


HISTORY = 30  # скільки останніх зборів пам'ятати


def history_path():
    return settings_path().with_name("collected.json")


def load_history():
    try:
        data = json.loads(history_path().read_text(encoding="utf-8"))
        return [x for x in data if isinstance(x, dict) and isinstance(x.get("pcs"), list) and x["pcs"]]
    except (OSError, ValueError, TypeError):
        return []


def save_history(items):
    try:
        path = history_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_text(json.dumps([x for x in items if x["pcs"]][-HISTORY:], ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, path)
    except OSError as e:
        unsaved.append(e)


def _receive_stream(conn, total, emit, cancel, target_for):
    """Приймає файли. target_for(header) → (шлях, пропустити_як_дубль).
    → (count, bad, dup, saved[(rel, шлях, mtime)], Progress)"""
    prog = Progress(emit, total)
    view = memoryview(bytearray(CHUNK))
    count = bad = dup = 0
    saved = []
    tmp = None
    try:
        while True:
            h = recv_msg(conn)
            if h.get("done"):
                break
            size, rel = int(h["size"]), h["path"]
            target, skip_dup = target_for(h)
            target.parent.mkdir(parents=True, exist_ok=True)
            tmp = target.with_name(target.name + ".part")
            left = size
            with open(tmp, "wb") as f:
                while left > 0:
                    if cancel.is_set():
                        raise Cancelled
                    n = conn.recv_into(view, min(CHUNK, left))
                    if n == 0:
                        raise ConnectionError(t("err_conn_lost"))
                    f.write(view[:n])
                    left -= n
                    prog.add(n, rel)
            status = recv_exact(conn, 1)
            if status == b"\x01" and not skip_dup:
                os.replace(tmp, target)
                try:
                    m = float(h.get("mtime", time.time()))
                    os.utime(target, (m, m))
                except (OSError, ValueError):
                    m = time.time()
                count += 1
                saved.append((rel, target, m))
            else:
                tmp.unlink(missing_ok=True)
                if skip_dup:
                    dup += 1
                else:
                    bad += 1
                    emit("log", text=t("log_changed", name=rel))
            tmp = None
        send_msg(conn, {"ok": True, "files": count})
    finally:
        if tmp is not None:
            try:
                tmp.unlink(missing_ok=True)
            except OSError:
                pass
    return count, bad, dup, saved, prog


def receive_files(conn, hello, get_dest, get_spread, emit, cancel):
    send_msg(conn, {"ok": True})
    sender = clean_name(hello.get("name"))
    info = recv_msg(conn)
    total = int(info.get("bytes", 0))
    base = Path(get_dest()) / sender
    spread = get_spread()
    emit("start", sender=sender, files=int(info.get("files", 0)), total=total)

    def target_for(h):
        rel, std = h["path"], h.get("std")
        if spread and std in STD_INFO and "/" in rel:
            target = safe_join(known_folder(std), rel.split("/", 1)[1])
            if target.exists():
                try:
                    st = target.stat()
                    if st.st_size == int(h["size"]) and abs(st.st_mtime - float(h.get("mtime", 0))) < 2:
                        return target, True
                except OSError:
                    pass
                return unique_path(target), False
            return target, False
        return safe_join(base, rel), False

    count, bad, dup, _saved, prog = _receive_stream(conn, total, emit, cancel, target_for)
    emit("done", sender=sender, files=count, bad=bad, dup=dup,
         seconds=time.time() - prog.start, total=total, base=str(base))


def _receive_group(conn, hello, auth, place, allow, emit, cancel):
    """allow — папка прийому, якщо відправник знає лише PIN; None, якщо це вчитель з ключем."""
    try:
        base = resolve_place(place)
        if allow is not None:
            check_place(base, allow)
        base.mkdir(parents=True, exist_ok=True)
    except TransferError as e:
        send_msg(conn, {"ok": False, "error": str(e)})
        return
    except OSError as e:
        send_msg(conn, {"ok": False, "error": t("err_no_access", err=problem(e)[0])})
        return
    send_msg(conn, {"ok": True})
    sender = clean_name(hello.get("name"))
    relay = [str(h) for h in (hello.get("relay") or [])][:512]
    info = recv_msg(conn)
    total = int(info.get("bytes", 0))
    emit("start", sender=sender, files=int(info.get("files", 0)), total=total)
    count, bad, dup, saved, prog = _receive_stream(
        conn, total, emit, cancel, lambda h: (safe_join(base, h["path"]), False))

    lock = threading.Lock()

    def up(obj):
        with lock:
            try:
                send_msg(conn, obj)
            except OSError:
                pass

    up({"report": {"host": "", "state": "ok" if not bad else "error",
                   "msg": "" if not bad else t("err_not_sent_n", n=bad), "files": count}})
    emit("done", sender=sender, files=count, bad=bad, dup=dup,
         seconds=time.time() - prog.start, total=total, base=str(base))
    if relay:
        emit("status", text=t("st_relaying", n=len(relay)))
        items = []
        for rel, path, m in saved:
            try:
                items.append({"rel": rel, "path": str(path), "size": path.stat().st_size, "mtime": m, "std": None})
            except OSError:
                pass
        total2 = sum(it["size"] for it in items)
        results = {}

        def report(h, state, **kw):
            if state in ("ok", "error"):
                results[h] = state
            up({"report": dict(kw, host=h, state=state)})

        def branch(group):
            try:
                deliver(group, auth, items, total2, place, report, cancel)
            except Exception as e:
                for h in group:
                    if h not in results:
                        text, more = problem(e)
                        report(h, "error", msg=text, details=more)

        half = (len(relay) + 1) // 2
        threads = [threading.Thread(target=branch, args=(g,), daemon=True)
                   for g in (relay[:half], relay[half:]) if g]
        for th in threads:
            th.start()
        for th in threads:
            th.join()
        ok = sum(1 for v in results.values() if v == "ok")
        emit("status", text=t("st_relayed", ok=ok, n=len(relay)))
    up({"end": True})


class ReceiverServer:
    def __init__(self, emit, get_dest, get_spread, code=None, port=TCP_PORT, public=None):
        self.emit, self.get_dest, self.get_spread = emit, get_dest, get_spread
        self.code = code or f"{secrets.randbelow(10000):04d}"
        self.port = port
        self.public = public   # відкритий ключ учителя: хто має закритий, надсилає без PIN і в будь-яку папку
        self.stop = threading.Event()
        self.turn = threading.Lock()
        self.calls = threading.BoundedSemaphore(32)
        self.guard = secure.Guard() if secure else None
        self.invites = secure.Invites() if secure else None
        self.tcp = self.udp = None

    @property
    def busy(self):
        return self.turn.locked()

    def start(self):
        self.tcp = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        if sys.platform != "win32":
            self.tcp.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            self.tcp.bind(("", self.port))
        except OSError:
            self.tcp.close()
            raise
        self.tcp.listen(16)
        self.tcp.settimeout(0.5)
        threading.Thread(target=self._accept_loop, daemon=True).start()
        try:
            self.udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            self.udp.bind(("", UDP_PORT))
            self.udp.settimeout(0.5)
            threading.Thread(target=self._udp_loop, daemon=True).start()
        except OSError:
            self.udp = None

    def _accept_loop(self):
        while not self.stop.is_set():
            try:
                conn, _addr = self.tcp.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            if self.calls.acquire(blocking=False):
                threading.Thread(target=self._handle, args=(conn,), daemon=True).start()
            else:
                conn.close()

    def _greet(self, conn):
        """Впізнає співрозмовника. → (з'єднання, спосіб, запрошення) або None, якщо приймати не можна."""
        conn.settimeout(10)
        try:
            return secure.accept(conn, self.public, self.code, self.invites, self.guard)
        except secure.OldVersion as e:  # програма до 2.3.2: пояснюємо її власною мовою протоколу
            n = struct.unpack("!I", e.data)[0]
            if n <= 1_000_000:
                recv_exact(conn, n)
                send_msg(conn, {"ok": False, "error": t("err_old_sender")})
        except secure.Refused as e:
            if str(e) in ("err_bad_code", "err_pause"):
                self.emit("log", text=t("log_bad_code" if str(e) == "err_bad_code" else "log_pause",
                                        name=conn.getpeername()[0]))
        except (OSError, ValueError, TransferError):  # сторонній запит або обрив: учня це не стосується
            pass
        return None

    def _handle(self, conn):
        try:
            with conn:
                met = self._greet(conn)
                if not met:
                    return
                sock, kind, invite = met
                conn.settimeout(120)
                hello = recv_msg(sock)
                if hello.get("app") != "pcmove":
                    return
                if hello.get("mode") == "invite":
                    return self._invite(sock, kind, hello)
                if not self.turn.acquire(blocking=False):
                    return send_msg(sock, {"ok": False, "error": "err_busy"})
                try:
                    self._receive(sock, kind, invite, hello)
                finally:
                    self.turn.release()
        except Exception:
            pass
        finally:
            self.calls.release()

    def _invite(self, sock, kind, hello):
        """Учитель попереджає про розсилку: далі файли з цим секретом можуть прийти й від іншого ПК."""
        secret = bytes.fromhex(str(hello.get("secret", "")))
        if kind != "K" or len(secret) != 32:
            return send_msg(sock, {"ok": False, "error": "err_rejected"})
        self.invites.add(secret, hello.get("place"))
        send_msg(sock, {"ok": True})

    def _receive(self, sock, kind, invite, hello):
        try:
            if hello.get("mode") == "group":
                auth = ("G", invite["secret"]) if invite else ("P", self.code)
                place = invite["place"] if invite else hello.get("place")
                allow = None if kind in ("K", "G") else self.get_dest()
                _receive_group(sock, hello, auth, place, allow, self.emit, self.stop)
                if invite:
                    self.invites.used(invite)
            else:
                receive_files(sock, hello, self.get_dest, self.get_spread, self.emit, self.stop)
        except Cancelled:
            self.emit("error", text=t("err_recv_cancelled"))
        except Exception as e:
            text, more = problem(e)
            self.emit("error", text=t("err_interrupted", err=text), details=more)

    def _udp_loop(self):
        while not self.stop.is_set():
            try:
                data, addr = self.udp.recvfrom(1024)
            except socket.timeout:
                continue
            except OSError:
                break
            if data == DISCOVER_MSG:
                reply = json.dumps({"name": socket.gethostname()}, ensure_ascii=False).encode()
                try:
                    self.udp.sendto(reply, addr)
                except OSError:
                    pass

    def close(self):
        self.stop.set()
        for s in (self.tcp, self.udp):
            if s:
                try:
                    s.close()
                except OSError:
                    pass


def local_ips():
    """Адреси всіх мережевих карт цього ПК."""
    try:
        ips = set(socket.gethostbyname_ex(socket.gethostname())[2])
    except OSError:
        ips = set()
    ips.add(local_ip())
    return sorted(ip for ip in ips if not ip.startswith("127."))


def discover(timeout=1.5, message=DISCOVER_MSG, port=UDP_PORT, sweep=False, near=()):
    """Шукає ПК у мережі через усі мережеві карти. → {адреса: назва}
    sweep — ще й спитати кожну адресу підмережі окремо (деякі точки доступу не пропускають
    широкомовних запитів); near — відомі адреси, чиї підмережі теж треба перевірити."""
    socks = []
    for ip in local_ips() or [""]:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        try:
            s.bind((ip, 0))
        except OSError:
            s.close()
            continue
        socks.append((s, ip))

    def send(s, targets):
        for n, target in enumerate(targets):
            try:
                s.sendto(message, (target, port))
            except OSError:
                pass
            if n % 64 == 63:
                time.sleep(0.01)

    found = {}
    start = time.time()
    rounds = 0
    while socks and time.time() - start < timeout:
        if rounds < 3 and time.time() - start >= rounds * 0.4:  # пакет може загубитися, тому тричі
            for n, (s, ip) in enumerate(socks):
                nets = {ip.rsplit(".", 1)[0]} if ip else set()
                targets = ["255.255.255.255"] + [net + ".255" for net in nets]
                if sweep and rounds < 2:
                    if n == 0:
                        nets |= {h.rsplit(".", 1)[0] for h in near if re.fullmatch(r"[\d.]+", h)}
                    targets += [f"{net}.{i}" for net in sorted(nets) for i in range(1, 255)]
                send(s, targets)
            rounds += 1
        for s in select.select([s for s, _ in socks], [], [], 0.1)[0]:
            try:
                data, addr = s.recvfrom(1024)
                found[addr[0]] = str(json.loads(data.decode()).get("name") or addr[0])
            except (OSError, ValueError, AttributeError):
                continue
    for s, _ in socks:
        s.close()
    return found


# ---------------------------------------------------------------- оновлення

REPO_URL = "https://github.com/whyuxavier/pc-class"
AUTHOR_URL = "https://github.com/whyuxavier"
LATEST_API = "https://api.github.com/repos/whyuxavier/pc-class/releases/latest"


def parse_version(text):
    """'v1.3.0', 'v.1.2.0', '1.2' → (1, 3, 0)."""
    nums = [int(x) for x in re.findall(r"\d+", str(text))[:3]]
    return tuple(nums + [0] * (3 - len(nums)))


def open_url(req, timeout):
    """Поки інтернет обмежено, програма звертається до GitHub напряму, повз власний проксі."""
    import urllib.request
    if internet.limited:
        return urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req, timeout=timeout)
    return urllib.request.urlopen(req, timeout=timeout)


def fetch_latest_release():
    import urllib.request
    req = urllib.request.Request(LATEST_API, headers={"Accept": "application/vnd.github+json",
                                                      "User-Agent": "pc-transfer"})
    with open_url(req, 8) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    ver = parse_version(data.get("tag_name", ""))
    asset = next((a for a in data.get("assets", []) if str(a.get("name", "")).lower().endswith(".exe")), None)
    url = asset.get("browser_download_url") if asset else None
    if url and not url.startswith("https://github.com/"):
        url = None
    return {"version": ver, "text": ".".join(map(str, ver)), "url": url,
            "page": data.get("html_url") or REPO_URL + "/releases"}


def download_file(url, dest, progress, cancel=None):
    import urllib.request
    req = urllib.request.Request(url, headers={"User-Agent": "pc-transfer"})
    with open_url(req, 20) as resp, open(dest, "wb") as f:
        total = int(resp.headers.get("Content-Length") or 0)
        done = 0
        while True:
            if cancel is not None and cancel.is_set():
                raise Cancelled
            chunk = resp.read(256 * 1024)
            if not chunk:
                break
            f.write(chunk)
            done += len(chunk)
            if total:
                progress(int(done * 100 / total))
    if total and done != total:  # недокачаний інсталятор запускати не можна
        raise ConnectionError(f"{done} of {total} bytes")


def can_self_update():
    return sys.platform == "win32" and getattr(sys, "frozen", False)


# ---------------------------------------------------------------- налаштування

def settings_path():
    if sys.platform == "win32" and os.environ.get("APPDATA"):
        return Path(os.environ["APPDATA"]) / "PcTransfer" / "settings.json"
    return Path.home() / ".config" / "pc-transfer" / "settings.json"


def load_settings():
    try:
        data = json.loads(settings_path().read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


unsaved = []  # помилки збереження: вікно програми покаже їх користувачеві


def save_settings(data):
    """Спершу пише новий файл поруч, потім замінює старий: вимкнення ПК посеред запису не зітре PIN-код."""
    try:
        path = settings_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, path)
    except OSError as e:
        unsaved.append(e)


def valid_code(code):
    return isinstance(code, str) and len(code) == 4 and code.isdigit()


def group_code(settings):
    """Постійний код цього ПК: свій, стандартний або None (порожній → щоразу випадковий)."""
    code = settings.get("group_code", DEFAULT_CODE)
    return code if valid_code(code) else None


RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_NAME = "PcTransfer"


def autostart_command():
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}" --receive'
    exe = Path(sys.executable)
    pyw = exe.with_name("pythonw.exe")
    return f'"{pyw if pyw.exists() else exe}" "{Path(__file__).resolve()}" --receive'


def set_autostart(enabled):
    if sys.platform != "win32":
        return
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
            if enabled:
                winreg.SetValueEx(key, RUN_NAME, 0, winreg.REG_SZ, autostart_command())
            else:
                try:
                    winreg.DeleteValue(key, RUN_NAME)
                except FileNotFoundError:
                    pass
    except OSError as e:
        unsaved.append(e)


def restore_at_logon(on):
    """Якщо ПК вимкнуть під час обмеження, Windows поверне інтернет під час входу, навіть без автозапуску програми."""
    if not can_self_update():
        return
    import winreg
    try:
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN_KEY + "Once") as key:
            if on:
                winreg.SetValueEx(key, "PcClassInternet", 0, winreg.REG_SZ, f'"{sys.executable}" --restore-internet')
            else:
                winreg.DeleteValue(key, "PcClassInternet")
    except OSError:
        pass


# ---------------------------------------------------------------- шаблон для кабінету
# Папка з інсталятором, install.bat і файлом налаштувань. Інсталятор копіює файл налаштувань
# у профіль користувача, а програма застосовує його під час першого запуску.

KIT_TEMPLATE = "pc-transfer-template.json"
KIT_SETUP = "PC-Class-Setup.exe"
KIT_MIN_VERSION = (2, 0, 0)  # старіші інсталятори не знають про шаблон

# Правило брандмауера додається заздалегідь (один запит прав адміністратора),
# щоб учень не побачив вікна «Дозволити доступ?» під час першого прийому.
INSTALL_BAT = r"""@echo off
setlocal
title PC Class
set "NOTE="
set "TRY=1"
set "SETUP=%~dp0PC-Class-Setup.exe"
if not exist "%SETUP%" goto nosetup
set "APP=%LOCALAPPDATA%\Programs\PcTransfer\pc-transfer.exe"
set "RULE=PcTransfer %USERNAME%"
echo Installing PC Class...
taskkill /f /im pc-transfer.exe >nul 2>&1
rem wake.ps1 is there only if the teacher chose "turn on over the network"; it needs to run once
set "WAKE="
if not exist "%~dp0wake.ps1" goto firewall
reg query "HKLM\SYSTEM\CurrentControlSet\Control\Session Manager\Power" /v HiberbootEnabled 2>nul | find "0x0" >nul
if errorlevel 1 set "WAKE=%~dp0wake.ps1"
:firewall
netsh advfirewall firewall show rule name="%RULE%" >nul 2>&1
if errorlevel 1 goto rule
rem An earlier "Cancel" in the Windows firewall window leaves a rule that blocks the app
powershell -NoProfile -Command "if (Get-NetFirewallRule -Direction Inbound -Action Block -Enabled True -ErrorAction SilentlyContinue | Get-NetFirewallApplicationFilter | Where-Object Program -eq $env:APP) { exit 1 }" >nul 2>&1
if errorlevel 1 goto rule
if not defined WAKE goto install
powershell -NoProfile -Command "Start-Process powershell -Verb RunAs -WindowStyle Hidden -Wait -ArgumentList ('-NoProfile -ExecutionPolicy Bypass -File \"' + $env:WAKE + '\"')" >nul 2>&1
goto install
:rule
powershell -NoProfile -Command "Start-Process cmd -Verb RunAs -WindowStyle Hidden -Wait -ArgumentList ('/c netsh advfirewall firewall delete rule name=all program=\"' + $env:APP + '\" & netsh advfirewall firewall add rule name=\"' + $env:RULE + '\" dir=in action=allow program=\"' + $env:APP + '\" profile=any' + $(if ($env:WAKE) { ' & powershell -NoProfile -ExecutionPolicy Bypass -File \"' + $env:WAKE + '\"' }))" >nul 2>&1
:install
start "" /wait "%SETUP%" /VERYSILENT /SUPPRESSMSGBOXES /NORESTART /SP-
set "CODE=%errorlevel%"
if "%CODE%"=="0" goto done
rem Often an antivirus is still checking the new file: one more try a little later
if "%TRY%"=="2" goto failed
set "TRY=2"
echo Not installed yet, code %CODE%. Trying again in 20 seconds...
ping -n 21 127.0.0.1 >nul
goto install

:done
netsh advfirewall firewall show rule name="%RULE%" >nul 2>&1
if errorlevel 1 call :explain firewall 0
exit /b 0

:nosetup
echo PC-Class-Setup.exe was not found next to install.bat.
call :explain nosetup 0
exit /b 1

:failed
echo Installation failed, code %CODE%.
set "NOTE=failed"
rem 4-8: Setup could not replace the app file; the rest: Windows or an antivirus did not let Setup start
for %%c in (4 5 7 8 32) do if "%CODE%"=="%%c" set "NOTE=busy"
for %%c in (225 226 577 1260 4551) do if "%CODE%"=="%%c" set "NOTE=blocked"
call :explain %NOTE% %CODE%
exit /b 1

:explain
if not exist "%~dp0help.ps1" goto :eof
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0help.ps1" %1 %2
if errorlevel 1 pause
goto :eof
"""


# Після звичайного вимкнення Windows зі швидким запуском мережева карта сигналу не чекає,
# тому швидкий запуск вимикається, а «пробудження магічним пакетом» — вмикається.
WAKE_PS1 = r"""$ErrorActionPreference = 'SilentlyContinue'
# PC Class: lets this PC be turned on over the network (Wake-on-LAN). Takes effect after a restart.
$power = 'HKLM:\SYSTEM\CurrentControlSet\Control\Session Manager\Power'
New-ItemProperty -Path $power -Name HiberbootEnabled -Value 0 -PropertyType DWord -Force | Out-Null
$cards = 'HKLM:\SYSTEM\CurrentControlSet\Control\Class\{4d36e972-e325-11ce-bfc1-08002be10318}'
foreach ($card in Get-ChildItem $cards) {
    $values = Get-ItemProperty $card.PSPath
    foreach ($name in '*WakeOnMagicPacket', 'S5WakeOnLan', 'EnablePME') {
        if ($values.PSObject.Properties[$name]) {
            [Microsoft.Win32.Registry]::SetValue($card.Name, $name, '1', 'String')
        }
    }
}
if (Get-Command Set-NetAdapterPowerManagement) {
    Get-NetAdapter -Physical | Set-NetAdapterPowerManagement -WakeOnMagicPacket Enabled -NoRestart
}
exit 0
"""


# Пояснення замість кодів: install.bat записаний латиницею, а це вікно — мовою вчителя.
HELP_PS1 = r"""param([string]$Why, [string]$Code)
$text = @{
%s
}
Add-Type -AssemblyName System.Windows.Forms
$message = $text[$Why]
if ($Code -ne '0') { $message += "`n`n" + $text['details'] + ': ' + $Code }
[void][System.Windows.Forms.MessageBox]::Show($message, $text['title'], 'OK', 'Warning')
exit 0
"""


def help_script():
    texts = {k: t("bat_" + k) for k in ("title", "nosetup", "busy", "blocked", "failed", "firewall")}
    texts["details"] = t("bat_code")
    quote = lambda v: "'" + re.sub("(['\u2018\u2019\u201a\u201b])", r"\1\1", v) + "'"  # апострофи в PowerShell подвоюються
    return HELP_PS1 % "\n".join(f"  {k} = {quote(v)}" for k, v in texts.items())


def make_template(code, place, autostart, locked, teacher_pub="", files_pub=""):
    """teacher_pub дозволяє керування, files_pub — лише приймати від учителя файли без PIN."""
    return {"app": "pc-transfer", "template": 1, "group_code": code, "recv_place": place,
            "autostart": bool(autostart), "locked": bool(locked), "lang": LANG, "teacher_pub": teacher_pub, "files_pub": files_pub or teacher_pub}


def write_kit(folder, template, wake=False):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / KIT_TEMPLATE).write_text(json.dumps(template, ensure_ascii=False, indent=2), encoding="utf-8")
    (folder / "install.bat").write_bytes(INSTALL_BAT.replace("\n", "\r\n").encode("ascii"))
    (folder / "help.ps1").write_bytes(b"\xef\xbb\xbf" + help_script().replace("\n", "\r\n").encode("utf-8"))
    script = folder / "wake.ps1"
    if wake:
        script.write_bytes(WAKE_PS1.replace("\n", "\r\n").encode("ascii"))
    elif script.exists():
        script.unlink()


def fetch_kit_setup(folder, progress):
    """Завантажує інсталятор у папку шаблону. → чи придатний він. Помилки пояснює problem()."""
    target = Path(folder) / KIT_SETUP
    tmp = target.with_name(KIT_SETUP + ".part")
    try:
        info = fetch_latest_release()
        if not info["url"] or info["version"] < KIT_MIN_VERSION:
            return False
        download_file(info["url"], tmp, progress)
        os.replace(tmp, target)
        return True
    except Exception:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:  # флешку вже вийняли
            pass
        raise


def apply_template():
    """Застосовує шаблон, який поклав інсталятор. → налаштування або None, якщо шаблону немає."""
    path = settings_path().with_name("template.json")
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        return None
    except (OSError, ValueError):
        data = None
    settings = None
    if isinstance(data, dict) and data.get("app") == "pc-transfer" and valid_code(data.get("group_code")):
        settings = load_settings()
        settings.update(group_code=data["group_code"], autostart=bool(data.get("autostart")),
                        locked=bool(data.get("locked")))
        pub = data.get("teacher_pub") or ""
        settings["teacher_pub"] = pub if classroom and classroom.load_public(pub) else ""
        settings["control"] = bool(settings["teacher_pub"])
        pub = data.get("files_pub") or ""
        settings["files_pub"] = pub if classroom and classroom.load_public(pub) else ""
        if data.get("lang") in LANGS:
            settings["lang"] = data["lang"]
        try:
            settings["recv_dest"] = str(resolve_place(data.get("recv_place")))
        except TransferError:
            pass
        save_settings(settings)
        set_autostart(settings["autostart"])
    try:
        os.chmod(path, 0o666)  # з флешки файл міг прийти «лише для читання»
        path.unlink()
    except OSError:
        pass
    return settings


# ---------------------------------------------------------------- робота у фоні

TRAY_EVENT = "Local\\PcClassShowWindow"  # другий запуск програми просить перший показати вікно


def wake_running():
    """Просить програму, що працює у фоні, показати вікно. → чи є така."""
    if sys.platform != "win32":
        return False
    kernel = ctypes.windll.kernel32
    kernel.OpenEventW.restype = ctypes.c_void_p
    handle = kernel.OpenEventW(0x0002, False, TRAY_EVENT)
    if not handle:
        return False
    kernel.SetEvent(ctypes.c_void_p(handle))
    kernel.CloseHandle(ctypes.c_void_p(handle))
    return True


def run_setup_detached(args):
    """Запускає інсталятор окремо від програми: він сам завершує pc-transfer.exe (installer.iss,
    PrepareToInstall), тому не повинен бути дочірнім процесом, який зникне разом із програмою."""
    if sys.platform != "win32":
        return subprocess.Popen(args, close_fds=True)
    flags = 0x00000008 | 0x00000200  # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
    try:
        return subprocess.Popen(args, close_fds=True, env=watchdog.clean_env(),
                                creationflags=flags | 0x01000000)  # CREATE_BREAKAWAY_FROM_JOB
    except OSError:
        return subprocess.Popen(args, close_fds=True, env=watchdog.clean_env(), creationflags=flags)


class Tray:
    """Значок біля годинника, поки вікно сховане. notify(kind): "tray_show" або "tray_quit"."""

    def __init__(self, notify):
        import pystray
        from PIL import Image as PilImage
        ico = Path(getattr(sys, "_MEIPASS", Path(__file__).parent)) / "app.ico"
        menu = pystray.Menu(pystray.MenuItem(t("tray_open"), lambda: notify("tray_show"), default=True),
                            pystray.MenuItem(t("tray_quit"), lambda: notify("tray_quit")))
        self.icon = pystray.Icon("pc-class", PilImage.open(ico), t("app_name"), menu)
        self.icon.run_detached()
        self.event = None
        if sys.platform == "win32":
            kernel = ctypes.windll.kernel32
            kernel.CreateEventW.restype = ctypes.c_void_p
            self.event = kernel.CreateEventW(None, False, False, TRAY_EVENT)

    def title(self, text):
        self.icon.title = text

    def asked(self):
        """Чи запустили програму ще раз."""
        return bool(self.event) and ctypes.windll.kernel32.WaitForSingleObject(ctypes.c_void_p(self.event), 0) == 0

    def message(self, text):
        try:
            self.icon.notify(text, t("app_name"))
        except Exception:
            pass

    def close(self):
        if self.event:
            ctypes.windll.kernel32.CloseHandle(ctypes.c_void_p(self.event))
            self.event = None
        self.icon.stop()


# ---------------------------------------------------------------- теми

LIGHT = dict(
    bg="#f3f3f3", card="#ffffff", accent="#005fb8", accent_dark="#0f6cbd", accent_off="#a9c8e6",
    text="#1b1b1b", muted="#616161", border="#e3e3e3", ok="#0f7b0f", err="#c42b1c", soft="#e0eefa",
    btn="#f5f5f5", btn_hover="#e8e8e8", btn_icon="#3b3b3b", field="#ffffff", trough="#e3e3e3", log="#f9f9f9",
)
DARK = dict(
    bg="#202020", card="#2b2b2b", accent="#60cdff", accent_dark="#4fb8e8", accent_off="#2f5a70",
    text="#f3f3f3", muted="#a8a8a8", border="#3a3a3a", ok="#6ccb5f", err="#ff99a4", soft="#21414f",
    btn="#353535", btn_hover="#404040", btn_icon="#dcdcdc", field="#242424", trough="#454545", log="#242424",
)


def system_theme():
    if sys.platform == "win32":
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                                r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as key:
                return "light" if winreg.QueryValueEx(key, "AppsUseLightTheme")[0] else "dark"
        except OSError:
            return "light"
    if sys.platform == "darwin":
        try:
            out = subprocess.run(["defaults", "read", "-g", "AppleInterfaceStyle"],
                                 capture_output=True, text=True, timeout=2).stdout
        except Exception:
            out = ""
        return "dark" if "Dark" in out else "light"
    return "light"


def set_titlebar(win, dark):
    """Темний заголовок вікна у Windows 10/11."""
    if sys.platform != "win32":
        return
    try:
        win.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(win.winfo_id())
        val = ctypes.c_int(1 if dark else 0)
        for attr in (20, 19):
            if ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(val), ctypes.sizeof(val)) == 0:
                break
    except Exception:
        pass


# ---------------------------------------------------------------- іконки

# Lucide icons (https://lucide.dev, ISC License; see THIRD_PARTY_NOTICES.md),
# pre-rendered alpha masks for several screen scales: name -> {size: base64(zlib(alpha bytes))}
ICON_MASKS = {
    "menu": {
        20: "eNpjYKAE6K1YhQRW6IHEIv7+RwJ/wxloAJxPn0ECp51wiVEbYPMbtjAgHwAASaJH2Q==",
        25: "eNpjYKALqL51FxXcqoFIHPmPDo5CJASdXVCBsyAD3YB9BzpwgEhcxHDuJQI66AFwhhXO0MUZHzQHAL3acxU=",
        30: "eNpjYBikgP/KfyzgCj9EVuc/VqAD1RzSgQWEMAxqIOuCBcjCJL9h8+43WWJk8Zs8SEFIORYAi0H8sY8/5QxCAAB7PKRd",
        40: "eNpjYBiBgMMnFCfw4UCo2/EfD9iJUPcZn7ovCHWFX3Er+1rEMAqoBAwXrMIJFhoh1D3AF28PSVdHrL2jgDJAbD4iNl8Sm8+JLTdGEAAAMx8jZA==",
    },
    "grid": {
        20: "eNqlkC0Og0AQhV9CVpDuAYoAEoLiIqxbtWfBIjGcoRU0TVB4LEX05xqI9g5MZ7aViCYd9c3szL6XB2yVts65MgCUYbChjF4kNQN3D8sOsNTyc095Tj1DSxZw5Hi7pqKgGt/215mhrqqqcY1jGhk6Muxg8nIn4LAK3JQYTLIsiwT2DOnHdMq4F4gYEgH1kIv1CJz9JxclGkPTNJNoTAwDlf953spAL17uCswenpq3Q8nUsIOglEz1ZvB4A3tBjSo=",
        25: "eNpjYCAdaB58+w4IHtQxMDC2PwIx3+xRAkkc/A8Fegw+MOZikMTL/6HGQLD5fwlD6f/NIGbo/5cgiVf/tUHU/P9lDGX/54OY2v9fUVni6v9VM4Hg5v9shsT/N0HMVf8fgCRyoU78IM/A+xrKbgH70L2sHAiy5YFMmSwQs8yLEW+QMPqUg3XIAtmKOWAdHmCJdqi5r3kYFD5C2TkgiQcwVyUy5MBcdZVeQQKNj03/SxlKUOJjMSzavBj0Ycz9IAml3W9AEf2wFciueQBivt2vQUbaYQAA1QPhgg==",
        30: "eNrNkjFOw0AQRf8BSMIRjEIO4AJyENIQpQCFQINkm4Y2JdcwkFBBTJ1I9i3cRBzBliKT9iezg9cyrRv/YqWnN5rV6i/QKKf3zyaPZ0IDT+m2q/KHf9m5wHBfUtoR+0CbV2BZ0VTsnNQbEsZALIeEnNds3Cbrk5u1JGMERMwNrMlArFPYF14DIwu/fbPDDXV6NRa6+lR6v0TjDD9019dIaBIpha6RA9sKj3pioXDEBqRO51wB38wMbEivvS38t0nNTqt/tgDeKpqJPUlL3F8cK9mVtO2ZHd2bF5Onc1Oor3TXa1jQAQXIQ/s=",
        40: "eNrllL9OAkEQh8cchD+VJsToS1CSA0M0VHi9lGJDltqEtxAx9Nz13ANQm/gUSqHwDgRMjnGPnWFncw2NoWCaTb77crPZ/e0AHK/y/WhKNawb1BozmXQ91j7QVqJSNNgKNCNRoaxVBeDq10Fd40WIS2oSa3oPEOiF+y4RQ+NNNeStaqED0NELE/v1BL34EG/kHD42ABouGRmvnkj4XQQofEmyvaVfq7WFP7WUVOeWbJ73wTpvP1DdFClDPpPg8v8CfR1wFz9vSLnJpH2x1wYilvNqSvyFJWtFWkuGHD8LAKWFJAm9mXHmnJsuec3c71n23uJTzvNBXmjnhoYYmLkR27kRGe/JOfyNzltl5aCe8byZDPkuvUo+hfccbcF7nHDftzt6My9Mwl7uiCMc/gCyh0G2",
    },
    "send": {
        20: "eNpjYEADYnzoAlmH/v0VQBIQTNr15/+f///EYAKcvqt+/v+x5dj/3wchAhy+i778/3MkX3zp/5P/M4EC7L6LPv3/CxRgYF76f/Wm32IMjP3v//87micJlAQJifzYxcCg9P//OQ2wASAhloT/yQxAdV/+f5iiBxVi2P5TECTPl3n+//9jSctBQiK/NsMcYj73y3+QEEP6/xiEe/n3/k8CUvu+8SJ5gv/LMQYGiT+rUbw6978BQ/7/EBQx8/+TGY594UYNk3MfNP4tQQunzP/n/vuhifF9+f+eHT2E+/73oAsxMMpBGQB32GX1",
        25: "eNpjYCAeCKce/rkaQ5Q/buuv/////0QV5Y5Y/x0o+uP//yNIouy+iz4BRa/2Pfz/838KTJTZZuZHoOiDicYyt/8/+f9LGCzKZDPxJVD00UQbRgag+IPe/1uAooy2U14ARZ9OsGQE8kDiCpf/xwGZS4Cir6bbM4H1gsV1/n/nB7Lf/v+/WQRqE1icofn/ehAn5+v//9/mWyLEGW79jwAr40s7DzTterkwVNz4/1dumGMt54O0vf9/VxbI6fq/Asl3AjmX////ABJnfPA/EDU86v9/EwDp/v+RAy38LvzPBpIT/y9AD9jc/5eAofDkvydGiH/9b8Hg+P8dG0ZczP8/n2HG/1mYUWf5/5voy//OWCL14v9N/18wY5HIBgbBFGzJAGj9f1usCSTn1XxGQokIAIisn+U=",
        30: "eNqd0z9IAlEcB/CnEsZRmkFGe1tjQSkOUQ4SZJM0VA5JDv3ZirayNQg6CBq1oKI/Ll1NNR3NSjRaS0EFDpmm1/nv23unmek7iN5w93587t7v7v1+j5D/DNusHOvlU/u0pAKIcUjwRXPQhtxIZu9BhsF7kV4Cv8jkEpOMUvvrCkrId/6Q0SW+MspJfsGjQE3jvGb94jMjRfK3EcJwA5iqUF/onlHxJmhhIUPvHhQWCKGERleBahoNzSmcsUCkVJLn7d85NCQTgI9Fl0B5p5vU4zghR8gILBxN05fzp25DPQofOKw8bQnGWeKnkL2GZBLw1pYbCmepq8fLVSRRvJnrtqlj8U7b2s8xbTkF4YYtdkYKwIo2nQE8TdUZLOBEm1wg2dJcvAhU9m82Fbuc0jqBVXqbA4Z5TRHHg5GQa7yYeLoEuElXAdvchrJm6XctAA5+v4WR75HxaOCrA9gpYVOvj29RBgb0lCZFQvcMWGlB1/SPyIi01frH0/QF+aPmLg==",
        40: "eNpjYKAW4PNxYSSoiCts7ff//+/iV8juv+zzfzBwxq2I1XPBh/8w4IVDEbPjzDf/EeA7LzZFjNaTnkMVPHgGptZiUaXdcAeq6MlE95MQVgimoptQRW8X+TLzg5S9+P//CzeKIoXya1BF7xf5sjIwgJWde/j//1IkRXL5R6CKvq7yZQOJQJS5AQk/mCLp/CP/oD7bHAe1RACsTKgfaDo7JMizDv2FKPqxIQLuEqgypif//8+HhCfUT7+2xfMjnAFWdlaIwQ5IeYBFXECK/uxNFUb2EkwZw9T//1+zItR96NfEqozl5f//MyFiLMch9h6M5sBQxuAKZDhCRTlzLkNUvunTQFPGMOf//2fMCHuMZ36BKD2TxoWsjPXt//8TUeJCMO8qROXryefhyhi8gUxr9Li1WfQdlo5OCUCEFv3//xBLUhYqgETweagyjo///3djT6C2B4HqJkM5QUC2Ca70DlT4BhpCK///v40zX9gCDYkCs7iBgdCMOwNd+f//AJgRBdShg1tdAVBaC8TY+P//dTy5VuDr//+9oHIAGEy1+LL3IohPEoDmauJTZwNUEM3AsB0YLfgLFWC6OMgg8uv//zL86vKBBmqn////TwG/OpBP+vf9/3+cUGm2EJjC//z/X0hInTU4OfyVJlg8glP4QcJlbQ5IXQZhdZwn/v8/wkFE4c3s7MRCVqkPAMzgmQo=",
    },
    "collect": {
        20: "eNpjYMAG9EKBQANFqOE/CPzNRxIS+X0mLDQ0/OovY4SY1v8GEKX/88vZM2CwWhEmxuCyByJ08e81JpgYHEz8rwIXc3aG2akFF7t4EVPsyhU0MaMP0VeuRH8wQhaTePjnyZM/DyVQ9Co+/PfvoSKaeYrfvyti2CEmBrdD6t9OdSUkoLH7nwTDwv9oYB4DA1NoUwcSaAphYiAWAAAzuHM5",
        25: "eNpjYCAd5Fx7BwTPl0iiiRf8h4IrnKgS9/7XGhobGzs8/d+HKvH1vwKY9vz3/8oZKNjmhSTBUPrrPxz8C0OSYBB3doGC2f8vI0sggNL/L8gSihMVoSyF/1+RJdr+t2GX6PrfhUVCIY8bKMGdp4AuMef/oQn/Jxz6PwddwvD9/8dA+N4Qww7T90CPvTfFYrnpj/8/TLG6KvRhKHbnIoAiSOLW/05jdND9/zoDQ9p/bCAZqC/uxF10cCKGgZoAAJQ0tNY=",
        30: "eNq10D8PwUAYx/GH+LN6EWISEmnSxNSIqTd4B2xESJpY9BV4BQZegEQsBqNQg7chFrHUZjmV+HGtoNwtxDc3XPLJtc8d0U/lO12RlZFh74Kgs/WJFTy6lD50gkPa3xSO2Kbe1cHqvmsC+/mjWTvhq3PXyBihnMSrUrQ6fZ7dAK2QhkpuMVNrAK8a6/djai0CRbUagPGVjlxTqOmOZOqC24DN4crU5PBwW9yU/pdx8X6cKaZi4ixTzlwDauobka6/veQSa/k7r7EgGsKrlyU1PAyIcico4lkx6V6Ou+DecU32ZS1O/+wK3hoEgg==",
        40: "eNpjYBg4oNe2chUYLK9VwK2Ksf3ffzj4kYVTXcl/ZPAvBIcy7g///3/dALF32+///1+LY1fnDDTEHsaJAnI2MmFVFwqUQvBWAnmXViGDlS3aYJkwFHUiT/9jgL8tmOoYdO5gKvyfj6mOgSN+Doq9G7/9//+OA1MdBnCBeJSgOkagglAi1DEAFYRhUWf04IERMeoW/P+/gBh1q/7/X0VndUAv2EDUWSN5BlPdvP//P9uC1Nl+/v9/Hm51qUD2533//+8DKvufgsd9zUDOn///gcn1fzdef7TBkkgbAf+2YSjDES5t6Mpwhd/W//+3EhPODElJRKUXHOnKF0hJ4VMmC1TgzcAg9ff//9OxoThB3BlgkILy/rL/BMFikLmC5wgpOysAdgBn7fW/uBX9uV7FyTB8AACpd89D",
    },
    "inbox": {
        20: "eNpjYCAeCGWXQ0G2EFRI4P5/OLgrABFr/l+uBAUV/5shyt7fYoaZwnz9oxBEWRTC6Oj/TWjKYApRlEEUSv/+fvbMmeNuIL7b8TNnzn7/LW36/9mZM2c+vRJjYBB79QnIfPbfVOt/A1BF2P8toaFb/ocBmQ3/tSBiDKtBDl7NgCLG5hsa6suGKoYAQDGpfzvVlZCAxu5/EgwL/6OBeQwMTKFNHUigKYSJ6DAGABOMc7c=",
        25: "eNpjYKAu0Fp/FwHWasDFpd7+RwavJWESk/6ftTKGAatz/ydBxSW//bdHMtfm/w8ZCGvy/30oNu6HakHTgNAyBU0DSMtkbBpgWjb/f9ABBFVcYDGuKhDn4f/NDAz/oK6fCpaYCuX9Y2D48X86UM2kf/+cgOJO//5NAvKm///BwPD1vwJE6b20tLR7EI0K/7/CJXjugY24x4MuwWCwbNWqVcsMGDAkkAFOCUWQxK3/ncbooPv/dQaGtP/YQDJQX9yJu+jgRAxVEwgAMwC12A==",
        30: "eNq1kztuwkAYhKcw3MIdIFAioPAJkKvkHqSIUlDRWb4CXagxnIJXwQFccQBi5QZB8carIV6/zSLRMI3t/fSNd3/LwINjWHYpllGB9hcrOY1KsH1mLT+tgi4o38vNH5KLQv3jsrqNFaNudu9RPldpr5Cv1bLsMerVaSdKZZ1ayEuNqmTv/9KVXKtjmBkw1eOG8gk4ZgM4DxI4yEdzBIJ8Pn4zhk0/XwiAPX3VNCPdmLrkTC343AM77pA6wplOHZF2JCCjGIqkTwyhoZiEMQwn0NJa7qBbHvT0wA0wpxjbmrwJfgL9kDfyG3/01289DF7UCxqWrtlqPPQXuQCUmwiF",
        40: "eNpjYBhmwHPft/9o4Ntedwxltf+xgio0ZU7/sKv754iq7tj//19KQtFA6df//4+hKHMHai3BdHMpUBjFiYf//3/Ng6mO+yWqgR7YjcMwEIdxQANf/P9/HMW4YuyhWoJsIE7jGBi4kAzEYxyKgXiMQzbQE6ijCHe8FwOlPUCM2///f1+7CgwWGCLkDRdAxNYCk8ddID8VOTpficGUib1CFk9lYKhCiffVMHWr0ZNNGJCC2LDqApAZBlEGEr0AFYaIgkSgZogAo/O1OCoLCDDUIUxBMhmbOmRXwV2KTR3ClwifY1MHDzXkkMSmDhugjTpfICWFT5ksUIE3A4PU3///T8eG4gRxZ/7//wMK8mX/CYLFIHMFzxFSdlYA7ADO2ut/cSv6c72KcxgVtwALgtPB",
    },
    "usb": {
        20: "eNpjYCAMBD2Y0URct/7874omtv///5+CUDZT0y5vIMWy5f//rTB55///XzMwMC/9v20fXOuC///PgoRWs8CN6fp/JlsYVajl/1FeiCqWtgCIUO7/Y3xQjfP+/3GDKvNmYFkLEuJ/+f8vREzp70rmU/9fx3Pwn/h/BKqXYdfPtf8ffPv/9sb/ZrgdYf+BGgXzriAJMS//fxXsCCmYCOfar/9XsqB62x3obTQhBpmP/7djhCK/FRMRYQ0AhSJVjA==",
        25: "eNpjYKAC0Gu+PA2LsNil////X8Km/h9QohnBZyvZFA9myL4CSughJMqAXC+Q+J3/b/4hm7QXKFEAFn+goCuGEA/58///K3mIOLKNgb/+L/XgwBT3/PF/BTPUHAa2aje4+M//S+DiLJv//w6CShz/vxkuzmCP5L+W/7sYGAxfgcVZ1vz//wemQ+7PPxXZD///7/NnYVn9/8ciuB0M2/9PufP/OzAsnhz5/8Mb2bX//wDNUel8+R9VnEHxz/8XIPezhS11RRLmtbjz/6shZjgnfvn//44slgi4AXS4K7aYPPT//28pbBKaq4+HUiOpMAAAcnSF3g==",
        30: "eNpjYKA+4AzIYschxRK47PP//9k4ZKf8B4EAHLJTQZKfOZGFuBq3NnJBmIF/gbLLUDTMB4rMB7O8f/wHSgeiyH4Cyr4HMTy+//8ZMnUKC7Kk9m+g7FWopB+aQzRfgLS6YJdUffr/f4MpH3ZJlSf//1czIIzlyDJHSMrf//+/FkmSc9f/H95w2atAY5EkwaHxXRYme///LWRJhtMosvX//xsxMJT8hUo2AyV/IkyW+fN/OoMHMHx+LbVnBEk+qkNyFcOm/58Dv///Bwr86yv+/3+ohOIjH6C2/z/97Zf+AClAk2RgfvUfYqdw0fX/D9AkGTyAgQwNIUY9fhQpweypP/7/LsaeEIQfoXoAFaSBHDKZAZ9sGi5ZoQf//z8QwpmwBTLSBWiQXwADOsD4",
        40: "eNpjYBicgNlpYg8fQUWO01/+//+/h4Ayo8f/wWAiAXXzIMr+OxFQlwpR9oIZQ4Y9e36rHJwn8AysbjqmslNA4S/6MGWncVmbBRbfC+HwnwTZ+f//Y0xr54LVfUAoOyeUPN8QQxnjWbC6S0jKsHmPcQbEPckElE0GSv3+eiMdvzKGLqDUe2MGApYydICUmaIp4/CSQVPWBvKoGZoygVP/P9uiKGvHqgwU0CgKzYECHy3R3dYD9v5DJHVWQH4+hhdWYKhjvP3//04QQ/wmQpntl//o9jKU////TwVo2gegzD1xiLLPmMoYRH78/98KsRQY+e3KUGWdGOGy8v//5yInoQn4/99dhSBlrZjB7AwUvg1KBPW3YIqxKWNghEgDvcDotOInTmUMDHX/ET4VLb2FSxn/OaCyO/CoZ7Qyw64M5IWPkvjzn9nBb99xJyQ4UPwIdvZpAQLZuRGs7BshZQxzwOo+Eiy6MsHq9hBUx3YCFN96hMtCtsy5zbKDtJwGAB/aVxc=",
    },
    "book": {
        20: "eNpjYMAG9EKBwImTgYHLGcTSBQo1/AeD9wVFH8CMfzUMIr/PhAFli27//3+rEMgIO/dbSOt/A9gEni9fuMGMhv9aMDGGK1cYhoqY4v8lTMhiTMv+yzPsB/v87ZJbt5e9BTP3MDDw1q8CguP//v79dwzEquWBh6Ltn9/WGEHr4cGADwAA+9N0wg==",
        25: "eNpjYCAd5Fx7BwSvz7ZJMki1n30N4lzLAooX/IeBj52f4OwcBoZ7/2sNjYEg7DiQfzQUxDRu+H+bgeHrfwWIkcyX/19igjAV/n9FkmDo/t/NgFWi63/XiJdQ/P+FgeH6/0kuQOCoDJZQdgBxpvy/ysAQD4uCW9v/b78D40QB9QXvvX0XCL6DBb6BmLf3BCLFMFfpn/9/ijixRX7T70YGSgAAy563fA==",
        30: "eNpjYKAI6BeVg0GEKIgnFgnhFemCJdv+/YeCXwvEJRb9hvH+tQAl/f8jgWfPkXk+DAyr/r9RAZvBbrMWJLTahh3MVX33fwUDw/7/B+AumPr//2Q458D//SDZ/XABh///HeCc/aOyg0V29/9z2GUv/N8JTDj//y+HpKRIUZAsLF2t/P+/mYFB9Ak8pfze8f//Tni6+v9YBGiC/OrP/7GATyvlkBMumy0kXVmz4UjZPf//d+JJ+H19DFQDAEx/Bek=",
        40: "eNpjYBg4oNe2chUEzMxTgwip586ACq1s1YEIMbb/+48EDlgxMNgcRBb52wJWV/IfFfzr6P6HJpQPVMb94f//rxuglhz9AZP6cQwqtPHb///vOBkYnIGC9nCnClR+Ban6XM4PFwIpcGBgCAVSKJ76/v//dx0kAUagglAGhjA0dQx7/v/fgyIAVBCGRd2q//9XjaobVTdE1QUDKXZ86jiBCoIYGAyBVCcHbnUcvUAFusDsdBkpQ787VC0DUidbc/gdkvB5kAaLbyh5/+fN//9v/UQR+moCNtn84n+84JwJPG8Hh0JA4eY/ELnfGwugQkG6WMs4jWMgZUfUCBaGHA/+/7/PTkSpKXPmjAzDoAEAyxDS4Q==",
    },
    "download": {
        16: "eNpjYMAKQkNR+atWUcC/XQjiF9yG8Qv/Fa1aVfSvAK6g4P+lC/8rIOzISCBR9P9/EZQNMWn6DJipyCaD2CvXIPhrVzIwlHxbswoK1nwvZmBgLloFB0XMGB4FAGsqMf0=",
        20: "eNpjYMAD1NQwxc6cwRS7coV6YuFGEDGjcITYi0/WIDHrTy8QYlYfvzhcuWL16Ys9A4rg/XsIIRYPFiBp/envX6ABUK7ffz+QlPWfPyAhCDf0fyhYvbs7mAJzYWJQgF0sBGjl/82hSGDrf3OgzLL/KGAxWLklsjpzHEEOAOySTg0=",
        25: "eNpjYKAAuN51xS7R9b9rcEnYdAtAJQS6bZAlNvw/JQCWEDj1fwOyhO5roAxQAij+WhfFLM3n/89O+j/xxP9Xemi2AGVe/H+GIm7oBab0Xv////81RNzLEETe/68Akfn2/xtEXOH/fRD16r82RKv3TW8IQ/v/KxQJOCBb4tL/TmNU0PX/Akgi+T8mSATrTLzwDhVcSCArzQAA02N6sA==",
        30: "eNrd0zEOgjAUBuA6cgI0kJjgTNiZOAET8QoSEwIJB4AIg/EWTg7cyaRObAw4sP3yiI1Qq4tM/str+vW9Li1jcyUIvqAN2J/VA7x/UaOKXxpXxlRToBBaAOlUTU48aI/clEavr8CJ9ADcNm83E1+AsxIZs/rhFG6Nd7XIHbNAN9KoJGhEdw3UorNBQiUHxBin6xyxBnJJx5lBM6UugIzqHlC8xC0QUl3doUyrD8f8Von+c8oyLI9Syp3+6895AIBGr90=",
        40: "eNrt1D0KwjAUB/DW3TaUbuKJVPAqvUcgg4p3SAUdSycRFyl4BqmDOIhDDvC3bdqmljR0q4NvSng/Xj5eiGX9SjiUOn0cBWgfxwH+d8O7QMSk6UgkAp0TQEKUIwkgdC6GhNLlDJHOuZcsc/WkqyYGmDsTq+AB2BtZCd/Ay8zK3RdRHL1VhTG3DRVTWQawVsVGNZX9bpT7AJ6ero2thk6SZGr1cJ3PYkAXdrtd7bbAbdz5K6XASg6X2cWmXB/hPUvOpBudYYyjXdb2T0bm15sYLTYd6/L13B701/4APd44OA==",
    },
    "network": {
        16: "eNpjYAACRrvQUBsGBCj7DwQlCP6qVQwMK1fj5i85npV1bCmC7/Ds//8XLkgGgnVAAWvnqlWrHj8GEu2sIL7PfyDz2DEg8d8LxA/7D1P5P4yBgefU//8/m0C89p///x/lDvgfXdf7kxHo5p+9ddH/A0CqQ/+D+P9DQTrQ+cq/gV45DdJ/Esj4o8ygGBoawAPic/mHhiozAADTx00H",
        20: "eNqFzj0PAUEQBuDJ4R+QuMTnNi50NES0qH39CxJRnEYot71SiEqjU9JfSSHRqOj4Bae7140t3InEW0xmn+zuDJFKWogUBRI5wosd9lsTWym3qPutiy5RD51/1oZZq43R8lvsyTOe0cDg7OjxGOXoK+dz4M7+4MVxuO4yyhbg0/3OFXNlG3zeYMM1MTjBLCmpmjj1YxS68RYoM1Xe7TVkwDKKDUzYJmgUDQtGHjOiAqZsUxSIZsj/sqRrS7nEkG2IpZS2m6SVy//qbPrFa92118WFEJraRcsKoRO9AOZodmk=",
        25: "eNpjYCAABDa8effu3evV3OgSrf8hIANdYtX/OiUlpbr/qzAlsoFk1v/VlEtM+H/92Itj1//PQ5fQ+gp21A9bDI/Ix+38vzNeEZsfu/53oYkwJ3WAwIn/J8B0IhNMov0/KmiFSVz6vwykcvKhySBq2f+LMImr/x2QDHb4fxXCsEp99r8niBcqzBfa8/9ZihmQ1QQx9xLERv67EG4mA8OL/0euPN33+r8bWCLk/+t9T68c+X+LgeHrfwWgwJb/iWCJxP9bgKTC/6/kSHz5bweMun3/E8ASCf/3AXl2IInNUO9agSUU/0J45xgYdM8AU8e7p41Qf1Q8AXHPm+BOTwDft72c",
        30: "eNpjYCAOcNRu3w0E20pZsMnO+Q8FU7DJfvx/F6T33v/32GT//28AUQ3//9NX9u//RS6RkS6L/v/FJnsB5qPL2GStXkMk3zlgDSxOq+L//4uteXAFpsP//9g0Cjm6gABIL5jhIIgk6fXlPxr45I6QvfcfA9xGDohFYANB/gWDRf//YQQTAiACjNXYBajXUQQhJ+m46P9/FwNmIFPqGsSi31kwyeI/EJELYgwMU2Hu+CUK1fkHJjKBgWHf/wsuARkgr9pBZO1Ans4IcLnwfy8Dw/7/+1GDCcYCS9BOdsP/96CEeub/f0OIrMH//2dBIu/+b2BgCIG5/worRJYFnkgigbzgtSCVuydLwkJDtH8XSGB9FKG8BQAuqxEq",
        40: "eNpjYCALSHqFgoGHIF5lpb/+Q8GPDDzKnP79h4O/VrjVTfqPBPpxq1v1//8qOGs1MepWDml1y///Px4aWlUVGnrs//8VuNXVIIdfA251Yq8Ryt7L4Ik41c2fIKq+7NYjlGQQnqGHOt/5q6Dg8f//j2HseV5oylr+4wD1KMoU/uJS90cWWV0QUARm1/qbN9fD2EDhAGR1YUABbK4GCofRSh3ftGdQJ59F0Zt07Q9E/FEPB5DLuB3Jd0gKk5GEQUlRGzkULiLUXUMWV2dgCAZSoaGZndGhfUCrGWHKGIGW9oZGd2aGgtwejOyFUCALoQ6kHdkzw0WdNXI4PUOE31NkcWBZyH4biT8Voa4XSfghJ1BA/y6cv40XoY5rDUKZOViE1RJSdgdrM6IkFpUgiLgNJwkVAQCAU+VT",
    },
    "lock": {
        16: "eNpjYAABYV8fIQYEKPr2//+3fDg3+l8lH1/NvzAY/+IcELngHIz/JxKs6jeM/x+sMuw/hKcQ9L8vFAj6/gfJALmOP/7DwVcLBob5B5lh+liOzWVgWLUK4Y7VK0nnzzvKCjfvMNA8iy8I+77bAkWlg0KhIEiOgQEATndDMw==",
        20: "eNpjYIAAZnl5ZgYUwFr35v//V9UsSELMW/7f6Ou/9X8TE0Is5/98oBLWxf8zEGIXX3KAKK435xBivzdA6E2/EGL/V0Lolf/xiIm1rvr/aBUYPPq/slEQKMR5+z8KuMjGwOD8vxbJpYyt/50YGEL/hyL7KOR/GPXFgv5HIIuF/w9mYFD8fa2qHA4qL/xVBcqkf0d28q8isHJOA2M4MOBmYGAAAOVbaPc=",
        25: "eNpjYCAETBY+ePdggSGGeNPf/yDwtx5NvOL/v8X2Sg5L/v8vQRGX+/k/G8zI//9dBlmi5v9eKOvg/0pkiU3/M6GsnP/rkSX2/w+DssL+76dAQqJo+tP/u2dCwO7/T6dnC4LFNd/8RwcP5UASG/6f7pi7q7sDArp3z+24+n8pSOLxf2O0YLD4/xBEvfqvjSah8//lgEu8/K+DJqH7/wWIOvp/orISCuj4fwwkEfgfE0SDdQafeIcKzsXjS04As4WlFg==",
        30: "eNpjYCASsAbN3LlzRhArVkmXe//B4I4TFsnYP///fzp69PP//7+jMCRNfv3/ks3BwMCR+/X/T0N02UP/f1hDWLa//u9Hk9T8/78Dxu75/18FVTbl/39NGFvn//8kVNm6//+ZYWyW//9rUGUb/v9HcP7/b6CSrGhU+e7//8vh4P//3eVB/FBJ19f/sYDHZhCdWCX//3/EB5KN/P8/ghE96Jiy//8PhXqVETNSmP7/r8NwLobDh58sMFlYYEpq//+fCqLlvv3/um83Gtj34f8vSOJK/o0tEv4VQ00xn7gLXe/uGfaEsxYAW/vrMg==",
        40: "eNpjYCATcFsGB1lyE1LlsvXnfyD4sdkJnyqRDf/hYJ0wTmVyt/8jgZsyuFx2FSj7qlqLlVW79jWQeYkLu7qJQLkdUNtEdgM5fViVyf76//8IO4zHcfz//59Yba79//+3GoKr/vv//yps6g7//78Rmb/5//8D2NS9+/8/H5lf9P//a2zq/v3/H47Mj/j//y82dUAPhiHzw4ACg0Uds3ZQKCgCQpFAH1AgNNSSBUlZ5Ov/OMETZ7iykv/4wJ9IqDLV73jV/X8nAVGXD0y/HszY0xBjHDD40yDs+f//b8WdxoEJbC6Eter//1W41a3+/3/lqLrBqG7e//+7cKvb/v//PAgr8///f/FM2FUx+wLLwxwIW/Id/vT3TQmqKeoPXnV5cNOdHuNW9SIU2RkWIaFYQZAmE2nVAABh4aQ5",
    },
    "unlock": {
        16: "eNpjYAABYR9fIQYEKPr2//+3fDg35l8VH1/NvwgY/9IcELngHIz/NxJE6rbC+P/DkMxiUAj63xcKBkEyQK7jj/9w8NWCgWH+QWaYSpZjcxkYVq1CaF29knT+vKOscPMOA82z+IKw77stUFQ6KBQKguQYGAB+p0Bd",
        20: "eNpjYIAAZlU1ZgYUwFb/9v//NzUsSELMW/9f7+q88X8TE0Is+/88oBLWRf/TEWIXX3KCKK43ZxFivzdA6KrZCLH/KxkwAIaYWOuq/49WQcHKRkGgEOft/yjgIhsDg/P/WiRNjK3/nRgYQv+HIpsU8j+M+mJB/yOQxcL/BzMwKP6+VlUOB5UX/qoCZdK/Izv5VxFYOaeBMRwYcDMwMAAAdStkhg==",
        25: "eNpjYCAETBY//PJwoRGGeMvf/yDwtwFNvOL/v0V2SnZL/v8vRRGX//k/C8zI/f9DBlmi7v8eKOvA/0pkiU3/M6CsxP+TkCX2/w+DshhtubBLoAHsEhJF05/+3z0TDqZnC4LFNd/8RwcP5UASG/6f7pi7q7sDAa7+XwqSePzfGM1si/8PQdSr/9poEjr/Xw64xMv/OmgSuv9fgKij/ycqK6GAjv/HQBKB/zFBNFhn8Il3qOBcPL7kBACMWJ3l",
        30: "eNpjYCASsIXO2rV7VjArVknXe//B4I4jFsn4P///fzpy+NP//7+jMSRNf/3/nMnOwMCR+/X/TyN02cP/f1hBWLY//x9Ak9T8/78dxu7+/18VVTbt/391GFv7//9wVNm6//+Z4Jy2pfyosg3//+MJCbJlRaPKd///X44CgmBWu77+jwU8NoPoxCr5//8jPpBs5P//EYzoljFl//8fCvUqI6ZbmP7/r8Pj3P//G4anbMr//xaYksAEkgqi5b79/7pvNxrY9+H/LxWwsuTf2CLhXzHUFPOJu9D17p5hTzhrAQCM8eEa",
        40: "eNpjYCAT8FiFhFjxEFLlvu3XfyD4tdUFnyqRzf/hYJ0wTmVyd/4jgVuyuFx2FSj7slKTlVmz+hWQeZkbu7pJQLntQhC28C4gpw+rMnmgDw6zw3jsx/7//ymDTV0d0JsqCK767///q7CpO/r//3pkPtDvB7Gpe///fx4yP/X//13Y1P37/z8Mmc9SN1sBm7r/aOpwgYFQx6wdFAqKgFAMYMmCpCzy9X+c4IkzXFnJf3zgTyRUmep3vOr+v5OAqMv///+HBzN2hzPGAYM/DcKe////Vtxe3P3//1wIa9X//6twq1v9///KUXWDUd08HBkQArb//z8Pwsr8//9fPBOOhO778///HAhb8h3+9PdNCaop6g9edYhSwukxblUvQpGdYRESihUEaTKRVg0AAJ2Okmw=",
    },
    "power": {
        16: "eNpjYAADBQUGFLB8OSp/1SoEW4UDwufUBnMtf0RA+EG/HIBc5uvbmCB8xnV3WRkYvP6pwvTL/wliYOi+gDDvxCQGhsUbQazQUBC5cjUDw7TDCJt2zWNgiP8uCONyf85kYOB73wHjN3wWBpLpfxMg3Og/eWC69f9aZ0FBx5X/uqHqPE//B4JzvgiD5dzc5SEsAFXgMRE=",
        20: "eNpjYIACHh4GDHDwIKbYlSsExcx4YGK8TlChtP8VMLGi/4VgIZXvd0RhYvxXf+mAxBb8t0WYZ/xvFZBk/3IE2Y5dP3gZGEz+1yCLFf13YGDw+x8L5rS1gang/xEMDO7/05DdFf0/iIFB8f8UZLGu/yCLb73gQAix3H/CCKTy/tcixIr+V4Eotku/Q2BCvj9vckE88uxvrzCIIdD+56UmVFb++P/vOyb0b/32/4wK3BSm8N3f/v//sS+GGSW8WGRkWWFsAPxJTKY=",
        25: "eNpjYCAMvJ95Y5fo+t9FuYQAG5IEpwhc3OLTISSJ/T9coOIiz/6vRpKY+/+dDERi9v/L3EgSbCf+rwSLS//6b4Viue7fv2oguvD/QTRXbf7fAKI2/C9Ck0j6fwBEXfnvDOE3/2+GMIz/PwFRj/4bQ/gSNRIQhur/Dyg64MAEomM9zA44SP6/H0Tl/z+MJrH5fz2Ikvr13xpFHOYPhpn/r/IgibOf+r8CwhJ++n8nN0J83f830lC2+ef/VyyhbKPT/787wVWZP/v//0CuraF11q5//187IpkrMvv3fwj4u1gK1YkyJVtuvru1o0KBYGICAOV/d98=",
        30: "eNpjYCAasEyZwoJb1ur/fyvcsg7//zvQU1bs+AVhZFnBmzfl4ZJsx///t0GWNfj//wo3TLb5///5jCgm9/z/PxUqKfvj/1k2VHuZ9v3/ow2R7f7/3wzdVep//s8FMxif/t+P6ea1/z+CzdP6/z8DUzYc6tDI///1MWVl///PAtGF//8LwIS+fZOFMpn+/G8G0aX//8P9JisLD4Sf/9tAVMr//wqYwcf3/38ZiLb//98fU9b2//8AEM314/8sTNm2///EwYyN/z8LoUtyPv9/FMJy+/9/Irps7f//UVDm/v9/vVElrX/+v8AMZat9/v/FBVnS4t3/n0ZwXsCf/79r2ODpNv/7/38JSIpDvv//f79ECRwgebf+//+VhGKR4eX/QPDm4vlXIPq2DXo2SLn2Hwpu57FjSZH6+TNXrZ1dZMJIbMYCAAFJrJQ=",
        40: "eNrVlUsoRFEYx2fGOxGTptgMJa/NCGMSshgLG03YEEnNQsluyEJpykLqymKk0MikGY9SrKQosmFnYyVCmqa8ySvM33e7d8x9HU2zc1b/7/t+93yPczpXp4t72WwxYU7AGQu3DCzHwq0Cq/+Xc3jK1Zx1sVeB9YQRSlBxV8CwDKv5AJ4StbiwQ4KlnwJfbeq89a/AjSnKjQIY0uqjiwLeX8z4DOwbNPtdoUSFEWOAyqjSnouZCp+MGEfANmt+PiAkpsqjIrpZnJ2ClYJsJWlicckvQL8gh4FL9rkdAFOC8lC3kgAHcPLP1gQ1B2xJApkclykxvcCmoKaBXfYFCQDrgnIDJ2xuD5gVVCfNPIOFGe6AQUEW0VyaWZyVgg2iPgcCLG6CLlyKqMeBD7M2lvUA+CJGwSfgZ26H6DMyT1arFlb7+Ts9fuXeA48WNZYfBN5LJY4O2vC6WokVn5HbparjrU8v83VQD/DLffoZ8uGwKeqt2+E9G8mKHPqRb95/NtFSlmMsaR475i1MJaqLtp9CsYKaM9CluoJS6tbNPPQkx8KFuNVSe9rfz1W2xd5YkRP3T+AHN9YzAw==",
    },
    "upload": {
        16: "eNpjYMAKps9A4Rb9/1+ExC38f+n8/0oE91/RqlVF/wpg/NuFDKtWMRTcRtIB5KMA3PzISAQfxIawQkNhosg6QeyVaxD8tSsZGEq+rVkFBWu+FzMwMBetgoMiZgyPAgBC8DH+",
        20: "eNpjYMAD3N0xhKz//LFGF/r09+8nVEGrT1/u3/v4xQFVyP7KFSsUwRdAbVeuAA14gRALN2IAiTEYhaPaAhJDB4TEWDxYkMXAXL//fmDOmTNgCswN/R8K5qipgSkwFyYGBdjFQoD++r85FAls/W8OlFn2HwUsBiu3RFZnjiPIAapqTg4=",
        25: "eNpjYKAAtP9qxyoe8+//vxhs4n/+////B1Mm/Pf/i//P/f8Thyk+u/t/1xR0mdA//2cwdv3vYpzx/08ossRaoDgDUIIBKLMWWULCm5EBLMHA6C2BYT9YAhugXMLQC0PCyxBE3v+vAA3E/9BAVPh/H0S9+q8N4avNUYMwtP+/QpGAA7IlLv3vNEYFXf8vgCSS/2OCRLDOxAvvUMGFBLLSDAD6/nqV",
        30: "eNq90zEKwjAUxvE4OmWsTkJcPYGDeAKnVsELKEKhN6iog0gv0Ht1luogODno/tdoA1pfXRS/5T3eLwmBEKV+lST5gCmklbjkluUnrOIFHOEAGxn3YxhtJbbY7kO/JXAAO6OsKrOD4FV9cqMeqkyOX9rc0cqp0h3x2oVW5K9aD7uSdsO6LREnN+lBz/UnIlvm4CY6y7TrYV7S5/xAY1FrENs64+1JbhnC1NbmBTFn775scBZxUJzSmK7Wpawm3rc/5wpz0LAN",
        40: "eNrt1MEKgjAYB3Dtnop4i56ogl7F9xh4qOgdNKijeIroIgOfIewQHaLDHuCfbVNBtunNDv1Pwveb374NtaxfyYzS+QDmPoCn389yVCn6oEfBQ71BrAfypm/gZW7NWXECjrkJCubHQOwaYF37OssAM7l77sREqcoxOaRwHDKVC1nGz0I6y0tZaDrD2vXl7+qLjSJX79pqBER611Y7BQIQ5bKOcwhxhjjtWCO6RO8OjdsDt6mOOSWwEY/r6ospY3WSe1VcCDe5wpizLd8dXIwsaDYxWe00fePt0h71r/0BdZ44Og==",
    },
    "star": {
        16: "eNplT1sNAzEMM4RAKIRCOAhl0EIYhEAYgwuDo1AIx6Bj0DLwTn1IneaPJI5tRQE6nMMOqVV2rq3pj6y6GfzZRNrpu3QVsgUgNLJc4nmHY9iOcNPDmFYu0Z76Wos0B62DV1370ZfvnYEYgTz1bPG5WaLlmSNNxMjPzFt/zlnCP76xdTus",
        20: "eNp1UFEVxCAMq4RKQAISKmEScMIkzMHmYBJWCTg4HICDHGzA7fHe5ac0pG1aogZmmmFSMjN3AMcsgyrMLBOZhBZKpLAtFX9eQC6pzcB1eiEGEHW7FXbTWFLiCPfu4hC5Vrg3VbuQDT/SITyGOPQVTAp9wxXSPGClwZluc3CKUuZ9+ajWHyTlvfjCzvrpl0NKUBGtsc/IiPcQicjjAkt/LZb+4AtrhF2F",
        25: "eNqVkGsRxCAMhCMBCZVQB0XCOSgSzkFxUCQg4RyAhDqgDqiDvdAH0A4zN5c/TfbLNglEv2MOc1OXAGQLOAaubZBNi4Mli0/L0FEH9LUohnEKbCC2hGkcxNGahnIsqRTLUTieFfm7eqNOtzJ+ZSUSecT+Ma+P8Lv7QVi//nsjl34QUVbM+k5sBrbo6Tqfc18/i7oBVYCGybmBpnvXy8G9iN6VmwLk+TJOSoSyIQvApqXe9qyclHrNfqxJaVftbq+is9VN/8UXEgCSXw==",
        30: "eNqlkmERgzAMhSuhEpCAA5AwByABB0UCDjYH4KB1AA6KA3CQvWQbBEbvdrf8avr1pelLjfk57P1u09QT+SQsCVGmpeuaFEPatkkxpNamxCw1JiHORkjxqJXGTO8Xles9t9tw1vDK964qpOBC7+heh7tPvuCKwIs5dM1WL2u6MPPuIEfjhX02SjE7EY1f2I5EE+9e4Q1iOZwxw8e280CiaX/Moc73LJd2lVEH/+BpdvK4TGXG1OfKtaaYjPRaFNKpTGuPQBOYg+WLA58oaBppECbmOxgQNcXMmIXbjYcS/esi/RlplkZLGY9uGh+C5q3NGnzVzubt4Ql1m5u/4wncE9Hy",
        40: "eNrFk22dhCAQxolABCLQYIlgA2xwNNAGtw20gTZYGkgDaLDbwGMG31ZmD3/35eaLMj785xFmGPtzSHlJNs3zdEHWzjHaoow/Qffkl3BlIOCsLQMBp1QRiDjGikDEMVYCLrgSUHQJl4CdyDk33QwPPBCbMhYXj6HRt5Urh3kPt2S5OyQHuV1Aile/1RL9a897nqwAyLZGvVnnyrR2wUbTAp715zOo4TuUucO9f2w5Cbbu+Nr/IkRZvyxQWJFFj7JUmvKI3sw5kZWW+XYQTsSkZFXMerV7VKeiKVzWSrHJHDmOuY4Y0NwLeM5kKvenqDOgNlOHuprmjY999IWdE4gpiQ08xodeutHruBi39t7Dw17tD72poYYnvHRJZasqTYf/zj2rFRPSvIV1rUhd2P6vDqQO5yu8nQIq3XnaxWjPd86NHQX75/gBEN51XA==",
    },
    "refresh": {
        16: "eNptj8ENgzAMRT0CI3SEjNB7e8gGZBQ2iDfCNy4R9M4BNkgGQPq1E9QKCV/sL9vv20Q34foYe0cUQpUREAFiJ2JyKd6S37dkmsujLb3WI2mCb5ACYFIGrmyWf23806OG8HUW2psVk89x6E3pWN+uGebBdtK+Pes9+VMZ0jEwjsDw83CBObi7T+kLVAk+Ww==",
        20: "eNp9ULkNwzAM1AjaIB5BG5h9UngI99YGUpd0yQZWn+zgbCD1LuQNkg0utB7DQABfQREH6u5IIQ7QtuWthIlgxLsUBEqM8ghOaxcQqXAK0Hm8++KZOQ9VNc8zEmfrlNCrKHruYqhO0lp7m07cwf3lou1rQjM1XN7NntMl3x4OXE7T1RgjK+dXxz4FqJoWNnlgvtTQCiH7vvDpyimQV+KlaYEfh2HkU6iSj4R8LKvoYrfQ5aGji4sfdO9fEQ==",
        25: "eNqdUssRwiAQpYSUQAkUkBnpIHQQOogdQAkevVmAzmgHbAfJzasdJFfHwxPCL5Px5F6A95a3b1kY+zd4Z9zs3CDCwdmCG+RwnEkgp4/AZLXUljylCyFmLCrlyAm4ZmIENbWaDYJptxS8uTv3TAQHVEmX0cE77BWmjW1lfZzbqGR/t0bQe2hYtV8QO1zgtaoe9xc06Lf4KVZtL8ZHtyHG6P8TrcvqGOBh9eCT6FGbn5P/kG6qTuNyaeAGjNmy8i/NMyF1GJDpD73xg6GEB4JxKhOs72NXSXEkWsgq/vevYV/FMJo+",
        30: "eNqtk8ttwzAMQDUCR/AI2kC8t0B8yzEG2nu8gbVBMkCAegNrg2aDdgN7AwvIACxlhQqNOrfwYpCPf8rGvEbcoet27q7gERTCYaYsAyZ9prYw+CIl39YYIi/QjmwLHgHQh0g0N4paTvprxbW6suupUBhVmiRNTPnvpn4NK+c+boUip9VQeguLGojsFr2YPFlYLaXCJO97Seyf768hwg0z5GqeCDboSE2OnbZCpZ7dCuVu6ufdeOlm/+aSVCsaKC7fi0yvsVWr+k9/JDFXoNsnooZnor7U53MfdFE+7gSFntNrKbGW00b76H059zx0DsB1A7tOVk3G/lf96vrHfto8GUrvMeijQCsa1t7X+KJfx/wBxdPgTQ==",
        40: "eNrNlLtxwzAMhjkCR9AI2iDcwOpcmndJb21AbiBtIG0QbSBu4DQ5FymsLqV4594M+AjFR6JjaVQw9RkggR9A6CkMHxgbBsYO2J90HU6p07vyNp/t516pPqaam4psZfpUKCWijC6WFGDS+rc646qL/rC0lfvZChOSJly1aoqGCYghu4jDOtpH+i6uwe+Q03cb8yo19p6ea3S0FHoBe71HHBRkSZPOW4Gu7oiCT9NwQSE/3dEE4bK7UY89ju6x4LcFvdevqAo4KJNEZZzYUZrX1bjLbbrKFRaa8J3CfY93OV5y+7WMq6FopIBrgXPu8eFblHVZS2Ry7lfQ8r+6/Pvn64aldcS3QCJmDu5vBCwNdwlfIey0NvkjhmgchBkWpViaNBkuPXm9WRVR3pNeDxJHnRGISrtUnBDrs1ki0ajaSa4Xt1VmsNX6I0YZBzqU8R5ayD8Kw3apWJuy3oS6woTzceScoCexH/H0hh0=",
    },
    "close": {
        16: "eNpjYCAZJCSg0f8TkCgYC8EFs5G5IAEULjofTT2aeej2obuHJAAAyIodcQ==",
        20: "eNq10MERwCAIBEBKpwPpgOsUIwYF8zW+bnbkZCS6f7hFahxJTGdQk3URE9WQph0rOZ408EPPYDyUCDjQuyq+9Rkl6rF35pWEf/g66k+tLls=",
        25: "eNrF0cENwCAIhWFGYANWY0PZRKbhak0NxYJ3PZn/S5oXC3D7cMPvjo0DZHQX7EMCUF1mV4QqubvUvoQO/RU7dQCyYXTo8/sWq39dSausPVjEd2aJ/Ukkdk7Z3ople13h638bHgFvRyY=",
        30: "eNrVktENACEIQxmNERyBTWWz3kXNHUTpv37RPkOUInLr0d6ibF2jdMB+ZYCnywj4hUithmNbueMT/NwzXH4FJy7hwhXklHamr6I/otOgk+Qp8ATVc/qu1y6yPK+7cyc=",
        40: "eNrt00sKwCAMBFCPkJs3N1P0QGm1Umo+RkqXzjI8FBwTws4fgeOAlRkSRTaESISKY7Ay6SAx2FiC4ECLMWizAc7YC87ZAz3WYc4e69BnFyyVFXB7rpdSdo+L970RfFaKB/uDiK51pnwKnc3h0IINWVkWFJ0aEEVZDWr7wTutUO4HIqzMdr7lBBGmw7U=",
    },
    "link": {
        16: "eNp1z1EVwCAIBdAXwYaj0QywDqMBtCCGNnDIUbeP+T44XkQ9ApuQiNj1sao1A9Jx+87ZO83Ua1VP7vQRgHXMN0K36iKIpoORcDDn5UpzNc9vza85bi4yUuKJRKwRpvTzzQdTrURv",
        20: "eNqV0M0NgCAMhuGO4AhsQkdgA91ANtIN5KY3GcGNPik/AUw08T3BE0iaEn2npbkjRsz2yLwDHE7mjG2iCw4xBXjJRVpZjDGVv4EoGzf0sEjhTtUy5am4knON2fTK+8aGNH1nud926tKIZHShydQVldTrvm84Hl6j",
        25: "eNq1kssRwjAMBVWCS3AJ7gAVkB6gA9wB7gg6iDqAew7QyQMiyYkdTjDszbvjz2hM9BvxjpmxDwxju4V5mDzsRyO9V+GKSUP27cjqb4MGwYUV84E1AFyvmD1tg3qKeLTB/OvVsQnVGx7cH1Mb3DOkDcXP70MqgT6GZY5/CILTbsW5hoKOg0+oyFpL/vbDPAGxdKCB",
        30: "eNrN09ERgyAMgOGM4AZ1BEZgBDeQDcwGZRM7gR3BjOQG0bYQIsQ3H/o/cfcd4Y4DgBvrpue3eXkYipx7G+q3rK+r8eGj8bce5zWFCpOuXBIMSf2xphQKQtLI3NdnBlBqoK0ZYWNsVBA8drUWzCltUakgMjY6yE5iapRkrKWeBrjW0h/o8czGM/bqTTk2Qn2VdaQmuRDPuTu+zQ6Kq+f3",
        40: "eNrl1NENwiAQBmBGYANXYARGcRPZQDawG8gGkNjn6ggmHQCTDnBSY+CO9rCPTfzfrvkKR4EKsavIs//mNg4H3llAGTa6sTGvDXP6aXb9zy7vn/FCfqBPPueiCJuKk1fcDUTMHn1xlMETMxmy06l+hZxOYSaKM4mtLyEx5AJeUc3arrCmQ2zeGcs4zNLOWLnuCEOpHMcqxzLqMFMxKsaR0TqAjnEeT1o1jkvSW8MdIUixwbU+2D84h0pTriJNBDConO9b9MskBhq/54CLo+ecg64+htqERZzRO/hhvwH6Bp/t",
    },
    "back": {
        20: "eNpjYKACqE/AEJr/fwOm0AUBagnt+P/58H4YgNq+4f/nIwdgAOaiBf/PC2A4jmLBDZhh0JBAjZBkAABaGS9X",
        25: "eNpjYKArCNhvgFU84f//AhziCwZCvPD///P1SADu6vf/UcEBZB0NSMAA2Y75DLh8TS+ZAhzxccCAvgmAAQBRfUlz",
        30: "eNpjYBj0wOD+fQHcku///zfAJ7lgyEjafv7/f7s9CkDy9+//GOA+XtkHaCY7oADkEDX48P//fDzhP7ilDfBIP3ggMPjTNwMAPott4w==",
        40: "eNpjYBjxwMCAKGXz//9PIE7Z/wnEKftgMKqMRsoOA5X9Pr0fE8SjKAv/jxMYkKMOYu+ZAxhgQwCaAxcAFb4nJuGNKqSewgkMxClMoGa5MbwBAFYvwUA=",
    },
    "search": {
        20: "eNp1kE0RAyEMhZGABCTgABwUCeugOCgOFgeLk+IAHICEPXVmT68tv7sz7bsk+SAvmRDyX0LQK5ABH6XHJHTF7sxiMwLrzMLX3CA1AwnfXzVsTcI+OogHLxFuWiuo2momY7WQWE4rVEPafesHXWJOk1nIttUw5Igti7g39Dp4H5bxvDEqVhzYxjSLosjdhIQrY/XX/gyHXJt8veXvm78BbjJMZA==",
        25: "eNqdUrERgzAM9AgahQ3iDcIGYYOwAS7ThQ1gg2QDvEG8gdylZISPc9ggkUuDKlmvl/7eMuZg0KWbeOrOtKvXM5Zgq9ofQHS1bVwE7gJIdZfTHui3OUAlH2UazWv/wuGsoEFUC2OhOEUwZixvj1oBLcYlWak5LHxhNApwhfG7oy3KWaniMjrp65UNYdsmdN2kDcmgO612vknaAB6up27gVMdLIDbm/wgVBYWQdU8/tl89O0QKDpj+HIB3R+7mAy7rdu0=",
        30: "eNqtk00ZgzAMhpFQCUjAwepgSKgD6qA4GA6GA3BADfDsuCN1UBx8CxvQP8Zl66np2yb5kjTL/rIulVLX/BAVHT5rUim8wa2pCBl70GEreZaXtaGtCChBw7ebDeHSg2S3zJl8hnXJFfSS+a4k0O1GD/AwDw3smZHfSEEO1FsYQMYCZ2gXhcdUY1p3NZAUx53RLiluu9MyFL+WR6cJZgcyDCYWQumVmgI3oVzrF89Emp5Bl6jQtnIvCY7+ZUFNG1ZZlUXc4XKmEzuo+zIGGGOc9/vgGPH2Fc5HUWvKTreCraHE9+ldMD/F8mT2uWS/fZ4Xeqi0Nw==",
        40: "eNrNlMuRgzAMhl2CSnAJbiATSkgHuAPowBz3FjoIHYQOoAPoADqAAjLjlSCb+CFnuGV1wvaHfr1sIf6DycJc78bk8AkCM9k/6/IkZhbrWpfxzrr9uEcb98+CwdSwQZc9MFnOtLzF3ggbXaVy5UAS7f0kFYHaxyrColAIlJ4qZjrGJcuQa0J3XBWawOHEqG46qFw5zcLfLmxRW2sHpwTI8Q3VeOKF1/OtpEzUa1UnOeEl2B7k0roQckM6PullJVmu9PIl7yXL4RS1zrK3dkrJ6qCcnEOcttVrAA76oiIM6+q29ykQgT+4OUOc2OKP1hW3Hidu1Ozt/Xe2X78BWHC552es07nYbt+DBbUNbD6NLCgbl1orEMCDQlXPl8C2ejtNgZQA2rvZH8BgsgisxTHwCCegruGLL/cvHms27g==",
    },
    "plus": {
        20: "eNpjYKACKEjAFDtwgJZiBftB4P17MAW1PeEACLx/D6YS6OcWqO0J1AhJBgDieSTT",
        25: "eNpjYKArMNhvgF2i4X/DYJIwqAeD/f/3QxhwVx/4jwoOwHU0gAFQB4RhMLg9CHP1AQP6JgAGAMUGPFM=",
        30: "eNpjYBj0QOD+fQHcsg7//zsMD1kBewjI//8/H8pE8vf9/xjgPkL2AabsAySTHSCg4P//AihTYDiHJNzfDx4IDP70zQAAAQBa6Q==",
        40: "eNpjYBjxwMCAKGUJ//8nEKPuwP//G4hUd2BUHY3Uxe+Hg/f//79H8OJRo/4/TmBAjjqGhA0HYABkL5yzIWA03gZe3QZq5nNiy43hDQDD7qdz",
    },
    "minus": {
        20: "eNpjYBiSoGA/EkiAiCUcQAIJQ9NfDABL4xOF",
        25: "eNpjYBgFWIBBPSowgEkc+I8KDsB1NKACg9FAxAoATNUgIw==",
        30: "eNpjYBgFgwQI2GMAAYTs/f8Y4D5C9gGm7AMkkx0wgMBoeA8aAABsizCJ",
        40: "eNpjYBgFo2DYgfj9OEA8ijKD/ziBATnqGBI2HMAKNgSMxskoGIYAAMe5WcM=",
    },
    "folder": {
        20: "eNpjYMAGDOyBQAFFaP5/MEhAEhL4fyHAwSHgwn8DhJjD/wawAR/+74eA9QYwMQaDDQfA4ML/93AxOJjwXwFDrOG/w2ASE/i/3h4F7P8vwHDgPxo4AAyYhAYUkMBANAAAdfpgsw==",
        25: "eNrd0MENgCAMheGO0I1kBDfQTewGsIFuIhvABqzABk9CJKmEi4knv0sT/pAUiF7jLaBIO3fB4Ra6kiCmmDPcMwCmTlPunM2iAq1QRAVi0xwIOqhNgXGgv4f68gg79SwikWCk/C6Lz91p9kJfugBKYpnX",
        30: "eNpjYKAIGOTXg0C8AjbJ/f9hIAFTsuA/AjhgyG74/8EAYsGH//cF0GUP/D+AMOX+fgTIF0CRZVjwHwW8F0CRZUhYcAAOHvz/X4AqiwI+/N+ARxYsMSpLc9nzIAlgpObbYwHx//9PYGAI+I8TBABNaMAh96EBmqAdsAEGmgIA5sDX1w==",
        40: "eNpjYBg4oFA/fz8YzI9XwKMs/z8CvA/AqSzgPwrAqfA9UPIAFIBMFMCuzADZjAQgZz12dQ5AKQRvA5B3fj8ymF+vgEWdwIX/mCAfUx12hQGY6hgEHBoOoACQ37CowxpuBkSoYwAqcBhVN6pu4NXhKy3AGdcBonx/vD1OEH8eauGE/wTBBHAGO0BI2QFoUdKAV+WBBoZhBABRGniu",
    },
    "folder_plus": {
        20: "eNqNzkENwzAMhWFDMIRCMIMGQiAESiCUwSDUDGoIYZIyeK0SzWu2HfJfLH2HJxP9S9a7ZaAXWulBjBJDiAXysYDcBk4cvV3eRqLWKqhu3obFLcZ+M4Kb2YRJf1Kexmq1mvLEnuqvMbsx9nXoAJPhq3uXUx5KNN0FQ6Fyiw==",
        25: "eNqtj9ENwyAMRD0CIzACG5QRukGzCd4g2aBsAhuQDbICG1yhIqpr5aNR836QePKdTXQaEwoa29MosWBQlNnAvnGvWL4F4N+vbzNp5yEETRCwEGT8TkSRQmwKSGGD/RRLwT35d2FDSEhhpAkRx55RC8fcJpjd/+U9LbtjoS5fMd80M9aefERrM5yr+q2Z6UpeQgu1gQ==",
        30: "eNq10mEVgyAUhuEbgQhEsMGIYANtgA1GhDWQBtpAGiyCa7Db4BtuY8hE/my+f59z4HIPRD9V6fNSI3M4IdRusUNMbXQEV68LGLP4VgcXT5mnmBaJkkXSXSRKrXWfbkCXahJjLOgTEu37gqr1k/+nQ3jnkFMOyjlVxvhlWWPUATNLQBZ2JWVpk+uuC/g59SlTA1yIauxW+xPMjrF5f2iViw7tASpWAQQ=",
        40: "eNrd1O0NgyAQBmBGYARHuA16I7ABbOAIOoIb6Aa6gWxAN2EEeloSMXxIYlKTvn8M4Ql6cMLYc2m6cd0zyqbAWnfEiiwT7pQstDSpfbYVeZpBuIaiwZx2SFPHaKGRWcOMXZNw/O3itLFLQxE7xrHXp2y1JVxy36DCMQJ4w4G1UOMm56YaRwXqHzuwQSdC3k3hYQ15p0KnCt8HiGios+gBD+zLUuNUUEKxXwDu9lXptth/XPzyVb6ykca/cHCX2Y+Q6yum/VXSF6Xu2R/lA93UwbQ=",
    },
    "file_plus": {
        20: "eNpjYGBgELAHg3AGOBDY/x8G8mFiCf83NIDAgv/P/8+HijX8dwDTDv87LsAEEWINAhf+T0ATm2/vffu/AbIYwwewPTtQxBQKQBZ1oIhBDUUSa2jAFDtwAF3M3v78eXt7FDEHiN8cUNQ5OJw/7+BA2Dzs9qK4L+H//no42P8/ARymB/4jgQOwkHaAAwEQHwB3j34q",
        25: "eNql0ssRwiAQgGFK2FIogRJSAh2kBLaD0IEpIR3sHr2ZGQ8eKUE7WPN2QXSc8T/ywUACxnwOwkX2ro0CFN3pBSzRrfVCWljcsRa9kgzMJLEKszQleElElORWAjzWk91LMOARsZfzGyw54RwgQB2WM/0O0AYSCi2UELd/GEuwAydJPNj/N5+ybOtQ+fIO9BPodsjvfA63KThmwyOabz0B9Q+/Fw==",
        30: "eNqt08ENwiAUBmBGYQQGMIERevTYxAXcgG6gG5S7l25QBjDBTajx6OFJG0EevpbE+J/gfQmBBzBWjTqNMc5fBMYOcDTSULjZdzw8Afp8XYA2TSxcJ8RBVaZWIC6VIf7ShRtanZTy8IA7pUM6145QNUXdExqmc46pVmhRy5TzDeUAfF1/Himt+9BBrRWlPh7UU5q6NPx7V9URM2ark3Sf21LDHYnPi3UjTiitvfYlXVqnOdsiRtX/F3sBxCQXqQ==",
        40: "eNrN1dENgjAQBuCOcCM4QjeQLXwlcQAdgQ16G+gIbkA3wA10A0gc4CzWmKP8RYgJ8X8paT5Cr1fAmIXZ6uwOG4jISZpbAVwjIG7EKoE5pc6LeL2gIqAOwDBVmsRZAMNMkToDIHQAYhfh8buL0E67V1/24eI87T555B3dNcw7Yy/dLDeqaAVHztEcxyI8x/WHbGVHrq7rVqQNQywGO9bt4t8dsfe+f24YmP5vXxb1jZjp93NVYlcOXFh6YxGzjS4q912LqdR91zzzgxeWc0zV/q4MZunfwDwBhMDmLQ==",
    },
    "trash": {
        20: "eNq1kL0Ng0AMRj1CRvAIbJAbgY3iTRiBEc4FPQVFihTQX8Ft8MXBgA4kRJXXWH7yn0zkPA06IFiQ0iGLkVGo4BWC4DnHT+oxRmNEn96RzemMLg1qDKnDrPyr1GIM1OOVqxqipjo6W7ks/6er84NzfX/f2Qna10q7vZAn7Ey8dXBYcfMFIHZ/Rw==",
        25: "eNpjYCAA8s//B4Hz+WjiAf9hIABVYsH/DQ4gsOH/AlSJA/8bwHTD/wNwsYb9118ffv///n4QuP///eHX1/eDVT34jwkegCQUHM7/L/BJcYCAFJ+C/+cdFGAWOCBZ54CwBr+EQb0Ag0C9AaZEA9DBIDxEJAwOKDAoHDAgwefYJfoF4OIC/QiJBrTYaEBE4gUk4QsN+NMTAIlKvwk=",
        30: "eNrdk70NgzAQhRnlRmAEj5IRskG8Qdgg2QBv4OsoSU9BSUGRbPBiw4n4TxFSqPIVp2c/yXon31XVPtTVLtxUwdTY0Lnrbh/sAZ75u8BpVWegLrgqVR5q7TB3PdCvqbzq5sG2lMSJWcKRcUFGniYWnBoBNrTl1Vl7YTe/unQhKSXXwEgpuQyW8i/u935Jk5Qjf+Eeuwavz8EPhw1wo8XRQKaEC1Frjmhoz269AaZ0GXs=",
        40: "eNrtlcENgzAMRRnBI2QENoBR2AQ2IBvZd5CC1AMDcOAIG7hJobRNYhC9lEP/Bb78FDuS+STJV1LZKrVHpYY3GZlMJ37TJIKGP2Sk2WytguUdKmuEA3NbgqcBa3KZe7mQgxqxHxt04+EmNyA2Y49Yr000H0if40CTa0nUDy1taocbkWtOGoQryJf5PbcslMoOOHysiZoY97ml4Nk/d3muYHIP4uJyewohFoSHi6AyAKEMwqiTvvHOi8g5js1+tqXRE7tIBKo8kDr/I7gD6DfqCg==",
    },
    "check_all": {
        20: "eNpjYKAUGMwXYOjfDwbrBaBC7/8bMFz4DwEGQP7/BKBQAoo2gQ//0YWACj9gCAFVGuC0ez3E3v0KSGIbDkAAXMweU9/8/w7IXIX5BkChBahO+f9+PZoQA0PCf4jQeYTfGBgCGsByDRBrNwhQFJoAucVDXA==",
        25: "eNpjYKAfSNivwGCwHwYaEOL//ycwFPyHgQcgsYL5AiDxBUCmAwwIgCQe/D9fABFHAwYf/mMVB8sswO4ihQQCThaoh4EAVIkGVOci6WiAASQdAv44jD//PwDDTQZg8QsC6BL3/ydgFWeY8P//fai4PQxAVC34DxVHhO59qJ4NEBUGB2CggT6JAAAwCWaN",
        30: "eNrN0tEVgyAMBdA3QkbpBs0obCAbtBu1G9gNdAO7AWyQAsWoxXj66fvDe4gJAJw61AcGHqLJS8VBxANx0bxM3zv+4kgA3zWesnoRN2MbTkUmCwGXf2JhYRtTcU//TX3VXFqdVvO6Rt+HSqzZVubuoDVXD9Y8Et4bNvRU0O3tSrcweAtB46p/vmlqk4XrzvB7+4lfcS77XDDyWR/5B+XJmrU=",
        40: "eNrl1O0NgyAQBmBGYISOcBvoKGwEG+AGHUE3qJscG5x4Je2B4SNN+sv3D4l55EA4lbpzAHiYssCFeSITh5XymCsjF8eC8bOChbOIyVlIhQERJKtlIYqwy7gMPruMJ6QBlmCfMRxhcY0O/njKfpWxuuKwfW6fhEEHyybj9K8b0NaOvKtf9bUUrOneXcFs18175QcY3xbfZwrO74pdlqBgRR8hZPA7W70vIxRFt3qfP2a5kDkL3PEPegClugzg",
    },
    "open": {
        20: "eNqN0F0RwyAQRlEkICES1kFWAhJwkDpoJNQBOEgcFAk4SB0EB183kJklbR96Hw/D8mPMr2iUhgsF1HxHFtkxuwxSY8x1QMGzNqkZWtNRAav125rRdG8FhNNoh/ZothU5+2xFNd/PjM1SsWrbq5pzSgPi511kjv+yCCvvXca+PctCwjU+PsbPXTcy//cGz3dzkQ==",
        25: "eNqt0EERwyAQheGVgIRIqIPiIHFQnGQdNA4SCTgIDlIHkUAcvBKgTJZy6Uz/C4dvGNgl+jk1bgjts6pgQm6rYAfr0HCAJQA6nkO4s6YeAsigZASQ0ikLJ+GThr9AP5ZmoCswQ+RvGQwOvmSxZtjlEBpHgnBBLMSc/zrBVVMvmBJortc0tOagDlBNiE+0YIlPvvC8y3qPMB8xvrNxp+zqWNFfewP5obNU",
        30: "eNq1klEVhCAQRYlgBCLQYImwDaQBNlgbbASNYANpYARpIA3eKiDqIF+evb+XM495wNgjhP5s1PxOjthRuWxwIDM7wIkQ4DBX1BqYY8o8RjpJLetPIWipZao3EWDJ7OWuomxlXGC3XI8nJuB7snwBpTvsethcsL67YNW+QqKymwh2hqU9Tcmq/Am4n2bCEUt3Un4nb4UR1K61FtvYbjKU7RrblK0KRRdsDxfT9Sujho9lbxQIv6O9dS61I2QO+zM/2QkCHA==",
        40: "eNrd1FERgzAMBuBKiAQk4GCVUAfggDkYDpiD4QAcFAfgABwwB1mgpawsLXvb3f63Xj9KmnAI8bskt4de88iSCCtwzyyDTKEXFXIzbXY2y4nAs/T9jJwWDe8kbe2rlla9dqky4B0MfrU4pqz7hFu9BydAlp3L8lDNOz81lfuNU2437iTn4KaRSXFw0COfBjwXYoj3d7fMrFXymHwwPXRuRJzYr5OA3N1yXM458BzQcUOwhYlzV/MUk7upxzoaUMe3ejQjti6dplSErqFO52buB1+42t7vzI1mHGduK+/MbeWtLvK3aFz7yensEkhFu6Xrdzz2bdDF2f5xlGH5bKX4q7wAZWjD0w==",
    },
    "gear": {
        20: "eNp9kGEVhTAIhYlghEVYAxfFCDaZEWwwG2wNtgauATTggfh8R8/x8Wfcj3EuAPAaQ0JMw51NXApPd1Y7QK+X9JVr5gVg4SypV4ZUSJFCSVG/mXbj6Ix7ZenwkFCPpEwqCzimeSZ0h9BoOwSetRgAmxnv/cfOeawXY0T69nre1IOYST0287VZQjhn0YcwI0fVkSXtx26NW7HdiqT+Wlrmgb09b5Xz81bDSrTCn/gAXNJ4Qg==",
        25: "eNqVUkERwyAQREIkIKEOGgl1kHPQOAAn4CA4aByAA+IAHGzvIDNNpp3J9B6ws2RvbyFKXdb0wmv6wc+Qmr8PIvzoEb/4ARiUluVTj4hsIlaGCdFkxLHxt9K615vg2nARrAKCJjv3HsNsSTMjGOhKbZzRDY2AbBsW2Ug6FhK4YGvegOPvC4INKKxxwKMpSZS29U2wMjjt82Z28UzJsWeHvPMHRTwq2MOzR+VsEZU9/O6R+9Qk2Sr1ZPmUw3p7yhGw6Mk89+RPM+ml9zjez/HeWJmw2dSeIiLZDWm8eI9eCe7ukP54c0UrVrr+mdQbGJq+qQ==",
        30: "eNqNU2G5wyAMRAISnoRKmIRKmIQ5KA6Kg80BOCgOWgfUAXFwL6Fh395rtzU/2i9cyCWXYMxZs0MIg30DdgVspTtGJ4AImI5RIBoTgUOwB/r2/XM+I49DAYlDKMOYMbeYK9Sue89YLsYz3arR/coFeE5Re7vtmLSKm/wdoApcplKmi2kZnRIFo2Fi9dCERrwAd7nJ1N4xqdy+A4smYZjlS1jFWZFYVAab4LZWUODF8Si10uc0fioHbYxeRHlB7ayZszhZM88KM/jYqmI981bVg+EmZNx3FLWjFzUSUfqnxmclLQs+sjS5TYGpw8jztN8nyNGLaEgig4hCzq9Y+nOb89y6UGdzvJOJl7m05vfbTlIMde9eiovR2dMPy/wCu4IPag==",
        40: "eNqdVW2BgzAMnYRKmIQ6oBLOAThYHQwHwwE4aB2Ag+KgOGgd9BLoR7bb1t36p1t45OPlJZxOX5+m+QDEVIAzshrMhf24CtCEeMxbGAeE5lzDxd/h+hA8RGQ+BFkJO+E9vQgslLOqbbDWH/z/Az9U0yoblCCwMeSzHRZfLGOGDcW4Rj7YWmxDhJ3xuZTwxE+ZNjb5ZA3RKBML5/ukz4kpmclYCYXt7dYS8sBhn3E2x7sdOV1pI/vSBPWqb0hVymfJ1WPl27JsITlBxpbse43JoufUj700SaiKQA13l3hm4LGDW9/B9vfcEXbJqSC97kEPgPPPcA+6YTbHtdkQ4xqSniF14GiwkdRRgHMqEykPdp5t5gULn6nYS5eicKKBjAA42RhRfsjeIkOlv0TkvBuGjt+NQv8/XaFOzeUCL7qyB9gIHJsrWpNOqe4TCcz81f1RfTzusLhimehcar/pTmg6l1p0evNaPJvjtehqfbcP5LGpmKvsjX0EOFe1PVT6tlT2ZFwYvrpQd44m9sGKFuL7b8DpF0fv1q4=",
    },
    "screen": {
        16: "eNpjYEADDvNXwcFcSwaFHwcR/KNfpYP+syDUsvwPCv3PCGRwPXjABRL4Hwbmc+39+XMvF4Lf/2bXrjd9CL6C0qpVigoIPgPD8uUMDMh8BQUo3+R/aSgQZGWByIL/FgxNn/7DwecemEtWrULygsLyVY8fr1qmgMQ/dgyJjwwA1bVQkA==",
        20: "eNpjYMAG1IJCkUCQAlCo5O9/FPA7jYHn17lwZHWR179xav2vRzWq4b+mNlSM//VrfqiYFlSM/+T//yf5UcR4Tv5/9er/SR5kMbv/TVeuNP23Q9ErwXDlCpBAEWNguHyZgQFdLDUVLqbyvwvVfR3/lZnufl+3CgTOnAFTa788YmLQOfYH2bt/Thsj9ADtRQVOoaGPHoWGOiEJScJ0SqGqy8tDVYcGAD4ffbY=",
        25: "eNpjYCAdxJ94+w4VvDkUCBRP/o8NhDAwXPjfbIwOJvw/w8Dw+b8ShumK/78wMHz5rwjlxj2Pg7IU/n9FkrD++f+nNRYJ609AOz9ZY0iYf/r/AAg/maNLzP6/u+9/3+7/s9ElZFI5u/53cabKYFrOAJTA6iqG1v+t2CVkOmSQJT78V8Pwucr/jwwMB/5vDgsFg6jWKAgjdOX/owwMVt+wBO5vV6A+vWm7IQDoQShrjhmKyQjnIgFmXWPjhf8XGhvrMqFKTIIbPxFVIuPVu3ef/35+9+5VBgO5AADgBcUs",
        30: "eNpjYKAIqKWVYwGJcmDJsl//sYLvSUBJp3//cYDfJgwMM/+/18Rmn/nX/1MYGPb9P4jdOQf/72Vg2P9/P0KkpwfBBksgy878/38mTtlmkFuaccg2Q5zajFW27v//l2BUh0328/+Hkf//Rz78/xmbbOZqRYf//x0UV2ficDNIFreP8Mvq/v+vi1uWISQELazwhPM+Boap/79aYJPU/vB/BgOD6W9c8fvPHqgo6Tt2yV8lYDPkEjugYNn//8tg7FQVdLtQ/MtAtCz/FYSNV/jRZXWQHaSDoTkE5JT160FkCAM1AAArOBp2",
        40: "eNpjYBg4oJo/fxVOsKRGDqqs+Pt/vOBjOFhZ1H9C4J87UBnz6///f2zFbe/Wv///32VkYNACavDE5/pEoAI1BoYgIMWCTx0LUEEQA0MokGLEGxxABWFY1CX9/p1EhDrb3////7YlqM72MygkPtsSUAdRhqoQizrrT7Cw/eqIR50JyLTrYPT/sxFudfOA7LZV//+vagMy5uFWlwxUxgBSx9D6/38yHveZmzNA1IFZ+MMZoo5wfBCrbsX//yuIUZeM5AV86pC9gFcd9nRlAaT08SlTAiqwYWBg//b//72kUCRQVYXMS7wATGfcQPXVBPPb/z5w+l9JSNkhLmhInP+BW9HnQ/nMWN2NER84APXUJa8AFRSP//9/DKJXJOFQZo7uBTPK1EHtXX/z5nq89tIVAAA2qfZM",
    },
    "message": {
        16: "eNpjYEADbktXwcESVwa13/sQ/P2/VEL/MyHUMv8PCfuPrPl/GF35kv/9wv5zrf7zHwbu8Ib93/smMRQK/HgZ7P+/MUDxn70sChcAe5tA5A==",
        20: "eNpjYMAG9EJRgA5QqOE/KvhXwyDy+0wYsrKwc78Ftf43oBrV8F9rOIgxLf0vDxTjX/sbORD2Mmj97z/5f88qBKjlZdD8/+d/E1qIctz614ARzBwSGEIAgr5lNQ==",
        25: "eNpjYCAd5Fx7hw6uZgLFC/5jAzkMDPf+1xqjAcOG/7cZGL7+V8AwXeH/11EJIiUU/3+BSDDquaCAKf+vgCUkTmDERwxIwuLa/8937iKB23uCGEASz/4/UsIS5c//YxdnCHt8XImkxAMALcuf0Q==",
        30: "eNpjYKAI6BeVYwFFumDJtn//sYJ/rUBJ//84gQ8Dw6r/b1Sw2af67v8KBob9/w9gd86B//tBsvuxy+4flR30suf/74LKckRipKsV//83Q2SVbmNLOE9EwLJKD7HIfV4lD7b8BlCyjQW75ftACptxpfU2fJIM7C07ksnMRAAGSeJ8",
        40: "eNpjYBg4oNe2chVOsLJFB6KKsf3ff7zgbwtYXcl/giAfqIz74///Xzfgtnfjt///33MyMDgD1dvjc70LUIEDA0MokMLrS0agglAGhjBC6hiACsJG1Y2qG2HqOIEKggir4+gGKtCFq1Na8BJ3Pr/AAFNn+xFPcfDNDKbO9jMeZRdAysDqwMrmh2IFwboQd4LUgZS1ESj8giGGE1LGoPyXKGXA8u/P/7/1xBS7Cn5K1CvDASMilUA=",
    },
    "globe": {
        16: "eNpjYAABjZRkDQYYYMm69x8I7mawgLmC+35MOHv1xsmJP/YIgmT3Pdbz/2di8c9L//EeoIqs73oMu7YwMGzfxmDwI52B4d4EBt7fEQwMsT+5GCbdYdD8b8pg9V+BgUHlvxmD2X/1xP/rVh39v3rVqjX/j6xa9z8hAZm//n+8BlC95X9FBgZVIMPivzrD3YkMPL+iGBjifnAyTL7NwJD5Q59hx1YGhp1bGAx/pgHds+exvu8/M+t/HoaPdzEDHSiw5+ekM9dvnpz8c5cAxD8Zd0D+uZ3GDPeienKyGoQFABVyZbM=",
        20: "eNptkDlOw2AQhV9jAzYUIEEZp3SuAoYWIUSbBUIiG+6BBEJQwAXYLxEHgbuYC4B3R9h15F+DJ5gIJKYaPb03ywd8l6zrMn6Xag0FkRhaykzaCugzJUoy8o1KOhRxs08nZ7TfTkR3Km0Kt7YQvSuLfjCnuYKdahDXsEc94Ih2oCW+wl0TeJosA6vFLdAiE3jOJGA84CkvcXlTbkMWd8AaXbB2RaX7XkgNihzHpcApK6SR40TU+EfTq+wlZ685+1BIsLPyz7HN2mvEO8p1FrWBx8lK6S5ugA7fovqJhl3qA8e0jXrqMQdDuNp8+KEuhZ5cfxMb04e7Imn16PSc2p1UHFRgDJ9yZpWTtz4DqJg2Mx2Yyh/Ukq5LP/0XYQadeA==",
        25: "eNqFUm0rg2EUvoZ8V8r4IPILxpi0JB+Jr2rGD6D8BnuxJlLCxuKLl7YkL0VtpbbHyz+Q5rvZRrbk0TTtvtzP45lZqZ0PV9d9Tuc659znADXM6lWypYzisVa77bcs281AxV3nE3w/yvOZuWOVwltX9kcogi2bvGu657p5SzBsRHwsTKDri3YMsdgBR4GeH30hJoAVXkge4xLgEKJfC9wyANRnOSL5GFNSJsQryXuptgA25hrko/GN3UCrquECD6Rnjqe67jlnJUboAhROShqk22hkTeIUE0Cau36//4FRv2YxJiXuMQWU+J+VgCcjI/YnY1/LUOiUqgFjqJ8a04wDbob1rs70wAVnJB5yHuihagb6mDfmsABtHxrimlvyI9MclXycj3LyHSpa9oAQDmCZUckvuQg4KWy6rocFBzqLHMQwi+1wfmoV9H2EKULmDd43J7natk3um8qb8giqJzm+8PX4g2LeVFlu/9XvzIqt+hy63YlMKRN3WWqdE74BbzT3OQ==",
        30: "eNqNk79PU1EUx08tA6lDEY2tizG6aWKIJi7SUhOMxj/BSNhMHDRijEnxlcaRBLWAi9CoiS7CKNDWX9HEXUsdVAztaguiLYNQ2o/nvtsGUDGc4X7zPd/37v3ec84V2V54I/EHhUIyFvb+re27t0AjSqPBzVpLfFnTNRpLJbbx/7aMpmaiq3yaYyWaUpLyr4sf4UNI3rHacbzKG+nKQq6taWcKJnxyDgZF7sAZaX0MmRarDsBTj8hrlvT79p+8EPFMQMwVg8u894kcqjNk6F3qB0R8WSoBQ0chpHADDht6FPoUumDEnFpixmSf89keNM+0gTRFvVYEzivxLJG06kMWDPS4Ww6wZswH4bJV+2CPQvsajkiSUrfGJYh3u3ELLhpcZEwkz5aR/686LzLO4lY733dd7bKurlhX1xquasaVXvuCSX5v3ugRJQO9cNKtRsqwDHNWzTNl+TevrWRY4TocMdkOuKpwCoYNDVTIahcO1rltaILafpGdOcpuF8TR9moHX/JD7e0uk9G6TsJNe9COZzDpk7OYFibgtLQ+gXRztPw5nZywvKV67ESVVxKZhdn1wfKbQUv3r/DlK7+iZgSn/Rsn3aloqk5jKff/MfGB4WKzvMXE3n+8lJAzXiiMOZ3ebT4t+Q3eH2XJ",
        40: "eNqdVW9r0lEUvk7XF/DvGjWdZi9iEBQNGwtStlz0JtYHGEjB1p83RczSZWsj+gJBBCOKIVqr2ZabBK0cUfQpooJ00Vyvcuo8Pedef6JTt9h98bvPee7zO57fuecchdjbanf7gkHfIcOOImd4dZPk2kyHulupTqXKVLPKy/3NVPufU8OKdTTI/L/4IL+QJdraIsosygDWBrfJLpbA/g4ZH2ALR/CYNk6sYysG6mUc2axZuODlo17/GZ7twhLlKGuFfngrXgJ4hv2IED2wn8AcZX6gKutEbMXzAPYi0UNmHhMVDmAfhjBr03T8pexN3K8cyxemGIzhKKrljWNj0PYDqai++k3HIIbDPsWl8KVmBifBnVHcWcBeBtYc0ZKkHPjWkESTROuVi923QTQhEZJUllcYRhKMkloheqHFPE/0VgITUnWLQZpoXjI6+Liu6W4iGIUWiN5zIUE/JokOxFRNlh+GRaIrRH8RzWEtYtEL5NR0bhjHJfIo2octEee1CvQyXlmvYKQlSgCdloHsvm78v27X332tftfd+juOCe2WQBvyRJclYavNyxAMeZniGu7BoPKcUGfN87yo8ixC6EJ1b++I5jQdspGSwFwgCspaQx2EJXWXKNdeqYM/NWTZIdEyysSiZX5I6c4BnpBBI5ik4vq1mm37ThRX3BzRV51W655KLFyzowym0SddDLrRF/cqRaBqXY6CNaLSMMBBtMUjZmbQKJ3YL0CfsVYbbhDnJfb4FA57hDiK4xmYV7kvvTUNHOA+j1mFE0n/pDd8Qcl1CRvHVh6pGwgBeKTcHRMipMgUHpOmyAbPjZFtA2YgK8deMqPm0M9kge2Mr2Fg2aKN5TRrbTYB+5bq5+QbT6uJ6rj9Ia9E+ZWgfccRbXB5x8e9Lv0e/wbEP5Q5fMI=",
    },
}

_icon_cache = {}


def _png(width, height, rows):
    def chunk(tag, data):
        return struct.pack("!I", len(data)) + tag + data + struct.pack("!I", zlib.crc32(tag + data) & 0xFFFFFFFF)
    raw = b"".join(b"\x00" + row for row in rows)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack("!IIBBBBB", width, height, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


SCALE = 1.0  # масштаб екрана Windows (1.25 = 125 %), задається при запуску


def px(n):
    """Розмір у пікселях з урахуванням масштабу екрана."""
    return int(round(n * SCALE))


def icon_image(name, color, base=None):
    """PhotoImage іконки потрібного кольору (з прозорістю) під масштаб екрана, з кешем."""
    variants = ICON_MASKS[name]
    base = base or min(variants)
    size = min(variants, key=lambda v: abs(v - base * SCALE))
    key = (name, color, size)
    if key not in _icon_cache:
        data = variants[size]
        alpha = zlib.decompress(base64.b64decode(data))
        r, g, b = (int(color[i:i + 2], 16) for i in (1, 3, 5))
        rows = [b"".join(bytes((r, g, b, a)) for a in alpha[y * size:(y + 1) * size]) for y in range(size)]
        _icon_cache[key] = tk.PhotoImage(data=base64.b64encode(_png(size, size, rows)), format="png")
    return _icon_cache[key]


def round_rect(cv, x1, y1, x2, y2, r, fill):
    pts = [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2,
           x2 - r, y2, x1 + r, y2, x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]
    cv.create_polygon(pts, smooth=True, fill=fill, outline="")


EDIT_KEYS = {86: "<<Paste>>", 67: "<<Copy>>", 88: "<<Cut>>", 65: "<<SelectAll>>", 90: "<<Undo>>"}
EDIT_SYMS = {"cyrillic_em": "<<Paste>>", "cyrillic_es": "<<Copy>>", "cyrillic_che": "<<Cut>>",
             "cyrillic_ef": "<<SelectAll>>", "cyrillic_ya": "<<Undo>>"}


def enable_editing(root):
    """Ctrl+C/V/X/A/Z у полях за будь-якої розкладки (Tk знає лише латинські літери) і контекстне меню."""
    def key(e):
        if e.keysym.lower() in ("c", "v", "x", "a", "z"):
            return None
        action = EDIT_KEYS.get(e.keycode) if sys.platform == "win32" else EDIT_SYMS.get(e.keysym.lower())
        if action and not e.state & 0x20000:  # не Alt
            e.widget.event_generate(action)
            return "break"
        return None

    def menu(e):
        field = e.widget
        field.focus_set()
        m = tk.Menu(field, tearoff=False, bg=C["card"], fg=C["text"], activebackground=C["soft"],
                    activeforeground=C["text"], disabledforeground=C["muted"], font=(FONT, 10), bd=0)
        chosen = "normal" if field.selection_present() else "disabled"
        for name, action, state in (("edit_cut", "<<Cut>>", chosen), ("edit_copy", "<<Copy>>", chosen),
                                    ("edit_paste", "<<Paste>>", "normal"), ("edit_all", "<<SelectAll>>", "normal")):
            m.add_command(label=t(name), state=state, command=lambda a=action: field.event_generate(a))
        m.tk_popup(e.x_root, e.y_root)
        return "break"

    for cls in ("TEntry", "TCombobox", "Entry"):
        root.bind_class(cls, "<Control-KeyPress>", key)
        root.bind_class(cls, "<Button-3>", menu)


class IconButton(tk.Canvas):
    """Кнопка-іконка з підказкою при наведенні."""

    def __init__(self, parent, icon, command, tip="", size=34):
        size = px(size)
        super().__init__(parent, width=size, height=size, bg=parent.cget("bg"),
                         highlightthickness=0, bd=0, cursor="hand2")
        self.icon, self.command, self.size, self.tip = icon, command, size, tip
        self.disabled = self.hover = False
        self._tip_win = self._tip_job = None
        self.bind("<Enter>", self._enter)
        self.bind("<Leave>", self._leave)
        self.bind("<ButtonRelease-1>", self._click)
        self._draw()

    def _draw(self):
        self.delete("all")
        s = self.size
        round_rect(self, 0, 0, s, s, px(9), C["btn_hover"] if self.hover and not self.disabled else C["btn"])
        self.create_image(s / 2, s / 2, image=icon_image(self.icon, C["muted"] if self.disabled else C["btn_icon"]))

    def state(self, flags):
        if "disabled" in flags:
            self.disabled = True
        elif "!disabled" in flags:
            self.disabled = False
        self.config(cursor="arrow" if self.disabled else "hand2")
        self._draw()

    def _enter(self, _e):
        self.hover = True
        self._draw()
        if self.tip:
            self._tip_job = self.after(450, self._show_tip)

    def _leave(self, _e):
        self.hover = False
        self._draw()
        self._hide_tip()

    def _click(self, e):
        self._hide_tip()
        if not self.disabled and 0 <= e.x <= self.size and 0 <= e.y <= self.size:
            self.command()

    def _show_tip(self):
        self._tip_win = tw = tk.Toplevel(self)
        tw.wm_overrideredirect(True)
        tk.Label(tw, text=self.tip, bg=C["text"], fg=C["card"], font=(FONT, 9), padx=px(8), pady=px(4)).pack()
        tw.update_idletasks()
        x = self.winfo_rootx() + self.size // 2 - tw.winfo_width() // 2
        tw.wm_geometry(f"+{max(x, 0)}+{self.winfo_rooty() + self.size + px(6)}")

    def _hide_tip(self):
        if self._tip_job:
            self.after_cancel(self._tip_job)
            self._tip_job = None
        if self._tip_win:
            self._tip_win.destroy()
            self._tip_win = None


class NavItem(tk.Canvas):
    """Пункт меню ліворуч: іконка й назва, а у згорнутому меню — лише іконка з підказкою."""

    def __init__(self, parent, icon, text, command):
        super().__init__(parent, height=px(40), bg=parent.cget("bg"), highlightthickness=0, bd=0, cursor="hand2")
        self.icon, self.text, self.command = icon, text, command
        self.active = self.hover = self.small = False
        self.tip = Tip(self, lambda: self.text, lambda: self.small)
        self.bind("<Enter>", lambda e: self._set(hover=True), add="+")
        self.bind("<Leave>", lambda e: self._set(hover=False), add="+")
        self.bind("<ButtonRelease-1>", self._click)
        self.bind("<Configure>", lambda e: self._draw())

    def _set(self, **kw):
        self.__dict__.update(kw)
        self._draw()

    def _click(self, e):
        if 0 <= e.x <= self.winfo_width() and 0 <= e.y <= self.winfo_height():
            self.command()

    def _draw(self):
        self.delete("all")
        w, h = self.winfo_width(), self.winfo_height()
        if w < 10:
            return
        if self.active or self.hover:
            round_rect(self, 0, 0, w, h, px(9), C["soft"] if self.active else C["btn"])
        self.create_image(px(20), h / 2, image=icon_image(self.icon, C["accent"] if self.active else C["btn_icon"]))
        if not self.small:
            self.create_text(px(42), h / 2, text=self.text, anchor="w", fill=C["accent"] if self.active else C["text"],
                             font=(FONT, 10, "bold" if self.active else "normal"))


def class_art():
    """Малюнок порожнього «Кабінету»: флешка з шаблоном і три ПК. Кольори — з поточної теми."""
    from PIL import ImageDraw
    k = 3 * SCALE  # малюється втричі більшим, тому краї гладкі
    img = Image.new("RGB", (int(400 * k), int(150 * k)), C["bg"])
    d = ImageDraw.Draw(img)

    def box(x, y, w, h, r, **kw):
        if "width" in kw:
            kw["width"] = int(kw["width"] * k)
        d.rounded_rectangle([x * k, y * k, (x + w) * k, (y + h) * k], r * k, **kw)

    def line(x1, y1, x2, y2, color, width=2):
        d.line([x1 * k, y1 * k, x2 * k, y2 * k], fill=color, width=int(width * k))

    for x in range(62, 112, 10):  # шлях від флешки до ПК
        line(x, 76, x + 5, 76, C["accent"])
    box(8, 62, 12, 28, 2, fill=C["card"], outline=C["muted"], width=2)
    box(18, 54, 36, 44, 6, fill=C["accent"])
    line(28, 70, 44, 70, C["card"], 3)
    line(28, 80, 38, 80, C["card"], 3)
    for x, y, w, h in ((116, 34, 88, 60), (304, 34, 88, 60), (194, 14, 120, 82)):
        middle = w > 100
        box(x + w / 2 - 6, y + h, 12, 16, 0, fill=C["border"])
        box(x + w / 2 - w / 5, y + h + 14, w / 2.5, 5, 2, fill=C["muted"])
        box(x - 4, y - 4, w + 8, h + 8, 9, fill=C["bg"])
        box(x, y, w, h, 7, fill=C["soft"], outline=C["accent"] if middle else C["muted"], width=2)
        box(x + 10, y + 10, w * 0.62, h - 24, 3, fill=C["card"])
        box(x + 10, y + 10, w * 0.62, 7, 3, fill=C["accent"] if middle else C["accent_off"])
        for i, part in enumerate((0.42, 0.3, 0.46)):
            row = y + 24 + i * (h - 34) / 4
            if row < y + h - 18:
                line(x + 17, row, x + 17 + w * part, row, C["border"], 3)
        line(x + 4, y + h - 7, x + w - 4, y + h - 7, C["accent_off"], 3)
    return ImageTk.PhotoImage(img.resize((px(400), px(150)), Image.LANCZOS))


# ---------------------------------------------------------------- список комп'ютерів

class HostList(tk.Frame):
    """Прокручуваний список ПК: галочка, назва, адреса, стан."""

    def __init__(self, parent, height=150):
        super().__init__(parent, bg=C["card"], highlightthickness=1, highlightbackground=C["border"])
        self.canvas = tk.Canvas(self, bg=C["card"], highlightthickness=0, height=height)
        self.sb = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.inner = tk.Frame(self.canvas, bg=C["card"])
        self.win = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.canvas.configure(yscrollcommand=self.sb.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.sb.pack(side="right", fill="y")
        self.inner.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfigure(self.win, width=e.width))
        self.bind("<Enter>", lambda e: self.bind_all("<MouseWheel>", self._wheel))
        self.bind("<Leave>", lambda e: self.unbind_all("<MouseWheel>"))
        self.rows = {}
        self.empty = ttk.Label(self.inner, text=t("no_pcs"), style="Muted.TLabel")
        self.empty.pack(anchor="w", padx=10, pady=8)

    def _wheel(self, e):
        self.canvas.yview_scroll(int(-e.delta / 120) or (-1 if e.delta > 0 else 1), "units")

    def add(self, host, name="", checked=True):
        if host in self.rows:
            if name:
                self.rows[host]["name"].config(text=name)
            return
        self.empty.pack_forget()
        row = tk.Frame(self.inner, bg=C["card"])
        row.pack(fill="x", padx=8, pady=1)
        var = tk.BooleanVar(value=checked)
        ttk.Checkbutton(row, variable=var, style="Card.TCheckbutton").pack(side="left")
        name_lbl = ttk.Label(row, text=name or "—", style="Card.TLabel", width=20)
        name_lbl.pack(side="left")
        ttk.Label(row, text=host, style="Muted.TLabel", width=17).pack(side="left")
        status = ttk.Label(row, text="", style="Muted.TLabel")
        status.pack(side="left", padx=(6, 0))
        status.full = ("", "")
        Tip(status, lambda: status.full[0], needed=lambda: bool(status.full[0]))
        status.bind("<Button-1>", lambda e: status.full[0] and self._root().show_details(*status.full), add="+")
        self.rows[host] = {"frame": row, "var": var, "name": name_lbl, "status": status}

    def set_status(self, host, text, color=None, details=""):
        """Довге пояснення скорочується до першого речення; решта — у підказці й за клацом."""
        if host in self.rows:
            label, short = self.rows[host]["status"], brief(text)
            label.full = (text, details) if short != text.rstrip(".") or details else ("", "")
            label.config(text=short, foreground=color or C["muted"], cursor="hand2" if label.full[0] else "")

    def checked(self):
        return [h for h, r in self.rows.items() if r["var"].get()]

    def toggle_all(self):
        state = not all(r["var"].get() for r in self.rows.values())
        for r in self.rows.values():
            r["var"].set(state)

    def remove(self, host):
        self.rows.pop(host)["frame"].destroy()
        if not self.rows:
            self.empty.pack(anchor="w", padx=10, pady=8)

    def clear(self):
        for r in self.rows.values():
            r["frame"].destroy()
        self.rows.clear()
        self.empty.pack(anchor="w", padx=10, pady=8)

    def items(self):
        return [{"host": h, "name": r["name"].cget("text").replace("—", ""), "checked": r["var"].get()}
                for h, r in self.rows.items()]


class Tip:
    """Підказка кнопки. Показується, лише коли на кнопці немає напису (або коли каже needed)."""

    def __init__(self, button, text, needed=None):
        self.button, self.text, self.job, self.win = button, text, None, None
        self.needed = needed or (lambda: not button.cget("text"))
        button.bind("<Enter>", self._enter, add="+")
        for event in ("<Leave>", "<Button-1>", "<Destroy>"):
            button.bind(event, self._hide, add="+")

    def _enter(self, _e):
        if self.needed():
            self.job = self.button.after(450, self._show)

    def _show(self):
        self.job, b = None, self.button
        win = self.win = tk.Toplevel(b)
        win.wm_overrideredirect(True)
        tk.Label(win, text=self.text(), bg=C["text"], fg=C["card"], font=(FONT, 9), padx=px(8), pady=px(4),
                 wraplength=px(380), justify="left").pack()
        win.update_idletasks()
        x = b.winfo_rootx() + b.winfo_width() // 2 - win.winfo_reqwidth() // 2
        x = max(0, min(x, b.winfo_screenwidth() - win.winfo_reqwidth()))
        win.wm_geometry(f"+{x}+{b.winfo_rooty() + b.winfo_height() + px(6)}")

    def _hide(self, _e):
        if self.job:
            self.button.after_cancel(self.job)
            self.job = None
        if self.win:
            self.win.destroy()
            self.win = None


class ScreenTile(tk.Frame):
    """Один ПК у сітці: екран, назва, стан. Клац — вибрати, двічі — відкрити, потягнути — поміняти місцями."""

    def __init__(self, parent, host, name, alias, on_select, on_open, on_menu, on_drag):
        super().__init__(parent, bg=C["card"], highlightthickness=2, highlightbackground=C["border"], cursor="hand2")
        self.host, self.name, self.alias, self.on_select, self.on_drag = host, name, alias, on_select, on_drag
        self.selected = self.online = self.locked = self.showing = self.limited = self.target = False
        self.mac = ""  # для ввімкнення через мережу
        self.photo, self.size, self.note = None, (0, 0), "row_connecting"
        self.details = ""
        self.at = ""   # о котрій це сталося
        self.problem = self.about = ""  # помилка останньої команди; що ПК повідомив про себе сам
        self.press, self.dragging = None, False
        self.cv = tk.Canvas(self, bg=C["trough"], highlightthickness=0, bd=0)
        self.cv.place(x=px(4), y=px(4))
        self.name_lbl = tk.Label(self, text=self.title, bg=C["card"], fg=C["text"], font=(FONT, 9, "bold"), bd=0, pady=0,
                                 anchor="w")
        self.note_lbl = tk.Label(self, bg=C["card"], fg=C["muted"], font=(FONT, 9), bd=0, pady=0,
                                 anchor="e")
        self.name_lbl.place(x=px(6), rely=1, y=-px(3), anchor="sw")
        self.note_lbl.place(relx=1, rely=1, x=-px(6), y=-px(3), anchor="se")
        self.note_lbl.lift()  # довга назва не закриває значок

        def double(_e):
            self.press = None
            self.select(True)
            on_open(host)
        for w in (self, self.cv, self.name_lbl, self.note_lbl):
            w.bind("<Button-1>", self._press)
            w.bind("<B1-Motion>", self._motion)
            w.bind("<ButtonRelease-1>", self._release)
            w.bind("<Double-Button-1>", double)
            w.bind("<Button-3>", lambda e: on_menu(host, e))
        self._draw()

    @property
    def title(self):
        """Назва, яку дав учитель, а без неї — ім'я ПК у Windows."""
        return self.alias or self.name or self.host

    def _press(self, e):
        self.press, self.dragging = (e.x_root, e.y_root), False

    def _motion(self, e):
        if not self.press:
            return
        if not self.dragging and max(abs(e.x_root - self.press[0]), abs(e.y_root - self.press[1])) < px(8):
            return
        self.dragging = True
        self.on_drag(self.host, e.x_root, e.y_root, False)

    def _release(self, e):
        pressed, self.press = self.press, None
        if self.dragging:
            self.dragging = False
            self.on_drag(self.host, e.x_root, e.y_root, True)
        elif pressed:
            self.select(not self.selected)

    def rename(self, alias):
        self.alias = alias
        self.name_lbl.config(text=self.title)

    def set_target(self, on):
        """Місце, куди впаде екран, який зараз тягнуть."""
        if on != self.target:
            self.target = on
            self._border()

    def _border(self):
        self.config(highlightbackground=C["ok"] if self.target else C["accent"] if self.selected else C["border"])

    def resize(self, width):
        size = (width - px(12), int((width - px(12)) * 9 / 16))
        if size != self.size:
            self.size = size
            self.cv.config(width=size[0], height=size[1])
            self._draw()

    def select(self, on):
        if on != self.selected:
            self.selected = on
            self._border()
            self.on_select()

    @property
    def reason(self):
        """Повне пояснення для рядка внизу: ключ тексту або нічого."""
        return self.problem or self.about or self.note

    def say(self, key):
        return t(key, time=self.at)

    def set_state(self, online, note="", name="", details="", at=""):
        self.online, self.note, self.details, self.at = online, note, details, at
        self.problem = self.about = ""
        if name:
            self.name = name
            self.name_lbl.config(text=self.title)
        if not online:
            self.photo = None
        self._draw()

    def set_note(self, note, details=""):
        self.note, self.details = note, details
        self._draw()

    def set_problem(self, key, details=""):
        self.problem, self.details = key, details
        self._draw()

    def set_about(self, key, at=""):
        self.about, self.at = key if key in STRINGS else "", at
        self._draw()

    def set_image(self, image):
        self.photo = fit_photo(image, *self.size)
        self.note = ""
        self._draw()

    def _draw(self):
        self.cv.delete("all")
        w, h = self.size
        if self.photo:
            self.cv.create_image(w / 2, h / 2, image=self.photo)
        elif w:
            self.cv.create_text(w / 2, h / 2, text=brief(self.say(self.note)) if self.note else "…", fill=C["muted"],
                                font=(FONT, 9), width=w - 8, justify="center")
        strip = self.problem or self.about
        if self.photo and strip and w > px(60):  # смужка з причиною внизу екрана
            line = self.cv.create_text(w / 2, h - px(4), text=brief(self.say(strip)), fill="#ffffff", font=(FONT, 9),
                                       width=w - px(12), justify="center", anchor="s")
            box = self.cv.create_rectangle(0, self.cv.bbox(line)[1] - px(3), w, h, outline="",
                                           fill="#3b3b3b" if strip.startswith("upd_") else "#c42b1c")
            self.cv.tag_lower(box, line)
        icon = "lock" if self.locked else "screen" if self.showing else "globe" if self.limited else ""
        self.note_lbl.config(image=icon_image(icon, C["accent"], 16) if icon else "",
                             text=brief(self.say(self.note)) if self.photo and self.note else "", compound="right", fg=C["err"])


def clock_text(seconds):
    """Час таймера: 4:05 або 1:20:00."""
    n = max(0, int(-(-seconds // 1)))
    return f"{n // 3600}:{n // 60 % 60:02}:{n % 60:02}" if n >= 3600 else f"{n // 60}:{n % 60:02}"


def corner(win, up=0):
    """Ставить маленьке вікно в нижній правий кут над панеллю завдань."""
    win.update_idletasks()
    win.geometry(f"+{win.winfo_screenwidth() - win.winfo_reqwidth() - px(12)}"
                 f"+{win.winfo_screenheight() - win.winfo_reqheight() - px(60) - up}")


def make_draggable(win, handle):
    grab = [0, 0]

    def press(e):
        grab[:] = e.x_root - win.winfo_x(), e.y_root - win.winfo_y()
    handle.bind("<Button-1>", press)
    handle.bind("<B1-Motion>", lambda e: win.geometry(f"+{e.x_root - grab[0]}+{e.y_root - grab[1]}"))
    handle.config(cursor="fleur")


def hide_from_capture(win):
    """Вікно видно лише на цьому ПК, на знімки екрана воно не потрапляє (Windows 10 2004 і новіші)."""
    if sys.platform != "win32":
        return
    try:
        win.update_idletasks()
        user32 = ctypes.windll.user32
        user32.GetAncestor.restype = ctypes.c_void_p
        hwnd = user32.GetAncestor(ctypes.c_void_p(win.winfo_id()), 2)  # GA_ROOT
        user32.SetWindowDisplayAffinity(ctypes.c_void_p(hwnd), 0x11)   # WDA_EXCLUDEFROMCAPTURE
    except Exception:
        pass


def fit_photo(image, width, height):
    """Вписує знімок у прямокутник зі збереженням пропорцій."""
    k = min(width / image.width, height / image.height)
    size = (max(1, int(image.width * k)), max(1, int(image.height * k)))
    return ImageTk.PhotoImage(image if size == image.size else image.resize(size, Image.BILINEAR))


# ---------------------------------------------------------------- інтерфейс

class App(tk.Tk):
    def __init__(self, start=None, minimized=False, note="", at=""):
        super().__init__()
        global LANG, SCALE
        SCALE = max(1.0, min(3.0, self.winfo_fpixels("1i") / 96))
        self.settings = load_settings()
        LANG = self.settings.get("lang") if self.settings.get("lang") in LANGS else system_language()
        self._pick_font()
        enable_editing(self)
        w = min(int(1100 * (1 + (SCALE - 1) * 0.5)), self.winfo_screenwidth() - 40)
        h = min(int(720 * (1 + (SCALE - 1) * 0.5)), self.winfo_screenheight() - 80)
        self.geometry(f"{w}x{h}")
        self.minsize(min(740, w), min(640, h))
        self.q = queue.Queue()
        self.server = None
        self.sending = self.group_sending = False
        self.send_cancel = threading.Event()
        self.group_cancel = threading.Event()
        self.found = {}
        self.lists = {}
        self.recv_spread = False
        self.last_recv_folder = None
        self.recv_dest = Path(self.settings.get("recv_dest") or Path.home() / t("recv_default_dir"))
        self.update_info = None
        self.banner_hidden = False
        self.updating = False
        self._set_icon()
        self.shell = self.container = None
        self.current = None
        self.file_tab = "group" if classroom and not self._is_student() else "send"
        self.agent, self.agent_job, self.agent_note, self.agent_note_at = None, None, note, at
        self.watchdog, self.watchdog_time = None, 0.0
        self.remotes = {}
        self.shots = {}
        self.finding, self.find_next, self.find_count, self.find_job = False, False, 0, None
        self.full_view = self.open_dlg = self.lock_win = self.watch_win = self.lock_look = None
        self.watched, self.notice_time = False, -NOTICE_EVERY
        self.presenter = self.show_bar = self.drag_win = None          # учитель: показ екрана, перетягування
        self.timer_end, self.timer_hosts, self.timer_job = 0.0, [], None  # учитель: таймер
        self.show_win = self.say_win = self.timer_win = None            # учень
        self.collecting, self.collect_cancel = False, threading.Event()
        self.tray, self.quitting = None, False
        self.net_job, self.net_win, self.net_text = None, None, ""
        self.agent_warned = self.quiet_update = self.save_warned = False
        self._build(start)
        self._start_agent()
        for event in ("<Map>", "<Unmap>"):  # згорнуте вікно не запитує екрани
            self.bind(event, lambda e: e.widget is self and self._class_views())
        self.bind("<Configure>", lambda e: e.widget is self and self._side_fit(), add="+")
        if minimized:
            self._hide()
        self.after(80, self._poll)
        self.after(2500, self._auto_check_updates)
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    # ---------- помилки
    def show_details(self, text, details=""):
        """Пояснення повністю і технічний опис, який можна скопіювати й надіслати."""
        win, body = self._dialog(t("details"))
        ttk.Label(body, text=text, style="Card.TLabel", wraplength=px(420), justify="left",
                  font=(FONT, 11)).pack(anchor="w")
        report = f"PC Class {APP_VERSION}, {platform.platform()}\n{text}\n{details}".strip()
        if details:
            tk.Label(body, text=details, bg=C["log"], fg=C["muted"], font=(FONT, 9), wraplength=px(400),
                     justify="left", anchor="w", padx=px(10), pady=px(8)).pack(fill="x", pady=(px(14), 0))
        row = tk.Frame(body, bg=C["card"])
        row.pack(fill="x", pady=(px(18), 0))
        ttk.Button(row, text=t("tip_close"), style="Accent.TButton", command=win.destroy).pack(side="right")

        def copy():
            self.clipboard_clear()
            self.clipboard_append(report)
        ttk.Button(row, text=t("copy"), command=copy).pack(side="right", padx=(0, px(8)))
        win.focus_set()

    def _fail(self, label, text, details="", color=None):
        """Показує помилку в рядку стану. Якщо є технічний опис, рядок відкриває «Подробиці»."""
        shown = f"{text}  {t('details')}…" if details else text
        label.failure = (shown, text, details)
        current = lambda: label.failure[2] and label.cget("text") == label.failure[0]
        if not getattr(label, "can_open", False):
            label.can_open = True
            label.bind("<Button-1>", lambda e: current() and self.show_details(*label.failure[1:]), add="+")
            label.bind("<Enter>", lambda e: label.config(cursor="hand2" if current() else ""), add="+")
        label.config(text=shown, foreground=color or C["err"])

    # ---------- побудова й оформлення
    def _dark(self):
        theme = self.settings.get("theme", "system")
        return (system_theme() if theme not in ("light", "dark") else theme) == "dark"

    def _build(self, screen):
        self._stop_server()
        C.update(DARK if self._dark() else LIGHT)
        self.title(t("app_name"))
        self.configure(bg=C["bg"])
        self._styles()
        if self.shell:
            self.shell.destroy()
        self.lists = {}
        self.shell = tk.Frame(self, bg=C["bg"])
        self.shell.pack(fill="both", expand=True)
        self._sidebar()
        self.container = tk.Frame(self.shell, bg=C["bg"])
        self.container.pack(side="left", fill="both", expand=True, padx=px(26), pady=px(20))
        self.banner = tk.Frame(self.container, bg=C["bg"])
        self.banner.pack(fill="x")
        self.screens = {"send": self._send_screen(), "recv": self._recv_screen(),
                        "group": self._group_screen(), "class": self._class_screen(),
                        "collect": self._collect_screen(), "kit": self._kit_screen(), "guide": self._guide_screen()}
        self.current = None
        self.show(screen or self._home_name())
        self._render_banner()
        set_titlebar(self, self._dark())

    def _pick_font(self):
        """Перший шрифт зі списку, який є в системі (усі мають українські літери)."""
        global FONT
        families = set(tkfont.families(self))
        FONT = next((f for f in FONT_CANDIDATES if f in families), FONT)
        for name in ("TkDefaultFont", "TkTextFont", "TkMenuFont", "TkHeadingFont"):
            try:
                tkfont.nametofont(name).configure(family=FONT)
            except tk.TclError:
                pass

    def _styles(self):
        st = ttk.Style(self)
        if sv_ttk:
            sv_ttk.set_theme("dark" if self._dark() else "light", self)
            # тема перефарбовує вже створені віджети у свої кольори — тут вони власні
            self.tk.call("bind", self.winfo_class(), "<<ThemeChanged>>", "")
        else:
            st.theme_use("clam")
        st.configure(".", font=(FONT, 10), background=C["bg"], foreground=C["text"])
        st.configure("TLabel", background=C["bg"], foreground=C["text"])
        st.configure("Title.TLabel", font=(FONT, 20, "bold"))
        st.configure("Card.TLabel", background=C["card"])
        st.configure("Bold.TLabel", background=C["card"], font=(FONT, 10, "bold"))
        st.configure("H.TLabel", background=C["card"], font=(FONT, 12, "bold"))
        st.configure("Muted.TLabel", background=C["card"], foreground=C["muted"])
        st.configure("Code.TLabel", background=C["card"], foreground=C["accent"], font=(FONT, 38, "bold"))
        st.configure("Status.TLabel", foreground=C["muted"])
        st.configure("On.TButton", foreground=C["accent"], font=(FONT, 10, "bold"))
        if sv_ttk:
            for name in ("TCheckbutton", "TRadiobutton"):
                st.configure(f"Card.{name}", background=C["card"], foreground=C["text"])
            st.configure("TEntry", insertcolor=C["text"], foreground=C["text"])
            st.configure("Tab.Toolbutton", font=(FONT, 10, "bold"), foreground=C["muted"])
            st.map("Tab.Toolbutton", foreground=[("selected", C["accent"])])
        else:
            self._styles_plain(st)
        st.configure("Banner.TLabel", background=C["soft"], foreground=C["text"], font=(FONT, 10, "bold"))
        st.configure("Link.TLabel", background=C["card"], foreground=C["accent"])
        self.option_add("*TCombobox*Listbox.background", C["card"])
        self.option_add("*TCombobox*Listbox.foreground", C["text"])
        self.option_add("*TCombobox*Listbox.selectBackground", C["soft"])
        self.option_add("*TCombobox*Listbox.selectForeground", C["text"])

    def _styles_plain(self, st):
        """Вигляд без sv-ttk (запуск із коду без додаткових бібліотек)."""
        st.configure("Accent.TButton", background=C["accent"], foreground="white", borderwidth=0,
                     focusthickness=0, padding=(22, 9), font=(FONT, 10, "bold"))
        st.map("Accent.TButton", background=[("disabled", C["accent_off"]), ("active", C["accent_dark"])],
               foreground=[("disabled", "white")])
        st.configure("TButton", background=C["btn"], foreground=C["text"], borderwidth=0, focusthickness=0,
                     padding=(14, 7))
        st.map("TButton", background=[("active", C["btn_hover"])])
        for kind in ("TCheckbutton", "TRadiobutton"):
            st.configure(f"Card.{kind}", background=C["card"], foreground=C["text"], focusthickness=0,
                         indicatorsize=px(13), indicatormargin=(0, px(2), px(6), px(2)))
            st.map(f"Card.{kind}", background=[("active", C["card"])],
                   indicatorbackground=[("selected", C["accent"]), ("!selected", C["field"])],
                   indicatorforeground=[("selected", "white")])
        st.configure("Tab.Toolbutton", background=C["card"], foreground=C["muted"], padding=(px(14), px(6)),
                     font=(FONT, 10, "bold"), borderwidth=0, focusthickness=0)
        st.map("Tab.Toolbutton", background=[("selected", C["soft"]), ("active", C["btn_hover"])],
               foreground=[("selected", C["accent"])])
        st.configure("Accent.Horizontal.TProgressbar", troughcolor=C["trough"], background=C["accent"],
                     bordercolor=C["trough"], lightcolor=C["accent"], darkcolor=C["accent"], thickness=px(10))
        st.configure("TEntry", padding=6, fieldbackground=C["field"], foreground=C["text"],
                     insertcolor=C["text"], bordercolor=C["border"], lightcolor=C["field"], darkcolor=C["field"])
        st.configure("TCombobox", padding=5, fieldbackground=C["field"], foreground=C["text"],
                     background=C["btn"], arrowcolor=C["text"], bordercolor=C["border"],
                     lightcolor=C["field"], darkcolor=C["field"], insertcolor=C["text"])
        st.map("TCombobox", fieldbackground=[("readonly", C["field"])], foreground=[("readonly", C["text"])])
        st.configure("Vertical.TScrollbar", background=C["btn"], troughcolor=C["card"], bordercolor=C["card"],
                     arrowcolor=C["muted"], lightcolor=C["btn"], darkcolor=C["btn"], arrowsize=px(14))
        st.map("Vertical.TScrollbar", background=[("disabled", C["card"]), ("active", C["btn_hover"])],
               lightcolor=[("disabled", C["card"])], darkcolor=[("disabled", C["card"])],
               arrowcolor=[("disabled", C["border"])])

    def _set_icon(self):
        ico = Path(getattr(sys, "_MEIPASS", Path(__file__).parent)) / "app.ico"
        if sys.platform == "win32" and ico.exists():
            try:
                self.iconbitmap(default=str(ico))
                return
            except tk.TclError:
                pass
        try:
            img = tk.PhotoImage(width=32, height=32)
            img.put("#2563eb", to=(0, 0, 32, 32))
            img.put("white", to=(14, 6, 18, 26))
            img.put("white", to=(8, 12, 24, 16))
            img.put("white", to=(6, 24, 26, 27))
            self.iconphoto(True, img)
            self._icon_img = img
        except tk.TclError:
            pass

    def _card(self, parent):
        outer = tk.Frame(parent, bg=C["card"], highlightthickness=1, highlightbackground=C["border"])
        inner = tk.Frame(outer, bg=C["card"])
        inner.pack(fill="both", expand=True, padx=20, pady=16)
        return outer, inner

    def _head(self, parent, title):
        """Заголовок екрана. → рядок, праворуч у якому можна ставити кнопки."""
        row = tk.Frame(parent, bg=C["bg"], height=px(40))
        row.pack(fill="x", pady=(0, px(14)))
        ttk.Label(row, text=title, style="Title.TLabel").pack(side="left")
        return row

    def _files_head(self, parent, active):
        """Заголовок «Надіслати файли» з перемикачем: один ПК чи кілька."""
        seg = tk.Frame(self._head(parent, t("nav_files")), bg=C["btn_hover"], padx=px(3), pady=px(3))
        seg.pack(side="right")
        for name in ("group", "send"):
            on = name == active
            lbl = tk.Label(seg, text=t("home_" + name), font=(FONT, 10, "bold" if on else "normal"), padx=px(16),
                           pady=px(6), bg=C["card"] if on else C["btn_hover"], fg=C["text"] if on else C["muted"],
                           cursor="arrow" if on else "hand2")
            lbl.pack(side="left")
            if not on:
                lbl.bind("<Button-1>", lambda e, n=name: self._go(n))

    def _is_student(self):
        return bool(self.settings.get("teacher_pub"))

    def _home_name(self):
        """Учитель починає з «Кабінету», ПК учня — з файлів."""
        teacher = classroom and not self._is_student() and (self.settings.get("class_hosts") or not self._locked())
        return "class" if teacher else "send"

    # ---------- меню ліворуч
    def _sidebar(self):
        self.side = tk.Frame(self.shell, bg=C["card"])
        self.side.pack(side="left", fill="y")
        self.side.pack_propagate(False)
        tk.Frame(self.shell, bg=C["border"], width=1).pack(side="left", fill="y")
        top = tk.Frame(self.side, bg=C["card"])
        top.pack(fill="x", padx=px(10), pady=(px(18), px(6)))
        self.side_btn = IconButton(top, "menu", self._side_toggle, size=40)
        self.side_btn.pack(side="left")
        self.side_name = tk.Label(top, text=t("app_name"), bg=C["card"], fg=C["text"], font=(FONT, 14, "bold"))
        self.nav, self.side_heads = {}, []
        teacher = classroom is not None and not self._is_student()
        groups = [("nav_lesson", [("class", "grid", "mode_class")] * teacher + [("files", "send", "nav_files")]
                   + [("collect", "collect", "nav_collect")] * teacher + [("recv", "inbox", "home_recv")])]
        if not self._is_student():
            groups.append(("nav_prep", [("kit", "usb", "nav_kit"), ("guide", "book", "nav_guide")]))
        for title, items in groups:
            head = tk.Frame(self.side, bg=C["card"], height=px(34))
            head.pack(fill="x", padx=px(10), pady=(px(6), 0))
            head.pack_propagate(False)
            text = tk.Label(head, text=t(title), bg=C["card"], fg=C["muted"], font=(FONT, 8, "bold"))
            self.side_heads.append((text, tk.Frame(head, bg=C["border"], height=1)))
            for name, icon, label in items:
                self._nav_item(name, icon, t(label), lambda n=name: self._go(self.file_tab if n == "files" else n)
                               ).pack(fill="x", padx=px(10), pady=(0, px(4)))
        self._nav_item("settings", "gear", t("tip_settings"), self._settings_dialog).pack(
            side="bottom", fill="x", padx=px(10), pady=px(14))
        names = tkfont.Font(self, font=(FONT, 10, "bold"))
        self.side_wide = max([px(212)] + [names.measure(x.text) + px(74) for x in self.nav.values()])
        self.side_small = None
        self._side_fit()

    def _nav_item(self, name, icon, text, command):
        item = self.nav[name] = NavItem(self.side, icon, text, command)
        return item

    def _side_fit(self):
        """Меню згорнуте, якщо так вибрав користувач або вікно завузьке."""
        if not self.shell or not self.side.winfo_exists():
            return
        width = self.winfo_width()
        narrow = 50 < width < px(880)
        small = narrow or bool(self.settings.get("menu_small"))
        if (small, narrow) == self.side_small:
            return
        self.side_small = (small, narrow)
        self.side.config(width=px(60) if small else self.side_wide)
        self.side_btn.tip = t("nav_unfold" if small else "nav_fold")
        self.side_btn.state(["disabled" if narrow else "!disabled"])
        if small:
            self.side_name.pack_forget()
        else:
            self.side_name.pack(side="left", padx=(px(8), 0))
        for text, line in self.side_heads:
            text.place_forget()
            line.place_forget()
            if small:
                line.place(relx=0.2, rely=0.5, relwidth=0.6)
            else:
                text.place(x=px(10), rely=0.5, anchor="w")
        for item in self.nav.values():
            item._set(small=small)

    def _side_toggle(self):
        self.settings["menu_small"] = not self.settings.get("menu_small")
        save_settings(self.settings)
        self._side_fit()

    # ---------- список папок і файлів
    def _files_box(self, parent, which, height):
        lrow = tk.Frame(parent, bg=C["card"])
        lrow.pack(fill="x", pady=(6, 0))
        box = tk.Listbox(lrow, height=height, selectmode="extended", relief="flat", highlightthickness=1,
                         highlightbackground=C["border"], highlightcolor=C["accent"], bg=C["field"],
                         selectbackground=C["soft"], selectforeground=C["text"],
                         activestyle="none", font=(FONT, 10), fg=C["text"])
        box.pack(side="left", fill="both", expand=True)
        btns = tk.Frame(lrow, bg=C["card"])
        btns.pack(side="left", padx=(10, 0), anchor="n")
        for icon, cmd, tip in (("folder_plus", lambda: self._add_folder(which), t("tip_add_folder")),
                               ("file_plus", lambda: self._add_files(which), t("tip_add_files")),
                               ("minus", lambda: self._remove_selected(which), t("tip_remove"))):
            IconButton(btns, icon, cmd, tip=tip).pack(pady=(0, 6))
        self.lists[which] = (box, [])
        return box

    def _add_extra(self, path, kind, which="send"):
        box, paths = self.lists[which]
        path = os.path.normpath(path)
        if any(p == path for p, _k in paths):
            return
        paths.append((path, kind))
        box.insert("end", (t("folder_tag") + "  " if kind == "dir" else "") + path)

    def _add_folder(self, which="send"):
        d = filedialog.askdirectory(title=t("pick_folder"))
        if d:
            self._add_extra(d, "dir", which)

    def _add_files(self, which="send"):
        for f in filedialog.askopenfilenames(title=t("pick_files")):
            self._add_extra(f, "file", which)

    def _remove_selected(self, which="send"):
        box, paths = self.lists[which]
        for i in reversed(box.curselection()):
            box.delete(i)
            del paths[i]

    def _split_sources(self, which, files_prefix, used=()):
        """Папки → sources для collect_items, файли → [(відносний шлях, шлях)]."""
        _box, paths = self.lists[which]
        used = {u.lower() for u in used}
        files_label = t("files_folder").lower()
        sources, files, file_names = [], [], set()
        for p, kind in paths:
            if kind == "file":
                name = clean_name(Path(p).name)
                stem, suffix = Path(name).stem, Path(name).suffix
                n = 2
                while name.lower() in file_names:
                    name = f"{stem} ({n}){suffix}"
                    n += 1
                file_names.add(name.lower())
                files.append((files_prefix + name, p))
                continue
            label = clean_name(Path(p).name or p)
            base, n = label, 2
            while label.lower() in used or (files_prefix and label.lower() == files_label):
                label = f"{base} ({n})"
                n += 1
            used.add(label.lower())
            sources.append((label, p, None))
        return sources, files

    # ---------- екран «Надіслати»
    def _send_screen(self):
        f = tk.Frame(self.container, bg=C["bg"])
        self._files_head(f, "send")

        outer, c = self._card(f)
        outer.pack(fill="x")
        ttk.Label(c, text=t("what"), style="H.TLabel").pack(anchor="w")
        grid = tk.Frame(c, bg=C["card"])
        grid.pack(fill="x", pady=(8, 2))
        self.std_vars = {}
        for i, (key, _label, _g, _fb) in enumerate(STANDARD):
            v = tk.BooleanVar(value=key in ("Desktop", "Documents", "Pictures"))
            ttk.Checkbutton(grid, text=t("std_" + key), variable=v, style="Card.TCheckbutton").grid(
                row=i // 3, column=i % 3, sticky="w", padx=(0, 34), pady=3)
            self.std_vars[key] = v
        self.programs_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(c, text=t("programs_list"), variable=self.programs_var,
                        style="Card.TCheckbutton").pack(anchor="w", pady=(2, 10))
        ttk.Label(c, text=t("other_items"), style="Bold.TLabel").pack(anchor="w")
        self._files_box(c, "send", height=4)

        outer2, c2 = self._card(f)
        outer2.pack(fill="x", pady=(12, 0))
        ttk.Label(c2, text=t("where_send"), style="H.TLabel").pack(anchor="w")
        r = tk.Frame(c2, bg=C["card"])
        r.pack(fill="x", pady=(8, 0))
        r.columnconfigure(0, weight=1)
        ttk.Label(r, text=t("pc_or_ip"), style="Muted.TLabel").grid(row=0, column=0, sticky="w")
        ttk.Label(r, text=t("code"), style="Muted.TLabel").grid(row=0, column=2, sticky="w", padx=(14, 0))
        self.target_var = tk.StringVar()
        self.target_box = ttk.Combobox(r, textvariable=self.target_var, font=(FONT, 10))
        self.target_box.grid(row=1, column=0, sticky="ew", pady=(3, 0))
        self.find_btn = IconButton(r, "search", self._discover, tip=t("tip_find"))
        self.find_btn.grid(row=1, column=1, padx=(8, 0), pady=(3, 0))
        self.code_var = tk.StringVar()
        ttk.Entry(r, textvariable=self.code_var, width=7, font=(FONT, 12, "bold"), justify="center").grid(
            row=1, column=2, padx=(14, 0), pady=(3, 0))

        bottom = tk.Frame(f, bg=C["bg"])
        bottom.pack(fill="x", pady=(16, 0))
        self.send_bar = ttk.Progressbar(bottom, style="Accent.Horizontal.TProgressbar", maximum=100)
        self.send_bar.pack(fill="x")
        srow = tk.Frame(bottom, bg=C["bg"])
        srow.pack(fill="x", pady=(8, 0))
        self.send_btn = ttk.Button(srow, text=t("btn_send"), style="Accent.TButton", command=self._start_send)
        self.send_btn.pack(side="right", anchor="n", padx=(px(14), 0))
        self.send_status = ttk.Label(srow, text="", style="Status.TLabel", wraplength=px(480), justify="left")
        self.send_status.pack(side="left", fill="x", expand=True)
        return f

    # ---------- екран «Отримати»
    def _recv_screen(self):
        f = tk.Frame(self.container, bg=C["bg"])
        self._head(f, t("home_recv"))

        outer, c = self._card(f)
        outer.pack(fill="x")
        ttk.Label(c, text=t("code"), style="Muted.TLabel").pack(anchor="w")
        self.code_lbl = ttk.Label(c, text="— — — —", style="Code.TLabel")
        self.code_lbl.pack(anchor="w")
        self.me_lbl = ttk.Label(c, text="", style="Muted.TLabel")
        self.me_lbl.pack(anchor="w")

        outer2, c2 = self._card(f)
        outer2.pack(fill="x", pady=(12, 0))
        ttk.Label(c2, text=t("save_to"), style="H.TLabel").pack(anchor="w")
        r = tk.Frame(c2, bg=C["card"])
        r.pack(fill="x", pady=(8, 0))
        self.dest_lbl = ttk.Label(r, text=str(self.recv_dest), style="Card.TLabel")
        self.dest_lbl.pack(side="left", fill="x", expand=True)
        IconButton(r, "folder", self._choose_dest, tip=t("tip_change_folder")).pack(side="right")
        self.spread_var = tk.BooleanVar(value=self.recv_spread)
        ttk.Checkbutton(c2, text=t("spread"), variable=self.spread_var, style="Card.TCheckbutton",
                        command=lambda: setattr(self, "recv_spread", self.spread_var.get())).pack(anchor="w", pady=(10, 0))

        outer3, c3 = self._card(f)
        outer3.pack(fill="x", pady=(12, 0))
        self.recv_bar = ttk.Progressbar(c3, style="Accent.Horizontal.TProgressbar", maximum=100)
        self.recv_bar.pack(fill="x")
        srow = tk.Frame(c3, bg=C["card"])
        srow.pack(fill="x", pady=(8, 6))
        self.open_btn = IconButton(srow, "open", self._open_received, tip=t("tip_open_folder"))
        self.recv_status = ttk.Label(srow, text=t("waiting"), style="Muted.TLabel", wraplength=620, justify="left")
        self.recv_status.pack(side="left", fill="x", expand=True)
        self.recv_log = tk.Text(c3, height=4, relief="flat", bg=C["log"], fg=C["muted"], font=(FONT, 9),
                                wrap="word", state="disabled", highlightthickness=0, padx=8, pady=6)
        return f

    # ---------- екран «Розіслати групі»
    def _group_screen(self):
        f = tk.Frame(self.container, bg=C["bg"])
        self._files_head(f, "group")

        outer, c = self._card(f)
        outer.pack(fill="x")
        ttk.Label(c, text=t("what_group"), style="H.TLabel").pack(anchor="w")
        self._files_box(c, "group", height=3)

        outer2, c2 = self._card(f)
        outer2.pack(fill="x", pady=(10, 0))
        ttk.Label(c2, text=t("where_group"), style="H.TLabel").pack(anchor="w")
        r = tk.Frame(c2, bg=C["card"])
        r.pack(fill="x", pady=(8, 0))
        place = self.settings.get("group_place") or {}
        self.place_var = tk.StringVar(value=place.get("key") if place.get("kind") == "std" else
                                      ("path" if place.get("kind") == "path" else "Desktop"))
        self.place_path = tk.StringVar(value=place.get("path", t("default_lesson_path")))
        for text, value in ((t("std_Desktop"), "Desktop"), (t("std_Documents"), "Documents"),
                            (t("other_folder"), "path")):
            ttk.Radiobutton(r, text=text, value=value, variable=self.place_var,
                            style="Card.TRadiobutton").pack(side="left", padx=(0, 18))
        self.place_entry = ttk.Entry(r, textvariable=self.place_path, width=12)
        self.place_entry.pack(side="left", fill="x", expand=True)
        self.place_entry.bind("<FocusIn>", lambda e: self.place_var.set("path"))

        bottom = tk.Frame(f, bg=C["bg"])
        bottom.pack(side="bottom", fill="x", pady=(10, 0))  # раніше за список: кнопку видно завжди
        self.g_btn = ttk.Button(bottom, text=t("btn_group_send"), style="Accent.TButton", command=self._start_group)
        self.g_btn.pack(side="right")
        self.g_status = ttk.Label(bottom, text="", style="Status.TLabel", wraplength=560, justify="left")
        self.g_status.pack(side="left", fill="x", expand=True)

        outer3, c3 = self._card(f)
        outer3.pack(fill="both", expand=True, pady=(10, 0))
        head = tk.Frame(c3, bg=C["card"])
        head.pack(fill="x")
        ttk.Label(head, text=t("computers"), style="H.TLabel").pack(side="left")
        self.g_code = tk.StringVar(value="" if self._locked() else group_code(self.settings) or "")
        ttk.Entry(head, textvariable=self.g_code, width=6, font=(FONT, 11, "bold"),
                  justify="center").pack(side="right")
        ttk.Label(head, text=t("code"), style="Muted.TLabel").pack(side="right", padx=(0, 8))
        tools = tk.Frame(c3, bg=C["card"])
        tools.pack(fill="x", pady=(8, 0))
        self.g_find = IconButton(tools, "search", self._group_discover, tip=t("tip_find"))
        self.g_find.pack(side="left")
        IconButton(tools, "check_all", lambda: self.hosts.toggle_all(), tip=t("tip_select_all")).pack(side="left", padx=(6, 0))
        IconButton(tools, "trash", lambda: self.hosts.clear(), tip=t("tip_clear")).pack(side="left", padx=(6, 0))
        self.g_add = tk.StringVar()
        add_entry = ttk.Entry(tools, textvariable=self.g_add, width=20)
        add_entry.pack(side="left", padx=(14, 0), fill="x", expand=True)
        add_entry.bind("<Return>", lambda e: self._add_hosts())
        IconButton(tools, "plus", self._add_hosts, tip=t("tip_add_ip")).pack(side="left", padx=(6, 0))
        self.hosts = HostList(c3, height=120)
        self.hosts.pack(fill="both", expand=True, pady=(8, 0))
        for h in self.settings.get("group_hosts", []):
            if isinstance(h, dict) and h.get("host"):
                self.hosts.add(h["host"], h.get("name", ""), h.get("checked", True))

        return f

    # ---------- навігація
    def show(self, name):
        if self.current:
            self.screens[self.current].pack_forget()
        self.current = name
        if name in ("send", "group"):
            self.file_tab = name
        for key, item in self.nav.items():
            item._set(active=key == ("files" if name in ("send", "group") else name))
        self.screens[name].pack(fill="both", expand=True)
        if name == "recv":
            self._start_server()
        elif name == "send" and not self.target_box["values"]:
            self.after(200, self._discover)
        elif name == "group" and not self.hosts.rows:
            self.after(200, self._group_discover)
        elif name in ("class", "collect"):
            self._class_start()
            self._collect_sync()
        elif name == "guide":
            self._guide_fill()
        elif name == "kit":
            code = group_code(self.settings)
            self.kit_code.set(code if code and code != DEFAULT_CODE else "")
        self._class_views()

    def _go(self, name):
        """Перехід між екранами. Надсилання при цьому триває, а прийом зупиняється. → чи перейшли."""
        if name == self.current:
            return True
        if name == "kit" and not self._unlock():
            return False
        if self.current == "recv":
            if self.server and self.server.busy and not messagebox.askyesno(t("app_name"), t("ask_stop_recv")):
                return False
            self._stop_server()
        self.show(name)
        return True

    def _visible(self):
        return self.state() not in ("iconic", "withdrawn")

    def _on_close(self):
        """Хрестик. На ПК, що приймає файли чи показує екран, вікно лише ховається до значка біля годинника."""
        if self.agent or self._locked() or self.settings.get("autostart"):
            self._hide(hint=True)
        else:
            self._quit()

    def _hide(self, hint=False):
        if not (self.sending or self.group_sending):
            self._go("recv")  # у фоні ПК має бути готовий приймати файли
        if not self.tray:
            try:
                self.tray = Tray(lambda kind: self.q.put(("app", kind, {})))
            except Exception:  # без значка вікно не можна було б повернути
                self.iconify()
                return
        self._tray_title()
        self.withdraw()
        if hint and not self.settings.get("tray_hint_shown"):
            self.settings["tray_hint_shown"] = True
            save_settings(self.settings)
            self.tray.message(t("tray_hint"))

    def _unhide(self):
        if self.tray:
            self.tray.close()
            self.tray = None
        self.deiconify()
        self.lift()
        self.focus_force()

    def _quit(self):
        if self.quitting:
            return
        self.quitting = True
        try:
            if not self._unlock():
                return
            if self.sending or self.group_sending or self.collecting or (self.server and self.server.busy):
                if not messagebox.askyesno(t("app_name"), t("ask_close")):
                    return
        finally:
            self.quitting = False
        self.send_cancel.set()
        self.group_cancel.set()
        self.collect_cancel.set()
        self._stop_server()
        if self.presenter:
            self.presenter.close()
        self._guard(False)
        if self.agent:
            self.agent.close("exit")
        for remote in self.remotes.values():
            remote.close()
        self.destroy()

    def destroy(self):
        if self.tray:
            self.tray.close()
            self.tray = None
        super().destroy()

    # ---------- надсилання
    def _discover(self):
        self.find_btn.state(["disabled"])
        self.send_status.config(text=t("searching"), foreground=C["muted"])

        def work():
            self.q.put(("send", "found", {"found": discover()}))
        threading.Thread(target=work, daemon=True).start()

    def _target_ip(self):
        text = self.target_var.get().strip()
        if text in self.found:
            return self.found[text]
        return text.split("—")[-1].strip()

    def _files_key(self):
        """Ключ учителя, якщо він тут уже є. Сам він створюється лише в «Кабінеті» або шаблоні."""
        if classroom is None or self._is_student() or not (settings_path().parent / "teacher.key").exists():
            return None
        try:
            return self._teacher_key()
        except (OSError, ValueError):
            return None

    def _start_send(self):
        if self.sending:
            self.send_cancel.set()
            self.send_btn.state(["disabled"])
            return
        ip, code = self._target_ip(), self.code_var.get().strip()
        if not ip:
            messagebox.showwarning(t("app_name"), t("warn_pick_pc"))
            return
        key = self._files_key()
        if not valid_code(code) and (code or not key):
            messagebox.showwarning(t("app_name"), t("warn_code"))
            return
        sources = [(t("std_" + key), known_folder(key), key) for key, *_ in STANDARD if self.std_vars[key].get()]
        extra, files = self._split_sources("send", t("files_folder") + "/", [s[0] for s in sources])
        sources += extra
        if not sources and not files and not self.programs_var.get():
            messagebox.showwarning(t("app_name"), t("warn_pick_items"))
            return
        self.sending = True
        self.send_cancel = threading.Event()
        self.send_bar["value"] = 0
        self.send_btn.config(text=t("btn_cancel"), style="TButton")
        self.find_btn.state(["disabled"])
        threading.Thread(target=self._send_worker,
                         args=(ip, code, sources, files, self.programs_var.get(), self.send_cancel, key), daemon=True).start()

    def _send_worker(self, ip, code, sources, files, programs, cancel, key=None):
        emit = lambda kind, **d: self.q.put(("send", kind, d))
        try:
            emit("status", text=t("preparing"))
            ptxt = installed_programs_text() if programs else None
            items, total = collect_items(sources, ptxt, cancel, files)
            emit("status", text=t("found_files", n=len(items), size=human_size(total)))
            files, skipped, secs, total = send_files(ip, code, items, total, emit, cancel, key)
            msg = t("sent_done", n=files, size=human_size(total), time=human_time(secs))
            if skipped:
                msg += t("skipped_n", n=skipped)
            emit("done", text=msg)
        except Cancelled:
            emit("error", text=t("send_cancelled"))
        except TransferError as e:
            emit("error", text=str(e), details=e.details)
        except (ConnectionError, OSError) as e:
            text, more = problem(e)
            emit("error", text=t("conn_broken", err=text), details=more)
        except Exception as e:
            text, more = problem(e)
            emit("error", text=text, details=more)

    def _reset_send(self):
        self.sending = False
        self.send_btn.state(["!disabled"])
        self.send_btn.config(text=t("btn_send"), style="Accent.TButton")
        self.find_btn.state(["!disabled"])

    # ---------- групова розсилка
    def _group_discover(self):
        self.g_find.state(["disabled"])
        self.g_status.config(text=t("searching"), foreground=C["muted"])

        def work():
            self.q.put(("group", "found", {"found": discover()}))
        threading.Thread(target=work, daemon=True).start()

    def _add_hosts(self):
        try:
            hosts = expand_hosts(self.g_add.get())
        except ValueError:
            messagebox.showwarning(t("app_name"), t("warn_ip"))
            return
        for h in hosts:
            self.hosts.add(h)
        self.g_add.set("")

    def _place(self):
        if self.place_var.get() == "path":
            path = self.place_path.get().strip()
            if not re.match(r"^([A-Za-z]:[\\/]|\\\\|/|%|~)", path):
                return None
            return {"kind": "path", "path": path}
        return {"kind": "std", "key": self.place_var.get()}

    def _start_group(self):
        if self.group_sending:
            self.group_cancel.set()
            self.g_btn.state(["disabled"])
            return
        hosts, code = self.hosts.checked(), self.g_code.get().strip()
        sources, files = self._split_sources("group", "")
        if not sources and not files:
            messagebox.showwarning(t("app_name"), t("warn_add_items"))
            return
        place = self._place()
        if not place:
            messagebox.showwarning(t("app_name"), t("warn_path"))
            return
        if not hosts:
            messagebox.showwarning(t("app_name"), t("warn_pick_pcs"))
            return
        key = self._files_key()
        if not valid_code(code) and (code or not key):
            messagebox.showwarning(t("app_name"), t("warn_group_code"))
            return
        self.settings.update(group_place=place, group_hosts=self.hosts.items())
        if not self._locked() and code:
            self.settings["group_code"] = code
        save_settings(self.settings)
        for h in self.hosts.rows:
            self.hosts.set_status(h, t("row_waiting") if h in hosts else "")
        self.group_sending = True
        self.group_cancel = threading.Event()
        self.group_targets = hosts
        self.group_results = {}
        self.g_btn.config(text=t("btn_cancel"), style="TButton")
        self.g_find.state(["disabled"])
        threading.Thread(target=self._group_worker,
                         args=(hosts, code, sources, files, place, self.group_cancel, key), daemon=True).start()

    def _group_worker(self, hosts, code, sources, files, place, cancel, key=None):
        emit = lambda kind, **d: self.q.put(("group", kind, d))
        try:
            emit("status", text=t("preparing"))
            items, total = collect_items(sources, None, cancel, files)
            if not items:
                emit("finish", text=t("no_files"), ok=False)
                return
            emit("status", text=t("group_sending", n=len(items), size=human_size(total)))
            start = time.time()
            deliver_class(hosts, key, code, items, total, place,
                          lambda h, state, **kw: emit("row", host=h, state=state, **kw), cancel)
            emit("finish", seconds=time.time() - start, ok=True)
        except Cancelled:
            emit("finish", text=t("group_cancelled"), ok=False)
        except Exception as e:
            text, more = problem(e)
            emit("finish", text=text, details=more, ok=False)

    def _group_event(self, kind, d):
        if kind == "found":
            self.g_find.state(["!disabled"])
            me = local_ip()
            found = {ip: name for ip, name in d["found"].items() if ip != me}
            key = lambda x: tuple(int(p) for p in x[0].split(".") if p.isdigit())
            for ip, name in sorted(found.items(), key=key):
                self.hosts.add(ip, name)
            self.g_status.config(text=t("found_n", n=len(found)) if found else t("not_found_group"),
                                 foreground=C["muted"])
        elif kind == "status":
            self.g_status.config(text=d["text"], foreground=C["muted"])
        elif kind == "row":
            h, state = d["host"], d["state"]
            if state == "progress":
                self.hosts.set_status(h, f"{d.get('pct', 0)}%")
            elif state == "ok":
                self.group_results[h] = "ok"
                self.hosts.set_status(h, t("row_done"), C["ok"])
            elif state == "error":
                self.group_results[h] = "error"
                self.hosts.set_status(h, t(d.get("msg") or "row_error"), C["err"], d.get("details", ""))
            errors = sum(1 for v in self.group_results.values() if v == "error")
            okn = len(self.group_results) - errors
            self.g_status.config(text=t("group_progress", ok=okn, n=len(self.group_targets))
                                 + (t("group_errors", n=errors) if errors else ""), foreground=C["muted"])
        elif kind == "finish":
            for h in self.group_targets:
                if h not in self.group_results:
                    self.hosts.set_status(h, t("row_cancelled") if not d.get("ok") else t("err_no_reply"), C["err"])
            if d.get("ok"):
                okn = sum(1 for v in self.group_results.values() if v == "ok")
                n = len(self.group_targets)
                self.g_status.config(text=t("group_done", ok=okn, n=n, time=human_time(d["seconds"])),
                                     foreground=C["ok"] if okn == n else C["err"])
            else:
                self._fail(self.g_status, d["text"], d.get("details", ""))
            self.group_sending = False
            self.g_btn.state(["!disabled"])
            self.g_btn.config(text=t("btn_group_send"), style="Accent.TButton")
            self.g_find.state(["!disabled"])

    # ---------- налаштування й «Про програму»
    def _settings_dialog(self, tab="settings"):
        if not self._unlock():
            return
        win = tk.Toplevel(self)
        win.title(t("settings"))
        win.configure(bg=C["card"])
        win.resizable(False, False)
        win.transient(self)
        self.settings_win = win
        tabs = tk.Frame(win, bg=C["card"])
        tabs.pack(fill="x", padx=px(20), pady=(px(16), 0))
        tab_var = tk.StringVar(value=tab)
        names = [("settings", t("tab_settings")), ("about", t("tab_about"))]
        if classroom and not self._is_student():
            names.insert(1, ("key", t("key_title")))
        pages = {name: tk.Frame(win, bg=C["card"]) for name, _ in names}

        def switch():
            for name, page in pages.items():
                page.pack_forget()
            pages[tab_var.get()].pack(padx=px(26), pady=(px(12), px(20)), fill="both")
        for value, text in names:
            ttk.Radiobutton(tabs, text=text, value=value, variable=tab_var, style="Tab.Toolbutton",
                            command=switch).pack(side="left", padx=(0, px(6)))
        self._settings_page(pages["settings"], win)
        self._about_page(pages["about"])
        if "key" in pages:
            self._key_page(pages["key"], win)
        switch()
        set_titlebar(win, self._dark())
        win.grab_set()

    def _settings_page(self, body, win):
        def section(text, first=False):
            ttk.Label(body, text=text, style="Bold.TLabel").pack(anchor="w", pady=(0 if first else 12, 6))

        def radios(var, options):
            row = tk.Frame(body, bg=C["card"])
            row.pack(anchor="w")
            for value, text in options:
                ttk.Radiobutton(row, text=text, value=value, variable=var,
                                style="Card.TRadiobutton").pack(side="left", padx=(0, 18))

        lang_var = tk.StringVar(value=LANG)
        section(t("language"), first=True)
        radios(lang_var, (("uk", "Українська"), ("en", "English")))
        theme_var = tk.StringVar(value=self.settings.get("theme", "system"))
        section(t("theme"))
        radios(theme_var, (("light", t("theme_light")), ("dark", t("theme_dark")), ("system", t("theme_system"))))

        section(t("recv_folder"))
        dest_var = tk.StringVar(value=str(self.recv_dest))
        row = tk.Frame(body, bg=C["card"])
        row.pack(fill="x")
        ttk.Label(row, textvariable=dest_var, style="Card.TLabel", width=42).pack(side="left", fill="x", expand=True)

        def pick_dest():
            d = filedialog.askdirectory(title=t("pick_dest"), parent=win)
            if d:
                dest_var.set(os.path.normpath(d))
        IconButton(row, "folder", pick_dest, tip=t("tip_change_folder")).pack(side="right", padx=(10, 0))

        section(t("group_code"))
        code_var = tk.StringVar(value=group_code(self.settings) or "")
        self._code_field(body, code_var)
        lock_var = tk.BooleanVar(value=self._locked())
        ttk.Checkbutton(body, text=t("lock"), variable=lock_var,
                        style="Card.TCheckbutton").pack(anchor="w", pady=(10, 0))
        auto_var = tk.BooleanVar(value=bool(self.settings.get("autostart")))
        ttk.Checkbutton(body, text=t("autostart"), variable=auto_var,
                        style="Card.TCheckbutton").pack(anchor="w", pady=(6, 0))

        control_var = tk.BooleanVar(value=bool(self.settings.get("control")))
        if self.settings.get("teacher_pub"):
            ttk.Checkbutton(body, text=t("control"), variable=control_var,
                            style="Card.TCheckbutton").pack(anchor="w", pady=(6, 0))

        look = classroom.clean_look(self.settings.get("lock_look")) if classroom else None
        look_vars = None
        if look and not self.settings.get("teacher_pub"):  # вигляд блокування обирає вчитель
            style_var, color_var = tk.StringVar(value=look["style"]), tk.StringVar(value=look["color"])
            text_var = tk.StringVar(value=look["text"] or t("look_default"))
            look_vars = (style_var, text_var, color_var)
            section(t("lock_look"))
            row = tk.Frame(body, bg=C["card"])
            row.pack(anchor="w")
            text_entry = ttk.Entry(body, textvariable=text_var, width=36)
            colors = tk.Frame(body, bg=C["card"])
            swatches = {}

            def paint():
                style = style_var.get()
                text_entry.pack_forget()
                colors.pack_forget()
                if style == "text":
                    text_entry.pack(anchor="w", pady=(8, 0))
                if style != "monster":
                    colors.pack(anchor="w", pady=(8, 0))
                for color, sw in swatches.items():
                    on = color == color_var.get()
                    sw.config(highlightbackground=C["accent"] if on else C["card"])
            for value in classroom.LOOK_STYLES:
                ttk.Radiobutton(row, text=t("look_" + value), value=value, variable=style_var,
                                style="Card.TRadiobutton", command=paint).pack(side="left", padx=(0, 18))
            for color in classroom.LOOK_COLORS:
                sw = tk.Frame(colors, bg=color, width=px(28), height=px(28), cursor="hand2",
                              highlightthickness=px(3), highlightbackground=C["card"])
                sw.pack(side="left", padx=(0, px(8)))
                sw.bind("<Button-1>", lambda e, c=color: (color_var.set(c), paint()))
                swatches[color] = sw
            paint()

        show_var = tk.StringVar(value=self.settings.get("show_mode", "ask"))
        if classroom and not self.settings.get("teacher_pub"):
            section(t("show_mode"))
            radios(show_var, [(v, t("show_" + v)) for v in ("ask", "full", "window")])

        def save():
            global LANG
            new_code = code_var.get().strip()
            if new_code and not valid_code(new_code):
                messagebox.showwarning(t("app_name"), t("code_4"), parent=win)
                return
            if lock_var.get() and not new_code:
                messagebox.showwarning(t("app_name"), t("lock_needs_code"), parent=win)
                return
            redraw = lang_var.get() != LANG or theme_var.get() != self.settings.get("theme", "system")
            self.settings.update(lang=lang_var.get(), theme=theme_var.get(), recv_dest=dest_var.get(),
                                 group_code=new_code, autostart=auto_var.get(), locked=lock_var.get())
            save_settings(self.settings)
            set_autostart(auto_var.get())
            self.settings["control"] = control_var.get()
            self.settings["show_mode"] = show_var.get()
            if look_vars:
                new_look = classroom.clean_look({"style": look_vars[0].get(), "text": look_vars[1].get(),
                                                 "color": look_vars[2].get()})
                if new_look != look:
                    self.settings["lock_look"] = new_look
                    for remote in self.remotes.values():  # уже заблоковані ПК одразу міняють вигляд
                        if remote.locked and remote.online:
                            remote.do("lock", on=True, look=self._lock_look())
            save_settings(self.settings)
            self._start_agent()
            self.recv_dest = Path(dest_var.get())
            win.destroy()
            if redraw:
                LANG = lang_var.get()
                self._build(self.current)
            else:
                self.g_code.set("" if self._locked() else new_code)
                self.dest_lbl.config(text=str(self.recv_dest))

        ttk.Button(body, text=t("save"), style="Accent.TButton", command=save).pack(anchor="e", pady=(20, 0))

    def _key_page(self, body, win):
        for text, style in (("key_hint", "Card.TLabel"), ("key_warn", "Muted.TLabel")):
            ttk.Label(body, text=t(text), style=style, wraplength=px(420), justify="left").pack(anchor="w", pady=(0, px(10)))
        row = tk.Frame(body, bg=C["card"])
        row.pack(anchor="w", pady=(px(8), 0))
        ttk.Button(row, text=t("key_save"), style="Accent.TButton",
                   command=lambda: self._key_save(win)).pack(side="left", padx=(0, px(8)))
        ttk.Button(row, text=t("key_load"), command=lambda: self._key_load(win)).pack(side="left")

    def _key_save(self, win):
        path = filedialog.asksaveasfilename(title=t("key_title"), parent=win, defaultextension=".pcclass",
                                            initialfile=t("key_file") + ".pcclass",
                                            filetypes=[(t("key_title"), "*.pcclass")])
        if not path:
            return
        try:
            self._teacher_key()  # створюється, якщо його ще немає
            data = {"app": "pc-class-key", "v": 1,
                    "key": (settings_path().parent / "teacher.key").read_text().strip(),
                    "group_code": group_code(self.settings) or "", "class_hosts": self.settings.get("class_hosts", []),
                    "class_names": self.settings.get("class_names", {})}
            Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        except (OSError, ValueError) as e:
            messagebox.showwarning(t("app_name"), problem(e)[0], parent=win)
            return
        messagebox.showinfo(t("app_name"), t("key_saved"), parent=win)

    def _key_load(self, win):
        path = filedialog.askopenfilename(title=t("key_title"), parent=win,
                                          filetypes=[(t("key_title"), "*.pcclass"), ("*", "*.*")])
        if not path:
            return
        try:
            data = json.loads(Path(path).read_text(encoding="utf-8-sig"))
            if data["app"] != "pc-class-key":
                raise ValueError
            key = classroom.key_from_text(data["key"])
        except OSError as e:
            messagebox.showwarning(t("app_name"), problem(e)[0], parent=win)
            return
        except (ValueError, KeyError, TypeError, AttributeError):
            messagebox.showwarning(t("app_name"), t("key_bad"), parent=win)
            return
        try:
            old = self._files_key()
            new = not old or classroom.public_text(old) != classroom.public_text(key)
            if old and new and self.tiles and not messagebox.askyesno(t("app_name"), t("key_replace"), icon="warning",
                                                                      default="no", parent=win):
                return
            if new:
                classroom.replace_key(settings_path().parent, data["key"])
        except OSError as e:
            messagebox.showwarning(t("app_name"), problem(e)[0], parent=win)
            return
        hosts = {h["host"]: h for h in self.settings.get("class_hosts", []) if isinstance(h, dict) and h.get("host")}
        for h in data.get("class_hosts") if isinstance(data.get("class_hosts"), list) else []:
            if isinstance(h, dict) and isinstance(h.get("host"), str) and re.fullmatch(r"[\w.\-]+", h["host"]):
                hosts[h["host"]] = {k: str(h.get(k) or "") for k in ("host", "name", "alias", "mac")}
        names = data.get("class_names")
        self.settings["class_hosts"] = list(hosts.values())
        if isinstance(names, dict):
            self.settings.setdefault("class_names", {}).update({str(k): str(v) for k, v in names.items()})
        if valid_code(data.get("group_code")) and not self._locked():
            self.settings["group_code"] = data["group_code"]
        save_settings(self.settings)
        for remote in self.remotes.values():
            remote.close()
        self.remotes = {}
        messagebox.showinfo(t("app_name"), t("key_loaded"), parent=win)
        win.destroy()
        self._build("class")

    def _code_field(self, body, var, wrap=420):
        """Поле PIN-коду з підказкою, якщо лишився стандартний."""
        ttk.Entry(body, textvariable=var, width=8, font=(FONT, 14, "bold"), justify="center").pack(anchor="w")
        hint = ttk.Label(body, style="Muted.TLabel", wraplength=px(wrap), justify="left")
        hint.pack(anchor="w", pady=(6, 0))

        def refresh(*_):
            hint.config(text=t("default_code_hint") if var.get().strip() == DEFAULT_CODE else "")
        var.trace_add("write", refresh)
        refresh()

    # ---------- екран «Шаблон для ПК»
    def _kit_screen(self):
        f = tk.Frame(self.container, bg=C["bg"])
        self._head(f, t("nav_kit"))
        ttk.Label(f, text=t("kit_desc"), wraplength=px(560), justify="left").pack(anchor="w", pady=(0, px(14)))
        outer, body = self._card(f)
        outer.pack(fill="x")
        ttk.Label(body, text=t("group_code"), style="Bold.TLabel").pack(anchor="w", pady=(0, 6))
        code_var = tk.StringVar()
        self.kit_code = code_var
        self._code_field(body, code_var, 560)

        ttk.Label(body, text=t("recv_folder"), style="Bold.TLabel").pack(anchor="w", pady=(8, 6))
        row = tk.Frame(body, bg=C["card"])
        row.pack(fill="x")
        place_var = tk.StringVar(value="Desktop")
        path_var = tk.StringVar(value=t("default_lesson_path"))
        for text, value in ((t("std_Desktop"), "Desktop"), (t("std_Documents"), "Documents"),
                            (t("other_folder"), "path")):
            ttk.Radiobutton(row, text=text, value=value, variable=place_var,
                            style="Card.TRadiobutton").pack(side="left", padx=(0, 14))
        entry = ttk.Entry(row, textvariable=path_var, width=12)
        entry.pack(side="left", fill="x", expand=True)
        entry.bind("<FocusIn>", lambda e: place_var.set("path"))

        outer, body = self._card(f)
        outer.pack(fill="x", pady=(12, 0))
        control_var = tk.BooleanVar(value=classroom is not None)
        if classroom:
            ttk.Label(body, text=t("kit_mode"), style="Bold.TLabel").pack(anchor="w", pady=(0, 6))
            modes = tk.Frame(body, bg=C["card"])
            modes.pack(anchor="w")
            for text, value in ((t("kit_control"), True), (t("kit_files_only"), False)):
                ttk.Radiobutton(modes, text=text, value=value, variable=control_var,
                                style="Card.TRadiobutton").pack(side="left", padx=(0, 14))

        auto_var, lock_var, wake_var = (tk.BooleanVar(value=True) for _ in range(3))
        ttk.Checkbutton(body, text=t("autostart"), variable=auto_var,
                        style="Card.TCheckbutton").pack(anchor="w", pady=(12, 0))
        ttk.Checkbutton(body, text=t("lock"), variable=lock_var,
                        style="Card.TCheckbutton").pack(anchor="w", pady=(6, 0))
        if classroom:
            wake_box = ttk.Checkbutton(body, text=t("kit_wake"), variable=wake_var, style="Card.TCheckbutton")
            wake_box.pack(anchor="w", pady=(6, 0))
            control_var.trace_add("write", lambda *_: wake_box.state(["!disabled" if control_var.get() else "disabled"]))

        bottom = tk.Frame(f, bg=C["bg"])
        bottom.pack(fill="x", pady=(16, 0))
        self.kit_btn = ttk.Button(bottom, text=t("kit_create"), style="Accent.TButton")
        self.kit_btn.pack(side="right")
        self.kit_lbl = ttk.Label(bottom, text="", style="Status.TLabel", wraplength=px(480), justify="left")
        self.kit_lbl.pack(side="left", fill="x", expand=True)

        def create():
            code = code_var.get().strip()
            if not valid_code(code):
                messagebox.showwarning(t("app_name"), t("code_4"), parent=self)
                return
            if code == DEFAULT_CODE:
                messagebox.showwarning(t("app_name"), t("kit_own_code"), parent=self)
                return
            place = {"kind": "std", "key": place_var.get()}
            if place_var.get() == "path":
                path = path_var.get().strip()
                if not re.match(r"^([A-Za-z]:[\\/]|%\w+%)", path):
                    messagebox.showwarning(t("app_name"), t("warn_path"), parent=self)
                    return
                place = {"kind": "path", "path": path}
            parent = filedialog.askdirectory(title=t("kit_pick"), parent=self)
            if not parent:
                return
            folder = Path(os.path.normpath(parent)) / "PC Class"
            try:
                public = classroom.public_text(self._teacher_key()) if classroom else ""
                write_kit(folder, make_template(code, place, auto_var.get(), lock_var.get(),
                                                public if control_var.get() else "", public),
                          wake=control_var.get() and wake_var.get())
            except (OSError, ValueError) as e:
                text, more = problem(e)
                self._fail(self.kit_lbl, t("kit_failed", err=text), more)
                return
            # той самий PIN одразу підставиться вчителю в «Розіслати групі»
            self.settings["group_code"] = code
            self.settings["kit_made"] = True
            save_settings(self.settings)
            self.g_code.set("" if self._locked() else code)
            self.kit_btn.state(["disabled"])
            self._kit_status(t("kit_download", pct=0))

            def work():
                why = ("", "")
                try:
                    ok = fetch_kit_setup(folder, lambda pct: self.q.put(("app", "kit", {"pct": pct})))
                except Exception as e:
                    ok, why = False, problem(e, True)
                self.q.put(("app", "kit", {"ok": ok, "why": why, "folder": str(folder)}))
            threading.Thread(target=work, daemon=True).start()
        self.kit_btn.config(command=create)
        return f

    def _kit_status(self, text, color=None):
        lbl = getattr(self, "kit_lbl", None)
        if lbl is not None and lbl.winfo_exists():
            lbl.config(text=text, foreground=color or C["muted"])

    def _about_page(self, body):
        head = tk.Frame(body, bg=C["card"])
        head.pack(fill="x")
        d = px(64)
        logo = tk.Canvas(head, width=d, height=d, bg=C["card"], highlightthickness=0)
        round_rect(logo, 0, 0, d, d, px(16), C["accent"])
        w = px(5)
        for y, x1, x2, tip in ((0.36, 0.25, 0.75, 0.75), (0.64, 0.75, 0.25, 0.25)):
            logo.create_line(x1 * d, y * d, x2 * d, y * d, fill="white", width=w, capstyle="round")
            dx = 0.12 if tip > 0.5 else -0.12
            logo.create_line((tip - dx) * d, (y - 0.12) * d, tip * d, y * d, (tip - dx) * d, (y + 0.12) * d,
                             fill="white", width=w, capstyle="round", joinstyle="round")
        logo.pack(side="left")
        names = tk.Frame(head, bg=C["card"])
        names.pack(side="left", padx=(px(16), 0))
        ttk.Label(names, text=t("app_name"), style="H.TLabel").pack(anchor="w")
        ttk.Label(names, text=t("version", v=APP_VERSION) + (f" ({t('legacy')})" if LEGACY else ""), style="Muted.TLabel").pack(anchor="w")
        ttk.Label(body, text=t("about_desc"), style="Card.TLabel", wraplength=px(420),
                  justify="left").pack(anchor="w", pady=(px(16), 0))

        ttk.Label(body, text=t("author"), style="Bold.TLabel").pack(anchor="w", pady=(16, 4))
        arow = tk.Frame(body, bg=C["card"])
        arow.pack(fill="x")
        ttk.Label(arow, text=t("author_name"), style="Card.TLabel").pack(side="left")
        author = ttk.Label(arow, text="github.com/whyuxavier", style="Link.TLabel", cursor="hand2")
        author.pack(side="left", padx=(px(12), 0))
        author.bind("<Button-1>", lambda e: webbrowser.open(AUTHOR_URL))

        grow = tk.Frame(body, bg=C["card"])
        grow.pack(fill="x", pady=(px(14), 0))
        IconButton(grow, "star", lambda: webbrowser.open(REPO_URL), tip="GitHub").pack(side="left")
        repo = ttk.Label(grow, text=t("github_page"), style="Link.TLabel", cursor="hand2")
        repo.pack(side="left", padx=(px(10), 0))
        repo.bind("<Button-1>", lambda e: webbrowser.open(REPO_URL))

        ttk.Label(body, text=t("updates"), style="Bold.TLabel").pack(anchor="w", pady=(16, 6))
        urow = tk.Frame(body, bg=C["card"])
        urow.pack(fill="x")
        self.about_update_btn = ttk.Button(urow, text=t("check_updates"), command=self._manual_check)
        self.about_update_btn.pack(side="left")
        self.about_update_lbl = ttk.Label(urow, text="", style="Muted.TLabel", wraplength=px(260), justify="left")
        self.about_update_lbl.pack(side="left", padx=(px(12), 0))
        if self.update_info:
            self._about_show_update()
        ttk.Label(body, text=t("icons_credit"), style="Muted.TLabel").pack(anchor="w", pady=(px(18), 0))

    # ---------- екран «Як почати»
    def _guide_screen(self):
        f = tk.Frame(self.container, bg=C["bg"])
        self._head(f, t("nav_guide"))
        self.guide = tk.Frame(f, bg=C["bg"])
        self.guide.pack(fill="x")
        return f

    def _guide_fill(self):
        """Кроки від шаблону до уроку; зроблені позначаються."""
        for w in self.guide.winfo_children():
            w.destroy()
        found = bool(self.settings.get("class_hosts"))
        actions = {1: ("class_make_kit", lambda: self._go("kit"))}
        if classroom:
            actions[3] = ("class_find", lambda: self._go("class") and self._class_refresh())
        done = {1: found or self.settings.get("kit_made"), 2: found, 3: found}
        current = next((n for n in (1, 2, 3) if not done[n]), 4)
        for n in range(1, 5):
            outer, c = self._card(self.guide)
            outer.pack(fill="x", pady=(0, px(10)))
            size = px(34)
            mark = tk.Canvas(c, width=size, height=size, bg=C["card"], highlightthickness=0)
            mark.pack(side="left", anchor="n", padx=(0, px(16)))
            round_rect(mark, 0, 0, size, size, px(9), C["ok"] if done.get(n) else C["accent"] if n == current else C["btn"])
            light = "#1b1b1b" if self._dark() else "#ffffff"
            if done.get(n):
                mark.create_line(size * .3, size * .52, size * .45, size * .67, size * .72, size * .36, fill=light,
                                 width=px(3), capstyle="round", joinstyle="round")
            else:
                mark.create_text(size / 2, size / 2, text=str(n), font=(FONT, 11, "bold"),
                                 fill=light if n == current else C["text"])
            if n in actions:
                text, command = actions[n]
                ttk.Button(c, text=t(text), style="Accent.TButton" if n == current else "TButton",
                           command=command).pack(side="right", padx=(px(16), 0))
            texts = tk.Frame(c, bg=C["card"])
            texts.pack(side="left", fill="x", expand=True)
            ttk.Label(texts, text=t(f"guide_{n}"), style="H.TLabel").pack(anchor="w")
            desc = ttk.Label(texts, text=t(f"guide_{n}_text"), style="Muted.TLabel", justify="left")
            desc.pack(anchor="w", fill="x", pady=(px(3), 0))
            texts.bind("<Configure>", lambda e, d=desc: d.config(wraplength=max(px(120), e.width - px(4))))

    # ---------- оновлення
    def _auto_check_updates(self):
        last = self.settings.get("last_update_check", 0)
        if isinstance(last, (int, float)) and time.time() - last < 6 * 3600:
            cached = self.settings.get("latest_release")
            if isinstance(cached, dict) and parse_version(cached.get("text", "")) > parse_version(APP_VERSION):
                self.update_info = dict(cached, version=parse_version(cached.get("text", "")))
                self._render_banner()
            return
        self._check_updates(manual=False)

    def _manual_check(self):
        self.about_update_btn.state(["disabled"])
        self.about_update_lbl.config(text=t("checking"), foreground=C["muted"])
        self._check_updates(manual=True)

    def _check_updates(self, manual):
        def work():
            try:
                info = fetch_latest_release()
                self.q.put(("app", "update", {"info": info, "manual": manual}))
            except Exception as e:
                self.q.put(("app", "update", {"info": None, "manual": manual, "why": problem(e, True)}))
        threading.Thread(target=work, daemon=True).start()

    def _render_banner(self):
        if not getattr(self, "banner", None) or not self.banner.winfo_exists():
            return
        for w in self.banner.winfo_children():
            w.destroy()
        if not self.update_info or self.banner_hidden:
            return
        box = tk.Frame(self.banner, bg=C["soft"])
        box.pack(fill="x", pady=(0, px(14)))
        inner = tk.Frame(box, bg=C["soft"])
        inner.pack(fill="x", padx=px(14), pady=px(10))
        cv = tk.Canvas(inner, width=px(22), height=px(22), bg=C["soft"], highlightthickness=0)
        cv.create_image(px(11), px(11), image=icon_image("refresh", C["accent"]))
        cv.pack(side="left")
        self.banner_lbl = ttk.Label(inner, text=t("update_available", v=self.update_info["text"]), style="Banner.TLabel")
        self.banner_lbl.pack(side="left", padx=(px(10), 0))
        close = IconButton(inner, "close", self._hide_banner, tip=t("tip_close"), size=30)
        close.pack(side="right")
        self.banner_btn = ttk.Button(inner, text=t("btn_update"), style="Accent.TButton", command=self._do_update)
        self.banner_btn.pack(side="right", padx=(0, px(10)))

    def _hide_banner(self):
        self.banner_hidden = True
        self._render_banner()

    def _about_show_update(self):
        if not getattr(self, "about_update_lbl", None) or not self.about_update_lbl.winfo_exists():
            return
        self.about_update_lbl.config(text=t("update_available", v=self.update_info["text"]), foreground=C["accent"])
        self.about_update_btn.config(text=t("btn_update"), style="Accent.TButton", command=self._do_update)
        self.about_update_btn.state(["!disabled"])

    def _update_status(self, text, color=None):
        for name in ("banner_lbl", "about_update_lbl"):
            w = getattr(self, name, None)
            if w is not None and w.winfo_exists():
                w.config(text=text, foreground=color or (C["text"] if name == "banner_lbl" else C["muted"]))

    def _do_update(self, quiet=False):
        """quiet — оновлення попросив учитель: учень не бачить вікон, а причина збою повертається вчителю."""
        info = self.update_info
        if not info or self.updating:
            return
        self.quiet_update = quiet
        if not (can_self_update() and info.get("url")):
            webbrowser.open(info.get("page") or REPO_URL + "/releases")
            return
        if self.sending or self.group_sending or (self.server and self.server.busy):
            if not messagebox.askyesno(t("app_name"), t("ask_close")):
                return
        self.updating = True
        for name in ("banner_btn", "about_update_btn"):
            w = getattr(self, name, None)
            if w is not None and w.winfo_exists():
                w.state(["disabled"])
        dest = Path(os.environ.get("TEMP", str(Path.home()))) / f"PcTransfer-Setup-{info['text']}.exe"

        def work():
            try:
                download_file(info["url"], dest, lambda pct: self.q.put(("app", "dl", {"pct": pct})))
                self.q.put(("app", "dl_done", {"path": str(dest)}))
            except Exception as e:
                self.q.put(("app", "dl_error", {"error": e}))
        threading.Thread(target=work, daemon=True).start()

    def _app_event(self, kind, d):
        if kind == "update":
            info, manual = d["info"], d["manual"]
            if info is not None:
                self.settings["last_update_check"] = time.time()
                self.settings["latest_release"] = {k: info[k] for k in ("text", "url", "page")}
                save_settings(self.settings)
            if info and info["version"] > parse_version(APP_VERSION):
                self.update_info = info
                self.banner_hidden = False
                self._render_banner()
                self._about_show_update()
            elif manual and getattr(self, "about_update_lbl", None) and self.about_update_lbl.winfo_exists():
                self.about_update_btn.state(["!disabled"])
                if info:
                    self.about_update_lbl.config(text=t("up_to_date"), foreground=C["ok"])
                else:
                    self._fail(self.about_update_lbl, t("check_failed", err=d["why"][0]), d["why"][1])
        elif kind == "update_now":
            self.update_info = d["info"]
            self._do_update(quiet=True)
        elif kind == "tell":
            self._tell_teacher(d["key"])
        elif kind == "tray_show":
            self._unhide()
        elif kind == "tray_quit":
            self._quit()
        elif kind == "kit" and "pct" in d:
            self._kit_status(t("kit_download", pct=d["pct"]))
        elif kind == "kit":
            if d["ok"]:
                self._kit_status(t("kit_done"), C["ok"])
            elif self.kit_lbl.winfo_exists():
                self._fail(self.kit_lbl, " ".join(t("kit_no_setup", v="2.0", err=d["why"][0]).split()), d["why"][1])
            if self.kit_btn.winfo_exists():
                self.kit_btn.state(["!disabled"])
            open_folder(d["folder"])
        elif kind == "dl":
            self._update_status(t("downloading", pct=d["pct"]))
        elif kind == "dl_done":
            self._update_status(t("installing"))
            try:
                run_setup_detached([d["path"], "/SP-", "/NOCANCEL", "/NORESTART", "/CLOSEAPPLICATIONS"] +
                                   (["/VERYSILENT", "/SUPPRESSMSGBOXES"] if self.quiet_update else ["/SILENT"]))
            except OSError as e:
                return self._app_event("dl_error", {"error": e})
            self.send_cancel.set()
            self.group_cancel.set()
            self._stop_server()
            self._guard(False)
            if self.agent:
                self.agent.close("update")
            self.after(600, self.destroy)
        elif kind == "dl_error":
            self.updating = False
            text, more = problem(d["error"], True)
            for name in ("banner_lbl", "about_update_lbl"):
                w = getattr(self, name, None)
                if w is not None and w.winfo_exists():
                    self._fail(w, t("update_failed", err=text), more)
            if self.quiet_update:
                self._tell_teacher(errors.download_key(d["error"]))
            for name in ("banner_btn", "about_update_btn"):
                w = getattr(self, name, None)
                if w is not None and w.winfo_exists():
                    w.state(["!disabled"])

    # ---------- режим «Кабінет»: сторона вчителя
    def _teacher_key(self):
        return classroom.teacher_key(settings_path().parent)

    def _class_screen(self):
        f = tk.Frame(self.container, bg=C["bg"])
        self.tiles = {}
        if classroom is None:
            return f
        head = self._head(f, t("mode_class"))
        self.c_find = ttk.Button(head, image=icon_image("refresh", C["btn_icon"], 16), compound="left",
                                 command=self._class_refresh)
        self.c_find.pack(side="right")
        ttk.Button(head, text=t("class_add_ip"), image=icon_image("plus", C["btn_icon"], 16), compound="left",
                   command=self._class_add).pack(side="right", padx=(0, px(6)))
        bar = tk.Frame(f, bg=C["bg"])
        for icon, cmd, tip in (("check_all", self._class_all, "tip_select_all"),
                               ("trash", self._class_remove, "class_remove")):
            IconButton(bar, icon, cmd, tip=t(tip)).pack(side="left", padx=(0, px(6)))
        self.c_buttons = {}
        for name, icon, cmd in (("power", "power", self._class_power), ("net", "globe", self._class_net),
                                ("lock", "lock", self._class_lock),
                                ("files", "upload", self._class_files), ("open", "link", self._class_open),
                                ("say", "message", self._class_say), ("show", "screen", self._class_show)):
            b = ttk.Button(bar, text=t("class_" + name), image=icon_image(icon, C["btn_icon"], 16), compound="left",
                           command=cmd)
            b.pack(side="right", padx=(px(6), 0))
            self.c_buttons[name] = b
        self.c_labels = {b: b.cget("text") for b in self.c_buttons.values()}
        for b in self.c_labels:
            Tip(b, lambda b=b: self.c_labels[b])
        self.c_bar, self.c_fitted = bar, None
        bar.bind("<Configure>", lambda e: self._class_fit())
        foot = tk.Frame(f, bg=C["bg"])
        foot.pack(side="bottom", fill="x", pady=(px(8), 0))
        self.c_timer = tk.Frame(foot, bg=C["bg"])
        self.c_timer_lbl = tk.Label(self.c_timer, bg=C["bg"], fg=C["accent"], font=(FONT, 10, "bold"))
        self.c_timer_lbl.pack(side="left", padx=(px(12), px(6)))
        IconButton(self.c_timer, "close", self._timer_stop, tip=t("timer_stop"), size=22).pack(side="left")
        self.c_status = ttk.Label(foot, text="", style="Status.TLabel", wraplength=px(720), justify="left")
        self.c_status.pack(side="left")
        if self.timer_job:
            self.c_timer.pack(side="right")

        area = self.c_area = tk.Frame(f, bg=C["bg"])
        area.pack(fill="both", expand=True)
        self.c_canvas = tk.Canvas(area, bg=C["bg"], highlightthickness=0, height=100)
        self.c_sb = ttk.Scrollbar(area, orient="vertical", command=self.c_canvas.yview)
        self.c_canvas.configure(yscrollcommand=self.c_sb.set)
        self.c_canvas.pack(side="left", fill="both", expand=True)
        self.c_grid = tk.Frame(self.c_canvas, bg=C["bg"])
        self.c_canvas.create_window((0, 0), window=self.c_grid, anchor="nw", tags="grid")
        self.c_canvas.bind("<Configure>", lambda e: self._class_layout())
        wheel = lambda e: self.c_sb.winfo_ismapped() and self.c_canvas.yview_scroll(-1 if e.delta > 0 else 1, "units")
        self.c_canvas.bind("<Enter>", lambda e: self.bind_all("<MouseWheel>", wheel))
        self.c_canvas.bind("<Leave>", lambda e: self.unbind_all("<MouseWheel>"))

        self.c_empty = tk.Frame(area, bg=C["bg"])
        self.c_art = class_art()
        tk.Label(self.c_empty, image=self.c_art, bg=C["bg"], bd=0).pack()
        ttk.Label(self.c_empty, text=t("class_empty"), font=(FONT, 16, "bold")).pack(pady=(px(20), px(8)))
        ttk.Label(self.c_empty, text=t("class_empty_text"), style="Status.TLabel", font=(FONT, 11),
                  wraplength=px(440), justify="center").pack()
        dark = sv_ttk and self._dark()
        ttk.Button(self.c_empty, text=t("class_make_kit"), style="Accent.TButton", compound="left",
                   image=icon_image("usb", "#000000" if dark else "#ffffff"),
                   command=lambda: self._go("kit")).pack(pady=(px(20), px(14)))
        how = tk.Label(self.c_empty, text=t("class_how"), bg=C["bg"], fg=C["accent"], cursor="hand2",
                       font=(FONT, 10, "bold"))
        how.pack()
        how.bind("<Button-1>", lambda e: self._go("guide"))
        for h in self.settings.get("class_hosts", []):
            if isinstance(h, dict) and h.get("host"):
                self._class_tile(h["host"], h.get("name", ""), h.get("alias", ""), h.get("mac", ""))
        self._class_update()
        return f

    def _class_label(self, button, text, icon, color=None):
        self.c_labels[button] = text
        button.config(image=icon_image(icon, color or C["btn_icon"], 16))
        if button.cget("text"):
            button.config(text=text)

    def _class_fit(self):
        """Якщо кнопки не вміщаються в рядок, частина з них лишається без напису, з підказкою."""
        room = self.c_bar.winfo_width()
        now = (room, *self.c_labels.values())
        if room < 50 or now == self.c_fitted:
            return
        self.c_fitted = now
        order = [self.c_buttons[n] for n in ("power", "net", "files", "open", "lock", "say", "show")]
        for b in order:
            b.config(text=self.c_labels[b])
        for b in order:
            need = sum(w.winfo_reqwidth() + px(6) for w in self.c_bar.winfo_children())
            if need <= room:
                break
            b.config(text="")

    def _class_tile(self, host, name="", alias="", mac=""):
        if host in self.tiles:
            return
        alias = alias or self.settings.get("class_names", {}).get(name, "")
        tile = self.tiles[host] = ScreenTile(self.c_grid, host, name, alias, self._class_update, self._class_full,
                                             self._class_menu, self._class_drag)
        tile.mac = mac
        remote = self.remotes.get(host)
        if remote:
            tile.locked, tile.showing = remote.locked, bool(remote.show)
            tile.limited = bool(remote.net)
            tile.set_state(remote.online, "" if remote.online else "row_connecting")
            if remote.online and host in self.shots:
                self.after_idle(lambda: tile.winfo_exists() and tile.size[0] and tile.set_image(self.shots[host]))

    def _class_start(self):
        """Під'єднується до всіх ПК зі списку й шукає нові."""
        for host in self.tiles:
            self._class_connect(host)
        self._class_layout()
        self._class_find(manual=False)

    def _class_connect(self, host):
        if host in self.remotes:
            return
        try:
            key = self._teacher_key()
        except (OSError, ValueError) as e:
            self._fail(self.c_status, *problem(e))
            return

        def ui(kind, h, **d):
            if kind == "shot" and "data" in d:
                try:
                    image = Image.open(io.BytesIO(d.pop("data")))
                    image.load()
                except Exception:
                    return
                d["image"] = image
            self.q.put(("class", kind, dict(d, host=h)))
        remote = self.remotes[host] = classroom.Remote(host, key, ui)
        remote.start()

    def _class_save(self):
        self.settings["class_hosts"] = [{"host": h, "name": tile.name, "alias": tile.alias, "mac": tile.mac}
                                        for h, tile in self.tiles.items()]
        save_settings(self.settings)

    # ---------- назви й порядок екранів
    def _class_menu(self, host, e):
        tile = self.tiles[host]
        menu = tk.Menu(self, tearoff=False, bg=C["card"], fg=C["text"], activebackground=C["soft"],
                       activeforeground=C["text"], font=(FONT, 10), bd=0)
        menu.add_command(label=t("class_view"), command=lambda: self._class_full(host),
                         state="normal" if tile.online else "disabled")
        menu.add_command(label=t("class_rename"), command=lambda: self._class_rename(host))
        menu.add_separator()
        menu.add_command(label=t("class_remove"), command=lambda: self._class_remove([host]))
        menu.tk_popup(e.x_root, e.y_root)

    def _class_rename(self, host):
        tile = self.tiles.get(host)
        if not tile:
            return
        win, body = self._dialog(t("rename_title"))
        var = tk.StringVar(value=tile.title)
        entry = ttk.Entry(body, textvariable=var, width=36, font=(FONT, 11))
        entry.pack(fill="x")
        ttk.Label(body, text=t("rename_prompt", name=tile.name or host), style="Muted.TLabel", wraplength=px(320),
                  justify="left").pack(anchor="w", pady=(px(8), px(16)))

        def go(*_):
            alias, live = " ".join(var.get().split())[:40], self.tiles.get(host)
            win.destroy()
            if live:
                live.rename("" if alias in (live.name, host) else alias)
                self._class_remember(live)
                self._class_save()
        ttk.Button(body, text=t("save"), style="Accent.TButton", command=go).pack(anchor="e")
        win.bind("<Return>", go)
        win.grab_set()
        entry.focus_set()
        entry.selection_range(0, "end")

    def _class_remember(self, tile):
        """Назва прив'язана до імені ПК у Windows, тож не загубиться, коли зміниться його адреса."""
        if tile.name:
            names = self.settings.setdefault("class_names", {})
            names.pop(tile.name, None)
            if tile.alias:
                names[tile.name] = tile.alias

    def _class_named(self, tile, name):
        """ПК назвався. Інше ім'я за тією самою адресою — це вже інший комп'ютер."""
        if not name or name == tile.name:
            return
        if tile.name or not tile.alias:
            tile.alias = self.settings.get("class_names", {}).get(name, "")
        tile.name = name
        tile.rename(tile.alias)
        self._class_remember(tile)

    def _class_drag(self, host, x, y, done):
        """Екран тягнуть мишею; на іншому екрані вони міняються місцями."""
        def under(tile):
            left, top = tile.winfo_rootx(), tile.winfo_rooty()
            return left <= x < left + tile.winfo_width() and top <= y < top + tile.winfo_height()
        target = next((h for h, tile in self.tiles.items() if h != host and under(tile)), None)
        for h, tile in self.tiles.items():
            tile.set_target(h == target and not done)
        if done:
            if self.drag_win:
                self.drag_win.destroy()
                self.drag_win = None
            if target and host in self.tiles:
                self._class_swap(host, target)
            return
        if not self.drag_win:
            tile, win = self.tiles[host], tk.Toplevel(self)
            win.overrideredirect(True)
            win.attributes("-topmost", True)
            tk.Label(win, text=tile.title, image=tile.photo or "", compound="top", bg=C["accent"], fg=C["card"],
                     font=(FONT, 9, "bold"), padx=px(6), pady=px(4)).pack()
            try:
                win.attributes("-alpha", 0.85)
            except tk.TclError:
                pass
            self.drag_win = win
        self.drag_win.geometry(f"+{x + px(12)}+{y + px(12)}")

    def _class_swap(self, a, b):
        order = list(self.tiles)
        i, j = order.index(a), order.index(b)
        order[i], order[j] = b, a
        self.tiles = {h: self.tiles[h] for h in order}
        self._class_save()
        self._class_layout()

    def _class_refresh(self):
        """Кнопка «Оновити»: рве всі з'єднання, під'єднується наново й шукає ПК у мережі."""
        for host in list(self.tiles):
            old = self.remotes.pop(host, None)
            if old:
                old.close()
            self._class_connect(host)
            remote = self.remotes.get(host)
            if remote and old:
                remote.take_over(old)
            self.tiles[host].set_state(False, "row_connecting")
        self._class_views()
        self._class_find()

    def _lock_look(self):
        look = classroom.clean_look(self.settings.get("lock_look"))
        look["text"] = look["text"] or t("look_default")
        return look

    def _class_find(self, manual=True):
        """Пошук ПК. Поки відкрито «Кабінет», сам повторюється: нові ПК з'являються без натискань."""
        if manual:
            self.settings["class_hidden"] = []
            self.c_status.config(text=t("searching"), foreground=C["muted"])
        if self.finding:
            self.find_next = self.find_next or manual
            return
        self.finding = True
        self.find_count += 1
        sweep = manual or self.find_count % 6 == 1
        near = list(self.tiles)

        def work():
            try:
                found = discover(2.0, classroom.FIND_MSG, classroom.PORT, sweep, near)
            except OSError:
                found = {}
            self.q.put(("class", "found", {"found": found, "manual": manual}))
        threading.Thread(target=work, daemon=True).start()

    def _class_find_again(self):
        self.find_job = None
        if self.current in ("class", "collect") and self._visible():
            self._class_find(manual=False)
        elif self.current in ("class", "collect"):
            self.find_job = self.after(10000, self._class_find_again)

    def _class_found(self, found, manual):
        self.finding = False
        if self.find_next:  # кнопку пошуку натиснули під час автоматичного
            self.find_next = False
            self._class_find()
            return
        hidden = self.settings.get("class_hidden", [])
        new = {h: name for h, name in found.items() if h not in self.tiles and h not in hidden}
        # ПК отримав іншу адресу: прибираємо його стару плитку, якщо вона не на зв'язку
        for host, tile in list(self.tiles.items()):
            if host not in found and not tile.online and tile.name and tile.name in new.values():
                fresh = next(h for h, name in new.items() if name == tile.name)
                order, old = list(self.tiles), self.remotes.get(host)
                self._class_forget(host)
                self._class_tile(fresh, new.pop(fresh), tile.alias, tile.mac)
                order[order.index(host)] = fresh  # місце й назва лишаються
                self.tiles = {h: self.tiles[h] for h in order}
                self._class_connect(fresh)
                if old and fresh in self.remotes:
                    self.remotes[fresh].take_over(old)
                    self.tiles[fresh].locked, self.tiles[fresh].showing = old.locked, bool(old.show)
                    self.tiles[fresh].limited = bool(old.net)
                self._class_save()
                self._class_layout()
        if new:
            self._class_add_hosts(sorted(new.items(), key=lambda x: (x[1].casefold(), x[0])))
        for host in found:  # щойно ввімкнений ПК — не чекати наступної спроби
            remote = self.remotes.get(host)
            if remote and not remote.online:
                remote.retry()
        if manual:
            self.c_status.config(text=t("found_n", n=len(found)) if found else t("not_found_group"),
                                 foreground=C["muted"])
        if self.find_job:
            self.after_cancel(self.find_job)
        self.find_job = self.after(10000, self._class_find_again)

    def _class_add_hosts(self, hosts):
        for host, name in hosts:
            self._class_tile(host, name)
            self._class_connect(host)
        self._class_save()
        self._class_layout()
        self._class_update()
        self._class_views()
        self._collect_sync()

    def _class_add(self):
        text = simpledialog.askstring(t("tip_add_ip"), t("class_add_prompt"), parent=self)
        if not text:
            return
        try:
            hosts = [(h, "") for h in expand_hosts(text)]
            for h, _ in hosts:
                socket.inet_aton(h)
        except (ValueError, OSError):
            hosts = []
        if not hosts:
            messagebox.showwarning(t("app_name"), t("warn_ip"), parent=self)
            return
        self.settings["class_hidden"] = [h for h in self.settings.get("class_hidden", []) if (h, "") not in hosts]
        self._class_add_hosts(hosts)

    def _class_chosen(self):
        return [h for h, tile in self.tiles.items() if tile.selected]

    def _class_all(self):
        tiles = [x for x in self.tiles.values() if x.online] or list(self.tiles.values())
        state = not all(x.selected for x in tiles)
        for x in tiles:
            x.select(state)

    def _class_forget(self, host):
        self.tiles.pop(host).destroy()
        remote = self.remotes.pop(host, None)
        if remote:
            remote.close()
        self.shots.pop(host, None)

    def _class_remove(self, hosts=None):
        hidden = self.settings.setdefault("class_hidden", [])
        for host in hosts or self._class_chosen():
            hidden.append(host)  # автоматичний пошук не поверне його сам
            self._class_forget(host)
        self._show_count()
        self._class_save()
        self._class_layout()
        self._class_update()

    def _class_update(self):
        chosen = self._class_chosen()
        self.c_find.config(text=t("class_refresh" if self.tiles else "class_find"))
        for b in self.c_buttons.values():
            b.state(["!disabled" if chosen else "disabled"])
        self.c_buttons["power"].state(["!disabled" if self.tiles else "disabled"])  # увімкнути можна й без вибору
        unlock = bool(chosen) and all(self.tiles[h].locked for h in chosen)
        self._class_label(self.c_buttons["lock"], t("class_unlock" if unlock else "class_lock"),
                          "unlock" if unlock else "lock")
        if self.presenter:
            self.c_buttons["show"].state(["!disabled"])
            self._class_label(self.c_buttons["show"], t("class_show_stop"), "screen", C["accent"])
        else:
            self._class_label(self.c_buttons["show"], t("class_show"), "screen")
        self._class_fit()
        one = self.tiles[chosen[0]] if len(chosen) == 1 else None
        if one and one.reason and one.reason not in ("row_connecting", "upd_loading", "upd_same", "row_off"):
            self._fail(self.c_status, f"{one.title}: {one.say(one.reason)}", one.details)  # вибрали ПК — видно, що з ним
            return
        self.c_status.config(text=t("class_selected", n=len(chosen)) if chosen else t("class_hint") if self.tiles else "",
                             foreground=C["muted"])

    def _class_layout(self):
        """Підбирає розмір плиток так, щоб усі екрани вмістилися без прокручування."""
        if self.tiles:
            self.c_empty.place_forget()
            self.c_bar.pack(fill="x", pady=(0, px(12)), before=self.c_area)
        else:
            self.c_bar.pack_forget()
            self.c_empty.place(relx=0.5, rely=0.48, anchor="center")
            return
        w, h = self.c_canvas.winfo_width(), self.c_canvas.winfo_height()
        if w < 50 or self.current != "class":
            return
        gap, n, foot, smallest = px(8), len(self.tiles), px(30), px(110)

        def height(tile):
            return int((tile - px(12)) * 9 / 16) + foot
        best, cols = 0, 1
        for c in range(1, n + 1):
            tile = min((w - gap * (c - 1)) // c, px(460))
            rows = -(-n // c)
            if rows * height(tile) + gap * (rows - 1) > h:
                tile = int(((h - gap * (rows - 1)) / rows - foot) * 16 / 9) + px(12)
            if tile > best:
                best, cols = tile, c
        scroll = best < smallest
        if scroll:
            cols = max(1, (w + gap) // (smallest + gap))
            best = (w - gap * (cols - 1)) // cols
        for i, tile in enumerate(self.tiles.values()):
            tile.resize(best)
            tile.config(width=best, height=height(best))
            tile.grid(row=i // cols, column=i % cols, padx=(0, gap if i % cols < cols - 1 else 0), pady=(0, gap))
            tile.grid_propagate(False)
        rows = -(-n // cols)
        self.c_canvas.config(scrollregion=(0, 0, w, rows * (height(best) + gap)))
        if scroll and not self.c_sb.winfo_ismapped():
            self.c_sb.pack(side="right", fill="y", before=self.c_canvas)
        elif not scroll and self.c_sb.winfo_ismapped():
            self.c_sb.pack_forget()
        self.tile_width = best
        self._class_views()

    def _class_views(self):
        """Каже кожному з'єднанню, який знімок потрібен: нічого, мініатюра чи великий екран."""
        full = self.full_view["host"] if self.full_view else None
        for host, remote in self.remotes.items():
            if host == full:
                remote.set_view((1920, 0.3))
            elif self.current == "class" and self._visible() and host in self.tiles:
                remote.set_view((max(160, getattr(self, "tile_width", 320)), 2.0))
            else:
                remote.set_view(None)

    def _class_do(self, cmd, **args):
        for host in self._class_chosen():
            remote = self.remotes.get(host)
            if remote and remote.online:
                remote.do(cmd, **args)

    def _class_lock(self):
        chosen = [h for h in self._class_chosen() if self.tiles[h].online]
        on = not all(self.tiles[h].locked for h in chosen)
        for h in chosen:
            self.tiles[h].locked = on
            self.tiles[h]._draw()
        self._class_do("lock", on=on, **({"look": self._lock_look()} if on else {}))
        self._class_update()

    # ---------- інтернет на учнівських ПК
    def _class_net(self):
        online = self._class_online()
        self._class_popup("net", [
            (t("net_limit"), self._net_dialog, online),
            (t("net_back"), self._net_back, any(self.tiles[h].limited for h in online))])

    def _net_dialog(self):
        hosts = self._class_online()
        if not hosts:
            return
        old = self.settings.get("net") or {}
        win, body = self._dialog(t("net_title", n=len(hosts)))
        mode = tk.StringVar(value=old.get("mode", "sites"))
        for value in ("sites", "off"):
            ttk.Radiobutton(body, text=t("net_" + value), value=value, variable=mode, style="Card.TRadiobutton",
                            command=lambda: show()).pack(anchor="w", pady=(0, px(6)))
        part = tk.Frame(body, bg=C["card"])
        ttk.Label(part, text=t("net_list"), style="Bold.TLabel").pack(anchor="w", pady=(px(10), px(6)))
        box = tk.Text(part, width=46, height=4, wrap="none", relief="flat", highlightthickness=1,
                      highlightbackground=C["border"], highlightcolor=C["accent"], bg=C["field"], fg=C["text"],
                      insertbackground=C["text"], font=(FONT, 11), padx=px(8), pady=px(6))
        box.insert("1.0", "\n".join(old.get("sites", [])))
        box.pack(fill="x")
        row = tk.Frame(part, bg=C["card"])
        row.pack(fill="x", pady=(px(8), 0))

        def add(site):
            lines = [x.strip() for x in box.get("1.0", "end").splitlines() if x.strip()]
            if site not in lines:
                box.delete("1.0", "end")
                box.insert("1.0", "\n".join(lines + [site]))
        for name, site in (("naurok", "naurok.com.ua"), ("vseosvita", "vseosvita.ua"),
                           ("forms", "docs.google.com"), ("kahoot", "kahoot.it")):
            ttk.Button(row, text=t("net_" + name), command=lambda site=site: add(site)).pack(side="left", padx=(0, px(6)))
        time_box = tk.Frame(body, bg=C["card"])
        time_box.pack(fill="x")
        ttk.Label(time_box, text=t("net_time"), style="Bold.TLabel").pack(anchor="w", pady=(px(16), px(6)))
        row = tk.Frame(time_box, bg=C["card"])
        row.pack(fill="x")
        minutes = tk.StringVar(value=str(old.get("minutes", 40)))
        ttk.Entry(row, textvariable=minutes, width=6, justify="center").pack(side="left", padx=(0, px(10)))
        for n in (10, 20, 30, 40, 90):
            ttk.Button(row, text=str(n), width=3, command=lambda n=n: minutes.set(str(n))).pack(side="left", padx=(0, px(6)))

        def show():
            if mode.get() == "sites":
                part.pack(fill="x", before=time_box)
            else:
                part.pack_forget()

        def go():
            sites = []
            if mode.get() == "sites":
                for line in re.split(r"[\s,;]+", box.get("1.0", "end").strip()):
                    site = internet.clean_site(line) if line else None
                    if line and not site:
                        messagebox.showwarning(t("app_name"), t("warn_site", site=line[:60]), parent=win)
                        return
                    if site and site not in sites:
                        sites.append(site)
                if not sites:
                    messagebox.showwarning(t("app_name"), t("warn_sites"), parent=win)
                    return
            text = minutes.get().strip()
            if not (text.isdigit() and 1 <= int(text) <= internet.MAX_SECONDS // 60):
                messagebox.showwarning(t("app_name"), t("warn_net_minutes"), parent=win)
                return
            self.settings["net"] = {"mode": mode.get(), "sites": sites or old.get("sites", []), "minutes": int(text)}
            save_settings(self.settings)
            win.destroy()
            self._net_start(hosts, mode.get(), sites, int(text) * 60)
        ttk.Button(body, text=t("net_go"), style="Accent.TButton", command=go).pack(anchor="e", pady=(px(18), 0))
        show()
        win.go = go
        win.grab_set()
        win.focus_set()
        return win

    def _net_start(self, hosts, mode, sites, seconds):
        live = [h for h in hosts if h in self.remotes and h in self.tiles and self.remotes[h].online]
        for host in live:
            self.remotes[host].do("net", mode=mode, sites=sites, seconds=seconds)
        self._net_tick()
        until = time.strftime("%H:%M", time.localtime(time.time() + seconds))
        self.c_status.config(text=t("net_done", time=until, n=len(live)), foreground=C["muted"])

    def _net_back(self):
        live = [h for h in self._class_online() if self.tiles[h].limited]
        for host in live:
            self.remotes[host].do("net", mode="on")
        self._net_tick()
        self.c_status.config(text=t("net_restored", n=len(live)), foreground=C["muted"])

    def _net_tick(self):
        """Позначає на екранах ПК з обмеженим інтернетом і знімає позначку, коли час вийшов."""
        if self.net_job:
            self.after_cancel(self.net_job)
            self.net_job = None
        left = []
        for host, remote in self.remotes.items():
            if remote.net and remote.net_end <= time.monotonic():
                remote.net = None
            if remote.net:
                left.append(remote.net_end - time.monotonic())
            tile = self.tiles.get(host)
            if tile and tile.limited != bool(remote.net):
                tile.limited = bool(remote.net)
                tile._draw()
        if left:
            self.net_job = self.after(int(min(left) * 1000) + 300, self._net_tick)

    def _class_popup(self, button, items):
        """Меню під кнопкою. items: (текст, дія, чи доступна) або None — лінія."""
        menu = tk.Menu(self, tearoff=False, bg=C["card"], fg=C["text"], activebackground=C["soft"],
                       activeforeground=C["text"], font=(FONT, 10), bd=0)
        for item in items:
            if item:
                menu.add_command(label=item[0], command=item[1], state="normal" if item[2] else "disabled")
            else:
                menu.add_separator()
        b = self.c_buttons[button]
        menu.tk_popup(b.winfo_rootx(), b.winfo_rooty() + b.winfo_height())

    def _class_files(self):
        self._class_popup("files", [(t("files_send"), self._class_send, True),
                                    (t("files_collect"), self._class_collect, self._class_online()),
                                    (t("clean_btn"), lambda: (self._go("collect"), self._clean_dialog()), bool(load_history()))])

    def _class_collect(self):
        """Відкриває «Зібрати роботи» з уже позначеними ПК."""
        chosen = self._class_chosen()
        self._go("collect")
        for h, row in self.w_hosts.rows.items():
            row["var"].set(h in chosen)

    # ---------- екран «Зібрати роботи»
    def _collect_screen(self):
        """Забирає роботи учнів: для кожного ПК своя папка."""
        f = tk.Frame(self.container, bg=C["bg"])
        self.w_hosts = None
        if classroom is None:
            return f
        self._head(f, t("nav_collect"))
        old = self.settings.get("collect") or {}
        outer, body = self._card(f)
        outer.pack(fill="x")
        ttk.Label(body, text=t("collect_from"), style="H.TLabel").pack(anchor="w", pady=(0, px(8)))
        row = tk.Frame(body, bg=C["card"])
        row.pack(fill="x")
        place_var = tk.StringVar(value=old.get("key", "Desktop"))
        path_var = tk.StringVar(value=old.get("path") or t("default_lesson_path"))
        for text, value in ((t("std_Desktop"), "Desktop"), (t("std_Documents"), "Documents"),
                            (t("other_folder"), "path")):
            ttk.Radiobutton(row, text=text, value=value, variable=place_var,
                            style="Card.TRadiobutton").pack(side="left", padx=(0, px(14)))
        entry = ttk.Entry(row, textvariable=path_var, width=12, font=(FONT, 10))
        entry.pack(side="left", fill="x", expand=True)
        entry.bind("<FocusIn>", lambda e: place_var.set("path"))
        today_var = tk.BooleanVar(value=old.get("today", True))
        ttk.Checkbutton(body, text=t("collect_today"), variable=today_var,
                        style="Card.TCheckbutton").pack(anchor="w", pady=(px(10), 0))
        erase_var = self.w_erase = tk.BooleanVar(value=False)  # видалення щоразу вмикають наново
        row = tk.Frame(body, bg=C["card"])
        row.pack(fill="x", pady=(px(10), 0))
        ttk.Label(row, text=t("collect_after") + ":", style="Card.TLabel").pack(side="left", padx=(0, px(12)))
        for value in (False, True):
            ttk.Radiobutton(row, text=t("collect_erase" if value else "collect_keep"), value=value, variable=erase_var,
                            style="Card.TRadiobutton").pack(side="left", padx=(0, px(14)))

        outer, body = self._card(f)
        outer.pack(fill="x", pady=(px(12), 0))
        ttk.Label(body, text=t("collect_to"), style="H.TLabel").pack(anchor="w", pady=(0, px(4)))
        dest_row = tk.Frame(body, bg=C["card"])
        dest_row.pack(fill="x")
        dest_var = tk.StringVar(value=old.get("dest") or str(known_folder("Documents") / t("collect_dir")))

        def pick():
            path = filedialog.askdirectory(title=t("collect_to"), parent=self)
            if path:
                dest_var.set(os.path.normpath(path))
        IconButton(dest_row, "folder", pick, tip=t("tip_change_folder")).pack(side="right", padx=(px(10), 0))
        ttk.Label(dest_row, textvariable=dest_var, style="Card.TLabel").pack(side="left", fill="x", expand=True)

        bottom = tk.Frame(f, bg=C["bg"])
        bottom.pack(side="bottom", fill="x", pady=(px(10), 0))
        outer, body = self._card(f)
        outer.pack(fill="both", expand=True, pady=(px(12), 0))
        head = tk.Frame(body, bg=C["card"])
        head.pack(fill="x")
        ttk.Label(head, text=t("computers"), style="H.TLabel").pack(side="left")
        IconButton(head, "check_all", lambda: self.w_hosts.toggle_all(), tip=t("tip_select_all")).pack(side="right")
        self.w_hosts = HostList(body, height=100)
        self.w_hosts.pack(fill="both", expand=True, pady=(px(8), 0))

        def go():
            hosts = [h for h in self.w_hosts.checked() if h in self.tiles and self.tiles[h].online and h in self.remotes]
            if self.collecting:
                return
            if not hosts:
                messagebox.showwarning(t("app_name"), t("warn_pick_pcs"), parent=self)
                return
            place, path = {"kind": "std", "key": place_var.get()}, path_var.get().strip()
            if place_var.get() == "path":
                if not re.match(r"^([A-Za-z]:[\\/]|%\w+%)", path):
                    messagebox.showwarning(t("app_name"), t("warn_path"), parent=self)
                    return
                place = {"kind": "path", "path": path}
            if erase_var.get():
                where = path if place_var.get() == "path" else t("std_" + place_var.get())
                text = t("ask_erase", place=where, n=len(hosts))
                if not today_var.get():
                    text += "\n\n" + t("ask_erase_all")
                if not messagebox.askyesno(t("app_name"), text, icon="warning", default="no", parent=self):
                    return
            self.settings["collect"] = {"key": place_var.get(), "path": path, "today": today_var.get(),
                                        "dest": dest_var.get()}
            save_settings(self.settings)
            self._collect_start(hosts, place, today_var.get(), dest_var.get(), erase_var.get())
            erase_var.set(False)
        self.w_btn = ttk.Button(bottom, text=t("collect_go"), style="Accent.TButton", command=go)
        self.w_btn.pack(side="right")
        self.w_btn.state(["disabled" if self.collecting else "!disabled"])
        self.w_clean = ttk.Button(bottom, text=t("clean_btn"), command=self._clean_dialog)
        self._clean_button()
        self.w_status = ttk.Label(bottom, text="", style="Status.TLabel", wraplength=px(340), justify="left")
        self.w_status.pack(side="left", fill="x", expand=True)
        return f

    def _clean_button(self):
        """Кнопка є лише тоді, коли на ПК учнів лишилися зібрані роботи."""
        if load_history():
            self.w_clean.pack(side="right", padx=(0, px(8)), after=self.w_btn)
        else:
            self.w_clean.pack_forget()
        self.w_clean.state(["disabled" if self.collecting else "!disabled"])

    def _clean_dialog(self):
        items = load_history()[::-1]
        if self.collecting or not items:
            return None
        win, body = self._dialog(t("clean_title"))
        ttk.Label(body, text=t("clean_text"), style="Card.TLabel", wraplength=px(520), justify="left").pack(anchor="w")
        row = tk.Frame(body, bg=C["card"])
        row.pack(fill="both", pady=(px(12), px(16)))
        box = tk.Listbox(row, height=min(8, max(3, len(items))), width=64, activestyle="none", relief="flat",
                         highlightthickness=1, highlightbackground=C["border"], bg=C["card"], fg=C["text"],
                         selectbackground=C["soft"], selectforeground=C["text"], font=(FONT, 10), exportselection=False)
        box.pack(side="left", fill="both", expand=True)
        if len(items) > 8:
            bar = ttk.Scrollbar(row, orient="vertical", command=box.yview)
            bar.pack(side="right", fill="y")
            box.config(yscrollcommand=bar.set)
        for x in items:
            place = x["place"]
            where = place.get("path") or t("std_" + str(place.get("key")))
            box.insert("end", t("clean_row", time=x["time"], place=where, n=sum(len(pc["files"]) for pc in x["pcs"]),
                                pcs=len(x["pcs"])))
        box.selection_set(0)

        def go(*_):
            item = items[box.curselection()[0]] if box.curselection() else None
            if not item or (not Path(item["folder"]).is_dir() and not messagebox.askyesno(
                    t("app_name"), t("clean_no_copy", path=item["folder"]), icon="warning", default="no", parent=win)):
                return
            win.destroy()
            self._clean_start(item)
        ttk.Button(body, text=t("clean_go"), style="Accent.TButton", command=go).pack(anchor="e")
        win.go = go
        win.grab_set()
        box.focus_set()
        return win

    def _clean_start(self, item):
        try:
            key = self._teacher_key()
        except (OSError, ValueError) as e:
            self._fail(self.w_status, *problem(e))
            return
        # адреса ПК могла змінитися, тому шукаємо його за ім'ям у Windows
        names = {tile.name: h for h, tile in self.tiles.items() if tile.name and tile.online}
        jobs, away = [], []
        for pc in item["pcs"]:
            tile = self.tiles.get(pc["host"])
            host = names.get(pc["name"]) if pc["name"] else pc["host"] if tile and tile.online else None
            if host:
                jobs.append((pc, host))
            else:
                away.append(pc["title"])
        self.collecting = True
        self.w_btn.state(["disabled"])
        self.w_clean.state(["disabled"])
        self.collect_cancel = threading.Event()
        results, guard = [], threading.Lock()

        def one(job):
            pc, host = job
            try:
                done, left = erase_works(host, key, item["place"], pc["files"], self.collect_cancel)
                result = (pc, done, left, "", "")
            except Exception as e:
                text, more = problem(e)
                result = (pc, 0, pc["files"], text, more)
            with guard:
                results.append(result)
                self.q.put(("class", "cleaning", {"ok": len(results), "n": len(jobs)}))

        def work():
            with ThreadPoolExecutor(8) as pool:
                list(pool.map(one, jobs))
            self.q.put(("class", "cleaned", {"item": item, "results": results, "away": away}))
        self._collect_say(t("clean_now", ok=0, n=len(jobs)), C["muted"])
        threading.Thread(target=work, daemon=True).start()

    def _cleaned(self, d):
        self.collecting = False
        self.w_btn.state(["!disabled"])
        item, history = d["item"], load_history()
        left = {(pc["host"], pc["name"]): files for pc, _n, files, _e, _m in d["results"]}
        for x in history:
            if x["id"] == item["id"]:
                for pc in x["pcs"]:
                    pc["files"] = left.get((pc["host"], pc["name"]), pc["files"])
                x["pcs"] = [pc for pc in x["pcs"] if pc["files"]]
        save_history(history)
        self._clean_button()
        stuck = sum(len(files) for _pc, _n, files, error, _m in d["results"] if not error)
        parts = [t("clean_done", n=sum(r[1] for r in d["results"]))]
        parts += [t("clean_left", n=stuck)] if stuck else []
        parts += [f"{pc['title']}: {error}" for pc, _n, _f, error, _m in d["results"] if error]
        parts += [t("clean_off", names=", ".join(d["away"]))] if d["away"] else []
        if len(parts) > 1:
            more = "\n".join(f"{r[0]['title']}: {r[4]}" for r in d["results"] if r[4])
            for label in (self.c_status, self.w_status):
                self._fail(label, " ".join(parts), more)
        else:
            self._collect_say(parts[0], C["ok"])

    def _collect_sync(self):
        """Список ПК для збору робіт — ті самі, що в «Кабінеті»."""
        if not self.w_hosts:
            return
        for host in [h for h in self.w_hosts.rows if h not in self.tiles]:
            self.w_hosts.remove(host)
        for host, tile in self.tiles.items():
            self.w_hosts.add(host, tile.title)
            self.w_hosts.set_status(host, tile.say("row_online" if tile.online else tile.note or "row_offline"),
                                    C["ok"] if tile.online else C["muted"])

    def _collect_say(self, text, color):
        self.c_status.config(text=text, foreground=color)
        self.w_status.config(text=text, foreground=color)

    def _collect_start(self, hosts, place, today, dest, erase=False):
        try:
            key = self._teacher_key()
            base = unique_path(Path(dest) / time.strftime("%Y-%m-%d %H-%M"))
            base.mkdir(parents=True)
        except (OSError, ValueError) as e:
            text, more = problem(e)
            for label in (self.c_status, self.w_status):
                self._fail(label, text, more)
            return
        self.collecting = True
        self.w_btn.state(["disabled"])
        self.w_clean.state(["disabled"])
        self.collect_cancel = threading.Event()
        names, taken = {}, set()
        logs = {h: [] for h in hosts}
        known = {h: self.tiles[h].name for h in hosts}
        for h in hosts:  # однакові назви не змішують роботи двох ПК
            name = clean_name(self.tiles[h].title)
            names[h] = name if name.casefold() not in taken else f"{name} ({h})"
            taken.add(name.casefold())
        got, results, guard, last, notes = [0], {}, threading.Lock(), [0.0], []

        def tell(size=0):
            with guard:
                got[0] += size
                if size and time.monotonic() - last[0] < 0.2:
                    return
                last[0] = time.monotonic()
                self.q.put(("class", "collect", {"ok": len(results), "n": len(hosts), "size": got[0]}))

        def one(host):
            try:
                result = collect_works(host, key, place, today, base / names[host], tell, self.collect_cancel,
                                       erase=erase, log=logs[host])
            except classroom.ControlError as e:
                result = str(e)
            except Exception as e:
                result = errors.key(e)
                notes.append(f"{names[host]}: {errors.details(e)}")
            results[host] = result
            tell()

        def work():
            tell()
            with ThreadPoolExecutor(4) as pool:
                list(pool.map(one, hosts))
            if not any(base.iterdir()):
                base.rmdir()
            pcs = [{"host": h, "name": known[h], "title": names[h], "files": logs[h]} for h in hosts if logs[h]]
            if pcs:  # після перевірки ці файли можна прибрати з ПК учнів
                save_history(load_history() + [{"id": secrets.token_hex(8), "time": time.strftime("%d.%m.%Y %H:%M"),
                                                "place": place, "folder": str(base), "pcs": pcs}])
            self.q.put(("class", "collected", {"results": results, "names": names, "folder": str(base),
                                                   "erase": erase, "details": "\n".join(notes)}))
        threading.Thread(target=work, daemon=True).start()

    def _collected(self, d):
        self.collecting = False
        self.w_btn.state(["!disabled"])
        self._clean_button()
        good = {h: r for h, r in d["results"].items() if isinstance(r, tuple)}
        saved, bad = sum(r[0] for r in good.values()), sum(r[1] for r in good.values())
        empty = [d["names"][h] for h, r in good.items() if r[:2] == (0, 0)]
        failed = [f"{d['names'][h]}: {t(r)}" for h, r in d["results"].items() if h not in good]
        parts = [t("collect_done", files=saved, n=sum(r[0] > 0 for r in good.values()))]
        parts += [t("collect_empty", names=", ".join(empty))] if empty else []
        parts += [t("collect_bad", n=bad)] if bad else []
        kept = sum(r[2] for r in good.values())
        if d.get("erase") and saved > kept:
            parts.append(t("collect_erased"))
        parts += [t("collect_kept", n=kept)] if kept else []
        parts += failed
        if bad or failed or kept:
            for label in (self.c_status, self.w_status):
                self._fail(label, " ".join(parts), d.get("details", ""))
        else:
            self._collect_say(" ".join(parts), C["ok"])
        if saved:
            open_folder(d["folder"])

    def _class_send(self):
        """Відкриває «Розіслати групі» з уже позначеними ПК."""
        chosen = self._class_chosen()
        for h in chosen:
            self.hosts.add(h, self.tiles[h].title)
        for h, row in self.hosts.rows.items():
            row["var"].set(h in chosen)
        self._go("group")

    def _class_power(self):
        online, off = self._class_online(), self._class_asleep()
        self._class_popup("power", [
            (t("class_wake", n=len(off)), self._class_wake, off),
            (t("class_restart"), lambda: self._class_power_do("restart"), online),
            (t("class_shutdown"), lambda: self._class_power_do("shutdown"), online), None,
            (t("class_close"), self._class_close_apps, online),
            (t("class_update"), self._class_update_app, online)])

    def _class_asleep(self):
        """Кого вмикати: вибрані ПК, яких немає на зв'язку, а якщо таких не вибрано — усі такі."""
        off = [h for h, tile in self.tiles.items() if not tile.online]
        return [h for h in off if self.tiles[h].selected] or off

    def _class_wake(self):
        off = self._class_asleep()
        macs = [self.tiles[h].mac for h in off if self.tiles[h].mac]
        unknown = [self.tiles[h].title for h in off if not self.tiles[h].mac]
        if macs:
            threading.Thread(target=classroom.send_wake, args=(macs, local_ips(), off), daemon=True).start()
            # ноутбук у Wi-Fi: той самий сигнал надсилають і ввімкнені ПК кабінету
            for remote in [r for h, r in self.remotes.items() if r.online and h in self.tiles][:2]:
                remote.do("wake", macs=macs)
        text = " ".join(([t("wake_sent", n=len(macs))] if macs else []) +
                        ([t("wake_unknown", names=", ".join(unknown))] if unknown else []))
        self.c_status.config(text=text, foreground=C["err"] if unknown else C["muted"])

    def _class_close_apps(self):
        n = len(self._class_online())
        if n and messagebox.askyesno(t("app_name"), t("ask_close_apps", n=n), parent=self):
            self._class_do("close")
            self.c_status.config(text=t("close_sent", n=n), foreground=C["muted"])

    def _class_power_do(self, action):
        n = len([h for h in self._class_chosen() if self.tiles[h].online])
        if n and messagebox.askyesno(t("app_name"), t("ask_" + action, n=n), icon="warning", parent=self):
            self._class_do("power", action=action)

    def _class_update_app(self):
        """Учнівські ПК самі завантажують останню версію з GitHub і тихо встановлюють її."""
        self._class_do("update")
        self.c_status.config(text=t("update_sent"), foreground=C["muted"])

    def _class_open(self):
        chosen = [h for h in self._class_chosen() if self.tiles[h].online]
        if not chosen:
            return
        win = tk.Toplevel(self)
        win.title(t("open_title", n=len(chosen)))
        win.configure(bg=C["card"])
        win.resizable(False, False)
        win.transient(self)
        body = tk.Frame(win, bg=C["card"])
        body.pack(padx=px(22), pady=px(18))
        ttk.Label(body, text=t("open_prompt"), style="Bold.TLabel").pack(anchor="w", pady=(0, px(6)))
        var = tk.StringVar()
        entry = ttk.Entry(body, textvariable=var, width=52)
        entry.pack(fill="x")
        box = tk.Listbox(body, height=11, activestyle="none", relief="flat", highlightthickness=1,
                         highlightbackground=C["border"], bg=C["card"], fg=C["text"], selectbackground=C["soft"],
                         selectforeground=C["text"], font=(FONT, 10), exportselection=False)
        box.pack(fill="x", pady=(px(10), px(14)))
        dlg = self.open_dlg = {"win": win, "apps": [], "host": chosen[0]}

        def fill(*_):
            text = var.get().strip().casefold()
            box.delete(0, "end")
            for name in dlg["apps"]:
                if text in name.casefold():
                    box.insert("end", name)
        dlg["fill"] = fill
        var.trace_add("write", fill)

        def go(*_):
            text = var.get().strip()
            if box.curselection():
                text = box.get(box.curselection()[0])
            if not text:
                return
            kind, value = open_kind(text, dlg["apps"])
            self._class_do("open", kind=kind, value=value)
            win.destroy()
        entry.bind("<Return>", go)
        box.bind("<Double-Button-1>", go)
        ttk.Button(body, text=t("class_open"), style="Accent.TButton", command=go).pack(anchor="e")
        win.bind("<Escape>", lambda e: win.destroy())
        set_titlebar(win, self._dark())
        win.geometry(f"+{self.winfo_rootx() + px(120)}+{self.winfo_rooty() + px(90)}")
        entry.focus_set()
        win.grab_set()
        self.remotes[chosen[0]].do("apps")

    # ---------- учитель: показ свого екрана
    def _dialog(self, title):
        win = tk.Toplevel(self)
        win.title(title)
        win.configure(bg=C["card"])
        win.resizable(False, False)
        win.transient(self)
        body = tk.Frame(win, bg=C["card"])
        body.pack(padx=px(22), pady=px(18), fill="both")
        win.bind("<Escape>", lambda e: win.destroy())
        set_titlebar(win, self._dark())
        win.geometry(f"+{self.winfo_rootx() + px(120)}+{self.winfo_rooty() + px(90)}")
        return win, body

    def _class_online(self):
        return [h for h in self._class_chosen() if self.tiles[h].online and h in self.remotes]

    def _class_show(self):
        if self.presenter:
            return self._show_stop()
        hosts = self._class_online()
        if not hosts:
            return
        mode = self.settings.get("show_mode")
        if mode in ("full", "window"):
            return self._show_start(hosts, mode)
        win, body = self._dialog(t("show_title", n=len(hosts)))
        var = tk.StringVar(value=self.settings.get("show_last", "full"))
        never = tk.BooleanVar(value=False)
        for value in ("full", "window"):
            ttk.Radiobutton(body, text=t(f"show_{value}_hint"), value=value, variable=var,
                            style="Card.TRadiobutton").pack(anchor="w", pady=(0, px(8)))
        ttk.Checkbutton(body, text=t("show_never_ask"), variable=never,
                        style="Card.TCheckbutton").pack(anchor="w", pady=(px(8), px(16)))

        def go(*_):
            self.settings["show_last"] = var.get()
            if never.get():
                self.settings["show_mode"] = var.get()
            save_settings(self.settings)
            win.destroy()
            self._show_start(hosts, var.get())
        ttk.Button(body, text=t("show_start"), style="Accent.TButton", command=go).pack(anchor="e")
        win.bind("<Return>", go)
        win.grab_set()
        win.focus_set()

    def _show_start(self, hosts, mode):
        self.presenter = classroom.Presenter()
        self.show_bar = self._show_window_bar()
        self.iconify()  # учні бачать робочий стіл учителя, а не екрани одне одного
        for host in hosts:
            if host in self.remotes and host in self.tiles:
                self.remotes[host].set_show((self.presenter, mode == "full"))
                self.tiles[host].showing = True
                self.tiles[host]._draw()
        self._class_update()
        self._show_count()
        if self.presenter:
            self.after(400, self.presenter.start)  # вікно програми встигає згорнутися

    def _show_window_bar(self):
        """Маленька панель «Учні бачать ваш екран» з кнопкою «Зупинити». На екранах учнів її немає."""
        win = tk.Toplevel(self)
        win.overrideredirect(True)
        win.attributes("-topmost", True)
        win.configure(bg="#1b1b1b")
        win.label = tk.Label(win, bg="#1b1b1b", fg="#ffffff", font=(FONT, 10), padx=px(14), pady=px(9))
        win.label.pack(side="left")
        stop = tk.Label(win, text=t("show_stop"), bg="#c42b1c", fg="#ffffff", font=(FONT, 10, "bold"),
                        padx=px(16), pady=px(8), cursor="hand2")
        stop.pack(side="left")
        stop.bind("<Button-1>", lambda e: self._show_stop())
        make_draggable(win, win.label)
        hide_from_capture(win)
        return win

    def _show_count(self):
        """Оновлює кількість глядачів; якщо їх не лишилося, показ завершується."""
        if not self.presenter:
            return
        n = sum(1 for tile in self.tiles.values() if tile.showing)
        if not n:
            return self._show_stop()
        self.show_bar.label.config(text="●  " + t("show_on", n=n))
        corner(self.show_bar)

    def _show_stop(self):
        if not self.presenter:
            return
        self.presenter.close()
        self.presenter = None
        for remote in self.remotes.values():
            remote.set_show(None)
        for tile in self.tiles.values():
            if tile.showing:
                tile.showing = False
                tile._draw()
        self.show_bar.destroy()
        self.show_bar = None
        if not self.quitting:
            self.deiconify()
            self.lift()
        self._class_update()

    # ---------- учитель: повідомлення й таймер
    def _class_say(self):
        hosts = self._class_online()
        if not hosts:
            return
        win, body = self._dialog(t("say_title", n=len(hosts)))
        ttk.Label(body, text=t("say_text"), style="Bold.TLabel").pack(anchor="w", pady=(0, px(6)))
        box = tk.Text(body, width=46, height=3, wrap="word", relief="flat", highlightthickness=1,
                      highlightbackground=C["border"], highlightcolor=C["accent"], bg=C["field"], fg=C["text"],
                      insertbackground=C["text"], font=(FONT, 11), padx=px(8), pady=px(6))
        box.pack(fill="x")
        ttk.Label(body, text=t("say_timer"), style="Bold.TLabel").pack(anchor="w", pady=(px(16), px(6)))
        row = tk.Frame(body, bg=C["card"])
        row.pack(fill="x")
        var = tk.StringVar()
        ttk.Entry(row, textvariable=var, width=6, justify="center").pack(side="left", padx=(0, px(10)))
        for n in (5, 10, 15, 20, 40):
            ttk.Button(row, text=str(n), width=3, command=lambda n=n: var.set(str(n))).pack(side="left", padx=(0, px(6)))

        def go(*_):
            text, raw, seconds = classroom.clean_message(box.get("1.0", "end")), var.get().strip(), 0
            if raw:
                try:
                    seconds = round(float(raw.replace(",", ".")) * 60)
                except (ValueError, OverflowError):
                    pass
                if not 30 <= seconds <= classroom.MAX_TIMER:
                    messagebox.showwarning(t("app_name"), t("warn_minutes"), parent=win)
                    return "break"
            if not text and not seconds:
                messagebox.showwarning(t("app_name"), t("warn_say"), parent=win)
                return "break"
            win.destroy()
            live = [h for h in hosts if h in self.remotes]
            for host in live:
                if text:
                    self.remotes[host].do("say", text=text)
                if seconds:
                    self.remotes[host].do("timer", seconds=seconds)
            if seconds:
                self.timer_end = time.monotonic() + seconds
                self.timer_hosts = list(set(self.timer_hosts) | set(live)) if self.timer_job else live
                self._timer_tick()
            self.c_status.config(text=t("say_sent", n=len(live)), foreground=C["muted"])
            return "break"
        ttk.Button(body, text=t("btn_send"), style="Accent.TButton", command=go).pack(anchor="e", pady=(px(18), 0))
        win.bind("<Control-Return>", go)
        win.grab_set()
        box.focus_set()

    def _timer_tick(self):
        if self.timer_job:
            self.after_cancel(self.timer_job)
            self.timer_job = None
        left = self.timer_end - time.monotonic()
        if left <= 0:
            self.c_timer.pack_forget()
            return
        self.c_timer_lbl.config(text=t("timer_left", time=clock_text(left)))
        if not self.c_timer.winfo_manager():
            self.c_timer.pack(side="right")
        self.timer_job = self.after(250, self._timer_tick)

    def _timer_stop(self):
        for host in self.timer_hosts:
            remote = self.remotes.get(host)
            if remote:
                remote.timer_end = 0.0
                if remote.online:
                    remote.do("timer", seconds=0)
        self.timer_end, self.timer_hosts = 0.0, []
        self._timer_tick()

    def _class_full(self, host):
        if not self.tiles[host].online:
            return
        if self.full_view:
            self.full_view["win"].destroy()
        win = tk.Toplevel(self)
        win.title(f"{self.tiles[host].title} — {t('app_name')}")
        win.configure(bg="#000000")
        win.geometry(f"{self.winfo_screenwidth() * 4 // 5}x{self.winfo_screenheight() * 4 // 5}+{px(40)}+{px(30)}")
        cv = tk.Canvas(win, bg="#000000", highlightthickness=0)
        cv.pack(fill="both", expand=True)
        view = self.full_view = {"win": win, "cv": cv, "host": host, "image": self.shots.get(host), "photo": None}

        def close(e):
            if e.widget is win and self.full_view is view:
                self.full_view = None
                self._class_views()
        win.bind("<Destroy>", close)
        win.bind("<Escape>", lambda e: win.destroy())
        cv.bind("<Configure>", lambda e: self._class_full_draw())
        try:
            win.state("zoomed")
        except tk.TclError:
            pass
        self._class_views()

    def _class_full_draw(self):
        view = self.full_view
        if not view or not view["image"]:
            return
        cv = view["cv"]
        w, h = cv.winfo_width(), cv.winfo_height()
        if w > 10 and h > 10:
            view["photo"] = fit_photo(view["image"], w, h)
            cv.delete("all")
            cv.create_image(w / 2, h / 2, image=view["photo"])

    def _class_event(self, kind, d):
        if kind == "found":
            return self._class_found(d["found"], d["manual"])
        if kind == "collect":
            if self.collecting:
                self._collect_say(t("collect_now", ok=d["ok"], n=d["n"], size=human_size(d["size"])), C["muted"])
            return
        if kind == "collected":
            return self._collected(d)
        if kind == "cleaning":
            return self._collect_say(t("clean_now", ok=d["ok"], n=d["n"]), C["muted"])
        if kind == "cleaned":
            return self._cleaned(d)
        host = d["host"]
        tile = self.tiles.get(host)
        if tile is None:
            return
        if kind == "state":
            if d["online"] and d.get("name") not in ("", tile.name):  # за цією адресою вже інший ПК
                tile.mac = ""
            tile.mac = d.get("mac") or tile.mac
            self._class_named(tile, d.get("name", ""))
            tile.set_state(d["online"], "" if d["online"] else d.get("error", "row_offline"),
                           details=d.get("details", ""), at=d.get("at", ""))
            self._collect_sync()
            if tile.selected:
                self._class_update()
            if d.get("error") in ("row_lost", "row_killed"):
                self._fail(self.c_status, f"{tile.title}: {tile.say(d['error'])}", d.get("details", ""))
            if d["online"]:
                self._class_save()
            else:
                self.shots.pop(host, None)
                if self.full_view and self.full_view["host"] == host:
                    self.full_view["win"].destroy()
            self._class_views()
        elif kind == "shot" and "image" in d:
            self.shots[host] = d["image"]
            if tile.size[0] > 0 and self.current == "class":
                tile.set_image(d["image"])
            if self.full_view and self.full_view["host"] == host:
                self.full_view["image"] = d["image"]
                self._class_full_draw()
        elif kind == "shot":
            tile.set_note(d["error"], d.get("details", ""))
        elif kind == "note":
            tile.set_about(d["note"], d.get("at", ""))
            if d["note"] == "note_closed":
                self._fail(self.c_status, f"{tile.title}: {tile.say(tile.about)}")
        elif kind == "result":
            job = d["job"]
            if not d.get("error") and tile.problem:
                tile.set_problem("")
            if job["cmd"] == "apps":
                dlg = self.open_dlg
                if dlg and dlg["win"].winfo_exists() and dlg["host"] == host:
                    dlg["apps"] = [str(a) for a in (d.get("reply") or {}).get("apps", [])]
                    dlg["fill"]()
            elif d.get("error") and job["cmd"] != "wake":  # пакет надсилає й сам учитель
                error = d["error"]
                if job["cmd"] in ("show", "say", "timer", "close", "net") and error == "err_command":
                    error = "err_old"  # на учнівському ПК стара версія
                if job["cmd"] == "show":
                    tile.showing = False
                    tile._draw()
                    self._show_count()
                if job["cmd"] == "net" and host in self.remotes:
                    self.remotes[host].net = None
                    self._net_tick()
                more = (d.get("reply") or {}).get("details", "")
                if tile.online:
                    tile.set_problem(error, more)
                self._fail(self.c_status, f"{tile.title}: {t(error)}", more)

    # ---------- режим «Кабінет»: учнівський ПК
    def _guard(self, on):
        """Сторож повертає програму, якщо її закрили через Диспетчер завдань. Потрібен лише на керованому ПК."""
        if on and not self.watchdog and (can_self_update() or os.environ.get("PCCLASS_WATCH")):
            self.watchdog = watchdog.Watchdog(settings_path().parent)
            self.watchdog.start()
        elif not on and self.watchdog:
            self.watchdog.stop()
            self.watchdog = None

    def _tell_teacher(self, key):
        """Коротка причина або стан, який учитель побачить на екрані цього ПК у «Кабінеті»."""
        self.agent_note, self.agent_note_at = key, ""
        if self.agent:
            self.agent.note, self.agent.note_at = key, ""
        if key == "upd_same":
            self.after(60000, lambda: self.agent_note == key and self._tell_teacher(""))

    def _start_agent(self):
        if self.agent_job:
            self.after_cancel(self.agent_job)
            self.agent_job = None
        if self.agent:
            self.agent.close()
            self.agent = None
            self._agent_event("watch", {"on": False})
            for kind in ("lock", "show", "timer"):
                self._agent_event(kind, {"on": False})
        public = classroom.load_public(self.settings.get("teacher_pub")) if classroom else None
        if not (public and self.settings.get("control")):
            return self._guard(False)
        agent = classroom.Agent(public, lambda kind, **d: self.q.put(("agent", kind, d)), place=resolve_place,
                                folder=settings_path().parent, version=APP_VERSION)
        agent.note, agent.note_at = self.agent_note, self.agent_note_at
        try:
            agent.start()
            self.agent, self.agent_warned = agent, False
            self._guard(True)
            if self.agent_note == "note_closed":
                self.after(10 * 60000, lambda: self.agent_note == "note_closed" and self._tell_teacher(""))
        except OSError:  # порт зайнятий: програма працює в іншому вікні чи обліковому записі. Він може звільнитися
            if not self.agent_warned:
                self.agent_warned = True
                self._log(t("why_port"))
            self.agent_job = self.after(5000, self._start_agent)

    def _remote_update(self):
        """Учитель попросив оновитися. Адресу інсталятора програма бере лише зі сторінки випусків."""
        if self.updating:
            return
        if (self.server and self.server.busy) or self.sending or self.group_sending:
            return self._tell_teacher("upd_busy")
        self._tell_teacher("upd_loading")
        tell = lambda key: self.q.put(("app", "tell", {"key": key}))

        def work():
            try:
                info = fetch_latest_release()
            except Exception as e:
                return tell(errors.download_key(e))
            if info["version"] <= parse_version(APP_VERSION):
                tell("upd_same")
            elif info["url"] and can_self_update():
                self.q.put(("app", "update_now", {"info": info}))
            else:
                tell("why_github" if can_self_update() else "")
        threading.Thread(target=work, daemon=True).start()

    def _watch_notice(self, on):
        """Коротко каже учневі, що вчитель бачить екран; далі про це нагадує значок біля годинника."""
        self.watched = on
        self._tray_title()
        if on and time.monotonic() - self.notice_time > NOTICE_EVERY:
            self.notice_time = time.monotonic()
            win = self.watch_win = self._watch_window()
            win.after(NOTICE_SHOW * 1000, win.destroy)

    def _tray_title(self):
        if self.tray:
            self.tray.title(self.net_text or t("watching" if self.watched else "app_name"))

    def _net_notice(self, d):
        """Каже учневі, що інтернет обмежено і до котрої години. Далі про це нагадує значок біля годинника."""
        internet.limited = d["on"]
        restore_at_logon(d["on"])
        until = time.strftime("%H:%M", time.localtime(time.time() + d.get("seconds", 0)))
        text = t("net_note_sites" if d.get("sites") else "net_note_off", time=until) if d["on"] else t("net_note_on")
        self.net_text = text if d["on"] else ""
        self._tray_title()
        if self.net_win:
            self.net_win.destroy()
        win = self.net_win = self._watch_window(text)

        def close():
            win.destroy()
            if self.net_win is win:
                self.net_win = None
        win.after(NOTICE_SHOW * 1000, close)

    def _agent_event(self, kind, d):
        if kind == "update":
            return self._remote_update()
        if kind == "net":
            return self._net_notice(d)
        if kind == "watch":
            return self._watch_notice(d["on"])
        if kind == "say":
            return self._say_window(d["text"])
        if kind == "timer":
            return self._timer_window(d.get("seconds", 0) if d["on"] else 0)
        if kind == "show":
            if self.show_win:
                self.show_win.destroy()
                self.show_win = None
            if d["on"]:
                self.show_win = self._teacher_window(d["full"])
            return
        look = d.get("look")
        if self.lock_win and (not d["on"] or look != self.lock_look):  # вимкнули або вчитель змінив вигляд
            self.lock_win.destroy()
            self.lock_win = None
        if d["on"] and not self.lock_win:
            self.lock_look = look
            self.lock_win = self._lock_window(look)

    def _watch_window(self, text=None):
        """Позначка для учня в кутку екрана: вчитель бачить екран або обмежив інтернет."""
        win = tk.Toplevel(self)
        win.overrideredirect(True)
        win.attributes("-topmost", True)
        tk.Label(win, text="●  " + (text or t("watching")), bg="#1b1b1b", fg="#ffffff", font=(FONT, 9),
                 padx=px(12), pady=px(6)).pack()
        win.update_idletasks()
        up = self.timer_win.winfo_height() + px(8) if self.timer_win else 0  # не закривати таймер
        corner(win, up)
        return win

    def _covered(self):
        """Екран учня зараз повністю закритий блокуванням або екраном учителя."""
        return bool(self.lock_win or (self.show_win and self.show_win.full))

    def _teacher_window(self, full):
        """Екран учителя: на весь екран (лише дивитися) або у вікні, яке можна рухати й згорнути."""
        win = tk.Toplevel(self)
        win.full = full
        win.title(t("teacher_screen"))
        win.configure(bg="#000000")
        sw, sh = win.winfo_screenwidth(), win.winfo_screenheight()
        cv = tk.Canvas(win, bg="#000000", highlightthickness=0)
        cv.pack(fill="both", expand=True)
        area = lambda: (0, 0, cv.winfo_width(), cv.winfo_height())
        if full:
            win.overrideredirect(True)
            win.protocol("WM_DELETE_WINDOW", lambda: None)
            x, y, w, h = 0, 0, sw, sh
            if sys.platform == "win32":
                metric = ctypes.windll.user32.GetSystemMetrics
                x, y, w, h = (metric(i) for i in (76, 77, 78, 79))
            win.geometry(f"{w}x{h}+{x}+{y}")
            area = lambda: (-x, -y, sw, sh)  # зображення — на головному моніторі

            def hold():
                if win.winfo_exists():
                    if not self.lock_win:
                        win.attributes("-topmost", True)
                        win.lift()
                        win.focus_force()
                    win.after(250, hold)
            hold()
        else:
            w = sw * 55 // 100
            win.geometry(f"{w}x{w * 9 // 16}+{sw - w - px(16)}+{px(16)}")
            win.minsize(px(320), px(180))
            win.attributes("-topmost", True)
            win.protocol("WM_DELETE_WINDOW", win.iconify)  # закрити не можна, лише згорнути
            set_titlebar(win, True)
        state = {"image": None, "cursor": None}

        def draw():
            left, top, w, h = area()
            image = state["image"]
            if image is None or w < 20 or h < 20:
                return
            win.photo = fit_photo(image, w, h)
            iw, ih = win.photo.width(), win.photo.height()
            left, top = left + (w - iw) // 2, top + (h - ih) // 2
            cv.delete("all")
            cv.create_image(left, top, image=win.photo, anchor="nw")
            if state["cursor"]:
                cx, cy, k = left + state["cursor"][0] * iw, top + state["cursor"][1] * ih, max(0.8, iw / 1400)
                arrow = (0, 0, 0, 17, 4, 13.4, 6.8, 19.6, 9.4, 18.4, 6.7, 12.4, 12, 12.2)
                cv.create_polygon([(cx if i % 2 == 0 else cy) + v * k for i, v in enumerate(arrow)],
                                  fill="#ffffff", outline="#000000", width=max(1, k))

        def follow():
            if not win.winfo_exists():
                return
            # щойно відкрите вікно малює й той кадр, який уже показало попереднє
            frame = self.agent.take_frame(first=state["image"] is None) if self.agent else None
            if frame:
                state["image"], state["cursor"] = frame
                draw()
            win.after(60, follow)
        cv.bind("<Configure>", lambda e: draw())
        follow()
        return win

    def _say_window(self, text):
        """Повідомлення вчителя посеред екрана: лишається, доки учень не натисне «Зрозуміло»."""
        if self.say_win:
            self.say_win.destroy()
        win = self.say_win = tk.Toplevel(self)
        win.overrideredirect(True)
        win.attributes("-topmost", True)
        win.configure(bg=C["accent"])
        body = tk.Frame(win, bg=C["card"])
        body.pack(padx=px(2), pady=px(2))
        tk.Label(body, text=t("say_from"), bg=C["card"], fg=C["muted"], font=(FONT, 10)).pack(
            anchor="w", padx=px(28), pady=(px(22), px(6)))
        tk.Label(body, text=text, bg=C["card"], fg=C["text"], font=(FONT, 17, "bold"), justify="left",
                 wraplength=min(px(560), win.winfo_screenwidth() * 7 // 10)).pack(anchor="w", padx=px(28))

        def done():
            win.destroy()
            if self.say_win is win:
                self.say_win = None
        ttk.Button(body, text=t("say_ok"), style="Accent.TButton", command=done).pack(
            anchor="e", padx=px(28), pady=(px(20), px(22)))
        win.update_idletasks()
        win.geometry(f"+{(win.winfo_screenwidth() - win.winfo_reqwidth()) // 2}"
                     f"+{(win.winfo_screenheight() - win.winfo_reqheight()) * 2 // 5}")

    def _timer_window(self, seconds):
        """Таймер у нижньому правому кутку; його можна пересунути мишею."""
        if self.timer_win:
            self.timer_win.destroy()
            self.timer_win = None
        if seconds <= 0:
            return
        win = self.timer_win = tk.Toplevel(self)
        win.overrideredirect(True)
        win.attributes("-topmost", True)
        end = time.monotonic() + seconds
        lbl = tk.Label(win, text=clock_text(seconds), bg="#1b1b1b", fg="#ffffff", font=(FONT, 20, "bold"),
                       padx=px(18), pady=px(8))
        lbl.pack()
        make_draggable(win, lbl)
        corner(win)

        def close():
            if win.winfo_exists():
                win.destroy()
            if self.timer_win is win:
                self.timer_win = None

        def tick():
            if not win.winfo_exists():
                return
            if not self._covered():
                win.attributes("-topmost", True)
            left = end - time.monotonic()
            if left > 0:
                lbl.config(text=clock_text(left))
                win.after(200, tick)
                return
            right = win.winfo_x() + win.winfo_width()
            lbl.config(text=t("timer_over"), bg="#c42b1c")
            win.update_idletasks()
            win.geometry(f"+{right - win.winfo_reqwidth()}+{win.winfo_y()}")
            win.after(TIMER_OVER_SHOW * 1000, close)
        tick()

    def _lock_window(self, look=None):
        """Закриває всі монітори монстриком, написом або кольором. Ctrl+Alt+Del навмисно лишається доступним."""
        look = classroom.clean_look(look) if classroom else {"style": "monster"}
        if look["style"] != "monster":
            return self._plain_lock_window(look)
        win = tk.Toplevel(self)
        win.overrideredirect(True)
        win.protocol("WM_DELETE_WINDOW", lambda: None)
        sw, sh = win.winfo_screenwidth(), win.winfo_screenheight()
        x, y, w, h = 0, 0, sw, sh
        if sys.platform == "win32":
            metric = ctypes.windll.user32.GetSystemMetrics
            x, y, w, h = (metric(i) for i in (76, 77, 78, 79))
        who = monster.sleepy()
        bg = monster.background(who)
        win.configure(bg=bg)
        win.geometry(f"{w}x{h}+{x}+{y}")
        cv = tk.Canvas(win, bg=bg, highlightthickness=0, cursor="none")
        cv.pack(fill="both", expand=True)

        p = max(4, sh * 6 // 10 // monster.SIZE)  # розмір одного «пікселя»
        left, top = sw // 2 - x - p * monster.SIZE // 2, sh // 2 - y - p * monster.SIZE // 2 + p * 2

        def cell(cx, cy, cw, color, tag):
            cv.create_rectangle(left + cx * p, top + cy * p, left + (cx + cw) * p, top + (cy + 1) * p,
                                fill=color, outline="", tags=tag)
        shadow = monster.shade(bg)
        cell(7, 33, 22, shadow, "shadow")
        cell(9, 34, 18, shadow, "shadow")
        for cy, row in enumerate(monster.paint(who)):
            cx = 0
            while cx < monster.SIZE:
                end = cx + 1
                while end < monster.SIZE and row[end] == row[cx]:
                    end += 1
                if row[cx]:
                    cell(cx, cy, end - cx, row[cx], "body")
                cx = end
        for n, (zx, zy) in enumerate(((30, 8), (34, 2), (39, -5))):
            for dy, line in enumerate(monster.Z):
                for dx, dot in enumerate(line):
                    if dot == "#":
                        cell(zx + dx, zy + dy, 1, monster.INK, f"z{n}")

        def breathe(step=0):
            """Повільне дихання і «z-z-z»."""
            if not win.winfo_exists():
                return
            cv.move("body", 0, p // 2 if step % 2 else -(p // 2))
            for n in range(3):
                cv.itemconfigure(f"z{n}", state="normal" if n < step % 4 else "hidden")
            win.after(1100, breathe, step + 1)

        def hold():
            if win.winfo_exists():
                win.attributes("-topmost", True)
                win.lift()
                win.focus_force()
                win.after(250, hold)
        breathe()
        hold()
        return win

    def _plain_lock_window(self, look):
        """Екран блокування одним кольором, за бажанням із написом."""
        win = tk.Toplevel(self)
        win.overrideredirect(True)
        win.protocol("WM_DELETE_WINDOW", lambda: None)
        x, y, w, h = 0, 0, win.winfo_screenwidth(), win.winfo_screenheight()
        if sys.platform == "win32":
            metric = ctypes.windll.user32.GetSystemMetrics
            x, y, w, h = (metric(i) for i in (76, 77, 78, 79))
        bg = look["color"]
        win.configure(bg=bg, cursor="none")
        win.geometry(f"{w}x{h}+{x}+{y}")
        if look["style"] == "text":
            sh = win.winfo_screenheight()
            tk.Label(win, text=look["text"] or t("look_default"), bg=bg, fg="#ffffff",
                     font=(FONT, max(24, sh // 14), "bold"), wraplength=int(win.winfo_screenwidth() * 0.8),
                     justify="center").place(relx=(win.winfo_screenwidth() / 2 - x) / w,
                                             rely=(sh / 2 - y) / h, anchor="center")

        def hold():
            if win.winfo_exists():
                win.attributes("-topmost", True)
                win.lift()
                win.focus_force()
                win.after(250, hold)
        hold()
        return win

    # ---------- отримання
    def _start_server(self):
        if self.server:
            return
        emit = lambda kind, **d: self.q.put(("recv", kind, d))
        self.server = ReceiverServer(emit, lambda: self.recv_dest, lambda: self.recv_spread,
                                     code=group_code(self.settings), public=self._teacher_public())
        try:
            self.server.start()
        except OSError:
            self.server = None
            self.code_lbl.config(text="— — — —")
            self._fail(self.recv_status, t("port_busy"))
            self.after(2000, lambda: self.current == "recv" and self._start_server())  # порт може звільнитися
            return
        self.code_lbl.config(text="  ".join("••••" if self._locked() else self.server.code))
        self.me_lbl.config(text=f"{socket.gethostname()}   ·   {local_ip()}")
        self.recv_status.config(text=t("waiting"), foreground=C["muted"])

    def _teacher_public(self):
        for name in ("teacher_pub", "files_pub"):
            public = classroom.load_public(self.settings.get(name)) if classroom else None
            if public:
                return public
        return None

    def _stop_server(self):
        if self.server:
            self.server.close()
            self.server = None

    def _locked(self):
        return bool(self.settings.get("locked")) and group_code(self.settings) is not None

    def _unlock(self):
        """Питає PIN, якщо налаштування захищені. → чи можна продовжувати."""
        if not self._locked():
            return True
        pin = simpledialog.askstring(t("settings"), t("ask_pin"), show="•", parent=self)
        if pin is None:
            return False
        if pin.strip() != group_code(self.settings):
            messagebox.showwarning(t("settings"), t("wrong_pin"), parent=self)
            return False
        return True

    def _choose_dest(self):
        if not self._unlock():
            return
        d = filedialog.askdirectory(title=t("pick_dest"))
        if d:
            self.recv_dest = Path(os.path.normpath(d))
            self.dest_lbl.config(text=str(self.recv_dest))
            self.settings["recv_dest"] = str(self.recv_dest)
            save_settings(self.settings)

    def _open_received(self):
        if self.last_recv_folder:
            open_folder(self.last_recv_folder)

    def _log(self, text):
        if not self.recv_log.winfo_ismapped():
            self.recv_log.pack(fill="both", expand=True)
        self.recv_log.config(state="normal")
        self.recv_log.insert("end", text + "\n")
        self.recv_log.see("end")
        self.recv_log.config(state="disabled")

    # ---------- події з потоків
    def _poll(self):
        try:
            while True:
                screen, kind, d = self.q.get_nowait()
                try:
                    self._event(screen, kind, d)
                except tk.TclError:
                    pass
        except queue.Empty:
            pass
        if self.watchdog and time.monotonic() - self.watchdog_time > 2:
            self.watchdog_time = time.monotonic()
            self.watchdog.check()
        if self.watchdog and watchdog.ending():  # Windows вимикається: це не учень закрив програму
            self._guard(False)
            if self.agent:
                self.agent.close("off")
                self.agent = None
        if unsaved:
            e = unsaved.pop()
            unsaved.clear()
            if not self.save_warned and self._visible():
                self.save_warned = True
                messagebox.showwarning(t("app_name"), t("not_saved", err=problem(e)[0]), parent=self)
        if self.tray and self.tray.asked():
            self._unhide()
        self.after(80, self._poll)

    def _progress_text(self, d):
        return t("progress", done=human_size(d["done"]), total=human_size(d["total"]),
                 speed=human_size(d["speed"]), eta=human_time(d["eta"]))

    def _event(self, screen, kind, d):
        if screen == "app":
            return self._app_event(kind, d)
        if screen == "class":
            return self._class_event(kind, d)
        if screen == "agent":
            return self._agent_event(kind, d)
        if screen == "group":
            return self._group_event(kind, d)
        if screen == "send":
            if kind == "found":
                self.find_btn.state(["!disabled"])
                self.found = {f"{name} — {ip}": ip for ip, name in d["found"].items()}
                self.target_box["values"] = list(self.found)
                if self.found:
                    if not self.target_var.get():
                        self.target_box.current(0)
                    self.send_status.config(text="", foreground=C["muted"])
                else:
                    self.send_status.config(text=t("not_found_single"), foreground=C["muted"])
            elif kind == "status":
                self.send_status.config(text=d["text"], foreground=C["muted"])
            elif kind == "progress":
                self.send_bar["value"] = d["done"] / d["total"] * 100
                self.send_status.config(text=self._progress_text(d), foreground=C["muted"])
            elif kind == "done":
                self.send_bar["value"] = 100
                self.send_status.config(text=d["text"], foreground=C["ok"])
                self._reset_send()
            elif kind == "error":
                self._fail(self.send_status, d["text"], d.get("details", ""))
                self._reset_send()
        else:
            if kind == "start":
                self.open_btn.pack_forget()
                self.recv_bar["value"] = 0
                self.recv_status.config(text=t("receiving", name=d["sender"], n=d["files"], size=human_size(d["total"])),
                                        foreground=C["muted"])
            elif kind == "progress":
                self.recv_bar["value"] = d["done"] / d["total"] * 100
                self.recv_status.config(text=self._progress_text(d), foreground=C["muted"])
            elif kind == "log":
                self._log(d["text"])
            elif kind == "done":
                self.recv_bar["value"] = 100
                msg = t("recv_done", n=d["files"], size=human_size(d["total"]), time=human_time(d["seconds"]))
                if d["dup"]:
                    msg += t("dup_n", n=d["dup"])
                if d["bad"]:
                    msg += t("bad_n", n=d["bad"])
                self.recv_status.config(text=msg, foreground=C["ok"])
                self.last_recv_folder = d["base"] if Path(d["base"]).exists() else str(self.recv_dest)
                self.open_btn.pack(side="right", padx=(10, 0))
            elif kind == "status":
                self.recv_status.config(text=d["text"])
            elif kind == "error":
                self._fail(self.recv_status, d["text"], d.get("details", ""))


def restore_internet():
    """Програму закрили або ПК вимкнули під час обмеження інтернету: повернути його."""
    try:
        internet.restore_if_dead(settings_path().parent)
    except OSError:
        pass


def main():
    if "--watch" in sys.argv[1:]:
        return watchdog.watch(settings_path().parent, int(sys.argv[sys.argv.index("--watch") + 1]))
    restore_internet()
    if "--restore-internet" in sys.argv[1:]:
        return
    if sys.platform == "win32":
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass
    applied = apply_template()
    receive = "--receive" in sys.argv[1:]
    if applied or "--updated" in sys.argv[1:]:  # щойно встановлено: учнівський ПК одразу працює у фоні
        receive = receive or bool(load_settings().get("autostart"))
    elif not receive and wake_running():
        return
    # інсталятор не зміг замінити програму й запустив попередню версію: учитель побачить причину
    note = "why_update" if "--update-failed" in sys.argv[1:] else ""
    at = ""
    if "--restarted" in sys.argv[1:-1]:
        note, at = "note_closed", sys.argv[sys.argv.index("--restarted") + 1][:5]
    App(start="recv" if receive else None, minimized=receive, note=note, at=at).mainloop()


if __name__ == "__main__":
    main()
