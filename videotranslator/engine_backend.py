from __future__ import annotations

import atexit
import json
import logging
import os
import socket
import subprocess
import threading
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from .config import LOGS_DIR, MODELS_DIR, ROOT_DIR, STRATA_DIR

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ModelProfile:
    key: str
    repo: str
    hf_filename: str
    local_name: str
    label: str
    size_gb: float
    min_bytes: int
    license_name: str


PROFILE = ModelProfile(
    key="gigachat",
    repo="ai-sage/GigaChat4-37B-A4B-GGUF",
    hf_filename="GigaChat4-37B-A4B-Q4_K_M/GigaChat4-37B-A4B-Q4_K_M.gguf",
    local_name="GigaChat4-37B-A4B-Q4_K_M.gguf",
    label="GigaChat 4 37B-A4B Q4_K_M",
    size_gb=23.3,
    min_bytes=20_000_000_000,
    license_name="Noncommercial License 1.0",
)

MODEL_LABEL = PROFILE.label
MODEL_SIZE_GB = PROFILE.size_gb
MODEL_LICENSE = PROFILE.license_name
MODEL_REPO = PROFILE.repo
MODEL_FILE = PROFILE.local_name
MODEL_MIN_BYTES = PROFILE.min_bytes
ENGINE_LABEL = "RustingStrata"

_SERVER = None
_PORT: Optional[int] = None
_LOG_HANDLE = None
_JOB_HANDLE = None
_LOCK = threading.RLock()
_LOCAL_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def _create_job_object():
    """Windows Job Object that kills the engine process when this process exits."""
    if os.name != "nt":
        return None
    try:
        import ctypes
        from ctypes import wintypes

        class IO_COUNTERS(ctypes.Structure):
            _fields_ = [
                ("ReadOperationCount", ctypes.c_ulonglong),
                ("WriteOperationCount", ctypes.c_ulonglong),
                ("OtherOperationCount", ctypes.c_ulonglong),
                ("ReadTransferCount", ctypes.c_ulonglong),
                ("WriteTransferCount", ctypes.c_ulonglong),
                ("OtherTransferCount", ctypes.c_ulonglong),
            ]

        class JOBOBJECT_BASIC_LIMIT_INFORMATION(ctypes.Structure):
            _fields_ = [
                ("PerProcessUserTimeLimit", ctypes.c_longlong),
                ("PerJobUserTimeLimit", ctypes.c_longlong),
                ("LimitFlags", wintypes.DWORD),
                ("MinimumWorkingSetSize", ctypes.c_size_t),
                ("MaximumWorkingSetSize", ctypes.c_size_t),
                ("ActiveProcessLimit", wintypes.DWORD),
                ("Affinity", ctypes.c_size_t),
                ("PriorityClass", wintypes.DWORD),
                ("SchedulingClass", wintypes.DWORD),
            ]

        class JOBOBJECT_EXTENDED_LIMIT_INFORMATION(ctypes.Structure):
            _fields_ = [
                ("BasicLimitInformation", JOBOBJECT_BASIC_LIMIT_INFORMATION),
                ("IoInfo", IO_COUNTERS),
                ("ProcessMemoryLimit", ctypes.c_size_t),
                ("JobMemoryLimit", ctypes.c_size_t),
                ("PeakProcessMemoryUsed", ctypes.c_size_t),
                ("PeakJobMemoryUsed", ctypes.c_size_t),
            ]

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.CreateJobObjectW.restype = wintypes.HANDLE
        kernel32.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
        job = kernel32.CreateJobObjectW(None, None)
        if not job:
            return None
        info = JOBOBJECT_EXTENDED_LIMIT_INFORMATION()
        info.BasicLimitInformation.LimitFlags = 0x00002000  # KILL_ON_JOB_CLOSE
        kernel32.SetInformationJobObject.argtypes = [
            wintypes.HANDLE,
            ctypes.c_int,
            ctypes.c_void_p,
            wintypes.DWORD,
        ]
        if not kernel32.SetInformationJobObject(
            job, 9, ctypes.byref(info), ctypes.sizeof(info)
        ):
            kernel32.CloseHandle(job)
            return None
        return job
    except Exception as exc:
        logger.warning("Не удалось создать Job Object для движка: %s", exc)
        return None


