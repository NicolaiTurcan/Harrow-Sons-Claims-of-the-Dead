import pytest

from harrow import __version__
from harrow.cli import main
from harrow.llm import PROFILES, LLMClient, LLMConfig, LLMUnavailableError
from harrow.paths import CASES_DIR


def test_version_flag_reports_installed_package_version(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exit_info:
        main(["--version"])

    assert exit_info.value.code == 0
    assert capsys.readouterr().out.strip() == f"hs {__version__}"


def test_play_text_with_llm_uses_the_profiles_model(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[LLMConfig | None] = []
    monkeypatch.setattr(
        "harrow.cli.play_case", lambda folder, seed, language, llm: calls.append(llm) or 0
    )

    main(["play-text", "cases/00_missing_ledger"])
    main(["play-text", "cases/00_missing_ledger", "--llm", "--profile", "lite"])

    assert calls[0] is None
    assert calls[1] is not None
    assert calls[1].model == PROFILES["lite"].ollama_model


def test_play_text_stops_with_a_message_when_the_model_cannot_answer(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    async def unavailable(self: LLMClient) -> None:
        raise LLMUnavailableError("No model server is running.")

    monkeypatch.setattr(LLMClient, "ensure_ready", unavailable)

    code = main(["play-text", str(CASES_DIR / "00_missing_ledger"), "--llm"])

    assert code == 1
    assert "No model server is running." in capsys.readouterr().err
