# PC Class

**English** · [Українська](README.uk.md)

Formerly PC-Transfer. A small Windows app that shows the screens of classroom PCs, opens links and programs on them and moves folders and files between computers on a local network (Wi-Fi or Ethernet): from an old laptop to a new PC, or from a teacher's laptop to every computer in a classroom at once.

![Classroom](screenshots/classroom.png)

## Features

- A menu on the left: the lesson (Classroom, Send files, Collect work, Receive) and setup (PC template, Getting started)
- **Send files → To one PC**: transfer standard folders (Desktop, Documents, Downloads, Pictures, Music, Videos), any other folders and separate files to another PC
- **Receive**: the PC shows a 4-digit code; transfers are accepted only with that code
- **Send files → To several PCs**: deliver one folder to many PCs at once. The laptop sends the data only once, and the PCs forward it to each other over the LAN
- Automatic discovery of computers on the network, plus manual IPs and ranges (`192.168.1.21-30`)
- A list of installed programs, saved as a text file, so you know what to reinstall on the new PC
- "Put standard folders into this PC's own folders": Documents go to Documents, Desktop to Desktop, even if the two PCs use different Windows languages or OneDrive. Existing files are never overwritten; identical ones are skipped
- PC control: turn on over the network (Wake-on-LAN), shut down, restart, close all apps
- Collect students' work from all PCs, a separate folder for each
- Progress, speed and time remaining, with file modification dates preserved
- Ukrainian and English interface, light, dark or system theme
- Optional start with Windows, so classroom PCs are always ready to receive
- Classroom template: set the PIN, folder and autostart once and install them on every PC from a USB drive
- Update notifications: when a new release appears on GitHub, the app offers to download and install it in one click

## Screenshots

| First start | Getting started |
|---|---|
| ![First start](screenshots/start.png) | ![Getting started](screenshots/guide.png) |
| **Send to one PC** | **Receive** |
| ![Send](screenshots/send.png) | ![Receive](screenshots/receive.png) |
| **Send to several PCs** | **Settings** |
| ![Send to several PCs](screenshots/group.png) | ![Settings](screenshots/settings.png) |

## Installation

