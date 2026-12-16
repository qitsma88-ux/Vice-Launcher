@echo off
setlocal
cd /d "%~dp0"
where py.exe >nul 2>&1
if not errorlevel 1 (
  py -3 -c "import sys; assert sys.version_info >= (3,10)" >nul 2>&1
  if not errorlevel 1 (
    py -3 -c "import webview" >nul 2>&1
    if errorlevel 1 (
      echo Run py -3 -m pip install -r requirements.txt first.
      pause
      exit /b 1
    )
    py -3 launcher.py
    goto done
  )
)
where python.exe >nul 2>&1
if not errorlevel 1 (
  python -c "import sys; assert sys.version_info >= (3,10)" >nul 2>&1
  if not errorlevel 1 (
    python -c "import webview" >nul 2>&1
    if errorlevel 1 (
      echo Run python -m pip install -r requirements.txt first.
      pause
      exit /b 1
    )
    python launcher.py
    goto done
  )
)
echo Python 3.10 or newer is required.
echo Install Python from https://www.python.org/downloads/windows/ then run Start.cmd.
echo No Visual Studio or C++ build tools are needed.
:done
if errorlevel 1 pause
