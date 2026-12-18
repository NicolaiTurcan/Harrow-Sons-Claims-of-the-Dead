"""Build the prototype into a folder that runs without Python, Ollama or a network.

    uv run python tools/build_exe.py

The result is `dist/HarrowPrototype/`: `HarrowPrototype.exe` with its Python runtime in
`_internal/`, plus the game data next to it (`cases/`, `classifiers/`, `locales/`, and
`models/` with the speech model, the dialogue model and `llama-server`). Copy the whole folder
to test it on another machine.

On Windows `llama-server` needs the Microsoft Visual C++ Redistributable. Steam installs it
for the player; for other copies its installer goes into `redist/`. Download it once into
`models/redist/` from https://aka.ms/vs/17/release/vc_redist.x64.exe.
"""

import os
import shutil
import subprocess
import sys
from pathlib import Path

import nicegui

ROOT = Path(__file__).resolve().parent.parent
NAME = "HarrowPrototype"
DIST = ROOT / "dist"
BUILD = ROOT / "build"
TARGET = DIST / NAME

MODELS = ROOT / "models"
MODEL_FILES = ["ggml-small-q8_0.bin", "Qwen3.5-4B-Q4_K_M.gguf"]
# llama.cpp's release also has benchmarks, quantizers and other tools the game does not need.
LLAMA_FILES = ["llama-server.exe", "llama-server", "*.dll", "*.so", "*.dylib", "LICENSE*"]
DOCUMENTS = ["LICENSE", "CREDITS.md"]
VC_REDIST = MODELS / "redist" / "vc_redist.x64.exe"


def build_executable() -> None:
    """Run PyInstaller, then replace the program in the target folder and keep its data.

    PyInstaller empties its output folder on every build, so it builds under `build/`:
    building into `dist/` directly would delete the gigabytes of models copied there.
    """
    nicegui_dir = Path(nicegui.__file__).parent
    output = BUILD / "dist"
    command = [
        sys.executable, "-m", "PyInstaller",
        "--name", NAME,
        "--onedir",  # starts faster than one file, and Steam ships folders anyway
        "--noconfirm",
        "--distpath", str(output),
        "--workpath", str(BUILD),
        "--specpath", str(BUILD),
        "--add-data", f"{nicegui_dir}{os.pathsep}nicegui",  # NiceGUI's web files
        # `hs gm` imports the game master's console, a development tool the game never runs
        "--exclude-module", "harrow.mcp_server",
        "--exclude-module", "fastmcp",
        str(ROOT / "tools" / "prototype_exe.py"),
    ]  # fmt: skip
    subprocess.run(command, check=True)  # noqa: S603 - our own interpreter and arguments
    shutil.rmtree(TARGET / "_internal", ignore_errors=True)
    shutil.copytree(output / NAME, TARGET, dirs_exist_ok=True)


def copy_if_changed(source: Path, target: Path) -> None:
    """Copy a file unless the same size is already there: the models take gigabytes."""
    if target.is_file() and target.stat().st_size == source.stat().st_size:
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, target)


def copy_game_data() -> None:
    for folder in ("cases", "classifiers", "locales"):
        shutil.copytree(ROOT / folder, TARGET / folder, dirs_exist_ok=True)
    for name in MODEL_FILES:
        copy_if_changed(MODELS / name, TARGET / "models" / name)
    for pattern in LLAMA_FILES:
        for source in (MODELS / "llama.cpp").glob(pattern):
            if source.stem.endswith("-impl") and source.stem != "llama-server-impl":
                continue  # the code of a llama.cpp tool other than the server
            copy_if_changed(source, TARGET / "models" / "llama.cpp" / source.name)
    for name in DOCUMENTS:
        copy_if_changed(ROOT / name, TARGET / name)
    if sys.platform == "win32":
        copy_if_changed(VC_REDIST, TARGET / "redist" / VC_REDIST.name)


def folder_size(folder: Path) -> float:
    return sum(file.stat().st_size for file in folder.rglob("*") if file.is_file()) / 1e9


def main() -> None:
    needed = [MODELS / name for name in MODEL_FILES]
    if sys.platform == "win32":
        needed.append(VC_REDIST)
    missing = [str(path.relative_to(MODELS)) for path in needed if not path.is_file()]
    if missing or not (MODELS / "llama.cpp").is_dir():
        sys.exit(f"Missing in {MODELS}: {', '.join(missing) or 'llama.cpp/'}")
    build_executable()
    copy_game_data()
    print(f"Built {TARGET} ({folder_size(TARGET):.1f} GB)")


if __name__ == "__main__":
    main()
