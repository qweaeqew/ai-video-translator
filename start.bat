@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
set PYTHONUTF8=1
set PATH=%~dp0bin;%PATH%

if not exist ".venv\Scripts\python.exe" (
  echo Run install.bat first.
  pause
  exit /b 1
)
if not exist "bin\ffmpeg.exe" (
  echo [ERROR] bin\ffmpeg.exe not found. Run install.bat.
  pause
  exit /b 1
)
if not exist "bin\ffprobe.exe" (
  echo [ERROR] bin\ffprobe.exe not found. Run install.bat.
  pause
  exit /b 1
)
if /I "%VT_MT_PROFILE%"=="hy-mt3" (
  if not exist "llama\llama-server.exe" (
    echo [ERROR] llama\llama-server.exe not found. Run install.bat.
    pause
    exit /b 1
  )
) else (
  if not exist "strata\rustingstrata.exe" (
    echo [ERROR] strata\rustingstrata.exe not found. Run install.bat.
    pause
    exit /b 1
  )
)
if not defined VT_PORT set VT_PORT=7860

echo Starting AI Video Translator...
echo The interface will open at http://127.0.0.1:%VT_PORT%
echo Close this window or press Ctrl+C to stop.
echo.
".venv\Scripts\python.exe" app.py
if errorlevel 1 (
  echo.
  echo The application exited with an error.
  pause
)
