# Credits and third-party licenses

Every entry must allow commercial use. Check before adding; keep this file current.

## Models shipped with the game

| Component | License | Source |
|---|---|---|
| Qwen3.5-9B (dialogue, `high` profile) | Apache-2.0 | https://huggingface.co/Qwen/Qwen3.5-9B |
| Qwen3.5-4B, GGUF Q4_K_M (`Qwen3.5-4B-Q4_K_M.gguf`, dialogue, `lite` profile, bundled with `llama-server`) | Apache-2.0 | https://huggingface.co/ggml-org/Qwen3.5-4B-GGUF (from https://huggingface.co/Qwen/Qwen3.5-4B) |
| Qwen3-Embedding-0.6B, GGUF Q8_0 (`Qwen3-Embedding-0.6B-Q8_0.gguf`, finds the lore NPCs draw on; served by a second `llama-server`; `qwen3-embedding:0.6b` in Ollama during development) | Apache-2.0 | https://huggingface.co/Qwen/Qwen3-Embedding-0.6B-GGUF (from https://huggingface.co/Qwen/Qwen3-Embedding-0.6B) |
| Whisper small, ggml q8_0 (`ggml-small-q8_0.bin`, speech recognition) | MIT | https://huggingface.co/ggerganov/whisper.cpp |

## Models used to create art (not shipped)

Local files verified on 2026-12-09: SHA-256 matches the official file in the source repository.

| File (`ComfyUI/models/…`) | Model | License | Source repository | SHA-256 |
|---|---|---|---|---|
| `diffusion_models/flux-2-klein-4b-fp8.safetensors` | FLUX.2 [klein] 4B, fp8 | Apache-2.0 | black-forest-labs/FLUX.2-klein-4b-fp8 | `97ed34fe0567e436200f2faee3939b88f2b5d99f8af2a4dc16532c4245c0ccb6` |
| `diffusion_models/z_image_turbo_bf16.safetensors` | Z-Image Turbo (Tongyi-MAI) | Apache-2.0 | Comfy-Org/Z-Image-Turbo | `2407613050b809ffdff18a4ac99af83ea6b95443ecebdf80e064a79c825574a6` |
| `text_encoders/qwen_3_4b.safetensors` | Qwen3-4B text encoder | Apache-2.0 | Comfy-Org/Z-Image-Turbo, Comfy-Org/Flux-2-Klein-4B | `6c671498573ac2f7a5501502ccce8d2b08ea6ca2f661c458e708f36b36edfc5a` |
| `vae/ae.safetensors` | FLUX.1 autoencoder (used by Z-Image) | Apache-2.0 | Comfy-Org/Z-Image-Turbo | `afc8e28272cd15db3919bacdb6918ce9c1ed22e96cb12c4d5ed0fba823529e38` |
| `vae/flux2-vae.safetensors` | FLUX.2 VAE | Apache-2.0 | Comfy-Org/Flux-2-Klein-4B | `868fe7b343cc8f3a19dbcfcafbc3d5f888802be3f89bd81b65b3621a066ce8f3` |

