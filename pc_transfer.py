#!/usr/bin/env python3
"""Data Transfer / Перенесення даних — fast folder transfer between PCs on a local network.

Run: python pc_transfer.py  (on both computers)
New PC: "Receive" shows a code.  Old PC: "Send" → choose folders, the PC and the code.
Group mode: one folder to many PCs at once, forwarded PC-to-PC over the LAN.
"""

import ctypes
import base64
import json
import math
import os
import queue
import random
import re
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
from pathlib import Path

import tkinter as tk
from tkinter import ttk, filedialog, messagebox, font as tkfont, simpledialog

APP_VERSION = "1.5.0"
DEFAULT_CODE = "1234"  # код, який діє, доки вчитель не встановить свій
TCP_PORT = 50505
UDP_PORT = 50506
DISCOVER_MSG = b"PCMOVE_DISCOVER_V1"
CHUNK = 1024 * 1024
SKIP_FILES = {"desktop.ini", "thumbs.db"}

C = dict(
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
    "err_conn_lost": ("З'єднання розірвано", "Connection lost"),
    "err_bad_data": ("Некоректні дані", "Invalid data"),
    "err_no_reply": ("Немає відповіді", "No response"),
    "err_rejected": ("Інший ПК відхилив підключення", "The other PC refused the connection"),
    "err_connect_single": ("Не вдалося підключитися. На іншому ПК має бути відкрито «Отримати».",
                           "Could not connect. Open “Receive” on the other PC."),
    "err_connect": ("Не вдалося підключитися", "Could not connect"),
    "err_place": ("Невідоме місце збереження", "Unknown destination"),
    "err_bad_code": ("Невірний код", "Wrong code"),
    "err_busy": ("Цей ПК уже отримує дані від іншого", "This PC is already receiving from another one"),
    "err_no_access": ("Немає доступу до папки: {err}", "No access to the folder: {err}"),
    "err_not_sent_n": ("Не передано файлів: {n}", "Files not transferred: {n}"),
    "err_recv_cancelled": ("Отримання скасовано.", "Receiving cancelled."),
    "err_interrupted": ("Передачу перервано: {err}", "Transfer interrupted: {err}"),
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
    "app_name": ("Перенесення даних", "Data Transfer"),
    "home_send": ("Надіслати", "Send"),
    "home_recv": ("Отримати", "Receive"),
    "home_group": ("Розіслати групі", "Send to group"),
    "tip_settings": ("Налаштування", "Settings"),
    "tip_back": ("Назад", "Back"),
    "send_title": ("Надіслати дані", "Send data"),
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
    "conn_broken": ("З'єднання перервано: {err}", "Connection interrupted: {err}"),
    "error": ("Помилка: {err}", "Error: {err}"),
    "warn_pick_pc": ("Виберіть комп'ютер або введіть його IP-адресу.", "Choose a computer or enter its IP address."),
    "warn_code": ("Введіть 4-значний код з екрана іншого ПК.", "Enter the 4-digit code shown on the other PC."),
    "warn_pick_items": ("Виберіть хоча б одну папку або файл.", "Select at least one folder or file."),
    "progress": ("{done} з {total}   ·   {speed}/с   ·   залишилось ~{eta}",
                 "{done} of {total}   ·   {speed}/s   ·   ~{eta} left"),
    "recv_title": ("Отримати дані", "Receive data"),
    "save_to": ("Куди зберігати", "Save to"),
    "tip_change_folder": ("Змінити папку", "Change folder"),
    "spread": ("Розкласти по стандартних папках цього ПК", "Put standard folders into this PC's own folders"),
    "waiting": ("Очікування…", "Waiting…"),
    "port_busy": ("Не вдалося відкрити порт. Можливо, програма вже запущена.",
                  "Could not open the port. The app may already be running."),
    "receiving": ("Отримання від {name}: {n} файлів, {size}…", "Receiving from {name}: {n} files, {size}…"),
    "recv_done": ("Готово: отримано {n} файлів ({size}) за {time}.", "Done: {n} files ({size}) received in {time}."),
    "dup_n": (" Уже були на цьому ПК: {n}.", " Already on this PC: {n}."),
    "bad_n": (" Не передано: {n}.", " Not transferred: {n}."),
    "tip_open_folder": ("Відкрити папку", "Open folder"),
    "recv_default_dir": ("Перенесені дані", "Transferred data"),
    "group_title": ("Розіслати групі", "Send to group"),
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
    "tab_kit": ("Шаблон для кабінету", "Classroom template"),
    "kit_desc": ("Створіть папку на флешці й запустіть install.bat на кожному ПК: програма встановиться "
                 "вже з цими налаштуваннями.",
                 "Create a folder on a USB drive and run install.bat on every PC: the app installs "
                 "with these settings already applied."),
    "kit_create": ("Створити…", "Create…"),
    "kit_pick": ("Куди зберегти шаблон (наприклад, флешка)", "Where to save the template (e.g. a USB drive)"),
    "kit_download": ("Завантаження інсталятора… {pct}%", "Downloading the installer… {pct}%"),
    "kit_done": ("Готово. Запустіть install.bat на кожному ПК.", "Done. Run install.bat on every PC."),
    "kit_no_setup": ("Шаблон створено, але інсталятор не завантажився. Покладіть у цю папку "
                     "PcTransfer-Setup.exe версії {v} або новішої.",
                     "The template is ready, but the installer was not downloaded. Put PcTransfer-Setup.exe "
                     "version {v} or newer in this folder."),
    "kit_failed": ("Не вдалося створити шаблон: {err}", "Could not create the template: {err}"),
    "autostart": ("Запускати прийом разом із Windows", "Start receiving with Windows"),
    "version": ("Версія {v}", "Version {v}"),
    "save": ("Зберегти", "Save"),
    "code_4": ("Код має складатися з 4 цифр.", "The code must be 4 digits."),
    "ask_stop_send": ("Зупинити передачу?", "Stop the transfer?"),
    "ask_stop_group": ("Зупинити розсилку?", "Stop sending?"),
    "ask_stop_recv": ("Зупинити отримання?", "Stop receiving?"),
    "ask_close": ("Передача ще триває. Закрити програму?", "A transfer is in progress. Close the app?"),
    "pick_folder": ("Виберіть папку", "Choose a folder"),
    "pick_files": ("Виберіть файли", "Choose files"),
    "pick_dest": ("Куди зберігати отримані файли", "Where to save received files"),
    "tab_settings": ("Налаштування", "Settings"),
    "tab_about": ("Про програму", "About"),
    "about_desc": ("Швидко переносить папки й файли між комп'ютерами локальною мережею: з одного ПК на інший "
                   "або одразу на всі комп'ютери кабінету.",
                   "Quickly moves folders and files between computers on a local network: from one PC to another "
                   "or to every computer in a classroom at once."),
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
    "update_failed": ("Не вдалося оновити: {err}", "Update failed: {err}"),
    "check_failed": ("Не вдалося перевірити оновлення.", "Could not check for updates."),
    "icons_credit": ("Іконки: Lucide (ISC)", "Icons: Lucide (ISC)"),
    "tip_close": ("Закрити", "Close"),
}
# польська мова: ключі, яких немає тут, беруться з англійської
POLISH = {
    "programs_title": "Zainstalowane programy na {host}",
    "programs_only_windows": "(lista jest dostępna tylko w Windows)",
    "programs_total": "Razem: {n}",
    "programs_file": "Zainstalowane programy.txt",
    "size_units": "B KB MB GB TB",
    "sec": "{n} s",
    "min": "{n} min",
    "hour": "{h} godz. {m} min",
    "other_pc": "Inny komputer",
    "err_empty_path": "Pusta ścieżka pliku",
    "err_bad_path": "Niedozwolona ścieżka pliku",
    "err_conn_lost": "Utracono połączenie",
    "err_bad_data": "Nieprawidłowe dane",
    "err_no_reply": "Brak odpowiedzi",
    "err_rejected": "Drugi komputer odrzucił połączenie",
    "err_connect_single": "Nie udało się połączyć. Na drugim komputerze otwórz „Odbierz”.",
    "err_connect": "Nie udało się połączyć",
    "err_place": "Nieznane miejsce zapisu",
    "err_bad_code": "Nieprawidłowy kod",
    "err_busy": "Ten komputer już odbiera dane z innego",
    "err_no_access": "Brak dostępu do folderu: {err}",
    "err_not_sent_n": "Nie przesłano plików: {n}",
    "err_recv_cancelled": "Odbieranie anulowano.",
    "err_interrupted": "Przesyłanie przerwano: {err}",
    "st_transfer": "Przesyłanie {n} plików…",
    "st_relaying": "Przekazywanie do {n} komp.…",
    "st_relayed": "Gotowe. Przekazano do {ok} z {n} komp.",
    "log_skipped": "Pominięto (zajęty lub brak dostępu): {name}",
    "log_changed": "Nie przesłano (plik był zmieniany): {name}",
    "log_bad_code": "Próba połączenia z błędnym kodem ({name})",
    "files_folder": "Pojedyncze pliki",
    "std_Desktop": "Pulpit",
    "std_Documents": "Dokumenty",
    "std_Downloads": "Pobrane",
    "std_Pictures": "Obrazy",
    "std_Music": "Muzyka",
    "std_Videos": "Wideo",
    "app_name": "Przenoszenie danych",
    "home_send": "Wyślij",
    "home_recv": "Odbierz",
    "home_group": "Wyślij do grupy",
    "tip_settings": "Ustawienia",
    "tip_back": "Wstecz",
    "send_title": "Wysyłanie danych",
    "what": "Co przenieść",
    "programs_list": "Lista zainstalowanych programów",
    "other_items": "Inne foldery i pliki",
    "tip_add_folder": "Dodaj folder",
    "tip_add_files": "Dodaj pliki",
    "tip_remove": "Usuń zaznaczone",
    "folder_tag": "[folder]",
    "where_send": "Dokąd wysłać",
    "pc_or_ip": "Komputer lub IP",
    "code": "Kod",
    "tip_find": "Znajdź komputery",
    "btn_send": "Wyślij",
    "btn_cancel": "Anuluj",
    "searching": "Szukanie…",
    "not_found_single": "Nie znaleziono komputera — wpisz IP ręcznie.",
    "preparing": "Przygotowywanie…",
    "found_files": "{n} plików, {size}. Łączenie…",
    "sent_done": "Gotowe: przesłano {n} plików ({size}) w {time}.",
    "skipped_n": " Pominięto: {n}.",
    "send_cancelled": "Przesyłanie anulowano.",
    "conn_broken": "Połączenie przerwane: {err}",
    "error": "Błąd: {err}",
    "warn_pick_pc": "Wybierz komputer lub wpisz jego adres IP.",
    "warn_code": "Wpisz 4-cyfrowy kod z ekranu drugiego komputera.",
    "warn_pick_items": "Wybierz co najmniej jeden folder lub plik.",
    "progress": "{done} z {total}   ·   {speed}/s   ·   pozostało ok. {eta}",
    "recv_title": "Odbieranie danych",
    "save_to": "Gdzie zapisać",
    "tip_change_folder": "Zmień folder",
    "spread": "Rozłóż do standardowych folderów tego komputera",
    "waiting": "Oczekiwanie…",
    "port_busy": "Nie udało się otworzyć portu. Być może program jest już uruchomiony.",
    "receiving": "Odbieranie od {name}: {n} plików, {size}…",
    "recv_done": "Gotowe: odebrano {n} plików ({size}) w {time}.",
    "dup_n": " Już były na tym komputerze: {n}.",
    "bad_n": " Nie przesłano: {n}.",
    "tip_open_folder": "Otwórz folder",
    "recv_default_dir": "Przeniesione dane",
    "group_title": "Wyślij do grupy",
    "what_group": "Co wysłać",
    "where_group": "Gdzie na każdym komputerze",
    "other_folder": "Inny folder",
    "computers": "Komputery",
    "tip_select_all": "Zaznacz wszystkie",
    "tip_clear": "Wyczyść listę",
    "tip_add_ip": "Dodaj IP lub zakres (192.168.1.21-30)",
    "no_pcs": "Brak komputerów",
    "btn_group_send": "Wyślij",
    "found_n": "Znaleziono: {n}",
    "not_found_group": "Nie znaleziono komputerów — dodaj IP ręcznie.",
    "warn_ip": "Wpisz adres IP lub zakres, np. 192.168.1.21-30.",
    "warn_add_items": "Dodaj folder lub pliki.",
    "warn_path": "Podaj pełną ścieżkę folderu, np. C:\\Lekcja.",
    "warn_pick_pcs": "Zaznacz co najmniej jeden komputer.",
    "warn_group_code": "Wpisz 4-cyfrowy kod grupowy.",
    "row_waiting": "oczekuje",
    "row_done": "gotowe",
    "row_error": "błąd",
    "row_cancelled": "anulowano",
    "no_files": "Brak plików do przesłania.",
    "group_sending": "{n} plików, {size}. Rozsyłanie…",
    "group_progress": "Gotowe {ok} z {n}",
    "group_errors": "   ·   błędów: {n}",
    "group_done": "Rozesłano do {ok} z {n} komp. w {time}.",
    "group_cancelled": "Rozsyłanie anulowano.",
    "default_lesson_path": "C:\\Lekcja",
    "settings": "Ustawienia",
    "language": "Język",
    "theme": "Motyw",
    "theme_light": "Jasny",
    "theme_dark": "Ciemny",
    "theme_system": "Jak w systemie",
    "recv_folder": "Folder na odebrane pliki",
    "group_code": "Grupowy kod PIN",
    "default_code_hint": "1234 to kod domyślny i wszyscy go znają. Lepiej ustawić własny.",
    "lock": "Chroń ustawienia tym kodem PIN",
    "lock_needs_code": "Aby chronić ustawienia, wpisz kod PIN.",
    "ask_pin": "Wpisz kod PIN:",
    "wrong_pin": "Nieprawidłowy kod PIN.",
    "tab_kit": "Szablon dla pracowni",
    "kit_desc": "Utwórz folder na pendrivie i uruchom install.bat na każdym komputerze: program "
                "zainstaluje się od razu z tymi ustawieniami.",
    "kit_create": "Utwórz…",
    "kit_pick": "Gdzie zapisać szablon (np. pendrive)",
    "kit_download": "Pobieranie instalatora… {pct}%",
    "kit_done": "Gotowe. Uruchom install.bat na każdym komputerze.",
    "kit_no_setup": "Szablon jest gotowy, ale nie udało się pobrać instalatora. Umieść w tym folderze "
                    "PcTransfer-Setup.exe w wersji {v} lub nowszej.",
    "kit_failed": "Nie udało się utworzyć szablonu: {err}",
    "autostart": "Uruchamiaj odbiór razem z Windows",
    "version": "Wersja {v}",
    "save": "Zapisz",
    "code_4": "Kod musi składać się z 4 cyfr.",
    "ask_stop_send": "Zatrzymać przesyłanie?",
    "ask_stop_group": "Zatrzymać rozsyłanie?",
    "ask_stop_recv": "Zatrzymać odbieranie?",
    "ask_close": "Przesyłanie jeszcze trwa. Zamknąć program?",
    "pick_folder": "Wybierz folder",
    "pick_files": "Wybierz pliki",
    "pick_dest": "Gdzie zapisać odebrane pliki",
    "tab_settings": "Ustawienia",
    "tab_about": "O programie",
    "about_desc": "Szybko przenosi foldery i pliki między komputerami w sieci lokalnej: z jednego komputera "
                  "na drugi albo od razu na wszystkie komputery w pracowni.",
    "author": "Autor",
    "author_name": "Oleksandr Mrochko",
    "github_page": "Strona programu na GitHub",
    "updates": "Aktualizacje",
    "check_updates": "Sprawdź aktualizacje",
    "checking": "Sprawdzanie…",
    "up_to_date": "Masz najnowszą wersję.",
    "update_available": "Dostępna nowa wersja {v}",
    "btn_update": "Aktualizuj",
    "downloading": "Pobieranie aktualizacji… {pct}%",
    "installing": "Instalowanie… Program zostanie uruchomiony ponownie.",
    "update_failed": "Nie udało się zaktualizować: {err}",
    "check_failed": "Nie udało się sprawdzić aktualizacji.",
    "icons_credit": "Ikony: Lucide (ISC)",
    "tip_close": "Zamknij",
}
LANGS = ("uk", "en", "pl")
LANG = "uk"