def _assign_to_job(job, proc) -> bool:
    if not job or os.name != "nt":
        return False
    try:
        import ctypes
        from ctypes import wintypes

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
        kernel32.AssignProcessToJobObject.restype = wintypes.BOOL
        return bool(kernel32.AssignProcessToJobObject(job, int(proc._handle)))
    except Exception as exc:
        logger.warning("Не удалось привязать движок к Job Object: %s", exc)
        return False


def _local_open(request: urllib.request.Request | str, timeout: float):
    return _LOCAL_OPENER.open(request, timeout=timeout)


def model_path() -> Path:
    override = os.environ.get("VT_MT_MODEL")
    return Path(override).expanduser() if override else MODELS_DIR / MODEL_FILE


def server_binary() -> Path:
    override = os.environ.get("VT_STRATA_BINARY")
    if override:
        return Path(override).expanduser()
    local = STRATA_DIR / ("rustingstrata.exe" if os.name == "nt" else "rustingstrata")
    if local.is_file():
        return local
    import shutil

    found = shutil.which("rustingstrata")
    if found:
        return Path(found)
    raise RuntimeError(
        "rustingstrata не найден. Запустите install.bat или скачайте "
        "RustingStrata и положите rustingstrata.exe в папку strata."
    )


def model_ready() -> bool:
    path = model_path()
    try:
        if not path.is_file():
            return False
        if os.environ.get("VT_MT_MODEL"):
            return path.stat().st_size > 1_000_000_000
        return path.stat().st_size >= MODEL_MIN_BYTES
    except OSError:
        return False


def ensure_model() -> Path:
    """Return the GGUF path, downloading it on first use."""
    path = model_path()
    if model_ready():
        return path

    if os.environ.get("VT_MT_MODEL"):
        raise RuntimeError(f"Файл VT_MT_MODEL не найден или слишком мал: {path}")

    path.parent.mkdir(parents=True, exist_ok=True)
    logger.info("Скачиваю %s (%s)", MODEL_REPO, PROFILE.hf_filename)
    try:
        from huggingface_hub import hf_hub_download

        downloaded = hf_hub_download(
            repo_id=MODEL_REPO,
            filename=PROFILE.hf_filename,
            local_dir=str(MODELS_DIR),
        )
        downloaded_path = Path(downloaded)
        if downloaded_path != path and downloaded_path.is_file():
            path.parent.mkdir(parents=True, exist_ok=True)
            if path.exists():
                path.unlink()
            os.replace(downloaded_path, path)
    except Exception as exc:
        raise RuntimeError(
            f"Не удалось скачать модель перевода {PROFILE.label}. Проверьте интернет/HF_TOKEN. "
            f"Ошибка: {exc}"
        ) from exc
    if not model_ready():
        raise RuntimeError(f"Файл модели не найден или повреждён: {path}")
    return path


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _last_log_lines(limit: int = 25) -> str:
    log_path = LOGS_DIR / "engine.log"
    try:
        text = log_path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    return "\n".join(text.splitlines()[-limit:])


def _health(port: int, timeout: float = 2.0) -> bool:
    try:
        with _local_open(f"http://127.0.0.1:{port}/health", timeout) as response:
            return response.status == 200
    except (urllib.error.URLError, TimeoutError, ConnectionError, OSError):
        return False


