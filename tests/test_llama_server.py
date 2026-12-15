import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import IO

import httpx2
import pytest

from harrow.llama_server import Launch, LlamaServer, LlamaServerConfig, embedding_server_config
from harrow.llm import LLMUnavailableError

SLEEPS = "import time; time.sleep(60)"
CRASHES = "print('error: unknown model architecture: qwen9'); raise SystemExit(3)"


@pytest.fixture
def config(tmp_path: Path) -> LlamaServerConfig:
    executable = tmp_path / "llama-server"
    model_file = tmp_path / "Qwen3.5-4B-Q4_K_M.gguf"
    executable.touch()
    model_file.touch()
    return LlamaServerConfig(
        executable=executable,
        model_file=model_file,
        start_timeout=10.0,
        log_file=tmp_path / "logs" / "llama-server.log",
    )


def python_running(script: str) -> Launch:
    """Launch a small Python process in place of llama-server."""

    def start(command: list[str], log: IO[bytes]) -> subprocess.Popen[bytes]:
        return subprocess.Popen(  # noqa: S603 - the test's own interpreter
            [sys.executable, "-c", script], stdout=log, stderr=subprocess.STDOUT
        )

    return start


def health_answers(*codes: int) -> httpx2.AsyncClient:
    """An HTTP client whose /health returns these status codes in turn, then the last one."""
    answers: Iterator[int] = iter(codes)
    last = codes[-1]

    def handler(request: httpx2.Request) -> httpx2.Response:
        assert request.url.path == "/health"
        return httpx2.Response(next(answers, last))

    return httpx2.AsyncClient(transport=httpx2.MockTransport(handler))


@pytest.fixture
def server(config: LlamaServerConfig) -> Iterator[LlamaServer]:
    server = LlamaServer(config, start=python_running(SLEEPS))
    yield server
    server.stop()


def test_command_serves_only_this_machine_with_a_key_and_no_thinking(
    server: LlamaServer,
) -> None:
    server.start()
    command = server.command()

    assert command[command.index("--host") + 1] == "127.0.0.1"
    assert command[command.index("--port") + 1] == str(server.port)
    assert command[command.index("--api-key") + 1] == server.api_key
    assert command[command.index("--reasoning") + 1] == "off"
    llm = server.llm_config()
    assert llm.base_url == f"http://127.0.0.1:{server.port}/v1"
    assert (llm.model, llm.api_key) == ("Qwen3.5-4B-Q4_K_M", server.api_key)


def test_the_embedding_server_pools_the_last_token_and_takes_a_text_in_one_batch(
    config: LlamaServerConfig,
) -> None:
    embedding = embedding_server_config(config.executable, config.model_file)

    command = LlamaServer(embedding).command()

    assert command[command.index("--pooling") + 1] == "last"
    assert "--embedding" in command
    assert command[command.index("--ubatch-size") + 1] == str(embedding.context_size)
    assert "--reasoning" not in command
    assert embedding.log_file != config.log_file


@pytest.mark.parametrize("missing", ["executable", "model_file"])
def test_start_names_the_missing_file(config: LlamaServerConfig, missing: str) -> None:
    path: Path = getattr(config, missing)
    path.unlink()
    launched: list[list[str]] = []

    def start(command: list[str], log: IO[bytes]) -> subprocess.Popen[bytes]:
        launched.append(command)
        raise AssertionError("must not launch")

    with pytest.raises(LLMUnavailableError, match=path.name):
        LlamaServer(config, start=start).start()
    assert launched == []


@pytest.mark.anyio
async def test_ready_once_health_says_ok(server: LlamaServer) -> None:
    server.start()

    await server.wait_until_ready(health_answers(503, 503, 200), poll_every=0.01)


@pytest.mark.anyio
async def test_crash_while_loading_shows_the_end_of_the_log(config: LlamaServerConfig) -> None:
    server = LlamaServer(config, start=python_running(CRASHES))
    server.start()

    with pytest.raises(LLMUnavailableError, match=r"exit code 3\)\.\n.*unknown model architecture"):
        await server.wait_until_ready(health_answers(503), poll_every=0.01)
    server.stop()


@pytest.mark.anyio
@pytest.mark.skipif(sys.platform != "win32", reason="Windows exit code")
async def test_missing_visual_cpp_runtime_says_what_to_install(config: LlamaServerConfig) -> None:
    server = LlamaServer(config, start=python_running("raise SystemExit(0xC0000135)"))
    server.start()

    with pytest.raises(LLMUnavailableError, match=r"Visual C\+\+ Redistributable"):
        await server.wait_until_ready(health_answers(503), poll_every=0.01)
    server.stop()


@pytest.mark.anyio
async def test_server_that_never_gets_ready_is_stopped(config: LlamaServerConfig) -> None:
    server = LlamaServer(
        config.model_copy(update={"start_timeout": 0.1}), start=python_running(SLEEPS)
    )
    server.start()

    with pytest.raises(LLMUnavailableError, match="within 0 s"):
        await server.wait_until_ready(health_answers(503), poll_every=0.01)
    assert not server.running


def test_stop_ends_the_process_and_can_be_repeated(server: LlamaServer) -> None:
    server.start()
    assert server.running

    server.stop()
    server.stop()

    assert not server.running