def t(key, **kw):
    """Переклад за ключем; невідомий ключ повертається як є (готовий текст)."""
    pair = STRINGS.get(key)
    if pair is None:
        return key
    if LANG == "pl":
        text = POLISH.get(key, pair[1])
    else:
        text = pair[LANGS.index(LANG)] if LANG in LANGS else pair[0]
    return text.format(**kw) if kw else text


def system_language():
    if sys.platform == "win32":
        try:
            lang_id = ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF
            return {0x22: "uk", 0x15: "pl"}.get(lang_id, "en")
        except Exception:
            return "uk"
    import locale
    loc = (locale.getlocale()[0] or os.environ.get("LANG", "")).lower()
    for code in ("uk", "pl"):
        if loc.startswith(code):
            return code
    return "en"



class Cancelled(Exception):
    pass


class TransferError(Exception):
    pass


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
    if not str(target.resolve()).startswith(str(Path(base).resolve())):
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


def short_err(e):
    text = str(e) or e.__class__.__name__
    return text if len(text) <= 60 else text[:57] + "…"


def recv_msg_waiting(sock, cancel, idle_limit=300):
    """Чекає на наступне повідомлення, не блокуючи скасування."""
    idle = 0.0
    while True:
        if cancel.is_set():
            raise Cancelled
        ready, _, _ = select.select([sock], [], [], 1.0)
        if ready:
            return recv_msg(sock)
        idle += 1
        if idle > idle_limit:
            raise TransferError(t("err_no_reply"))