def start_server() -> int:
    """Start RustingStrata and return its local port."""
    global _SERVER, _PORT, _LOG_HANDLE
    with _LOCK:
        if _SERVER is not None and _SERVER.poll() is None and _PORT and _health(_PORT):
            return _PORT

        path = ensure_model()
        binary = server_binary()
        LOGS_DIR.mkdir(parents=True, exist_ok=True)
        port = _free_port()
        ctx = int(os.environ.get("VT_MT_CTX", "4096"))
        threads = int(os.environ.get("VT_MT_THREADS", str(max(4, (os.cpu_count() or 8) - 2))))
        backend = os.environ.get("VT_MT_BACKEND", "").strip()
        vram_margin = os.environ.get("VT_MT_VRAM_MARGIN", "1024").strip()
        mtp = os.environ.get("VT_MT_MTP", "").strip()

        cmd = [
            str(binary),
            "serve",
            "--model",
            str(path),
            "--gpu",
            "--addr",
            f"127.0.0.1:{port}",
            "--ctx",
            str(ctx),
            "--no-webui",
            "--alias",
            PROFILE.key,
            "--threads",
            str(threads),
        ]
        if backend:
            cmd.extend(["--backend", backend])
        if vram_margin:
            cmd.extend(["--vram-margin", vram_margin])
        if mtp:
            cmd.extend(["--mtp", mtp])
        os.environ["STRATA_NO_UPDATE_CHECK"] = "1"
        logger.info("Запускаю RustingStrata: %s", " ".join(cmd))

        log_path = LOGS_DIR / "engine.log"
        if _LOG_HANDLE is not None:
            try:
                _LOG_HANDLE.close()
            except Exception:
                pass
        _LOG_HANDLE = open(log_path, "w", encoding="utf-8", errors="replace")
        creationflags = 0x08000000 if os.name == "nt" else 0  # CREATE_NO_WINDOW
        try:
            _SERVER = subprocess.Popen(
                cmd,
                cwd=str(ROOT_DIR),
                stdout=_LOG_HANDLE,
                stderr=subprocess.STDOUT,
                creationflags=creationflags,
            )
        except Exception:
            _LOG_HANDLE.close()
            _LOG_HANDLE = None
            raise
        _PORT = port

        global _JOB_HANDLE
        if _JOB_HANDLE is not None:
            try:
                import ctypes

                ctypes.windll.kernel32.CloseHandle(_JOB_HANDLE)
            except Exception:
                pass
            _JOB_HANDLE = None
        _JOB_HANDLE = _create_job_object()
        if _JOB_HANDLE:
            _assign_to_job(_JOB_HANDLE, _SERVER)

        timeout = float(os.environ.get("VT_MT_LOAD_TIMEOUT", "1200"))
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if _SERVER.poll() is not None:
                raise RuntimeError(
                    f"{ENGINE_LABEL} завершился при загрузке модели. Лог:\n" + _last_log_lines()
                )
            if _health(port):
                logger.info("%s готов на порту %d", ENGINE_LABEL, port)
                return port
            time.sleep(2.0)
        stop_server()
        raise RuntimeError(
            f"{ENGINE_LABEL} не загрузился за {timeout:.0f} секунд. Лог:\n" + _last_log_lines()
        )


def stop_server() -> None:
    global _SERVER, _PORT, _LOG_HANDLE, _JOB_HANDLE
    with _LOCK:
        if _SERVER is not None:
            try:
                _SERVER.terminate()
                _SERVER.wait(timeout=10)
            except Exception:
                try:
                    _SERVER.kill()
                except Exception:
                    pass
        _SERVER = None
        _PORT = None
        if _LOG_HANDLE is not None:
            try:
                _LOG_HANDLE.close()
            except Exception:
                pass
            _LOG_HANDLE = None
        if _JOB_HANDLE is not None:
            try:
                import ctypes

                ctypes.windll.kernel32.CloseHandle(_JOB_HANDLE)
            except Exception:
                pass
            _JOB_HANDLE = None


atexit.register(stop_server)


def chat(
    prompt: str,
    max_tokens: int = 256,
    temperature: float = 0.0,
    system: str | None = None,
    reasoning: bool | None = None,
) -> str:
    """Send one chat request to the local inference engine."""
    port = start_server()
    messages = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": prompt})
    payload = {
        "model": PROFILE.key,
        "messages": messages,
        "temperature": temperature,
        "top_p": 1.0,
        "max_tokens": int(max_tokens),
        "stream": False,
        "reasoning_effort": "medium" if reasoning else "none",
    }
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(
        f"http://127.0.0.1:{port}/v1/chat/completions",
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with _local_open(request, 600) as response:
            body = response.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:2000]
        raise RuntimeError(f"{ENGINE_LABEL} вернул HTTP {exc.code}: {detail}") from exc
    except Exception as exc:
        raise RuntimeError(f"Ошибка запроса к {ENGINE_LABEL}: {exc}") from exc

    try:
        parsed = json.loads(body)
        content = parsed["choices"][0]["message"]["content"]
    except Exception as exc:
        raise RuntimeError(f"Неожиданный ответ {ENGINE_LABEL}: {body[:1000]}") from exc
    return str(content or "")
