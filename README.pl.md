# Przenoszenie danych

[English](README.md) · [Українська](README.uk.md) · **Polski**

Mała aplikacja dla Windows, która przenosi foldery i pliki między komputerami w sieci lokalnej (Wi-Fi lub kabel): ze starego laptopa na nowy komputer albo z laptopa nauczyciela od razu na wszystkie komputery w pracowni.

![Ekran główny](screenshots/home.png)

## Możliwości

- **Wyślij**: standardowe foldery (Pulpit, Dokumenty, Pobrane, Obrazy, Muzyka, Wideo), dowolne inne foldery i pojedyncze pliki na inny komputer
- **Odbierz**: komputer pokazuje 4-cyfrowy kod, a przesyłanie jest akceptowane tylko z tym kodem
- **Wyślij do grupy**: jeden folder na wiele komputerów naraz. Laptop wysyła dane tylko raz, a komputery przekazują je sobie nawzajem w sieci LAN
- Automatyczne wyszukiwanie komputerów w sieci oraz ręczne adresy IP i zakresy (`192.168.1.21-30`)
- Lista zainstalowanych programów zapisana w pliku tekstowym, dzięki czemu wiadomo, co zainstalować na nowym komputerze
- „Rozłóż do standardowych folderów tego komputera”: Dokumenty trafiają do Dokumentów, Pulpit na Pulpit, nawet jeśli komputery mają różne języki Windows albo OneDrive. Istniejące pliki nigdy nie są nadpisywane, identyczne są pomijane
- Postęp, prędkość i pozostały czas, z zachowaniem dat modyfikacji plików
- Interfejs w języku ukraińskim, angielskim i polskim, motyw jasny, ciemny lub systemowy
- Opcjonalne uruchamianie razem z Windows, dzięki czemu komputery w pracowni zawsze są gotowe do odbioru
- Szablon dla pracowni: kod PIN, folder i autostart ustawiasz raz i instalujesz na wszystkich komputerach z pendrive'a
- Powiadomienia o aktualizacjach: gdy na GitHubie pojawi się nowe wydanie, program proponuje pobranie i instalację jednym kliknięciem

## Zrzuty ekranu

| Wyślij | Odbierz |
|---|---|
| ![Wyślij](screenshots/send.png) | ![Odbierz](screenshots/receive.png) |
| **Wyślij do grupy** | **Ustawienia** |
| ![Wyślij do grupy](screenshots/group.png) | ![Ustawienia](screenshots/settings.png) |

## Instalacja

