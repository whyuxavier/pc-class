# PC Class

**English** · [Українська](README.uk.md) · [Polski](README.pl.md)

Formerly PC-Transfer. A small Windows app that shows the screens of classroom PCs, opens links and programs on them and moves folders and files between computers on a local network (Wi-Fi or Ethernet): from an old laptop to a new PC, or from a teacher's laptop to every computer in a classroom at once.

![Classroom](screenshots/classroom.png)

## Features

- **Send**: transfer standard folders (Desktop, Documents, Downloads, Pictures, Music, Videos), any other folders and separate files to another PC
- **Receive**: the PC shows a 4-digit code; transfers are accepted only with that code
- **Send to group**: deliver one folder to many PCs at once. The laptop sends the data only once, and the PCs forward it to each other over the LAN
- Automatic discovery of computers on the network, plus manual IPs and ranges (`192.168.1.21-30`)
- A list of installed programs, saved as a text file, so you know what to reinstall on the new PC
- "Put standard folders into this PC's own folders": Documents go to Documents, Desktop to Desktop, even if the two PCs use different Windows languages or OneDrive. Existing files are never overwritten; identical ones are skipped
- Progress, speed and time remaining, with file modification dates preserved
- Ukrainian, English and Polish interface, light, dark or system theme
- Optional start with Windows, so classroom PCs are always ready to receive
- Classroom template: set the PIN, folder and autostart once and install them on every PC from a USB drive
- Update notifications: when a new release appears on GitHub, the app offers to download and install it in one click

## Screenshots

| Send | Receive |
|---|---|
| ![Send](screenshots/send.png) | ![Receive](screenshots/receive.png) |
| **Send to group** | **Settings** |
| ![Send to group](screenshots/group.png) | ![Settings](screenshots/settings.png) |

## Installation