def _connect(host, hello, fail_text):
    ip, port = parse_host(host)
    try:
        sock = socket.create_connection((ip, port), timeout=6)
    except OSError:
        raise TransferError(fail_text)
    try:
        sock.settimeout(120)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 4 * 1024 * 1024)
        send_msg(sock, hello)
        reply = recv_msg(sock)
    except Exception:
        sock.close()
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


def send_files(host, code, items, total, emit, cancel):
    hello = {"app": "pcmove", "v": 1, "code": code, "name": socket.gethostname()}
    sock = _connect(host, hello, t("err_connect_single"))
    with sock:
        files, skipped, prog = _stream_items(sock, items, total, emit, cancel)
        return files, skipped, time.time() - prog.start, total


# ---------------------------------------------------------------- груповий режим
# Учитель надсилає дані першому ПК зі списку разом з рештою адрес (relay).
# Кожен ПК, отримавши файли, ділить свій список навпіл і пересилає двом наступним —
# виходить дерево, і Wi-Fi учителя використовується лише один раз.
# Звіти про стан кожного ПК повертаються тим самим ланцюжком з'єднань до вчителя.

def group_send(host, code, items, total, place, relay, report, cancel):
    hello = {"app": "pcmove", "v": 2, "mode": "group", "code": code,
             "name": socket.gethostname(), "place": place, "relay": relay}
    sock = _connect(host, hello, t("err_connect"))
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


def deliver(hosts, code, items, total, place, report, cancel):
    """Доставляє файли на hosts через дерево пересилань; збійний ПК обходить."""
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
            group_send(head, code, items, total, place, rest, rep, cancel)
            for h in rest:
                if h not in finished:
                    report(h, "error", msg="err_no_reply")
            return
        except Cancelled:
            raise
        except Exception as e:
            if head not in finished:
                rep(head, "error", msg=short_err(e))
            pending = [h for h in rest if h not in finished]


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


def receive_files(conn, code, get_dest, get_spread, emit, cancel):
    conn.settimeout(120)
    hello = recv_msg(conn)
    if hello.get("app") != "pcmove":
        return
    if str(hello.get("code", "")).strip() != code:
        send_msg(conn, {"ok": False, "error": "err_bad_code"})
        emit("log", text=t("log_bad_code", name=clean_name(hello.get("name"))))
        return
    if hello.get("mode") == "group":
        return _receive_group(conn, hello, code, emit, cancel)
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


