"""Start and stop the llama.cpp server that ships with the game.

Ollama serves the models during development. The release starts its own `llama-server` on a
free local port for each model, waits until it is loaded, and stops it when the game closes: one
for the chat model and one, in embedding mode, for the model that finds the lore.
"""

import asyncio
import secrets
import socket
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import IO

import httpx2
from platformdirs import user_log_path
from pydantic import BaseModel, ConfigDict

from harrow.llm import PROFILES, LLMConfig, LLMUnavailableError
from harrow.paths import MODELS_DIR

HOST = "127.0.0.1"
EXECUTABLE = "llama-server.exe" if sys.platform == "win32" else "llama-server"
LOG_LINES_SHOWN = 5
# Windows exit code of a program that cannot start because a DLL it needs is missing.
DLL_NOT_FOUND = 0xC0000135
VC_REDIST_URL = "https://aka.ms/vs/17/release/vc_redist.x64.exe"

type Launch = Callable[[list[str], IO[bytes]], subprocess.Popen[bytes]]


class LlamaServerConfig(BaseModel):
    """Which server binary and model file to run, and how long the model may take to load."""

    model_config = ConfigDict(frozen=True)

    executable: Path = MODELS_DIR / "llama.cpp" / EXECUTABLE
    model_file: Path = MODELS_DIR / PROFILES["lite"].gguf_file
    context_size: int = 8192
    start_timeout: float = 180.0  # loading 4B on a slow CPU-only machine
    log_file: Path = user_log_path("HarrowAndSons", appauthor=False) / "llama-server.log"
    embedding: bool = False
    """Serve `/v1/embeddings` instead of chat."""


def embedding_server_config(executable: Path, model_file: Path) -> LlamaServerConfig:
    """The server for the embedding model: lore sections are short, so a small context."""
    log_file = LlamaServerConfig().log_file.with_name("llama-server-embedding.log")
    return LlamaServerConfig(
        executable=executable,
        model_file=model_file,
        context_size=2048,
        log_file=log_file,
        embedding=True,
    )


def free_port() -> int:
    """A port on the loopback interface that nothing listens on right now."""
    with socket.socket() as probe:
        probe.bind((HOST, 0))
        return int(probe.getsockname()[1])


def launch(command: list[str], log: IO[bytes]) -> subprocess.Popen[bytes]:
    hide_console = 0
    if sys.platform == "win32":
        hide_console = subprocess.CREATE_NO_WINDOW
        # A missing DLL would otherwise open a Windows error box that blocks the server until
        # the player clicks OK; this way it exits with DLL_NOT_FOUND and the game explains.
        # The server inherits the error mode from this process.
        import ctypes  # Windows API through the standard library, no extra dependency

        fail_critical_errors, no_open_file_error_box = 0x0001, 0x8000
        ctypes.windll.kernel32.SetErrorMode(fail_critical_errors | no_open_file_error_box)
    return subprocess.Popen(  # noqa: S603 - our own command line, no shell
        command,
        stdin=subprocess.DEVNULL,
        stdout=log,
        stderr=subprocess.STDOUT,
        creationflags=hide_console,
    )


