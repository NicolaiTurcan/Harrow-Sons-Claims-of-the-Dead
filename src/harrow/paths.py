"""Where the game's data lives, both in a source checkout and in a packaged build."""

import sys
from pathlib import Path


def is_packaged() -> bool:
    """Whether this runs from the PyInstaller build rather than from source."""
    return bool(getattr(sys, "frozen", False))


def game_dir() -> Path:
    """The folder that holds `cases/` and `models/`.

    From source it is the repository root; in the packaged build it is the folder of the
    executable, so the game finds its files however it was started.
    """
    if is_packaged():
        return Path(sys.executable).parent
    return Path(__file__).resolve().parents[2]


GAME_DIR = game_dir()
MODELS_DIR = GAME_DIR / "models"
CASES_DIR = GAME_DIR / "cases"
LOCALES_DIR = GAME_DIR / "locales"
