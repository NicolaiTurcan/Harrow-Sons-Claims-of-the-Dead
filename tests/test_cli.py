import io
import logging
import sys
from pathlib import Path

import pytest

from harrow import __version__
from harrow.cli import ModelConfigs, embedding_client, lore_search, main
from harrow.engine.cases.loader import load_case
from harrow.llama_server import LlamaServer, LlamaServerConfig, embedding_server_config
from harrow.llm import PROFILES, LLMClient, LLMConfig, LLMUnavailableError
from harrow.paths import CASES_DIR, MODELS_DIR


def test_version_flag_reports_installed_package_version(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exit_info:
        main(["--version"])

    assert exit_info.value.code == 0
    assert capsys.readouterr().out.strip() == f"hs {__version__}"


def models_for(monkeypatch: pytest.MonkeyPatch, *arguments: str) -> ModelConfigs | None:
    calls: list[ModelConfigs | None] = []
    monkeypatch.setattr(
        "harrow.cli.play_case",
        lambda folder, seed, language, models, **options: calls.append(models) or 0,
    )
    main(["play-text", "cases/00_missing_ledger", *arguments])
    return calls[0]


def test_play_text_with_llm_uses_the_profiles_models_in_ollama(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    models = models_for(monkeypatch, "--llm", "--profile", "lite")

    assert models is not None
    assert isinstance(models.chat, LLMConfig)
    assert isinstance(models.embedding, LLMConfig)
    assert models.chat.model == PROFILES["lite"].ollama_model
    assert models.embedding.model == PROFILES["lite"].ollama_embedding_model
    assert models_for(monkeypatch) is None


def test_play_text_with_gguf_serves_both_models_with_llama_server(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    models = models_for(monkeypatch, "--llm", "--gguf", "chat.gguf")

    assert models is not None
    assert isinstance(models.chat, LlamaServerConfig)
    assert isinstance(models.embedding, LlamaServerConfig)
    assert models.chat.model_file == Path("chat.gguf")
    assert not models.chat.embedding
    assert models.embedding.embedding
    assert models.embedding.model_file == MODELS_DIR / PROFILES["high"].embedding_gguf_file


@pytest.mark.anyio
async def test_without_the_embedding_model_file_the_npcs_talk_without_lore(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    executable = tmp_path / "llama-server"
    executable.touch()
    source = embedding_server_config(executable, tmp_path / "missing.gguf")
    servers: list[LlamaServer] = []
    case = load_case(CASES_DIR / "00_missing_ledger")

    with caplog.at_level(logging.WARNING):
        search = await lore_search(case, await embedding_client(source, servers), None)

    assert search is None
    assert "talk without lore" in caplog.text
    assert "missing.gguf" in caplog.text


def test_play_text_stops_with_a_message_when_the_model_cannot_answer(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    async def unavailable(self: LLMClient) -> None:
        raise LLMUnavailableError("No model server is running.")

    monkeypatch.setattr(LLMClient, "ensure_ready", unavailable)

    code = main(["play-text", str(CASES_DIR / "00_missing_ledger"), "--llm"])

    assert code == 1
    assert "No model server is running." in capsys.readouterr().err


def test_the_console_reads_utf8_even_from_a_pipe_on_windows(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    path = tmp_path / "schön.yaml"
    command = f"save {path}\n".encode()
    monkeypatch.setattr(sys, "stdin", io.TextIOWrapper(io.BytesIO(command), encoding="cp1252"))

    main(
        [
            "play-text",
            str(Path(__file__).parent / "cases" / "manor"),
            "--saves",
            str(tmp_path / "s"),
        ]
    )

    assert path.is_file()
