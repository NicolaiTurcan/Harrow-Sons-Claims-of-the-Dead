# Harrow & Sons: Claims of the Dead

An offline detective game set in 1890s Britain. You play Nathaniel Graves, an insurance
investigator, and question suspects in free text or by voice. A local language model gives
the characters their voices, while a deterministic engine decides what is true, what has been
found and how the case ends.

> Status: early development. Bootcamp capstone project, built with a later Steam release in mind.

## Design in one line

The language model is the characters' **voice**, not the game's **brain**: evidence, unlocked
facts and endings are decided by plain Python rules, so the plot stays consistent, testable and
spoiler-safe.

## Requirements

- [uv](https://docs.astral.sh/uv/) (installs the right Python by itself)
- For development: [Ollama](https://ollama.com/) running locally. Release builds bundle their
  own model server, so players don't need Ollama.

## Quick start

```bash
uv sync
uv run hs --version
```

## Development

```bash
uv run pre-commit install    # once per clone: ruff + pyright before every commit
uv run ruff check --fix      # lint
uv run ruff format           # format
uv run pyright               # type check
uv run pytest                # tests (offline: no GPU, network or model needed)
uv run hs validate-case cases/01_greyhallow   # check a case: every problem, with file and place
uv run hs play-text tests/cases/manor --seed 1  # developer console: play a case without the LLM
```

A case is a folder of YAML files: logic (`case.yaml`, `scenes/`, `npcs/`, `evidence.yaml`,
`endings.yaml`) refers to everything by id, and every text the player sees is in
`i18n/<lang>/`. English is complete; another language may leave texts out, which then show in
English. Interface texts are in `locales/<lang>.yaml`. `tests/cases/manor` is a small example
that uses every part of the format.

### Prototype and Windows build

Model files go into `models/` (git-ignored):

- `ggml-small-q8_0.bin` from https://huggingface.co/ggerganov/whisper.cpp
- `Qwen3.5-4B-Q4_K_M.gguf` from https://huggingface.co/ggml-org/Qwen3.5-4B-GGUF
- `llama.cpp/`: the `bin-win-vulkan-x64` release from https://github.com/ggml-org/llama.cpp/releases,
  plus its `LICENSE` and `licenses/LICENSE-jsonhpp`
- `redist/vc_redist.x64.exe` from https://aka.ms/vs/17/release/vc_redist.x64.exe

```bash
uv run hs prototype                                     # through Ollama
uv run hs prototype --gguf models/Qwen3.5-4B-Q4_K_M.gguf  # through the bundled llama-server
uv run python tools/build_exe.py                        # build dist/HarrowPrototype/
```

On Linux (tested on Ubuntu 26.04 in WSL) the window needs WebKitGTK and PyGObject from the
system, so build the environment on the system Python 3.14 with its packages visible:

```bash
sudo apt install gir1.2-webkit2-4.1 python3-gi libportaudio2
uv venv --system-site-packages --python /usr/bin/python3
uv sync
uv run hs prototype --gguf models/Qwen3.5-4B-Q4_K_M.gguf --llama-server <path>/llama-server
```

Use the `bin-ubuntu-vulkan-x64` release of llama.cpp there. Inside WSL, point
`UV_PROJECT_ENVIRONMENT` at a folder in the Linux home, so the Windows `.venv` stays untouched.

## License

- **Source code** is MIT-licensed, see [LICENSE](LICENSE).
- **Game content**, meaning cases, series and character data, lore, dialogue, art and audio,
  is © 2026 Nicolai Turcan, all rights reserved. It may not be redistributed or sold.
- Third-party models, libraries and fonts keep their own licenses, listed in
  [CREDITS.md](CREDITS.md). Every one of them permits commercial use.

## AI disclosure

Character dialogue is generated during play by a local language model, within guardrails that
keep it to the case's facts. Scene and portrait art was generated with local image models and
selected and edited by hand.