def _receive_group(conn, hello, code, emit, cancel):
    try:
        base = resolve_place(hello.get("place"))
        base.mkdir(parents=True, exist_ok=True)
    except (TransferError, OSError) as e:
        send_msg(conn, {"ok": False, "error": t("err_no_access", err=short_err(e))})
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
                deliver(group, code, items, total2, hello.get("place"), report, cancel)
            except Exception as e:
                for h in group:
                    if h not in results:
                        report(h, "error", msg=short_err(e))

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
    def __init__(self, emit, get_dest, get_spread, code=None, port=TCP_PORT):
        self.emit, self.get_dest, self.get_spread = emit, get_dest, get_spread
        self.code = code or f"{random.randint(0, 9999):04d}"
        self.port = port
        self.stop = threading.Event()
        self.busy = False
        self.tcp = self.udp = None

    def start(self):
        self.tcp = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        if sys.platform != "win32":
            self.tcp.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.tcp.bind(("", self.port))
        self.tcp.listen(4)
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
            if self.busy:
                try:
                    recv_msg(conn)
                    send_msg(conn, {"ok": False, "error": "err_busy"})
                except Exception:
                    pass
                conn.close()
                continue
            self.busy = True
            threading.Thread(target=self._handle, args=(conn,), daemon=True).start()

    def _handle(self, conn):
        try:
            with conn:
                receive_files(conn, self.code, self.get_dest, self.get_spread, self.emit, self.stop)
        except Cancelled:
            self.emit("error", text=t("err_recv_cancelled"))
        except Exception as e:
            self.emit("error", text=t("err_interrupted", err=short_err(e)))
        finally:
            self.busy = False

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


def discover(timeout=1.5):
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
    s.settimeout(0.25)
    targets = {"255.255.255.255"}
    ip = local_ip()
    if not ip.startswith("127."):
        targets.add(ip.rsplit(".", 1)[0] + ".255")
    for t in targets:
        try:
            s.sendto(DISCOVER_MSG, (t, UDP_PORT))
        except OSError:
            pass
    found = {}
    end = time.time() + timeout
    while time.time() < end:
        try:
            data, addr = s.recvfrom(1024)
            found[addr[0]] = json.loads(data.decode()).get("name", addr[0])
        except socket.timeout:
            continue
        except (OSError, ValueError):
            continue
    s.close()
    return found


# ---------------------------------------------------------------- оновлення

REPO_URL = "https://github.com/whyuxavier/pc-transfer"
AUTHOR_URL = "https://github.com/whyuxavier"
LATEST_API = "https://api.github.com/repos/whyuxavier/pc-transfer/releases/latest"


def parse_version(text):
    """'v1.3.0', 'v.1.2.0', '1.2' → (1, 3, 0)."""
    nums = [int(x) for x in re.findall(r"\d+", str(text))[:3]]
    return tuple(nums + [0] * (3 - len(nums)))


def fetch_latest_release():
    import urllib.request
    req = urllib.request.Request(LATEST_API, headers={"Accept": "application/vnd.github+json",
                                                      "User-Agent": "pc-transfer"})
    with urllib.request.urlopen(req, timeout=8) as resp:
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
    with urllib.request.urlopen(req, timeout=20) as resp, open(dest, "wb") as f:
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


def save_settings(data):
    try:
        path = settings_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    except OSError:
        pass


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
    except OSError:
        pass


# ---------------------------------------------------------------- шаблон для кабінету
# Папка з інсталятором, install.bat і файлом налаштувань. Інсталятор копіює файл налаштувань
# у профіль користувача, а програма застосовує його під час першого запуску.

KIT_TEMPLATE = "pc-transfer-template.json"
KIT_SETUP = "PcTransfer-Setup.exe"
KIT_MIN_VERSION = (1, 5, 0)  # старіші інсталятори не знають про шаблон

# Правило брандмауера додається заздалегідь (один запит прав адміністратора),
# щоб учень не побачив вікна «Дозволити доступ?» під час першого прийому.
INSTALL_BAT = r"""@echo off
setlocal
title PcTransfer
set "SETUP=%~dp0PcTransfer-Setup.exe"
if not exist "%SETUP%" goto nosetup
set "APP=%LOCALAPPDATA%\Programs\PcTransfer\pc-transfer.exe"
set "RULE=PcTransfer %USERNAME%"
echo Installing PcTransfer...
taskkill /f /im pc-transfer.exe >nul 2>&1
netsh advfirewall firewall show rule name="%RULE%" >nul 2>&1
if errorlevel 1 powershell -NoProfile -Command "Start-Process netsh -Verb RunAs -WindowStyle Hidden -Wait -ArgumentList ('advfirewall firewall add rule name=\"' + $env:RULE + '\" dir=in action=allow program=\"' + $env:APP + '\" profile=any')" >nul 2>&1
start "" /wait "%SETUP%" /VERYSILENT /SUPPRESSMSGBOXES /NORESTART /SP-
if errorlevel 1 goto failed
exit /b 0

:nosetup
echo PcTransfer-Setup.exe was not found next to install.bat.
pause
exit /b 1

:failed
echo Installation failed.
pause
exit /b 1
"""


def make_template(code, place, autostart, locked):
    return {"app": "pc-transfer", "template": 1, "group_code": code, "recv_place": place,
            "autostart": bool(autostart), "locked": bool(locked), "lang": LANG}


def write_kit(folder, template):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / KIT_TEMPLATE).write_text(json.dumps(template, ensure_ascii=False, indent=2), encoding="utf-8")
    (folder / "install.bat").write_bytes(INSTALL_BAT.replace("\n", "\r\n").encode("ascii"))


def fetch_kit_setup(folder, progress):
    """Завантажує інсталятор у папку шаблону. → чи є там придатний інсталятор."""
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
        tmp.unlink(missing_ok=True)
        return False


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


# ---------------------------------------------------------------- теми

