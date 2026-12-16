@echo off
setlocal
cd /d "%~dp0"
where py.exe >nul 2>&1
if errorlevel 1 (set "PY=python") else (set "PY=py -3")
%PY% -c "import sys; assert sys.version_info >= (3,10)" >nul 2>&1
if errorlevel 1 (
  echo Install Python 3.10+ first.
  pause
  exit /b 1
)
echo This optional build downloads PyInstaller from PyPI into a local virtual environment.
choice /C YN /M "Build the Windows EXE now"
if errorlevel 2 exit /b 0
%PY% -m venv .build-env
if errorlevel 1 goto fail
".build-env\Scripts\python.exe" -m pip install pyinstaller==6.11.1 -r requirements.txt
if errorlevel 1 goto fail
".build-env\Scripts\python.exe" -m PyInstaller --noconfirm --clean --onefile --windowed --collect-all webview --name ViceLauncher --add-data "ui.html;." --add-data "VERSION;." launcher.py
if errorlevel 1 goto fail
echo Created dist\ViceLauncher.exe
pause
exit /b 0
:fail
echo Build failed. Start.cmd can still run the launcher with Python.
pause
exit /b 1
