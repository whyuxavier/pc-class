@echo off
chcp 65001 >nul
cd /d "%~dp0"

echo [1/3] Installing PyInstaller...
python -m pip install --upgrade pyinstaller sv-ttk pillow cryptography pystray
if errorlevel 1 goto nopython

echo [2/3] Building pc-transfer.exe...
python -m PyInstaller --onefile --noconsole --clean --name pc-transfer --icon app.ico --add-data "app.ico;." --collect-data sv_ttk --hidden-import pystray._win32 pc_transfer.py
if errorlevel 1 goto fail
rmdir /s /q build 2>nul
del /q pc-transfer.spec 2>nul

echo [3/3] Building the installer...
set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if not exist "%ISCC%" set "ISCC=%LocalAppData%\Programs\Inno Setup 6\ISCC.exe"
if not exist "%ISCC%" set "ISCC=%ProgramFiles%\Inno Setup 6\ISCC.exe"
if not exist "%ISCC%" goto noinno
"%ISCC%" installer.iss
if errorlevel 1 goto fail

echo.
echo Done:
echo   app         dist\pc-transfer.exe
echo   installer   Output\PC-Class-Setup.exe
pause
exit /b 0

:nopython
echo Could not run Python. Install Python and check "Add Python to PATH".
pause
exit /b 1

:noinno
echo.
echo pc-transfer.exe is built (dist folder), but Inno Setup 6 was not found.
echo Install it: winget install JRSoftware.InnoSetup
echo or https://jrsoftware.org/isdl.php and run build.bat again.
pause
exit /b 1

:fail
echo Build failed.
pause
exit /b 1
