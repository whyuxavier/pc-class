; PC Class (раніше PC-Transfer) — installer (Inno Setup 6)
; Build: build.bat or GitHub Actions. Version can be passed: ISCC /DAppVersion=1.2.0 installer.iss

#ifndef AppVersion
  #define AppVersion "2.3.0"
#endif
#define AppExe "pc-transfer.exe"

[Setup]
AppId={{FCC93FA2-B9F9-4094-BD9B-C0DE370C7B48}
AppName=PC Class
AppVersion={#AppVersion}
AppPublisher=whyuxavier
AppPublisherURL=https://github.com/whyuxavier/pc-class
DefaultDirName={autopf}\PcTransfer
DefaultGroupName=PC Class
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=Output
OutputBaseFilename=PC-Class-Setup
SetupIconFile=app.ico
UninstallDisplayIcon={app}\{#AppExe}
UninstallDisplayName=PC Class
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesInstallIn64BitMode=x64compatible
ShowLanguageDialog=auto
; the app hides to the tray instead of closing, so Restart Manager cannot close it: PrepareToInstall stops it
CloseApplications=force

[Languages]
Name: "ukrainian"; MessagesFile: "compiler:Languages\Ukrainian.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"
Name: "polish"; MessagesFile: "compiler:Languages\Polish.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
#if FileExists("dist-legacy\" + AppExe)
; two builds in one installer: Python 3.12 (64-bit, Windows 10+) and Python 3.8 (32-bit, Windows 7 SP1, 8, 8.1)
Source: "dist\{#AppExe}"; DestDir: "{app}"; Flags: ignoreversion; Check: not UseLegacy
Source: "dist-legacy\{#AppExe}"; DestDir: "{app}"; Flags: ignoreversion; Check: UseLegacy
#else
Source: "dist\{#AppExe}"; DestDir: "{app}"; Flags: ignoreversion
#endif
; classroom template next to the installer (if any): the app applies and removes it on first launch
Source: "{src}\pc-transfer-template.json"; DestDir: "{userappdata}\PcTransfer"; DestName: "template.json"; Flags: external skipifsourcedoesntexist ignoreversion

[InstallDelete]
; shortcuts with the names used before version 2.0
Type: files; Name: "{autoprograms}\Перенесення даних.lnk"
Type: files; Name: "{autoprograms}\Data Transfer.lnk"
Type: files; Name: "{autoprograms}\Przenoszenie danych.lnk"
Type: files; Name: "{autodesktop}\Перенесення даних.lnk"
Type: files; Name: "{autodesktop}\Data Transfer.lnk"
Type: files; Name: "{autodesktop}\Przenoszenie danych.lnk"

[Icons]
Name: "{autoprograms}\PC Class"; Filename: "{app}\{#AppExe}"
Name: "{autodesktop}\PC Class"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Registry]
; the app itself writes this value when "Start receiving with Windows" is on; remove it on uninstall
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: none; ValueName: "PcTransfer"; Flags: uninsdeletevalue

[Run]
Filename: "{app}\{#AppExe}"; Description: "{cm:LaunchProgram,PC Class}"; Flags: nowait postinstall skipifsilent
; after a silent update started from the app, launch it again
Filename: "{app}\{#AppExe}"; Parameters: "--updated"; Flags: nowait; Check: WizardSilent

[Code]
// Old Windows and 32-bit PCs get the legacy build; /LEGACY=1 forces it (used in tests).
function UseLegacy: Boolean;
var
  V: TWindowsVersion;
begin
  GetWindowsVersionEx(V);
  Result := (V.Major < 10) or (not IsX64Compatible) or (ExpandConstant('{param:LEGACY|0}') = '1');
end;

// Before copying files: stop every running pc-transfer.exe of this user (the app in the tray,
// both PyInstaller processes, the copy that started this update) and wait until the exe is free.
// Without this the update fails with "DeleteFile failed; code 5. Access is denied".
function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  ExePath: String;
  ResultCode, I: Integer;
begin
  Result := '';
  ExePath := ExpandConstant('{app}\{#AppExe}');
  for I := 1 to 20 do
  begin
    Exec(ExpandConstant('{sys}\taskkill.exe'), '/F /IM {#AppExe}', '', SW_HIDE,
      ewWaitUntilTerminated, ResultCode);
    if not FileExists(ExePath) then
      Exit;
    if DeleteFile(ExePath) then
      Exit;
    Sleep(500);
  end;
end;
