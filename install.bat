@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"

echo ============================================================
echo   AI Video Translator - installer
echo ============================================================
echo.

where py >nul 2>nul
if errorlevel 1 (
  echo [ERROR] Python launcher "py" was not found.
  echo Install Python 3.12 from https://www.python.org/downloads/
  echo and enable "Add python.exe to PATH".
  pause
  exit /b 1
)

where git >nul 2>nul
if errorlevel 1 (
  echo [ERROR] Git was not found. Install Git for Windows:
  echo https://git-scm.com/download/win
  pause
  exit /b 1
)

py -3.12 -c "import sys" >nul 2>nul
if errorlevel 1 (
  echo [ERROR] Python 3.12 is required. Install it from python.org.
  pause
  exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
  echo [1/7] Creating virtual environment...
  py -3.12 -m venv .venv
  if errorlevel 1 goto error
) else (
  echo [1/7] Virtual environment already exists.
)

echo [2/7] Updating pip...
".venv\Scripts\python.exe" -m pip install --upgrade pip setuptools wheel
if errorlevel 1 goto error

echo [3/7] Installing PyTorch...
where nvidia-smi >nul 2>nul
if errorlevel 1 (
  echo      No NVIDIA GPU found - installing the CPU build.
  ".venv\Scripts\python.exe" -m pip install torch==2.9.1 torchaudio==2.9.1 --index-url https://download.pytorch.org/whl/cpu
) else (
  echo      NVIDIA GPU found - installing the CUDA 12.8 build.
  ".venv\Scripts\python.exe" -m pip install torch==2.9.1 torchaudio==2.9.1 --index-url https://download.pytorch.org/whl/cu128
)
if errorlevel 1 goto error

echo [4/7] Installing GigaAM and Gradio...
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto error

echo [5/7] Checking RustingStrata...
if exist strata\rustingstrata.exe (
  echo      rustingstrata.exe is already installed.
) else (
  echo      Downloading RustingStrata...
  powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\download_strata.ps1"
  if errorlevel 1 (
    echo [WARNING] Could not download RustingStrata. Put rustingstrata.exe into strata manually.
  )
)

echo [6/7] Checking llama.cpp...
if exist "llama\llama-server.exe" (
  echo      llama-server.exe is already installed.
) else (
  echo      Downloading llama.cpp CUDA build...
  powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\download_llama.ps1"
  if errorlevel 1 (
    echo [WARNING] Could not download llama.cpp. Install it into the llama folder manually.
  )
)

echo [7/7] Checking ffmpeg...
if exist "bin\ffmpeg.exe" if exist "bin\ffprobe.exe" (
  echo      ffmpeg and ffprobe are already installed.
) else (
  echo      Downloading ffmpeg...
  powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\download_ffmpeg.ps1"
  if errorlevel 1 (
    echo [WARNING] Could not download ffmpeg. Put ffmpeg.exe and ffprobe.exe into bin manually.
  )
)

echo.
echo ============================================================
echo   Done! Run start.bat
echo ============================================================
pause
exit /b 0

:error
echo.
echo [ERROR] Installation aborted. See the messages above.
pause
exit /b 1