The `flux2-vae.safetensors` from Comfy-Org/Flux-2-Dev is a different file (non-commercial license); don't swap it in.
ComfyUI itself (GPL-3.0, https://github.com/comfyanonymous/ComfyUI) is a tool only and is not distributed.

## Art made with online services

| Asset | Service | Terms |
|---|---|---|
| `cases/01_greyhallow/assets/scenes/study.png` (face repainted locally with FLUX.2 [klein] 4B; see `art/manifest.yaml`) | ChatGPT image generation (OpenAI), December 2026 | OpenAI Terms of Use: the user owns the output and may use it commercially; output must not be presented as human-made. https://openai.com/policies/terms-of-use/ |
| `cases/01_greyhallow/assets/scenes/dining_room.png`, `guest_corridor.png`, `housekeepers_room.png` (one corner taken back from the first version; see `art/manifest.yaml`), `boudoir.png`, `doctors_room.png`, `boathouse.png` (two versions blended; see `art/manifest.yaml`), `drawing_room.png` | ChatGPT image generation (OpenAI), December 2026 | OpenAI Terms of Use, as above. https://openai.com/policies/terms-of-use/ |

AI-generated art must be disclosed on the Steam store page.

Not allowed (non-commercial): FLUX.2 [klein] 9B, FLUX.1/FLUX.2 [dev], FLUX Kontext [dev].

## Runtime

| Component | License |
|---|---|
| llama.cpp `llama-server`, release b13146, Windows Vulkan build (bundled; ships its `LICENSE`) | MIT; bundles nlohmann/json (MIT, `LICENSE-jsonhpp`) |
| LLVM OpenMP runtime `libomp.dll` (part of the llama.cpp Windows build) | Apache-2.0 WITH LLVM-exception (`LICENSE-LLVM-OpenMP`) |
| Microsoft Visual C++ 2015-2022 Redistributable (x64), needed by `llama-server` on Windows; Steam installs it, other builds ship Microsoft's installer in `redist/` | Microsoft redistributable, free to ship with applications |
| Ollama (development only) | MIT |

`vulkan-1.dll` comes with the player's graphics driver and is not shipped. Without it
`llama-server` runs on the CPU.

## Python libraries

Licenses of runtime dependencies are listed here when they are added with `uv add`.

| Package | License |
|---|---|
| pydantic | MIT |
| PyYAML | MIT |
| platformdirs | MIT |
| openai (client for the local model server; no cloud calls) | Apache-2.0 |
| httpx2, httpcore2, idna | BSD-3-Clause |
| anyio, h11, jiter, sniffio, truststore | MIT |
| pywhispercpp (speech recognition; bundles whisper.cpp and ggml, both MIT, and the redistributable MSVC runtime DLLs) | MIT |
| sounddevice (microphone; bundles PortAudio, MIT, on Windows and macOS) | MIT |
| numpy | BSD-3-Clause (bundled parts: 0BSD, MIT, Zlib, CC0-1.0) |
| nicegui, fastapi, python-socketio, python-engineio, httptools, ifaddr, markdown2, simple-websocket, wsproto, watchfiles, annotated-doc, annotated-types, attrs, charset-normalizer, urllib3, typing-inspection, bottle, proxy_tools, pythonnet, clr_loader, uvloop (Linux/macOS), qtpy (Linux), pyobjc (macOS) | MIT |
| cffi | MIT-0 |
| pywebview, starlette, uvicorn, websockets, jinja2, markupsafe, itsdangerous, python-dotenv, tinycss2, webencodings, click, colorama, pycparser | BSD-3-Clause |
| pygments | BSD-2-Clause |
| packaging | Apache-2.0 OR BSD-2-Clause |
| aiohttp (Apache-2.0 AND MIT), aiofiles, aiosignal, frozenlist, multidict, propcache, yarl, python-multipart, opentelemetry-api, requests | Apache-2.0 |
| opentelemetry-sdk (spans of the turn graph and the model calls, written only to the local `telemetry.sqlite`; no exporter sends anything) | Apache-2.0 |
| aiohappyeyeballs, typing-extensions | PSF-2.0 |
| certifi, bidict, orjson (also Apache-2.0 OR MIT), tqdm (also MIT) | MPL-2.0, used unmodified |
| docutils | Public domain and BSD-2-Clause (its GPL part, an Emacs mode, is not in the Python package) |
| pydantic-ai-slim (NPC replies with a checked schema; its banner and online version check are switched off in code), pydantic-graph, genai-prices (price tables, never updated online by the game), logfire-api (no-op shim), tiktoken | MIT |
| griffelib | ISC |
| regex | Apache-2.0 AND CNRI-Python |
| chromadb (in-memory store of the lore vectors; its telemetry is switched off in code), onnxruntime (pulled in by chromadb; MIT), and their dependencies: bcrypt, flatbuffers, grpcio, googleapis-common-protos, hf-xet, huggingface-hub, importlib-resources, kubernetes, overrides, pypika, tenacity, tokenizers, tzdata, websocket-client, opentelemetry-proto, opentelemetry-semantic-conventions, opentelemetry-exporter-otlp-common, opentelemetry-exporter-otlp-proto-common, opentelemetry-exporter-otlp-proto-grpc | Apache-2.0 |
| aiohttp-retry, build, durationpy, jsonschema, jsonschema-specifications, markdown-it-py, mdurl, mmh3, pydantic-settings, pyproject-hooks, referencing, rich, rpds-py, typer | MIT |
| fsspec, httpx, httpcore, oauthlib, protobuf, python-dateutil | BSD-3-Clause |
| pybase64 | BSD-2-Clause |
| requests-oauthlib, shellingham | ISC |
| langgraph, langgraph-checkpoint, langgraph-checkpoint-sqlite, langgraph-prebuilt, langgraph-sdk (the turn graph and its SQLite saves), langchain-core, langchain-protocol, langsmith (pulled in by LangGraph; its tracing is switched off in code), aiosqlite | MIT |
| ormsgpack (checkpoint serializer) | Apache-2.0 OR MIT |
| meteorjson (pulled in by langchain-core). Its code is under MPL-2.0 AND (Apache-2.0 OR MIT): MPL-2.0 is file-level copyleft, so the game ships the wheel unchanged and names where its source is: https://pypi.org/project/meteorjson/ | MPL-2.0 AND (Apache-2.0 OR MIT) |
| distro, requests-toolbelt | Apache-2.0 |
| sqlite-vec | MIT OR Apache-2.0 |
| jsonpatch, jsonpointer, uuid-utils, zstandard | BSD-3-Clause |
| xxhash | BSD-2-Clause |

Not used: `faster-whisper`. It depends on PyAV, whose wheels bundle FFmpeg built with x264 and
x265 (GPL), which is unclear for a commercial game.

Game window on Windows: Microsoft Edge WebView2 Runtime (Microsoft, free to redistribute with
the Evergreen Bootstrapper or the Evergreen Standalone Installer). Windows 11 ships it. Without
it the game opens in the web browser.

## Build tools (not shipped, except where noted)

| Tool | License |
|---|---|
| PyInstaller (packs the game into an executable; its bootloader is in the build) | GPL-2.0-or-later with an exception that allows distributing the built program under any license, commercial included |
| pyinstaller-hooks-contrib (its runtime hooks are in the build) | runtime hooks Apache-2.0; the rest GPL-2.0-or-later, build time only |
| altgraph, pefile, setuptools | MIT |
| pywin32-ctypes | BSD-3-Clause |

Not used: Nuitka. It is AGPL-3.0, which is unclear for a commercial game.

## Notebooks (development only, not shipped)

`notebooks/intent_classifier.ipynb` trains the intent classifier; the game ships only the
exported weights (`classifiers/intent.json`) and runs them with numpy.

| Package | License |
|---|---|
| scikit-learn, scipy, joblib, threadpoolctl, cloudpickle | BSD-3-Clause |
| matplotlib (Matplotlib License, PSF-based), contourpy, cycler, kiwisolver (BSD-3-Clause), fonttools, pyparsing (MIT), pillow (MIT-CMU) | permissive |
| ipykernel, ipython, ipython-pygments-lexers, jupyter-client, jupyter-core, jupyterlab-pygments, nbclient, nbconvert, nbformat, matplotlib-inline, traitlets, comm, mistune, pandocfilters, fastjsonschema, nest-asyncio2, psutil, pyzmq (bundles libzmq, MPL-2.0, unmodified), prompt-toolkit | BSD-3-Clause |
| tornado | Apache-2.0 |
| asttokens | Apache-2.0 |
| beautifulsoup4, soupsieve, debugpy, executing, jedi, parso, pure-eval, stack-data, narwhals, turbohtml, wcwidth | MIT |
| defusedxml | PSF-2.0 |

## Game master's console (development only, not shipped)

`hs gm` is an MCP server for looking into a saved game and granting evidence or flags while
testing. It is a dev dependency and never part of the release build.

| Package | License |
|---|---|
| fastmcp, fastmcp-slim, cyclopts, jsonschema-path, pathable, py-key-value-aio, aiofile, caio | Apache-2.0 |
| mcp, mcp-types, beartype, cachetools, docstring_parser, exceptiongroup, jsonref, openapi-pydantic, pyjwt, rich-rst, uncalled-for | MIT |
| joserfc, sse-starlette, pyperclip | BSD-3-Clause |
| cryptography | Apache-2.0 OR BSD-3-Clause |
| dnspython | ISC |
| email-validator | Unlicense |
| pywin32 (Windows) | PSF-2.0 |

## Fonts

To choose; SIL Open Font License only, with German umlauts and ß.