1. Download **PC-Class-Setup.exe** from [Releases](https://github.com/whyuxavier/pc-class/releases).
2. Run it on every computer. No administrator rights are required.
3. Open **PC Class** from the desktop or the Start menu.

Windows may show a SmartScreen warning because the app is not digitally signed. Click **More info → Run anyway**.

To uninstall, use Settings → Apps → PC Class.

### Running without installing

Requires [Python 3.9+](https://www.python.org/downloads/) with **Add Python to PATH** checked. Without extra packages only file transfer works:

```
pip install sv-ttk pillow cryptography pystray
python pc_transfer.py
```

## How to use

### One PC to another

1. On the **new PC**, click **Receive**. A 4-digit code appears.
2. On the **old PC**, click **Send**:
   - tick the folders you need, or add your own with the folder and file buttons;
   - click the search button and pick the new PC (or type its IP, shown on the new PC's screen);
   - enter the code and click **Send**.
3. Wait for "Done". On the new PC, click the folder button to open the received files.

By default, files are saved to `Transferred data\<old PC name>` in the user folder. You can change this in Settings.

### Classroom template

To avoid setting up every PC by hand:

1. On your laptop, open **Settings → Classroom template**, set the PIN and the folder for files, choose “Files only” or “Files and control”, click **Create…** and choose a USB drive. The `PC Class` folder will contain the installer, `install.bat` and a settings file.
2. Run `install.bat` on every PC. The app installs without installer windows, takes the settings and starts waiting for files.

On the first install Windows asks for administrator permission once, to add the app to the firewall. Install under the Windows account that students use. To change the PIN on all PCs, create a new template and run `install.bat` again.

The settings file contains the PIN, so do not leave the drive with students. Settings protection stops casual changes; it does not replace Windows account restrictions.

### One folder to many PCs (classroom)

1. Every classroom PC needs the same **group PIN** and **Receive** open. The easiest way is the [template](#classroom-template). Without it the default code `1234` is used; you can change it in **Settings** (gear icon).
2. On your laptop, open **Send to group**:
   - add the folder or files;
   - choose where to put them on each PC: Desktop, Documents or another folder such as `C:\Lesson`;
   - click search to find the PCs, or add IPs or a range;
   - enter the group code and click **Send**.
3. Each row shows the status of its PC: percentage, "done" or the error.

How it works: the laptop sends the data to the first PC only. That PC splits the remaining list in two and forwards the files to two more PCs, and so on. Your Wi-Fi carries the data once, and the rest travels at wired LAN speed. If a PC is off or has a different code, it is marked with an error and the others still receive the files.

## Classroom mode

The switch at the top: **Files** is transfer only, **Classroom** shows the screens of all PCs and simple commands.

- All screens at once; double-click opens one at full size (view only)
- **Refresh**: reconnect to all PCs and find new ones when a connection drops or a PC is missing
- **Open**: a link in a new Chrome window (Edge if there is no Chrome) on top of all apps, or a program from the list on the selected PCs
- **Files**: send to the selected PCs
- **Lock**: the screen is covered by a random dozing pixel monster, your own text or a plain colour (chosen in the settings)
- **My screen**: the selected PCs see your screen, either full screen (students only watch) or in a window (they can follow along). The app asks every time until you tick “Don't ask again”
- **Message**: a short text in the middle of the screen and a countdown timer in the corner that ends with “Time is up”
- **Power**: restart, shut down or update the app on the selected PCs
- **Rename**: right-click a screen. Only the teacher sees the name; the Windows name of the PC does not change
- **Swap places**: drag one screen onto another

To make PCs appear here, install a [template](#classroom-template) with **Files and control** on them. With "Files only" the screen is never transmitted.

### Privacy and security

- When the teacher starts watching, the student sees "The teacher can see this screen" for a few seconds (at most once every 45 minutes). After that the tooltip of the icon near the clock says so. Let students and parents know that the classroom uses such a program.
- Only the PC where the template was created can control the others: the teacher's key is stored in `%APPDATA%\PcTransfer\teacher.key` and is never copied to the USB drive. Do not share this file. If it is lost, create a new template and install it on all PCs.
- Screens and commands are encrypted. Files are transferred without encryption.
- A student cannot quit the app without the PIN but can end it in Task Manager. The PC then goes offline in Classroom.
- Locking helps get attention but is not a security barrier: Ctrl+Alt+Del works. If the connection to the laptop is lost, the screen unlocks by itself in about 10–40 seconds. Sharing your screen stops by itself too.

## Settings

| Setting | Description |
|---|---|
| Language | Ukrainian, English or Polish |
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
3. In the second window, click **Send**, untick the standard folders, add a small test folder, enter `127.0.0.1` and the code from the first window.

## Troubleshooting

| Problem | What to do |
|---|---|
| Search finds nothing | Make sure **Receive** is open on the other PC and both are on the same network. Enter the IP manually. |
| "Could not connect" | Allow the app in the firewall and set the network type to Private. |
| "Wrong code" | Enter the code currently shown on the other PC (or the same group code on all PCs). |
| "Could not open the port" | The app is already running in Receive mode on this PC (possibly minimized). Close the extra window. |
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

Result: `dist\pc-transfer.exe` (the app) and `Output\PC-Class-Setup.exe` (the installer).

Some antivirus programs are suspicious of executables built with PyInstaller. If that happens, add the file to exclusions.

## Technical details

- File transfer: TCP, port `50505`
- Discovery: UDP broadcast, port `50506`
- Screens and commands: TCP and UDP, port `50507`, Ed25519 + X25519 + ChaCha20-Poly1305
- Files are not encrypted, so use the app only on your own trusted network
- Service files `desktop.ini` and `Thumbs.db` are not transferred
- Python: `pc_transfer.py` (the app), `classroom.py` (screens and commands) and `monster.py` (monsters)

## Repository files

| File | Purpose |
|---|---|
| `pc_transfer.py` | The app |
| `classroom.py` | Screens and commands, encryption |
| `monster.py` | Dozing pixel monsters for locked screens |
| `app.ico` | App and installer icon |
| `installer.iss` | Inno Setup installer script |
| `build.bat` | Local build of the .exe and the installer |
| `.github/workflows/build.yml` | Automatic build on GitHub |
| `screenshots/` | Images for this README |
| `THIRD_PARTY_NOTICES.md` | Licenses of third-party components (Lucide icons) |

## Credits

Icons: [Lucide](https://lucide.dev), ISC License. See [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
