; PC Class (раніше PC-Transfer) — installer (Inno Setup 6)
; Build: build.bat or GitHub Actions. Version can be passed: ISCC /DAppVersion=1.2.0 installer.iss

#ifndef AppVersion
  #define AppVersion "2.3.2"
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

; plain words instead of "DeleteFile failed; code 5"
[Messages]
ukrainian.ErrorReplacingExistingFile=Не вдалося оновити файл PC Class: його тримає сама програма або антивірус.%n%nЗачекайте хвилину й натисніть «Спробувати знову». Якщо не допоможе, перезавантажте ПК і запустіть встановлення ще раз.%n%nПодробиці:
english.ErrorReplacingExistingFile=A PC Class file could not be updated: the app itself or an antivirus is holding it.%n%nWait a minute and press Try again. If that does not help, restart the PC and run Setup again.%n%nDetails:
ukrainian.ErrorCopying=Не вдалося скопіювати файл. Перевірте, чи вистачає місця на диску й чи не заблокував файл антивірус.%n%nПодробиці:
english.ErrorCopying=A file could not be copied. Check the free disk space and that the antivirus is not blocking the file.%n%nDetails:
ukrainian.ErrorCreatingTemp=Не вдалося створити файл у папці встановлення. Перевірте, чи вистачає місця на диску й чи не блокує його антивірус.%n%nПодробиці:
english.ErrorCreatingTemp=A file could not be created in the installation folder. Check the free disk space and the antivirus.%n%nDetails:
ukrainian.ErrorRenamingTemp=Не вдалося завершити копіювання: файл перевіряє антивірус. Зачекайте хвилину й натисніть «Спробувати знову».%n%nПодробиці:
english.ErrorRenamingTemp=Copying could not be finished: an antivirus is checking the file. Wait a minute and press Try again.%n%nDetails:

[CustomMessages]
ukrainian.StillBusy=PC Class ще працює у фоні або її файл перевіряє антивірус.%n%nЩо зробити:%n1. Натисніть значок PC Class біля годинника правою кнопкою і виберіть «Вийти».%n2. Зачекайте хвилину й запустіть встановлення ще раз.%n3. Якщо не допоможе, перезавантажте ПК.%n%nПопередня версія лишилася на місці.
english.StillBusy=PC Class is still running in the background, or an antivirus is checking its file.%n%nWhat to do:%n1. Right-click the PC Class icon next to the clock and choose Exit.%n2. Wait a minute and run Setup again.%n3. If that does not help, restart the PC.%n%nThe previous version is still in place.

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

[UninstallRun]
; stop the app in the tray and give the internet back if a lesson limit was on
Filename: "{sys}\taskkill.exe"; Parameters: "/F /IM {#AppExe}"; Flags: runhidden waituntilterminated; RunOnceId: "StopApp"
Filename: "{app}\{#AppExe}"; Parameters: "--restore-internet"; Flags: runhidden waituntilterminated skipifdoesntexist; RunOnceId: "RestoreInternet"

[UninstallDelete]
Type: files; Name: "{app}\{#AppExe}.old*"

[Code]
var
  ExePath, OldPath: String;  // the installed app and its copy kept until the new one is in place
  Moved, Refused: Boolean;

// Old Windows and 32-bit PCs get the legacy build; /LEGACY=1 forces it (used in tests).
function UseLegacy: Boolean;
var
  V: TWindowsVersion;
begin
  GetWindowsVersionEx(V);
  Result := (V.Major < 10) or (not IsX64Compatible) or (ExpandConstant('{param:LEGACY|0}') = '1');
end;

// Before copying files: stop every running pc-transfer.exe of this user (the app in the tray,
// both PyInstaller processes, the copy that started this update) and set the old exe aside.
// Windows lets a running exe be renamed but not deleted, so a slow process no longer blocks the update
// with "DeleteFile failed; code 5", and the old version can be put back if anything goes wrong later.
function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  ResultCode, I: Integer;
begin
  Result := '';
  ExePath := ExpandConstant('{app}\{#AppExe}');
  OldPath := ExePath + '.old';
  for I := 1 to 60 do
  begin
    Exec(ExpandConstant('{sys}\taskkill.exe'), '/F /IM {#AppExe}', '', SW_HIDE,
      ewWaitUntilTerminated, ResultCode);
    if not FileExists(ExePath) then
      Exit;
    // a copy left by an earlier update: if it cannot be deleted yet, move this one under another name
    if FileExists(OldPath) and not DeleteFile(OldPath) then
      OldPath := ExePath + '.old' + IntToStr(I);
    if RenameFile(ExePath, OldPath) then
    begin
      Moved := True;
      Exit;
    end;
    Sleep(500);
  end;
  Refused := True;
  Result := CustomMessage('StillBusy');
end;

// The end of Setup, successful or not. After a failure the previous version comes back and, if Setup
// was started by the app or install.bat (silent), runs again, so the PC does not drop out of the class.
procedure DeinitializeSetup;
var
  ResultCode, I: Integer;
begin
  if ExePath = '' then
    Exit;
  if Moved and not FileExists(ExePath) then
  begin
    RenameFile(OldPath, ExePath);
    Moved := False;
    if WizardSilent then
      Exec(ExePath, '--updated --update-failed', '', SW_SHOW, ewNoWait, ResultCode);
  end
  else if Moved then
    for I := 1 to 10 do
    begin
      if DeleteFile(OldPath) then
        Break;
      Sleep(300);
    end
  else if Refused and WizardSilent then
    Exec(ExePath, '--updated --update-failed', '', SW_SHOW, ewNoWait, ResultCode);
end;
