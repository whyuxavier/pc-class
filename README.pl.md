# PC Class

[English](README.md) · [Українська](README.uk.md) · **Polski**

Dawniej PC-Transfer. Mała aplikacja dla Windows, która pokazuje ekrany komputerów w pracowni, otwiera na nich linki i programy oraz przenosi foldery i pliki między komputerami w sieci lokalnej (Wi-Fi lub kabel): ze starego laptopa na nowy komputer albo z laptopa nauczyciela od razu na wszystkie komputery w pracowni.

![Pracownia](screenshots/classroom.png)

## Możliwości

- **Wyślij**: standardowe foldery (Pulpit, Dokumenty, Pobrane, Obrazy, Muzyka, Wideo), dowolne inne foldery i pojedyncze pliki na inny komputer
- **Odbierz**: komputer pokazuje 4-cyfrowy kod, a przesyłanie jest akceptowane tylko z tym kodem
- **Wyślij do grupy**: jeden folder na wiele komputerów naraz. Laptop wysyła dane tylko raz, a komputery przekazują je sobie nawzajem w sieci LAN
- Automatyczne wyszukiwanie komputerów w sieci oraz ręczne adresy IP i zakresy (`192.168.1.21-30`)
- Lista zainstalowanych programów zapisana w pliku tekstowym, dzięki czemu wiadomo, co zainstalować na nowym komputerze
- „Rozłóż do standardowych folderów tego komputera”: Dokumenty trafiają do Dokumentów, Pulpit na Pulpit, nawet jeśli komputery mają różne języki Windows albo OneDrive. Istniejące pliki nigdy nie są nadpisywane, identyczne są pomijane
- Sterowanie: włączanie przez sieć (Wake-on-LAN), wyłączanie, ponowne uruchamianie, zamykanie wszystkich programów
- Zbieranie prac uczniów ze wszystkich komputerów, każdy ma osobny folder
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

