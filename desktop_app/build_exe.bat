@echo off
setlocal EnableExtensions EnableDelayedExpansion

cd /d "%~dp0"
echo ==========================================
echo   WOSB Code Desktop - build script
echo ==========================================
echo.

REM --- Find Python (prefer py -3) ---
set "PYTHON=py -3"
%PYTHON% --version >nul 2>&1
if errorlevel 1 (
  set "PYTHON=python"
  %PYTHON% --version >nul 2>&1
  if errorlevel 1 (
    echo [ERROR] Python not found. Install Python 3.10+ and retry.
    exit /b 1
  )
)
echo [OK] Python:
%PYTHON% --version

REM --- Find npm / node ---
set "NODEDIR="
where npm.cmd >nul 2>&1
if errorlevel 1 (
  where npm >nul 2>&1
  if errorlevel 1 (
    if exist "C:\Program Files\nodejs\npm.cmd" (
      set "NODEDIR=C:\Program Files\nodejs"
      set "PATH=C:\Program Files\nodejs;!PATH!"
      set "NPM=npm.cmd"
    ) else (
      echo [ERROR] npm not found. Install Node.js LTS and retry.
      pause
      exit /b 1
    )
  ) else (
    set "NPM=npm"
  )
) else (
  set "NPM=npm.cmd"
)
for /f "delims=" %%i in ('where node 2^>nul') do if not defined NODEDIR for %%j in ("%%~dpi.") do set "NODEDIR=%%~fj"
if defined NODEDIR set "PATH=!NODEDIR!;!PATH!"
echo [OK] npm:
call %NPM% --version

echo.
echo [1/4] Installing Python dependencies...
%PYTHON% -m pip install --upgrade pip >nul
%PYTHON% -m pip install requests flask flask-cors pyinstaller
if errorlevel 1 (
  echo [ERROR] Failed to install Python dependencies.
  exit /b 1
)

echo.
echo [2/4] Building Python backend (PyInstaller)...
if exist backend-bin rmdir /s /q backend-bin
mkdir backend-bin

REM Build from wosb_cli root so agent_core.py is importable
pushd ..
%PYTHON% -m PyInstaller ^
  --noconfirm ^
  --clean ^
  --onefile ^
  --name wosb_backend ^
  --distpath "desktop_app\backend-bin" ^
  --workpath "desktop_app\build\pyinstaller" ^
  --specpath "desktop_app\build" ^
  --paths "." ^
  --hidden-import agent_core ^
  --collect-submodules flask ^
  --collect-submodules flask_cors ^
  "desktop_app\backend\backend_entry.py"
set "PY_ERR=%ERRORLEVEL%"
popd
if not "%PY_ERR%"=="0" (
  echo [ERROR] PyInstaller build failed.
  exit /b 1
)

if not exist "backend-bin\wosb_backend.exe" (
  echo [ERROR] backend-bin\wosb_backend.exe not found after PyInstaller build.
  pause
  exit /b 1
)
echo [OK] Backend built: backend-bin\wosb_backend.exe

echo.
echo [3/4] Installing Node dependencies...
call %NPM% install
if errorlevel 1 (
  echo [ERROR] npm install failed.
  exit /b 1
)

echo.
echo [4/4] Building Electron app (electron-builder)...
if exist dist\win-unpacked rmdir /s /q dist\win-unpacked
REM If GitHub is slow/blocked, uncomment the mirror line below:
REM set "ELECTRON_MIRROR=https://npmmirror.com/mirrors/electron/"
REM set "ELECTRON_BUILDER_BINARIES_MIRROR=https://npmmirror.com/mirrors/electron-builder-binaries/"
set "CSC_IDENTITY_AUTO_DISCOVERY=false"
call %NPM% exec -- electron-builder --win nsis --x64 -c.win.signAndEditExecutable=false
if errorlevel 1 (
  echo [WARN] npm exec failed, trying npx...
  call npx --yes electron-builder --win nsis --x64 -c.win.signAndEditExecutable=false
  if errorlevel 1 (
    echo [ERROR] electron-builder failed.
    pause
    exit /b 1
  )
)

echo.
echo ==========================================
echo   BUILD COMPLETE
echo   Output: %cd%\dist\
echo ==========================================
dir /b dist
exit /b 0