LIGHT = dict(
    bg="#f3f5f9", card="#ffffff", accent="#2563eb", accent_dark="#1d4ed8", accent_off="#a9c0f3",
    text="#111827", muted="#6b7280", border="#e3e7ee", ok="#15803d", err="#dc2626", soft="#e8efff",
    btn="#eef1f6", btn_hover="#e2e7ef", btn_icon="#374151", field="#ffffff", trough="#e4e9f2", log="#f7f9fc",
)
DARK = dict(
    bg="#15171c", card="#1e2128", accent="#4f8cff", accent_dark="#3b76e6", accent_off="#2a3c63",
    text="#e6e8ee", muted="#9aa1ad", border="#2e323b", ok="#4ade80", err="#f87171", soft="#22314f",
    btn="#2a2e37", btn_hover="#363b47", btn_icon="#d1d5db", field="#16181d", trough="#2e323b", log="#191c22",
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
    "big_send": {
        30: "eNq908ENwyAMBVCPwAgdwSOwSTnkHkbwHjkwQzbKBomUAX5xE6qKmFzS5gsJpCchrC+IfpVhOMERGJuYkJPOsMUZ1/dKNi4d0C0WK7IHPBscFEmVlEOtGTdVrpTYUVFybD5710ZuVdd7S32vU1DEbOmMqJsAn2umyZUzIJV+5+8agecRw14jo5GtKbFRSrdBDomPqz/nBdtOs0g=",
        38: "eNrl1M0RgyAQBeAtgQ6kBDqIJVgCHWgJdCClpAPpwC70KB1slJ8YExa8ccgbjt/MzixvFqB6mmVpioitiCsroRn3zOwGKrCIssyhp3s0c0gqRCVp5hEcCkgWkFckUx4F5Zj6Va1HUR2sTYzkAj4VCJ7ZmUpO+g8lppFW4+TXCOay5avaf8SkVIfYlRUIATfUdwdqqoFSw1tpxK1/JNNviDqU1GImNlZWZpiVZ+W1IaJ5pQP5AhZdDYo=",
        45: "eNrt00sNhDAQBuCRUAcgAQMklVAJOFgJcFwZSKgDcICFOuDCjUO3hZZXmM5cNiHZ/RMIGb6ktDMAPDfZK2PbcrZzybTFZK2dCp4drc9Y8C1Lb5ahD5bUq327S5N6tZV0t6YidLCwYEjrPNiAg87vsQ424lVrHHu74UW3yGfoXsIJg+q1IA57x4z88Xew6moC152KbY4zgWI/IznyzhfUsdC4gsRW1ZdZS+JrfgkL9zgk8eBE/BeN1zUeb802G5bO3tGWtMeOKpOkRp33ICQeAc/KBzUHjLs=",
        60: "eNrt18sNhCAQBmBKsIQtwRIsgRIswRIswQ7k4t2bR0qQTqQCWfDFQ+LOkE02m/AfiOB8Gg4OkZCcb2RY1yGRTkpnSqK92tKn0xR8UTx2KBZ7FIcDisEHna8Bjg/KWjO2DINPSnZLEPiip4VjSy8LxY2l1p64ebaLpY498PJspaWu3bF8trUu6cjdkk5f1x82XLUViVn3BiC+xSXbbH9nC654AbVBMddFHGqD4q0rQG1QHLeVWS3TLKmljLQKmI0n27+zwkxfMFqaWmHn20nFSwh9zc5pZ0IVMtR52oijo/c9SwyVfp8oEG8eby2GMgGBgtH8U5KQN7GCvkM=",
    },
    "big_recv": {
        30: "eNrd08EJgCAUBuBGcARHcIHATXKD3EA3aYSOjaXQscNfL3xkZV2qSz+CwscTfGpVvZWmuUEFqGvVgP6Lyt5t6nq5Vw90rB3gD7WReNUFozw2kZiU8NxO4mEdsdRrYsoeRatzZtStoMkicPUIjFwZYNNheJt6mmpep2NlmudztUDhJRrApIdYjuL7KYXvSRl/ipVPf84MrX+zBg==",
        38: "eNrt1LENhCAUxnFGeCMwghucI9jZuoGMYGkncQFHYATZwDGulA2+i7xT4ol41dncPxQUvwTCSxDi9sgYulYN0PzVbxUNPJlVkRkik1LAREHRBKijKsCM1YJQRI6smHnlURW9GbNFJdCbtUCbQsyefiUQM98RZWP3yQLqxow3Fsj3LKAcsBEleqAXl0qUpfhC7bpZqTOlNqWBuX5Eq2dAs5IOiZxc3zvBXJiD1PYkLW/6IF/ekg2A",
        45: "eNrt1c8NgjAUBnBGeCOwiR2BEdikbIAbwBYeYQN7N5F68coIz1dssdC/J6PRLyGB8ju8kK+lKD43cIB8O+GUrStErHIxI9z88TdicHCwImzGdodbnJkfj2S6De7oZvTjI2ptsLKh4UForfFiRWhqo584ble94JQ1+kTXOWmN1hGpjWhpv60G7tG25YPZwCW9qR1t25qeS39v4EILV3uGhhZYoGRwx9tm3hh28ksYVG+iWLXKfEupNA9HWWkf3qm8Dvc+aXu7dzJK5e6nASyc/F/Xe/IAFW+M4Q==",
        60: "eNrt18ENgyAUBmBGYARHcARHYARHcIO6gSPIybPpqTdGkE1gAqmoBUVAIE2TJryDQf0/QYIkApDrG1UzVifSSixVpdlW2jbbbLP9qa0eld0ebri2iiXe2Wy3tG82ESbz/dX2ss38lguND3algvttIzTWdqOiuXlhrLGyO8W3E63xxwbTA95tBNV4s1FU4UkdwqnCunDEysTp1MBeCokg0ImxN0yWBHH1bPZqhNeMY9iXARthqwUvefUJkiwY5nkAidZe2f6dpfK0CKOlzFJj6ZIyhBaTsciRiCx0eNoYR8fT98xjKD/vEzCi5xGak4AwDYEUo/xTklBvGze+Uw==",
    },
    "big_group": {
        30: "eNq9k8sVgyAQRSnBEiwhHTAFuNelC/dSAh2kBOggdhA60A60A+xg4vALOZKTbJK3GZh7+MxjYOw71de7k6pKdMKgqUQRN3NoQyxTSUH+nyretlyV6R4r2kq0j7QvmlWBQBRQvzMTEKG0jDuNiKMf5RsIPCk7fD3TNS9Vg1PX+ajzooNNT2WGcU42XbI+IMM4py4AG05SEd5Cwh4LdLpIqKJOCc2YwQWagWyCZImAoYEFDVHzalMcmV9TSz0+53SmjCUq4/33+F6pScQxEcZJJ7NA+4z89LcerLoV8A==",
        38: "eNrdlM0RgyAQhS2BEizBDqAEO5AS7EBKSAdSgkdv0oGlQAcvjKj8DBBzTN4JmG9gd9+yTfO9umE6NHQV6IVbonwTAhVvY4BRhwzAKpRyK/XPlFeRakOqLRafm4sxvGY3YxKQjH1qC1Fz+hFFpksbsN0bEmenkZUmyTN5RY8vturi1LpeK+vAElIqG7K4HXtMEUp3YKY0ZiidgZ1Sl8DoMwps4T7rMfk42lM6Np5n2yVqoj4MMaXCxH6bspXQ26GUcqe2cDwZR961dEhJRF6c8r5BuuHGXTv10Rdse3fKu8fz9g3skbwq",
        45: "eNrtlc0RhCAMhS3BEizBDpYS7GDtYO1Aj3u0g6UD7SB0oB24MxaAHbAw4E9QQQ/uyXcK4ZvMyEtiEPxLuZiVe9hCLFW44QbBjRuWxMC0Bhl7YWZCdsNnYQ7Q8x6Ae2GGHGRuOEFw4ukkwlpDtowcaVPib7jL4Ogx6SXhz3yMVmzKxZ54atcVLlm1UyecrgeVFqNK+p5iuv5aBZOjT3MN/ASATm0JgCrGYAWgNkkniWRjCcVW0VmZSmE36gVcY29kJhS7/Y53mXCP3eI4PsANW3CXa0nTvxZsbsCMwL4pbG0K3V1CeHxKlQoX9JDhxh3mKxqaZEi0ttpZKzr/+/0BkQ1vQw==",
        60: "eNrtlNENgjAURR2BEboJbCCb0A3on34yglvAX9kANsANyga1qZHQvvfiqyRGxfsBabmHEPruPRw+SnlVL6ryFFJoG0gLNppNNtKUcdnGAjVcdoDswGW9Wy3yyySWXP7Z3bMufKe2PblbEjvCeR7fkaPsGqPXjN8bfYj2IqV1CqmULx6tlCzS+84HV73Wld/Brhu9ru//ar1Dt3zc6JiIloeNjglv+cay1DAbHdPAaHSnc9edgw0yjYyY/gorjo9acvcjevyUpTLBKZgKopRFgjOUMUpZhAEPTPTZpKVEhqcMWdLip6V3U3PRF3ftkdSSlijiimIxy5/dAavDRsdYzLJlnsUM9uc4R6RlQ37dk/C1s4S9QVtEuSrwEu+r55a36Qbh1UZ1",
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
        self.rows[host] = {"frame": row, "var": var, "name": name_lbl, "status": status}

    def set_status(self, host, text, color=None):
        if host in self.rows:
            self.rows[host]["status"].config(text=text, foreground=color or C["muted"])

    def checked(self):
        return [h for h, r in self.rows.items() if r["var"].get()]

    def toggle_all(self):
        state = not all(r["var"].get() for r in self.rows.values())
        for r in self.rows.values():
            r["var"].set(state)

    def clear(self):
        for r in self.rows.values():
            r["frame"].destroy()
        self.rows.clear()
        self.empty.pack(anchor="w", padx=10, pady=8)

    def items(self):
        return [{"host": h, "name": r["name"].cget("text").replace("—", ""), "checked": r["var"].get()}
                for h, r in self.rows.items()]


# ---------------------------------------------------------------- інтерфейс

class App(tk.Tk):
    def __init__(self, start="home", minimized=False):
        super().__init__()
        global LANG, SCALE
        SCALE = max(1.0, min(3.0, self.winfo_fpixels("1i") / 96))
        self.settings = load_settings()
        LANG = self.settings.get("lang") if self.settings.get("lang") in LANGS else system_language()
        self._pick_font()
        w = min(int(820 * (1 + (SCALE - 1) * 0.5)), self.winfo_screenwidth() - 40)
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
        self.container = None
        self.current = None
        self._build(start)
        if minimized:
            self.iconify()
        self.after(80, self._poll)
        self.after(2500, self._auto_check_updates)
        self.protocol("WM_DELETE_WINDOW", self._on_close)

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
        if self.container:
            self.container.destroy()
        self.lists = {}
        self.container = tk.Frame(self, bg=C["bg"])
        self.container.pack(fill="both", expand=True, padx=26, pady=20)
        self.screens = {"home": self._home(), "send": self._send_screen(), "recv": self._recv_screen(),
                        "group": self._group_screen()}
        self.current = None
        self.show(screen)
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
        st.configure("Banner.TLabel", background=C["soft"], foreground=C["text"], font=(FONT, 10, "bold"))
        st.configure("Link.TLabel", background=C["card"], foreground=C["accent"])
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
        self.option_add("*TCombobox*Listbox.background", C["card"])
        self.option_add("*TCombobox*Listbox.foreground", C["text"])
        self.option_add("*TCombobox*Listbox.selectBackground", C["soft"])
        self.option_add("*TCombobox*Listbox.selectForeground", C["text"])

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

    def _big_icon(self, parent, kind):
        d = px(56)
        cv = tk.Canvas(parent, width=d, height=d, bg=C["card"], highlightthickness=0)
        cv.create_oval(px(2), px(2), d - px(2), d - px(2), fill=C["soft"], outline="")
        cv.create_image(d / 2, d / 2, image=icon_image("big_" + kind, C["accent"]))
        return cv

    def _header(self, parent, title):
        row = tk.Frame(parent, bg=C["bg"])
        row.pack(fill="x", pady=(0, 14))
        IconButton(row, "back", self._back, tip=t("tip_back")).pack(side="left")
        ttk.Label(row, text=title, style="Title.TLabel").pack(side="left", padx=(12, 0))

    # ---------- головний екран
    def _home(self):
        f = tk.Frame(self.container, bg=C["bg"])
        top = tk.Frame(f, bg=C["bg"])
        top.pack(fill="x", pady=(0, 20))
        ttk.Label(top, text=t("app_name"), style="Title.TLabel").pack(side="left")
        IconButton(top, "gear", self._settings_dialog, tip=t("tip_settings"), size=38).pack(side="right")
        self.banner = tk.Frame(f, bg=C["bg"])
        self.banner.pack(fill="x")
        row = tk.Frame(f, bg=C["bg"])
        row.pack(fill="x")
        row.columnconfigure((0, 1, 2), weight=1, uniform="c")
        cards = [("send", t("home_send")), ("recv", t("home_recv")), ("group", t("home_group"))]
        for col, (kind, title) in enumerate(cards):
            outer, inner = self._card(row)
            outer.grid(row=0, column=col, sticky="nsew", padx=(0 if col == 0 else 6, 0 if col == 2 else 6))
            icon = self._big_icon(inner, kind)
            icon.pack(pady=(26, 12))
            lbl = ttk.Label(inner, text=title, style="H.TLabel")
            lbl.pack(pady=(0, 22))
            go = lambda e, k=kind: self.show(k)
            on = lambda e, o=outer: o.config(highlightbackground=C["accent"])
            off = lambda e, o=outer: o.config(highlightbackground=C["border"])
            for w in (outer, inner, icon, lbl):
                w.bind("<Button-1>", go)
                w.config(cursor="hand2")
            outer.bind("<Enter>", on)
            outer.bind("<Leave>", off)
        return f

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
        self._header(f, t("send_title"))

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
        self.send_status = ttk.Label(bottom, text="", style="Status.TLabel", wraplength=700, justify="left")
        self.send_status.pack(anchor="w", pady=(8, 0))
        self.send_btn = ttk.Button(bottom, text=t("btn_send"), style="Accent.TButton", command=self._start_send)
        self.send_btn.pack(anchor="e", pady=(10, 0))
        return f

    # ---------- екран «Отримати»
    def _recv_screen(self):
        f = tk.Frame(self.container, bg=C["bg"])
        self._header(f, t("recv_title"))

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
        self._header(f, t("group_title"))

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
        self.place_entry = ttk.Entry(r, textvariable=self.place_path, width=22)
        self.place_entry.pack(side="left", fill="x", expand=True)
        self.place_entry.bind("<FocusIn>", lambda e: self.place_var.set("path"))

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

        bottom = tk.Frame(f, bg=C["bg"])
        bottom.pack(fill="x", pady=(10, 0))
        self.g_btn = ttk.Button(bottom, text=t("btn_group_send"), style="Accent.TButton", command=self._start_group)
        self.g_btn.pack(side="right")
        self.g_status = ttk.Label(bottom, text="", style="Status.TLabel", wraplength=560, justify="left")
        self.g_status.pack(side="left", fill="x", expand=True)
        return f

    # ---------- навігація
    def show(self, name):
        if self.current:
            self.screens[self.current].pack_forget()
        self.current = name
        self.screens[name].pack(fill="both", expand=True)
        if name == "recv":
            self._start_server()
        elif name == "send" and not self.target_box["values"]:
            self.after(200, self._discover)
        elif name == "group" and not self.hosts.rows:
            self.after(200, self._group_discover)

    def _back(self):
        if self.current == "send" and self.sending:
            if not messagebox.askyesno(t("app_name"), t("ask_stop_send")):
                return
            self.send_cancel.set()
        if self.current == "group" and self.group_sending:
            if not messagebox.askyesno(t("app_name"), t("ask_stop_group")):
                return
            self.group_cancel.set()
        if self.current == "recv":
            if self.server and self.server.busy and not messagebox.askyesno(t("app_name"), t("ask_stop_recv")):
                return
            self._stop_server()
        self.show("home")

    def _on_close(self):
        if self.sending or self.group_sending or (self.server and self.server.busy):
            if not messagebox.askyesno(t("app_name"), t("ask_close")):
                return
        self.send_cancel.set()
        self.group_cancel.set()
        self._stop_server()
        self.destroy()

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

    def _start_send(self):
        if self.sending:
            self.send_cancel.set()
            self.send_btn.state(["disabled"])
            return
        ip, code = self._target_ip(), self.code_var.get().strip()
        if not ip:
            messagebox.showwarning(t("app_name"), t("warn_pick_pc"))
            return
        if not valid_code(code):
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
                         args=(ip, code, sources, files, self.programs_var.get(), self.send_cancel), daemon=True).start()

    def _send_worker(self, ip, code, sources, files, programs, cancel):
        emit = lambda kind, **d: self.q.put(("send", kind, d))
        try:
            emit("status", text=t("preparing"))
            ptxt = installed_programs_text() if programs else None
            items, total = collect_items(sources, ptxt, cancel, files)
            emit("status", text=t("found_files", n=len(items), size=human_size(total)))
            files, skipped, secs, total = send_files(ip, code, items, total, emit, cancel)
            msg = t("sent_done", n=files, size=human_size(total), time=human_time(secs))
            if skipped:
                msg += t("skipped_n", n=skipped)
            emit("done", text=msg)
        except Cancelled:
            emit("error", text=t("send_cancelled"))
        except TransferError as e:
            emit("error", text=str(e))
        except (ConnectionError, OSError) as e:
            emit("error", text=t("conn_broken", err=short_err(e)))
        except Exception as e:
            emit("error", text=t("error", err=short_err(e)))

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
        if not valid_code(code):
            messagebox.showwarning(t("app_name"), t("warn_group_code"))
            return
        self.settings.update(group_place=place, group_hosts=self.hosts.items())
        if not self._locked():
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
                         args=(hosts, code, sources, files, place, self.group_cancel), daemon=True).start()

    def _group_worker(self, hosts, code, sources, files, place, cancel):
        emit = lambda kind, **d: self.q.put(("group", kind, d))
        try:
            emit("status", text=t("preparing"))
            items, total = collect_items(sources, None, cancel, files)
            if not items:
                emit("finish", text=t("no_files"), ok=False)
                return
            emit("status", text=t("group_sending", n=len(items), size=human_size(total)))
            start = time.time()
            deliver(hosts, code, items, total, place,
                    lambda h, state, **kw: emit("row", host=h, state=state, **kw), cancel)
            emit("finish", seconds=time.time() - start, ok=True)
        except Cancelled:
            emit("finish", text=t("group_cancelled"), ok=False)
        except Exception as e:
            emit("finish", text=t("error", err=short_err(e)), ok=False)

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
                self.hosts.set_status(h, t(d.get("msg") or "row_error"), C["err"])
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
                self.g_status.config(text=d["text"], foreground=C["err"])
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
        pages = {"settings": tk.Frame(win, bg=C["card"]), "kit": tk.Frame(win, bg=C["card"]),
                 "about": tk.Frame(win, bg=C["card"])}

        def switch():
            for name, page in pages.items():
                page.pack_forget()
            pages[tab_var.get()].pack(padx=px(26), pady=(px(12), px(20)), fill="both")
        for value, text in (("settings", t("tab_settings")), ("kit", t("tab_kit")), ("about", t("tab_about"))):
            ttk.Radiobutton(tabs, text=text, value=value, variable=tab_var, style="Tab.Toolbutton",
                            command=switch).pack(side="left", padx=(0, px(6)))
        self._settings_page(pages["settings"], win)
        self._kit_page(pages["kit"], win)
        self._about_page(pages["about"])
        switch()
        set_titlebar(win, self._dark())
        win.grab_set()

    def _settings_page(self, body, win):
        def section(text, first=False):
            ttk.Label(body, text=text, style="Bold.TLabel").pack(anchor="w", pady=(0 if first else 16, 6))

        def radios(var, options):
            row = tk.Frame(body, bg=C["card"])
            row.pack(anchor="w")
            for value, text in options:
                ttk.Radiobutton(row, text=text, value=value, variable=var,
                                style="Card.TRadiobutton").pack(side="left", padx=(0, 18))

        lang_var = tk.StringVar(value=LANG)
        section(t("language"), first=True)
        radios(lang_var, (("uk", "Українська"), ("en", "English"), ("pl", "Polski")))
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
            self.recv_dest = Path(dest_var.get())
            win.destroy()
            if redraw:
                LANG = lang_var.get()
                self._build(self.current or "home")
            else:
                self.g_code.set("" if self._locked() else new_code)
                self.dest_lbl.config(text=str(self.recv_dest))

        ttk.Button(body, text=t("save"), style="Accent.TButton", command=save).pack(anchor="e", pady=(20, 0))

    def _code_field(self, body, var):
        """Поле PIN-коду з підказкою, якщо лишився стандартний."""
        ttk.Entry(body, textvariable=var, width=8, font=(FONT, 14, "bold"), justify="center").pack(anchor="w")
        hint = ttk.Label(body, style="Muted.TLabel", wraplength=px(420), justify="left")
        hint.pack(anchor="w", pady=(6, 0))

        def refresh(*_):
            hint.config(text=t("default_code_hint") if var.get().strip() == DEFAULT_CODE else "")
        var.trace_add("write", refresh)
        refresh()

    def _kit_page(self, body, win):
        ttk.Label(body, text=t("kit_desc"), style="Card.TLabel", wraplength=px(420), justify="left").pack(anchor="w")
        ttk.Label(body, text=t("group_code"), style="Bold.TLabel").pack(anchor="w", pady=(16, 6))
        code_var = tk.StringVar(value=group_code(self.settings) or DEFAULT_CODE)
        self._code_field(body, code_var)

        ttk.Label(body, text=t("recv_folder"), style="Bold.TLabel").pack(anchor="w", pady=(16, 6))
        row = tk.Frame(body, bg=C["card"])
        row.pack(fill="x")
        place_var = tk.StringVar(value="Desktop")
        path_var = tk.StringVar(value=t("default_lesson_path"))
        for text, value in ((t("std_Desktop"), "Desktop"), (t("std_Documents"), "Documents"),
                            (t("other_folder"), "path")):
            ttk.Radiobutton(row, text=text, value=value, variable=place_var,
                            style="Card.TRadiobutton").pack(side="left", padx=(0, 14))
        entry = ttk.Entry(row, textvariable=path_var, width=16)
        entry.pack(side="left", fill="x", expand=True)
        entry.bind("<FocusIn>", lambda e: place_var.set("path"))

        auto_var, lock_var = tk.BooleanVar(value=True), tk.BooleanVar(value=True)
        ttk.Checkbutton(body, text=t("autostart"), variable=auto_var,
                        style="Card.TCheckbutton").pack(anchor="w", pady=(16, 0))
        ttk.Checkbutton(body, text=t("lock"), variable=lock_var,
                        style="Card.TCheckbutton").pack(anchor="w", pady=(6, 0))

        bottom = tk.Frame(body, bg=C["card"])
        bottom.pack(fill="x", pady=(20, 0))
        self.kit_btn = ttk.Button(bottom, text=t("kit_create"), style="Accent.TButton")
        self.kit_btn.pack(side="right")
        self.kit_lbl = ttk.Label(bottom, text="", style="Muted.TLabel", wraplength=px(300), justify="left")
        self.kit_lbl.pack(side="left", fill="x", expand=True)

        def create():
            code = code_var.get().strip()
            if not valid_code(code):
                messagebox.showwarning(t("app_name"), t("code_4"), parent=win)
                return
            place = {"kind": "std", "key": place_var.get()}
            if place_var.get() == "path":
                path = path_var.get().strip()
                if not re.match(r"^([A-Za-z]:[\\/]|%\w+%)", path):
                    messagebox.showwarning(t("app_name"), t("warn_path"), parent=win)
                    return
                place = {"kind": "path", "path": path}
            parent = filedialog.askdirectory(title=t("kit_pick"), parent=win)
            if not parent:
                return
            folder = Path(os.path.normpath(parent)) / "PcTransfer"
            try:
                write_kit(folder, make_template(code, place, auto_var.get(), lock_var.get()))
            except OSError as e:
                self._kit_status(t("kit_failed", err=short_err(e)), C["err"])
                return
            # той самий PIN одразу підставиться вчителю в «Розіслати групі»
            self.settings["group_code"] = code
            save_settings(self.settings)
            self.g_code.set("" if self._locked() else code)
            self.kit_btn.state(["disabled"])
            self._kit_status(t("kit_download", pct=0))

            def work():
                ok = fetch_kit_setup(folder, lambda pct: self.q.put(("app", "kit", {"pct": pct})))
                self.q.put(("app", "kit", {"ok": ok, "folder": str(folder)}))
            threading.Thread(target=work, daemon=True).start()
        self.kit_btn.config(command=create)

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
        ttk.Label(names, text=t("version", v=APP_VERSION), style="Muted.TLabel").pack(anchor="w")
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
            except Exception:
                self.q.put(("app", "update", {"info": None, "manual": manual}))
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

    def _do_update(self):
        info = self.update_info
        if not info or self.updating:
            return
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
                self.q.put(("app", "dl_error", {"err": short_err(e)}))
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
                self.about_update_lbl.config(text=t("up_to_date") if info else t("check_failed"),
                                             foreground=C["ok"] if info else C["err"])
        elif kind == "kit" and "pct" in d:
            self._kit_status(t("kit_download", pct=d["pct"]))
        elif kind == "kit":
            if d["ok"]:
                self._kit_status(t("kit_done"), C["ok"])
            else:
                self._kit_status(t("kit_no_setup", v="1.5"), C["err"])
            if self.kit_btn.winfo_exists():
                self.kit_btn.state(["!disabled"])
            open_folder(d["folder"])
        elif kind == "dl":
            self._update_status(t("downloading", pct=d["pct"]))
        elif kind == "dl_done":
            self._update_status(t("installing"))
            try:
                subprocess.Popen([d["path"], "/SILENT", "/SP-", "/NOCANCEL", "/CLOSEAPPLICATIONS"])
            except OSError as e:
                return self._app_event("dl_error", {"err": short_err(e)})
            self.send_cancel.set()
            self.group_cancel.set()
            self._stop_server()
            self.after(600, self.destroy)
        elif kind == "dl_error":
            self.updating = False
            self._update_status(t("update_failed", err=d["err"]), C["err"])
            for name in ("banner_btn", "about_update_btn"):
                w = getattr(self, name, None)
                if w is not None and w.winfo_exists():
                    w.state(["!disabled"])

    # ---------- отримання
    def _start_server(self):
        if self.server:
            return
        emit = lambda kind, **d: self.q.put(("recv", kind, d))
        self.server = ReceiverServer(emit, lambda: self.recv_dest, lambda: self.recv_spread,
                                     code=group_code(self.settings))
        try:
            self.server.start()
        except OSError:
            self.server = None
            self.code_lbl.config(text="— — — —")
            self.recv_status.config(text=t("port_busy"), foreground=C["err"])
            return
        self.code_lbl.config(text="  ".join("••••" if self._locked() else self.server.code))
        self.me_lbl.config(text=f"{socket.gethostname()}   ·   {local_ip()}")
        self.recv_status.config(text=t("waiting"), foreground=C["muted"])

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
        self.after(80, self._poll)

    def _progress_text(self, d):
        return t("progress", done=human_size(d["done"]), total=human_size(d["total"]),
                 speed=human_size(d["speed"]), eta=human_time(d["eta"]))

    def _event(self, screen, kind, d):
        if screen == "app":
            return self._app_event(kind, d)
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
                self.send_status.config(text=d["text"], foreground=C["err"])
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
                self.recv_status.config(text=d["text"], foreground=C["err"])


def main():
    if sys.platform == "win32":
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass
    applied = apply_template()
    receive = "--receive" in sys.argv[1:] or bool(applied and applied.get("autostart"))
    App(start="recv" if receive else "home", minimized=receive).mainloop()


if __name__ == "__main__":
    main()
