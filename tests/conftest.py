from pathlib import Path

import pytest


@pytest.fixture
def anyio_backend() -> str:
    """Run `@pytest.mark.anyio` tests on asyncio only; the game does not use trio."""
    return "asyncio"


@pytest.fixture(autouse=True)
def no_telemetry_in_the_players_folder(
    monkeypatch: pytest.MonkeyPatch, tmp_path_factory: pytest.TempPathFactory
) -> Path:
    """`hs play-text` records by default; a test never writes into the player's data folder."""
    path = tmp_path_factory.getbasetemp() / "telemetry.sqlite"
    monkeypatch.setattr("harrow.cli.TELEMETRY_FILE", path)
    return path
