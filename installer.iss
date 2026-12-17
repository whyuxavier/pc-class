; Data Transfer / Перенесення даних — installer (Inno Setup 6)
; Build: build.bat or GitHub Actions. Version can be passed: ISCC /DAppVersion=1.2.0 installer.iss

#ifndef AppVersion
  #define AppVersion "1.5.0"
#endif
#define AppExe "pc-transfer.exe"

[Setup]
AppId={{FCC93FA2-B9F9-4094-BD9B-C0DE370C7B48}
AppName={cm:AppName}
AppVersion={#AppVersion}
AppPublisher=whyuxavier
AppPublisherURL=https://github.com/whyuxavier/pc-transfer
DefaultDirName={autopf}\PcTransfer
DefaultGroupName={cm:AppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=Output
OutputBaseFilename=PcTransfer-Setup
SetupIconFile=app.ico
UninstallDisplayIcon={app}\{#AppExe}
UninstallDisplayName={cm:AppName}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesInstallIn64BitMode=x64compatible
ShowLanguageDialog=auto

[Languages]
Name: "ukrainian"; MessagesFile: "compiler:Languages\Ukrainian.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"
Name: "polish"; MessagesFile: "compiler:Languages\Polish.isl"

[CustomMessages]
ukrainian.AppName=Перенесення даних
english.AppName=Data Transfer
polish.AppName=Przenoszenie danych

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "dist\{#AppExe}"; DestDir: "{app}"; Flags: ignoreversion
; classroom template next to the installer (if any): the app applies and removes it on first launch
Source: "{src}\pc-transfer-template.json"; DestDir: "{userappdata}\PcTransfer"; DestName: "template.json"; Flags: external skipifsourcedoesntexist ignoreversion

[Icons]
Name: "{autoprograms}\{cm:AppName}"; Filename: "{app}\{#AppExe}"
Name: "{autodesktop}\{cm:AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Registry]
; the app itself writes this value when "Start receiving with Windows" is on; remove it on uninstall
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: none; ValueName: "PcTransfer"; Flags: uninsdeletevalue

[Run]
Filename: "{app}\{#AppExe}"; Description: "{cm:LaunchProgram,{cm:AppName}}"; Flags: nowait postinstall skipifsilent
; after a silent update started from the app, launch it again
Filename: "{app}\{#AppExe}"; Flags: nowait; Check: WizardSilent