1. Download **PC-Class-Setup.exe** from [Releases](https://github.com/whyuxavier/pc-class/releases).
2. Run it on every computer. No administrator rights are required.
3. Open **PC Class** from the desktop or the Start menu.

Windows or your antivirus may show a warning. It does not mean that a virus was found: [why it happens and what to do](#windows-or-an-antivirus-blocks-the-app).

To uninstall, use Settings → Apps → PC Class.

### Windows or an antivirus blocks the app

PC Class contains no viruses. Protection software stops it because it does not know the app, not because it found a threat:

- **No digital signature.** This is a paid certificate that confirms the author. Without it Windows says “Unknown publisher”.
- **The app is new.** Protection software trusts files that thousands of people have already downloaded.
- **It controls other PCs.** Teachers need screen viewing, locking and starting programs, but some malware behaves the same way, so antivirus programs look more closely.

You can check it yourself:

- all the code is open in this repository, and GitHub builds the installer from it ([build log](https://github.com/whyuxavier/pc-class/actions));
- the app works on the local network and contacts only GitHub on the internet, to look for updates;
- the file's checksum must match the one shown next to it in [Releases](https://github.com/whyuxavier/pc-class/releases): `certutil -hashfile PC-Class-Setup.exe SHA256`;
- [VirusTotal](https://www.virustotal.com) checks the file with dozens of antivirus engines. One or two doubts out of many usually mean a false alarm.

Download PC Class only from this repository. If the file came from elsewhere, the checksum differs or the antivirus names a specific virus, do not run it and tell us in [Issues](https://github.com/whyuxavier/pc-class/issues).

**The blue “Windows protected your PC” window (SmartScreen).** Click **More info → Run anyway**.

**Smart App Control, Windows 11 only.** It blocks unsigned apps and has no “Run anyway” button. Windows offers no exception for a single app, so PC Class will run only with this feature turned off:

1. Open **Windows Security → App & browser control → Smart App Control settings**.
2. Choose **Off** and run the installer again.

Before you turn it off: the PC loses one layer of protection against unknown apps, although Windows antivirus and SmartScreen keep working. On school PCs, agree it with whoever is responsible for them. An updated Windows 11 lets you turn the feature on again; older versions need Windows to be reinstalled. Once on, it may block PC Class again.

**Avast or AVG: a suspicious file message, then “Error 5: Access is denied”.** The antivirus held the installer while checking it, so the installation stopped:

1. Close the error and wait for the result. It usually takes a few minutes, sometimes a few hours.
2. Run `PC-Class-Setup.exe` (or `install.bat` from the USB drive) again.
3. If Avast still blocks it, add exceptions: **Menu → Settings → General → Exceptions → Add exception**. You need the file `PC-Class-Setup.exe` and the folder `%LOCALAPPDATA%\Programs\PcTransfer`.

**Another antivirus (ESET, Norton, Avira and so on).** The order is the same: wait for the check to finish, run the installer again and, if that does not help, exclude the same file and folder. If the file is in quarantine, restore it. There is no need to turn the antivirus off completely.

In a classroom, install on one PC first to see how its protection reacts before you go round the rest.

### Older Windows versions

There is one installer for everyone; it picks the right build itself.

| Windows | Works? |
|---|---|
| 10, 11 (64-bit) | Yes, the main build |
| 7 SP1, 8, 8.1 and any 32-bit version from 7 | Test build: the same features, but not yet checked on real old PCs. Tell us in [Issues](https://github.com/whyuxavier/pc-class/issues) how it works for you |
| XP, Vista | No: the libraries the app needs do not support them |

Windows 7 needs Service Pack 1 and update KB2533623 (or the later KB3063858). If the app does not start, install them first. On Windows 7 and 8 the network wake-up preparation may be incomplete; then follow the [manual steps](#turning-pcs-on-over-the-network).

### Running without installing

Requires [Python 3.8+](https://www.python.org/downloads/) with **Add Python to PATH** checked. File transfer needs `cryptography`; Classroom also needs `pillow`:

```
pip install sv-ttk pillow cryptography pystray
python pc_class.py
```

## How to use

### One PC to another

1. On the **new PC**, click **Receive**. A 4-digit code appears.
2. On the **old PC**, open **Send files → To one PC**:
   - tick the folders you need, or add your own with the folder and file buttons;
   - click the search button and pick the new PC (or type its IP, shown on the new PC's screen);
   - enter the code and click **Send**.
3. Wait for "Done". On the new PC, click the folder button to open the received files.

By default, files are saved to `Transferred data\<old PC name>` in the user folder. You can change this in Settings.

### Classroom template

To avoid setting up every PC by hand:

1. On your laptop, open **PC template** in the menu, set the PIN and the folder for files, choose “Files only” or “Files and control”, click **Create…** and choose a USB drive. The `PC Class` folder will contain the installer, `install.bat` and a settings file.
2. Run `install.bat` on every PC. The app installs without installer windows, takes the settings and starts waiting for files.

On the first install Windows asks for administrator permission once, to add the app to the firewall. Install under the Windows account that students use. “Prepare the PCs to be turned on over the network” sets Windows up for [Wake-on-LAN](#turning-pcs-on-over-the-network). To change the PIN on all PCs, create a new template and run `install.bat` again.

The settings file contains the PIN, so do not leave the drive with students. Settings protection stops casual changes; it does not replace Windows account restrictions.

### One folder to many PCs (classroom)

1. Every classroom PC needs the same **group PIN** and **Receive** open. The easiest way is the [template](#classroom-template). Without it the default code `1234` is used; you can change it in **Settings** at the bottom of the menu.
2. On your laptop, open **Send files → To several PCs**:
   - add the folder or files;
   - choose where to put them on each PC: Desktop, Documents or another folder such as `C:\Lesson`;
   - click search to find the PCs, or add IPs or a range;
   - click **Send**. PCs with your template need no PIN; for the others enter the group code.

With a PIN, files are accepted only in the receiving folder, Desktop and Documents. Only a teacher with the key can send to other folders such as `C:\Lesson`.
3. Each row shows the status of its PC: percentage, "done" or the error.

How it works: the laptop sends the data to the first PC only. That PC splits the remaining list in two and forwards the files to two more PCs, and so on. Your Wi-Fi carries the data once, and the rest travels at wired LAN speed. If a PC is off or has a different code, it is marked with an error and the others still receive the files.

## Classroom mode

The app opens on **Classroom**: the screens of all PCs and simple commands. PCs you have already added connect by themselves, and new ones are searched for right away. If there are none yet, **Getting started** in the menu shows the four steps. The ≡ button collapses the menu to icons and leaves more room for the screens.

- All screens at once; double-click opens one at full size (view only)
- **Refresh** (**Find PCs** while the list is empty): reconnect to all PCs and find new ones when a connection drops or a PC is missing
- **Open**: a link in a new Chrome window (Edge if there is no Chrome) on top of all apps, or a program from the list on the selected PCs
- **Files**: send to the selected PCs or [collect work](#collecting-students-work)
- **Lock**: the screen is covered by a random dozing pixel monster, your own text or a plain colour (chosen in the settings)
- **My screen**: the selected PCs see your screen, either full screen (students only watch) or in a window (they can follow along). The app asks every time until you tick “Don't ask again”
- **Message**: a short text in the middle of the screen and a countdown timer in the corner that ends with “Time is up”
- **Internet**: turn it off for a set time or leave only allowed sites, for example during a test. It comes back by itself when the time is up. The limit works for browsers and programs that use the Windows proxy; a VPN in the browser may get around it
- **Power**: [turn on](#turning-pcs-on-over-the-network), restart, shut down, close all apps or update PC Class. When apps are closed, those with unsaved work ask the student whether to save it
- **Rename**: right-click a screen. Only the teacher sees the name; the Windows name of the PC does not change
- **Swap places**: drag one screen onto another

To make PCs appear here, install a [template](#classroom-template) with **Files and control** on them. With "Files only" the screen is never transmitted.

### Collecting students' work

1. Open **Collect work** in the menu and tick the PCs, or select them in Classroom and click **Files → Collect work**.
2. Choose where to take the files from: Desktop, Documents or another folder. “Only today's files” keeps those created or changed today by the student PC's clock.
3. Click **Collect**. You get a folder named with the date and time, with a separate folder for each PC inside.

By default the files stay on the student PCs. With “Move to Recycle Bin” the app removes only those you already have a copy of.

To check the work first, keep it on the PCs, then click **Remove from students' PCs…** and choose the collection. Exactly the collected files go to the Recycle Bin; files changed since then stay. It works the next day too, and PCs that are off can be cleaned later.

Shortcuts and system files are not copied. The transfer is encrypted.

### Turning PCs on over the network

The app sends a Wake-on-LAN signal and the network card turns the PC on. This needs to be set up once on each PC.

**1. BIOS.** Turn the PC on and immediately press Del or F2 (HP: F10, Lenovo: F1 or F2). In the power section, enable wake-up over the network and disable deep power saving:

| Manufacturer | Enable | Disable |
|---|---|---|
| ASUS | Advanced → APM Configuration → Power On By PCI-E | ErP |
| MSI | Wake Up Event Setup → Resume By PCI-E Device | ErP Ready |
| Gigabyte | Wake on LAN | ErP |
| Dell | Power Management → Wake on LAN: LAN Only | Deep Sleep Control |
| HP | Wake On LAN | S5 Maximum Power Savings |
| Lenovo | Power → Wake on LAN | Enhanced Power Saving Mode |

Names depend on the model. Press F10 to save.

**2. Windows.** Create a [template](#classroom-template) with “Prepare the PCs to be turned on over the network” ticked, run `install.bat` and restart the PC. Or do it by hand:

- Control Panel → Power Options → Choose what the power buttons do → turn off Fast Startup;
- Device Manager → Network adapters → your card → Power Management → allow this device to wake the computer;
- on the Advanced tab, set Wake on Magic Packet (and Shutdown Wake-On-Lan, if present) to Enabled.

**3. PC Class.** Open Classroom once while all PCs are on, so the app remembers their network cards. After that use **Power → Turn on**. If no switched-off PC is selected, all of them are turned on.

Good to know:

- The PC must be connected by cable. A PC that is off usually does not wake over Wi-Fi.
- The teacher's laptop can be on Wi-Fi in the same network. If the access point blocks the signal, turn one PC on by hand: PC Class passes the signal on through it.
- A PC appears in Classroom after someone signs in to Windows. If there is a password, it has to be typed in.
- After a power cut some PCs do not wake until they are turned on by hand once.
- Not every PC can wake from a full shutdown: it depends on the motherboard and the network card.

### Privacy and security

- When the teacher starts watching, the student sees "The teacher can see this screen" for a few seconds (at most once every 45 minutes). After that the tooltip of the icon near the clock says so. Let students and parents know that the classroom uses such a program.
- Only a laptop that has the teacher's key can control the PCs. The key is never copied to the template drive. To work from a second laptop or together with another teacher, open **Settings → Teacher's key → Save to a file**, then **Load from a file** on the other laptop. The key file is not encrypted and gives full control of the class, so keep it away from students. If it gets into the wrong hands, delete `teacher.key` in `%APPDATA%\PcTransfer`, make a new template (it gets a new key) and install it on all PCs.
- Screens, commands and all files are encrypted. The PIN is never sent over the network, and after 5 wrong tries the PC pauses: a minute at first, longer each time.
- The teacher can copy files from PCs where control is allowed. Let students know.
- A student cannot quit the app without the PIN but can end it in Task Manager. It then starts again in a few seconds, and the PC's screen in Classroom shows when it was closed. If both the app and its second process are ended, the PC goes offline marked “The connection was suddenly lost”.
- Locking helps get attention but is not a security barrier: Ctrl+Alt+Del works. If the connection to the laptop is lost, the screen unlocks by itself in about 10–40 seconds. Sharing your screen stops by itself too.

## Settings

| Setting | Description |
|---|---|
| Language | Ukrainian or English |
| Theme | Light, dark or as in Windows |
| Folder for received files | Where files from a regular transfer are saved |
| Group PIN | A fixed code the PC accepts files with. The default is `1234`. If empty, a random code is shown each time |
| Sharing your screen | Ask every time, always full screen or always in a window |
| Protect settings with this PIN | Settings can be changed only after entering the PIN, and the code is hidden on the Receive screen |
| Start receiving with Windows | The app starts in the background and waits for files. The close button hides the window to an icon near the clock; “Quit” in the icon menu closes the app (after the PIN if protected) |

Settings are stored in `%APPDATA%\PcTransfer\settings.json`.

The **About** tab shows the version and author, links to GitHub and a button to check for updates. The app also checks for updates on its own (at most every 6 hours) and shows a banner at the top of the window.

## Network notes

### Firewall

On first launch, Windows asks whether to allow network access. Allow it for **private networks**. If the network is marked as Public, switch it to Private: Settings → Network & internet → Wi-Fi or Ethernet → Network profile type.

### Direct cable connection

Two computers can be connected with a regular Ethernet cable without a router. This is the fastest option, up to ~110 MB/s on gigabit adapters.

- After connecting, wait about a minute while Windows assigns addresses (`169.254.x.x`).
- If search finds nothing, set addresses manually in the Ethernet adapter settings: `192.168.10.1` on one PC, `192.168.10.2` on the other, mask `255.255.255.0`. Then enter the IP manually.
- If Wi-Fi is also on, use the cable IP address.

### School networks

- Wi-Fi and wired PCs may be in different subnets. Broadcast discovery does not cross subnets, so add IPs or a range manually.
- Some access points isolate Wi-Fi clients. In that case a laptop on Wi-Fi cannot reach the PCs; connect it with a cable.

## Testing on one computer

1. Run the app twice.
2. In the first window, click **Receive**.
3. In the second window, open **Send files → To one PC**, untick the standard folders, add a small test folder, enter `127.0.0.1` and the code from the first window.

## Troubleshooting

| Problem | What to do |
|---|---|
| Search finds nothing | Make sure **Receive** is open on the other PC and both are on the same network. Enter the IP manually. |
| "Could not connect" | Allow the app in the firewall and set the network type to Private. |
| "Wrong code" | Enter the code currently shown on the other PC (or the same group code on all PCs). |
| "Could not open the port" | The app is already running in Receive mode on this PC (possibly minimized). Close the extra window. |
| A PC does not turn on from Classroom | Check the BIOS, Fast Startup and the cable using the [guide](#turning-pcs-on-over-the-network). Is the network light on while the PC is off? If not, the card has no power: disable ErP in the BIOS. |
| “Error 5: Access is denied” during installation | The antivirus is holding the installer. Wait for the check to finish and run it again: [details](#windows-or-an-antivirus-blocks-the-app). |
| `install.bat` says “Installation failed” | This is usually protection software too. Run `PC-Class-Setup.exe` from the same folder by hand to see the reason. |
| A PC is on but its screen is not there yet | This is normal: Windows has to start, sign in and launch PC Class. Wait about a minute or click **Refresh**. |
| Some files were skipped | A file was open in another program or access was denied. Close the programs and send again. |

## Building the installer

### Automatically on GitHub

Create a release with a new tag (for example `v1.2.0`) on the **Releases** page, or push a tag:

```
git tag v1.2.0
git push --tags
```

GitHub Actions builds `PC-Class-Setup.exe` and attaches it to the release. To test a build without a release, open **Actions → Build installer → Run workflow** (the file appears under Artifacts).

### Locally

1. Install Python and [Inno Setup 6](https://jrsoftware.org/isdl.php) (or `winget install JRSoftware.InnoSetup`).
2. Run `build.bat`.

A local build makes only the main version; the build for older Windows (Python 3.8, 32-bit) is added by GitHub Actions.

Result: `dist\pc-transfer.exe` (the app) and `Output\PC-Class-Setup.exe` (the installer).

Some antivirus programs are suspicious of executables built with PyInstaller: [what to do](#windows-or-an-antivirus-blocks-the-app).

## Technical details

- File transfer: TCP, port `50505`, teacher's key (Ed25519) or PIN (CPace over X25519), then ChaCha20-Poly1305. Versions before 2.3.2 cannot exchange files with it: update all PCs together
- Discovery: UDP broadcast, port `50506`
- Turning PCs on: UDP, port `9`, magic packet
- Screens and commands: TCP and UDP, port `50507`, Ed25519 + X25519 + ChaCha20-Poly1305
- Service files `desktop.ini` and `Thumbs.db` are not transferred
- Python: `pc_class.py` (the app), `classroom.py` (screens and commands), `secure.py` (file protection), `internet.py` (internet limits), `watchdog.py` (restart after a forced close), `errors.py` (error explanations) and `monster.py` (monsters)

## Repository files

| File | Purpose |
|---|---|
| `pc_class.py` | The app |
| `classroom.py` | Screens and commands, encryption |
| `secure.py` | File protection: PIN, teacher's key, encryption |
| `internet.py` | Internet limits |
| `watchdog.py` | Brings the app back after a forced close |
| `errors.py` | Plain-language errors |
| `monster.py` | Dozing pixel monsters for locked screens |
| `app.ico` | App and installer icon |
| `installer.iss` | Inno Setup installer script |
| `build.bat` | Local build of the .exe and the installer |
| `.github/workflows/build.yml` | Automatic build on GitHub |
| `screenshots/` | Images for this README |
| `THIRD_PARTY_NOTICES.md` | Licenses of third-party components (Lucide icons) |

## Credits

Icons: [Lucide](https://lucide.dev), ISC License. See [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

## License

[MIT](LICENSE) © Oleksandr Mrochko. Third-party components keep their own licenses: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