1. Pobierz **PC-Class-Setup.exe** ze strony [Releases](https://github.com/whyuxavier/pc-class/releases).
2. Uruchom go na każdym komputerze. Prawa administratora nie są potrzebne.
3. Otwórz **PC Class** z pulpitu lub menu Start.

Windows może pokazać ostrzeżenie SmartScreen, bo aplikacja nie ma podpisu cyfrowego. Kliknij **Więcej informacji → Uruchom mimo to**.

Aby odinstalować, użyj Ustawienia → Aplikacje → PC Class.

### Starsze wersje Windows

Instalator jest jeden dla wszystkich i sam wybiera właściwą wersję.

| Windows | Czy działa |
|---|---|
| 10, 11 (64-bitowy) | Tak, wersja główna |
| 7 SP1, 8, 8.1 i każdy 32-bitowy od 7 | Wersja testowa: te same funkcje, ale jeszcze niesprawdzone na prawdziwych starych komputerach. Napisz w [Issues](https://github.com/whyuxavier/pc-class/issues), jak działa u Ciebie |
| XP, Vista | Nie: potrzebne biblioteki ich nie obsługują |

Windows 7 wymaga Service Pack 1 i aktualizacji KB2533623 (lub późniejszej KB3063858). Jeśli program się nie uruchamia, najpierw je zainstaluj. W Windows 7 i 8 przygotowanie do włączania przez sieć może być niepełne; wtedy wykonaj [kroki ręcznie](#włączanie-komputerów-przez-sieć).

### Uruchomienie bez instalacji

Wymagany jest [Python 3.8+](https://www.python.org/downloads/) z zaznaczoną opcją **Add Python to PATH**. Bez dodatkowych pakietów działa tylko przesyłanie plików:

```
pip install sv-ttk pillow cryptography pystray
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

1. Na swoim laptopie otwórz **Ustawienia → Szablon dla pracowni**, ustaw kod PIN i folder na pliki, wybierz „Tylko pliki” lub „Pliki i sterowanie”, kliknij **Utwórz…** i wybierz pendrive. W folderze `PC Class` pojawią się instalator, `install.bat` i plik ustawień.
2. Na każdym komputerze uruchom `install.bat`. Program zainstaluje się bez okien instalatora, przejmie ustawienia i od razu będzie czekał na pliki.

Przy pierwszej instalacji Windows raz poprosi o zgodę administratora, aby dodać program do zapory. Instaluj na koncie Windows, z którego korzystają uczniowie. Opcja „Przygotuj komputery do włączania przez sieć” ustawia Windows pod [Wake-on-LAN](#włączanie-komputerów-przez-sieć). Aby zmienić PIN na wszystkich komputerach, utwórz nowy szablon i ponownie uruchom `install.bat`.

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

## Tryb „Pracownia”

Przełącznik u góry: **Pliki** to samo przesyłanie, **Pracownia** pokazuje ekrany wszystkich komputerów i proste polecenia.

- Wszystkie ekrany naraz; dwukrotne kliknięcie otwiera ekran w pełnym rozmiarze (tylko podgląd)
- **Odśwież**: połącz się ponownie ze wszystkimi komputerami i znajdź nowe, gdy zniknie połączenie lub brakuje komputera
- **Otwórz**: link w nowym oknie Chrome (gdy go nie ma — Edge) na wierzchu wszystkich aplikacji lub program z listy na wybranych komputerach
- **Pliki**: wyślij na wybrane komputery lub [zbierz prace](#zbieranie-prac-uczniów)
- **Zablokuj**: ekran zakrywa losowy drzemiący pikselowy potworek, Twój napis albo sam kolor (wybór w ustawieniach)
- **Mój ekran**: wybrane komputery widzą Twój ekran — na pełnym ekranie (uczniowie tylko patrzą) lub w oknie (mogą powtarzać kroki). Program pyta za każdym razem, dopóki nie zaznaczysz „Nie pytaj więcej”
- **Wiadomość**: krótki tekst na środku ekranu i minutnik w rogu, który na końcu pokazuje „Czas minął”
- **Zasilanie**: [włącz](#włączanie-komputerów-przez-sieć), uruchom ponownie, wyłącz, zamknij wszystkie programy lub zaktualizuj PC Class. Przy zamykaniu program z niezapisaną pracą zapyta ucznia, czy ją zapisać
- **Zmień nazwę**: prawy przycisk myszy na ekranie. Nazwę widzi tylko nauczyciel, nazwa komputera w Windows się nie zmienia
- **Zamień miejscami**: przeciągnij jeden ekran na drugi

Aby komputery pojawiły się tutaj, zainstaluj na nich [szablon](#szablon-dla-pracowni) z opcją **Pliki i sterowanie**. Przy opcji „Tylko pliki” ekran nigdy nie jest przesyłany.

### Zbieranie prac uczniów

1. Wybierz komputery i kliknij **Pliki → Zbierz prace…**.
2. Wskaż, skąd wziąć pliki: Pulpit, Dokumenty lub inny folder. „Tylko dzisiejsze pliki” zostawia te utworzone lub zmienione dzisiaj według zegara komputera ucznia.
3. Kliknij **Zbierz**. Powstanie folder z datą i godziną, a w nim osobny folder dla każdego komputera.

Pliki pozostają na komputerach uczniów. Skróty i pliki systemowe nie są kopiowane. Przesyłanie jest szyfrowane.

### Włączanie komputerów przez sieć

Program wysyła sygnał Wake-on-LAN, a karta sieciowa włącza komputer. Trzeba to ustawić raz na każdym komputerze.

**1. BIOS.** Włącz komputer i od razu naciskaj Del lub F2 (HP: F10, Lenovo: F1 lub F2). W sekcji zasilania włącz wybudzanie przez sieć i wyłącz głębokie oszczędzanie energii:

| Producent | Włącz | Wyłącz |
|---|---|---|
| ASUS | Advanced → APM Configuration → Power On By PCI-E | ErP |
| MSI | Wake Up Event Setup → Resume By PCI-E Device | ErP Ready |
| Gigabyte | Wake on LAN | ErP |
| Dell | Power Management → Wake on LAN: LAN Only | Deep Sleep Control |
| HP | Wake On LAN | S5 Maximum Power Savings |
| Lenovo | Power → Wake on LAN | Enhanced Power Saving Mode |

Nazwy zależą od modelu. Zapisz zmiany klawiszem F10.

**2. Windows.** Utwórz [szablon](#szablon-dla-pracowni) z zaznaczoną opcją „Przygotuj komputery do włączania przez sieć”, uruchom `install.bat` i zrestartuj komputer. Albo ręcznie:

- Panel sterowania → Opcje zasilania → Wybierz działanie przycisków zasilania → wyłącz szybkie uruchamianie;
- Menedżer urządzeń → Karty sieciowe → Twoja karta → Zarządzanie energią → zezwól urządzeniu na wznawianie pracy komputera;
- na karcie Zaawansowane ustaw Wake on Magic Packet (i Shutdown Wake-On-Lan, jeśli jest) na Enabled.

**3. PC Class.** Otwórz raz „Pracownię”, gdy wszystkie komputery są włączone: program zapamięta ich karty sieciowe. Potem używaj **Zasilanie → Włącz**. Jeśli nie wybrano żadnego wyłączonego komputera, włączą się wszystkie.

Warto wiedzieć:

- Komputer musi być podłączony kablem. Wyłączony komputer zwykle nie wybudza się przez Wi-Fi.
- Laptop nauczyciela może być w Wi-Fi tej samej sieci. Jeśli punkt dostępu blokuje sygnał, włącz ręcznie jeden komputer: PC Class przekaże sygnał przez niego.
- Komputer pojawi się w „Pracowni” po zalogowaniu do Windows. Jeśli jest hasło, ktoś musi je wpisać.
- Po odcięciu prądu niektóre komputery nie wybudzają się, dopóki raz nie włączy się ich ręcznie.
- Nie każdy komputer potrafi się włączyć ze stanu pełnego wyłączenia: zależy to od płyty i karty sieciowej.

### Prywatność i bezpieczeństwo

- Gdy nauczyciel zaczyna patrzeć, uczeń przez kilka sekund widzi napis „Nauczyciel widzi ekran” (najwyżej raz na 45 minut). Potem przypomina o tym podpowiedź ikony obok zegara. Poinformuj uczniów i rodziców, że w pracowni działa taki program.
- Sterować można tylko z komputera, na którym utworzono szablon: klucz nauczyciela jest w `%APPDATA%\PcTransfer\teacher.key` i nie trafia na pendrive. Nie udostępniaj tego pliku. Jeśli zginie, utwórz nowy szablon i zainstaluj go na wszystkich komputerach.
- Ekrany, polecenia i zebrane prace są szyfrowane. Pliki, które rozsyłasz, są przesyłane bez szyfrowania.
- Nauczyciel może kopiować pliki z komputerów, na których dozwolono sterowanie. Uprzedź o tym uczniów.
- Uczeń nie zamknie programu bez kodu PIN, ale może zakończyć go w Menedżerze zadań. Komputer zniknie wtedy z „Pracowni”.
- Blokada pomaga zwrócić uwagę, ale nie jest zabezpieczeniem: Ctrl+Alt+Del działa. Po utracie połączenia ekran odblokuje się sam po około 10–40 sekundach. Pokaz Twojego ekranu również zatrzyma się sam.

## Ustawienia

| Ustawienie | Opis |
|---|---|
| Język | Ukraiński, angielski lub polski |
| Motyw | Jasny, ciemny lub zgodny z Windows |
| Folder na odebrane pliki | Gdzie zapisywane są pliki z zwykłego przesyłania |
| Grupowy kod PIN | Stały kod, z którym komputer odbiera pliki. Domyślny to `1234`. Jeśli pole jest puste, za każdym razem pokazywany jest losowy kod |
| Pokaz Twojego ekranu | Pytaj za każdym razem, zawsze pełny ekran lub zawsze w oknie |
| Chroń ustawienia tym kodem PIN | Ustawienia można zmienić dopiero po wpisaniu kodu PIN, a na ekranie Odbierz kod jest ukryty |
| Uruchamiaj odbiór razem z Windows | Program startuje w tle i czeka na pliki. Krzyżyk chowa okno do ikony obok zegara, a „Zakończ” w menu ikony zamyka program (przy ochronie po podaniu kodu PIN) |

Ustawienia są zapisywane w `%APPDATA%\PcTransfer\settings.json`.

Karta **O programie** pokazuje wersję i autora, linki do GitHuba oraz przycisk sprawdzania aktualizacji. Aplikacja sprawdza aktualizacje też samodzielnie (najwyżej co 6 godzin) i pokazuje baner u góry okna.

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
| Komputer nie włącza się z „Pracowni” | Sprawdź BIOS, szybkie uruchamianie i kabel według [instrukcji](#włączanie-komputerów-przez-sieć). Czy dioda sieci świeci przy wyłączonym komputerze? Jeśli nie, karta nie ma zasilania: wyłącz ErP w BIOS-ie. |
| Niektóre pliki zostały pominięte | Plik był otwarty w innym programie albo brak dostępu. Zamknij programy i wyślij ponownie. |

## Budowanie instalatora

### Automatycznie na GitHubie

Utwórz wydanie z nowym tagiem (np. `v1.2.0`) na stronie **Releases** albo wyślij tag:

```
git tag v1.2.0
git push --tags
```

GitHub Actions zbuduje `PC-Class-Setup.exe` i dołączy go do wydania. Aby przetestować kompilację bez wydania, otwórz **Actions → Build installer → Run workflow** (plik pojawi się w sekcji Artifacts).

### Lokalnie

1. Zainstaluj Python i [Inno Setup 6](https://jrsoftware.org/isdl.php) (lub `winget install JRSoftware.InnoSetup`).
2. Uruchom `build.bat`.

Lokalnie powstaje tylko wersja główna, a wersję dla starszych Windows (Python 3.8, 32 bity) dodaje GitHub Actions.

Wynik: `dist\pc-transfer.exe` (aplikacja) i `Output\PC-Class-Setup.exe` (instalator).

Niektóre programy antywirusowe podejrzewają pliki wykonywalne zbudowane przez PyInstaller. W takim wypadku dodaj plik do wyjątków.

## Szczegóły techniczne

- Przesyłanie plików: TCP, port `50505`
- Wyszukiwanie: rozgłoszenie UDP, port `50506`
- Włączanie komputerów: UDP, port `9`, magiczny pakiet
- Ekrany i polecenia: TCP i UDP, port `50507`, Ed25519 + X25519 + ChaCha20-Poly1305
- Pliki nie są szyfrowane, więc używaj aplikacji tylko we własnej, zaufanej sieci
- Pliki systemowe `desktop.ini` i `Thumbs.db` nie są przesyłane
- Python: `pc_transfer.py` (aplikacja), `classroom.py` (ekrany i polecenia) i `monster.py` (potworki)

## Pliki repozytorium

| Plik | Przeznaczenie |
|---|---|
| `pc_transfer.py` | Aplikacja |
| `classroom.py` | Ekrany i polecenia, szyfrowanie |
| `monster.py` | Drzemiące pikselowe potworki na zablokowanym ekranie |
| `app.ico` | Ikona aplikacji i instalatora |
| `installer.iss` | Skrypt instalatora Inno Setup |
| `build.bat` | Lokalna kompilacja pliku .exe i instalatora |
| `.github/workflows/build.yml` | Automatyczna kompilacja na GitHubie |
| `screenshots/` | Obrazy do tego README |
| `THIRD_PARTY_NOTICES.md` | Licencje komponentów zewnętrznych (ikony Lucide) |

## Podziękowania

Ikony: [Lucide](https://lucide.dev), licencja ISC. Zobacz [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