class LlamaServer:
    """One `llama-server` process, private to this game session."""

    def __init__(self, config: LlamaServerConfig, start: Launch = launch) -> None:
        self.config = config
        self.port = 0
        # Only the game knows the key, so web pages open in the player's browser cannot use
        # the server (llama-server allows requests from any origin).
        self.api_key = secrets.token_urlsafe(16)
        self._start = start
        self._process: subprocess.Popen[bytes] | None = None
        self._log: IO[bytes] | None = None
        self._job: object = None

    @property
    def running(self) -> bool:
        return self._process is not None and self._process.poll() is None

    @property
    def model(self) -> str:
        """The name the server answers to: the model file without its extension."""
        return self.config.model_file.stem

    def llm_config(self) -> LLMConfig:
        return LLMConfig(
            base_url=f"http://{HOST}:{self.port}/v1", model=self.model, api_key=self.api_key
        )

    def command(self) -> list[str]:
        common = [
            str(self.config.executable),
            "--model", str(self.config.model_file),
            "--alias", self.model,
            "--host", HOST,
            "--port", str(self.port),
            "--api-key", self.api_key,
            "--ctx-size", str(self.config.context_size),
            "--parallel", "1",  # one player, one conversation at a time
        ]  # fmt: skip
        if not self.config.embedding:
            return [*common, "--reasoning", "off"]  # thinking costs seconds per line
        size = str(self.config.context_size)
        return [
            *common,
            "--embedding",
            "--pooling", "last",  # how Qwen3-Embedding makes one vector of a text
            # An embedding needs the whole text in one batch.
            "--batch-size", size,
            "--ubatch-size", size,
        ]  # fmt: skip

    def start(self) -> None:
        """Launch the server process; `wait_until_ready` tells when it can answer."""
        for path, what in [
            (self.config.executable, "llama-server"),
            (self.config.model_file, "model file"),
        ]:
            if not path.is_file():
                raise LLMUnavailableError(f"The {what} is missing: {path}")
        self.port = free_port()
        self.config.log_file.parent.mkdir(parents=True, exist_ok=True)
        self._log = self.config.log_file.open("wb")
        self._process = self._start(self.command(), self._log)
        self._job = stop_with_this_process(self._process.pid)

    async def wait_until_ready(
        self, http_client: httpx2.AsyncClient | None = None, poll_every: float = 0.25
    ) -> None:
        """Return once the model is loaded; raise `LLMUnavailableError` if it never is."""
        process = self._running()
        deadline = time.monotonic() + self.config.start_timeout
        async with http_client or httpx2.AsyncClient() as client:
            while time.monotonic() < deadline:
                if process.poll() is not None:
                    raise LLMUnavailableError(self._crash_message(process.returncode))
                try:
                    health = await client.get(f"http://{HOST}:{self.port}/health", timeout=2.0)
                except httpx2.TransportError:
                    pass  # not listening yet
                else:
                    if health.status_code == httpx2.codes.OK:
                        return
                await asyncio.sleep(poll_every)
        self.stop()
        seconds = self.config.start_timeout
        raise LLMUnavailableError(f"llama-server did not load the model within {seconds:.0f} s.")

    def stop(self) -> None:
        """Stop the server and wait for it to exit. Safe to call more than once."""
        if self._process is not None and self.running:
            self._process.terminate()
            try:
                self._process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self._process.kill()
                self._process.wait()
        if self._log is not None:
            self._log.close()

    def _running(self) -> subprocess.Popen[bytes]:
        if self._process is None:
            raise RuntimeError("LlamaServer.start() was not called")
        return self._process

    def _crash_message(self, exit_code: int) -> str:
        if sys.platform == "win32" and exit_code == DLL_NOT_FOUND:
            return (
                "llama-server cannot start: Windows lacks the Microsoft Visual C++ "
                f"Redistributable. Install it (free) from {VC_REDIST_URL} and start the "
                "game again."
            )
        if self._log is not None:
            self._log.flush()
        log = self.config.log_file
        lines = log.read_text(encoding="utf-8", errors="replace").splitlines()
        last = "\n".join(lines[-LOG_LINES_SHOWN:])
        return f"llama-server stopped while loading the model (exit code {exit_code}).\n{last}"


def stop_with_this_process(pid: int) -> object:
    """Make Windows end the server if the game dies without stopping it.

    A crash or Task Manager skips `LlamaServer.stop`. On Windows the server goes into a job
    object that is closed, together with every process in it, when this process ends. The
    returned handle must stay referenced for as long as the server runs. Elsewhere the server
    is only stopped by `stop()`.
    """
    if sys.platform != "win32":
        return None
    import ctypes  # Windows API through the standard library, no extra dependency
    from ctypes import wintypes

    class BasicLimits(ctypes.Structure):
        _fields_ = (
            ("PerProcessUserTimeLimit", ctypes.c_int64),
            ("PerJobUserTimeLimit", ctypes.c_int64),
            ("LimitFlags", wintypes.DWORD),
            ("MinimumWorkingSetSize", ctypes.c_size_t),
            ("MaximumWorkingSetSize", ctypes.c_size_t),
            ("ActiveProcessLimit", wintypes.DWORD),
            ("Affinity", ctypes.c_size_t),
            ("PriorityClass", wintypes.DWORD),
            ("SchedulingClass", wintypes.DWORD),
        )

    class ExtendedLimits(ctypes.Structure):
        _fields_ = (
            ("BasicLimitInformation", BasicLimits),
            ("IoInfo", ctypes.c_uint64 * 6),
            ("ProcessMemoryLimit", ctypes.c_size_t),
            ("JobMemoryLimit", ctypes.c_size_t),
            ("PeakProcessMemoryUsed", ctypes.c_size_t),
            ("PeakJobMemoryUsed", ctypes.c_size_t),
        )

    kill_on_job_close = 0x2000
    extended_limit_information = 9
    set_quota_and_terminate = 0x0100 | 0x0001

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateJobObjectW.restype = wintypes.HANDLE
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.SetInformationJobObject.argtypes = [
        wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD,
    ]  # fmt: skip
    kernel32.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]

    job = kernel32.CreateJobObjectW(None, None)
    limits = ExtendedLimits()
    limits.BasicLimitInformation.LimitFlags = kill_on_job_close
    kernel32.SetInformationJobObject(
        job, extended_limit_information, ctypes.byref(limits), ctypes.sizeof(limits)
    )
    process = kernel32.OpenProcess(set_quota_and_terminate, False, pid)
    kernel32.AssignProcessToJobObject(job, process)
    kernel32.CloseHandle(process)
    return job