1. Pobierz **PcTransfer-Setup.exe** ze strony [Releases](https://github.com/whyuxavier/pc-transfer/releases).
2. Uruchom go na każdym komputerze. Prawa administratora nie są potrzebne.
3. Otwórz **Przenoszenie danych** z pulpitu lub menu Start.

Windows może pokazać ostrzeżenie SmartScreen, bo aplikacja nie ma podpisu cyfrowego. Kliknij **Więcej informacji → Uruchom mimo to**.

Aby odinstalować, użyj Ustawienia → Aplikacje → Przenoszenie danych.

### Uruchomienie bez instalacji

Wymagany jest [Python 3.9+](https://www.python.org/downloads/) z zaznaczoną opcją **Add Python to PATH**. Dodatkowe pakiety nie są potrzebne:

```
python pc_transfer.py
```

## Jak korzystać

### Z jednego komputera na drugi

1. Na **nowym komputerze** kliknij **Odbierz**. Pojawi się 4-cyfrowy kod.
2. Na **starym komputerze** kliknij **Wyślij**:
   - zaznacz potrzebne foldery albo dodaj własne przyciskami folderów i plików;
   - kliknij przycisk wyszukiwania i wybierz nowy komputer (albo wpisz jego IP, widoczne na ekranie nowego komputera);
   - wpisz kod i kliknij **Wyślij**.
3. Poczekaj na „Gotowe”. Na nowym komputerze kliknij przycisk folderu, aby otworzyć odebrane pliki.

Domyślnie pliki zapisują się w `Przeniesione dane\<nazwa starego komputera>` w folderze użytkownika. Można to zmienić w Ustawieniach.

### Szablon dla pracowni

Aby nie ustawiać każdego komputera osobno:

1. Na swoim laptopie otwórz **Ustawienia → Szablon dla pracowni**, ustaw kod PIN i folder na pliki, kliknij **Utwórz…** i wybierz pendrive. W folderze `PcTransfer` pojawią się instalator, `install.bat` i plik ustawień.
2. Na każdym komputerze uruchom `install.bat`. Program zainstaluje się bez okien instalatora, przejmie ustawienia i od razu będzie czekał na pliki.

Przy pierwszej instalacji Windows raz poprosi o zgodę administratora, aby dodać program do zapory. Instaluj na koncie Windows, z którego korzystają uczniowie. Aby zmienić PIN na wszystkich komputerach, utwórz nowy szablon i ponownie uruchom `install.bat`.

Plik ustawień zawiera kod PIN, więc nie zostawiaj pendrive'a uczniom. Ochrona ustawień zapobiega przypadkowym zmianom, ale nie zastępuje ograniczeń konta Windows.

### Z jednego folderu na wiele komputerów (pracownia)

1. Na każdym komputerze w pracowni musi być ten sam **grupowy kod PIN** i otwarte **Odbierz**. Najprościej zrobić to [szablonem](#szablon-dla-pracowni). Bez niego działa kod domyślny `1234`, można go zmienić w **Ustawieniach** (ikona koła zębatego).
2. Na laptopie otwórz **Wyślij do grupy**:
   - dodaj folder lub pliki;
   - wybierz, gdzie umieścić je na każdym komputerze: Pulpit, Dokumenty albo inny folder, np. `C:\Lekcja`;
   - kliknij wyszukiwanie, aby znaleźć komputery, albo dodaj adresy IP lub zakres;
   - wpisz kod grupowy i kliknij **Wyślij**.
3. Każdy wiersz pokazuje stan swojego komputera: procent, „gotowe” lub błąd.

Jak to działa: laptop wysyła dane tylko do pierwszego komputera. Ten dzieli pozostałą listę na pół i przekazuje pliki kolejnym dwóm komputerom, i tak dalej. Wi-Fi przenosi dane raz, a reszta idzie z prędkością kabla LAN. Jeśli komputer jest wyłączony albo ma inny kod, otrzymuje błąd, a pozostałe i tak dostają pliki.

## Ustawienia

| Ustawienie | Opis |
|---|---|
| Język | Ukraiński, angielski lub polski |
| Motyw | Jasny, ciemny lub zgodny z Windows |
| Folder na odebrane pliki | Gdzie zapisywane są pliki z zwykłego przesyłania |
| Grupowy kod PIN | Stały kod, z którym komputer odbiera pliki. Domyślny to `1234`. Jeśli pole jest puste, za każdym razem pokazywany jest losowy kod |
| Chroń ustawienia tym kodem PIN | Ustawienia można zmienić dopiero po wpisaniu kodu PIN, a na ekranie Odbierz kod jest ukryty |
| Uruchamiaj odbiór razem z Windows | Aplikacja startuje zminimalizowana i czeka na pliki |

Ustawienia są zapisywane w `%APPDATA%\PcTransfer\settings.json`.

Karta **O programie** pokazuje wersję i autora, linki do GitHuba oraz przycisk sprawdzania aktualizacji. Aplikacja sprawdza aktualizacje też samodzielnie (najwyżej co 6 godzin) i pokazuje baner na ekranie głównym.

## Uwagi o sieci

### Zapora

Przy pierwszym uruchomieniu Windows pyta, czy zezwolić na dostęp do sieci. Zezwól na **sieci prywatne**. Jeśli sieć jest oznaczona jako publiczna, przełącz ją na prywatną: Ustawienia → Sieć i Internet → Wi-Fi lub Ethernet → Typ profilu sieci.

### Bezpośrednie połączenie kablem

Dwa komputery można połączyć zwykłym kablem Ethernet bez routera. To najszybsza opcja, do ok. 110 MB/s na kartach gigabitowych.

- Po podłączeniu poczekaj około minuty, aż Windows przydzieli adresy (`169.254.x.x`).
- Jeśli wyszukiwanie nic nie znajdzie, ustaw adresy ręcznie w ustawieniach karty Ethernet: `192.168.10.1` na jednym komputerze, `192.168.10.2` na drugim, maska `255.255.255.0`. Następnie wpisz IP ręcznie.
- Jeśli Wi-Fi jest też włączone, używaj adresu IP z połączenia kablowego.

### Sieci szkolne

- Komputery przez Wi-Fi i kablem mogą być w różnych podsieciach. Wyszukiwanie przez rozgłaszanie nie przechodzi między podsieciami, więc dodaj IP lub zakres ręcznie.
- Niektóre punkty dostępowe izolują klientów Wi-Fi. Wtedy laptop na Wi-Fi nie widzi komputerów; podłącz go kablem.

## Test na jednym komputerze

1. Uruchom aplikację dwa razy.
2. W pierwszym oknie kliknij **Odbierz**.
3. W drugim oknie kliknij **Wyślij**, odznacz standardowe foldery, dodaj mały folder testowy, wpisz `127.0.0.1` i kod z pierwszego okna.

## Rozwiązywanie problemów

| Problem | Co zrobić |
|---|---|
| Wyszukiwanie nic nie znajduje | Upewnij się, że na drugim komputerze jest otwarte **Odbierz** i oba są w tej samej sieci. Wpisz IP ręcznie. |
| „Nie udało się połączyć” | Zezwól aplikacji w zaporze i ustaw typ sieci na prywatną. |
| „Nieprawidłowy kod” | Wpisz kod aktualnie widoczny na drugim komputerze (albo ten sam kod grupowy na wszystkich komputerach). |
| „Nie udało się otworzyć portu” | Aplikacja jest już uruchomiona w trybie Odbierz na tym komputerze (być może zminimalizowana). Zamknij dodatkowe okno. |
| Niektóre pliki zostały pominięte | Plik był otwarty w innym programie albo brak dostępu. Zamknij programy i wyślij ponownie. |

## Budowanie instalatora

### Automatycznie na GitHubie

Utwórz wydanie z nowym tagiem (np. `v1.2.0`) na stronie **Releases** albo wyślij tag:

```
git tag v1.2.0
git push --tags
```

GitHub Actions zbuduje `PcTransfer-Setup.exe` i dołączy go do wydania. Aby przetestować kompilację bez wydania, otwórz **Actions → Build installer → Run workflow** (plik pojawi się w sekcji Artifacts).

### Lokalnie

1. Zainstaluj Python i [Inno Setup 6](https://jrsoftware.org/isdl.php) (lub `winget install JRSoftware.InnoSetup`).
2. Uruchom `build.bat`.

Wynik: `dist\pc-transfer.exe` (aplikacja) i `Output\PcTransfer-Setup.exe` (instalator).

Niektóre programy antywirusowe podejrzewają pliki wykonywalne zbudowane przez PyInstaller. W takim wypadku dodaj plik do wyjątków.

## Szczegóły techniczne

- Przesyłanie plików: TCP, port `50505`
- Wyszukiwanie: rozgłoszenie UDP, port `50506`
- Dane nie są szyfrowane, więc używaj aplikacji tylko we własnej, zaufanej sieci
- Pliki systemowe `desktop.ini` i `Thumbs.db` nie są przesyłane
- Tylko biblioteka standardowa Pythona (tkinter, socket), jeden plik `pc_transfer.py`

## Pliki repozytorium

| Plik | Przeznaczenie |
|---|---|
| `pc_transfer.py` | Aplikacja |
| `app.ico` | Ikona aplikacji i instalatora |
| `installer.iss` | Skrypt instalatora Inno Setup |
| `build.bat` | Lokalna kompilacja pliku .exe i instalatora |
| `.github/workflows/build.yml` | Automatyczna kompilacja na GitHubie |
| `screenshots/` | Obrazy do tego README |
| `THIRD_PARTY_NOTICES.md` | Licencje komponentów zewnętrznych (ikony Lucide) |

## Podziękowania

Ikony: [Lucide](https://lucide.dev), licencja ISC. Zobacz [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
