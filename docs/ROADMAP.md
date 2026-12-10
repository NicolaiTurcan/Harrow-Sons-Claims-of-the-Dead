# Roadmap

Six-week plan for the capstone: from 9 December 2026 to the defence in late January 2027.
Status as of 10 December 2026.

**Priority:** [M] must · [S] should · [C] could
**Status:** ✅ done · 🔶 in progress · ⬜ not started

## Calendar

Weeks 3 and 4 fall on the holidays, so they carry less work.

| Week | Dates | Focus |
|---|---|---|
| 1 | 9–15 Dec | Foundation and technical prototype |
| 2 | 16–22 Dec | Game engine and case content |
| 3 | 23–29 Dec (holidays) | LLM agents |
| 4 | 30 Dec – 5 Jan (holidays) | Interface and art |
| 5 | 6–12 Jan | Safety, evals, localisation, telemetry |
| 6 | 13–19 Jan | Release |
| Buffer | 20 Jan – defence | |

## Week 1: foundation and prototype

| | Task | Status |
|---|---|---|
| [M] | Repository, uv, CI on Windows, Linux and macOS, ruff, pyright, pre-commit, Claude Code hooks and skills | ✅ |
| [M] | **Technical prototype:** full-screen NiceGUI window → scene picture with clickable polygons → voice → whisper → input field → reply from Qwen 3.5 9B streamed through the OpenAI-compatible API (Ollama now, the same code against `llama-server` later). Checked on Windows and Linux | ✅ |
| [M] | **Packaging check:** build the prototype into an exe together with `llama-server` and run it on a clean machine. If it does not build, we find out now, not in week 6 | ✅ |
| [M] | Pydantic case schemas, condition language, case loader, i18n with English fallback | ✅ |
| [M] | World bible, true timeline and evidence matrix for the main case; script of the tutorial case | ⬜ |
| [S] | Art style guide and first generations in ComfyUI | ✅ |

**Result:** the prototype works, the schemas are agreed, the lore is fixed.

### Done so far

- `uv run hs prototype` runs the first scene, the study where the victim was found:
  - eight clickable objects, highlighted on hover;
  - push-to-talk voice input;
  - a housemaid NPC answering in English or German, with the reply streamed word by word.
- `harrow.llm`: streams replies from any OpenAI-compatible local server. Clear errors when the
  server is down or the model is missing; a warm-up request at start.
- `harrow.voice`: offline speech recognition with whisper.cpp (Whisper small). A 3–4 s question
  is recognised in about 0.35 s on the CPU, leaving the GPU to the LLM.
- Art pipeline: `tools/gen_assets.py` drives a local ComfyUI over its HTTP API. Every approved
  asset is recorded in `art/manifest.yaml` with its prompt, model and seed, so it can be
  regenerated.
- The first scene is generated and approved. Style: realistic oil painting in the manner of
  British painters of the 1890s.
- `harrow.llama_server`: the game starts its own `llama-server` on a free local port with a
  random API key, waits until the model is loaded and stops the server on exit. On Windows the
  server is also stopped when the game crashes or is killed (job object). `hs prototype --gguf`
  uses it; the packaged build always does.
- Packaging: `tools/build_exe.py` builds `dist/HarrowPrototype/` with PyInstaller (one folder,
  3.5 GB, almost all of it models). Tested in Windows Sandbox with no GPU and no network:
  the 4B model on the CPU answers in 0.5 s to the first words and 1.9 s for the whole reply.
- Linux: the prototype runs in WSL Ubuntu 26.04 with a WebKitGTK window and the Linux build of
  `llama-server`; the 4B model on the CPU answers in 0.6 s to the first words.
- The input field and the buttons stay locked until the model can answer, so a question asked
  while the model is still loading no longer fails.
- Case format (`harrow.engine`): Pydantic schemas for every file of a case folder, the
  condition language, effects, an immutable `CaseState`, and the choice of ending. The loader
  reports every mistake at once, with the file and the place in it; `hs validate-case` prints
  them, or how complete each translation is. A small made-up case in `tests/cases/manor`
  exercises every part; the study of Greyhallow is the first real scene in the new format.
- i18n: one catalog for the interface (`locales/`) and the open case, `t()` with English as the
  fallback. The prototype's texts all come through it, and `--lang de` shows a German interface.
- 114 offline tests, among them the first test of the screen (NiceGUI's simulated user); ruff,
  pyright and CI are green.

### Decisions

1. Order: prototype → packaging → schemas. Lore runs in parallel and may slip into week 2.
2. Lore: Claude drafts in English, the author edits and approves.
3. The prototype is half production code: `harrow.llm` and `harrow.voice` are written properly
   with types and tests; the screen itself is throwaway. The real interface comes in week 4.
4. Models: Qwen 3.5 9B and 4B, chosen by a flag; a 4B GGUF file for `llama-server`.
5. Linux is checked in WSL Ubuntu (WSLg). A microphone in WSL is not required.
6. Packaging: `nicegui-pack` (PyInstaller), with Nuitka as the fallback. Tested in Windows
   Sandbox with 4B on the CPU.
7. The prototype uses a real scene from the main case, not a placeholder.
8. Claude generates art itself through the ComfyUI API; the author picks from 4 candidates.
9. Speech recognition uses **whisper.cpp (`pywhispercpp`, MIT) instead of `faster-whisper`**.
   `faster-whisper` depends on PyAV, whose wheels bundle FFmpeg with GPL codecs (x264, x265),
   which is not clear enough for a commercial game.
10. Qwen's "thinking" mode is switched off: it costs seconds per line of dialogue. The same
    request field works in Ollama and `llama-server`; the bundled server also starts with
    thinking off.
11. Screen layout for week 4, decided after testing the prototype:
    - **Investigation** scenes have no chat. Clicking an object opens a pop-up with a close-up
      and a description. The player either keeps it in the notebook or puts it back.
    - Every scene has more clickable objects than evidence, so clicking everything does not
      solve the case.
    - **Interrogation** scenes show the NPC painted into the scene at full height, with the
      dialogue box at the bottom of the screen. A portrait card in the dialogue box shows the
      NPC's emotion.
12. Packaging uses PyInstaller in one-folder mode. Nuitka is dropped as the fallback: it is now
    AGPL-3.0.
13. The model server is llama.cpp b13146, Vulkan build, with Qwen 3.5 4B Q4_K_M in GGUF
    (ggml-org, Apache-2.0). On Windows it needs the Microsoft Visual C++ Redistributable:
    Steam installs it for the player, other builds ship Microsoft's installer.
14. Case format, decided before step 7:
    - Logic files hold only ids, conditions and effects. Every player-visible text lives in
      `i18n/<lang>/` as nested YAML that mirrors the case. An NPC fact has two texts:
      `knowledge` (English, for the model only) and a translated notebook entry.
    - Conditions: `flag`, `evidence` (in the notebook), `presented` (shown to an NPC),
      `trust` and `pressure` (always with `npc`, bounds inclusive), `time`, `visited`,
      `accused` and `cited` (the final accusation), `all`, `any`, `not`, `always`.
    - Time is written `"09:30"` on the first day and `"day 2, 08:00"` after it: the storm cuts
      the island off for about 36 hours.
    - Effects: only `set_flag` and shifts of trust or pressure, kept within 0–100. New scenes
      and objects appear through `available_when`. Flags are not declared: a flag exists
      where an effect sets it, and a condition on a flag nothing sets is an error.
    - Endings are checked in order and the last one must be `always`. Deals live in the NPC
      file with `on_accept` / `on_decline` effects; the pause for the player's choice comes
      with the graph in week 2.
    - Cases are written by the developer only, so there is no format version. Player-made
      cases are out of scope until after the defence.

### Acceptance criteria

| # | Criterion | Status |
|---|---|---|
| 1 | `hs prototype` opens a full-screen window, F11 toggles it, `--browser` is the fallback | ✅ native window with WebView2; without it the game opens in the browser by itself (tested in Windows Sandbox) |
| 2 | Hover highlights the glass, a click shows its description; polygons are stored as 0–1 fractions | ✅ |
| 3 | Hold the mic button, release it, and the text (en/de) appears in the input field | ✅ English tested live; German not yet tested by voice |
| 4 | The reply streams and time to first words is shown; works with 9B and 4B; `--lang de` answers in German | ✅ |
| 5 | Model server off → a clear message, no crash | ✅ covered by tests |
| 6 | The same code works with `llama-server`; only the URL changes | ✅ |
| 7 | The exe starts `llama-server` on a free port and stops it on exit, leaving no processes behind | ✅ also after a crash or a kill from Task Manager |
| 8 | The exe runs in Windows Sandbox (4B on the CPU); response time recorded | ✅ first words 0.51 s, whole reply 1.85 s (Ryzen 7 3800XT, 8 cores) |
| 9 | Window and streaming work in WSL Ubuntu | ✅ WebKitGTK window, Linux `llama-server`, 4B on the CPU: first words 0.64 s, whole reply 2.87 s |
| 10 | Schemas, condition language and loader are tested; `t()` falls back to English | ✅ every condition and mistake kind has a test; `validate-case` passes for Greyhallow |
| 11 | ruff, pyright, pytest and CI are green | ✅ |
| 12 | Lore of the main case and the tutorial script are approved (may move to week 2) | ⬜ |

### Risks

- Players on Windows 10 may lack Microsoft Edge WebView2, which the game window needs. The game
  falls back to the browser for now. The release will ship Microsoft's free WebView2
  installer; the Standalone Installer is safer than the Bootstrapper, which once failed to
  download during testing.
- On a new machine the first long prompt on the GPU takes about 20 s while Vulkan compiles its
  shaders (once; the driver caches them). The game does it while loading, with the NPC's real
  prompt.
- On Linux the window needs WebKitGTK and PyGObject from the system (`gir1.2-webkit2-4.1`,
  `python3-gi`), so the Python environment must be built on the system Python. How the Linux
  release ships them (Steam Runtime or a bundled Qt) is decided with the Linux builds.
- On Linux a clean exit stops `llama-server`, but a killed game leaves it running: the Windows
  job object has no Linux counterpart yet (`PR_SET_PDEATHSIG` would be one). Needed before the
  Linux builds.
- In WSL, Vulkan sees no GPU, so `llama-server` runs on the CPU there. This only matters for
  testing; a real Linux machine with a GPU driver is not affected.
- ComfyUI and Qwen do not fit into 10 GB of VRAM together. This only matters during
  development, because art is generated in advance.
- SmartScreen warnings on an unsigned exe.
- The response time was measured on a fast 8-core CPU; weak laptops without a GPU will be
  slower.

Resolved in week 1: switching off thinking in `llama-server` (the same request field as in
Ollama) and native libraries in the exe (PyInstaller finds whisper.cpp, ggml and PortAudio).

### Steps

1. Environment ✅
2. Dependencies and `harrow.llm` ✅
3. Generate the study scene ✅
4. `harrow.voice` and `hs prototype` ✅
5. `llama-server`, exe and Windows Sandbox ✅
6. WSL check ✅
7. Schemas, conditions, loader, i18n ✅
8. Lore, between the other steps ⬜

## Week 2: game engine and content

| | Task | Status |
|---|---|---|
| [M] | Rules, game clock, trust and pressure, notebook, accusation, endings | ⬜ |
| [M] | `validate-case`: golden path and fuzzer | ⬜ |
| [M] | Content for the tutorial case and the main case in English (YAML and lore) | ⬜ |
| [M] | Temporary button-based dialogue: both cases can be finished without the LLM | ⬜ |
| [S] | Intent dataset (first ~200 phrases) | ⬜ |

**Result:** every ending can be reached; tests are green.

## Week 3: LLM agents

| | Task | Status |
|---|---|---|
| [M] | LLM client with profiles, prompts, `NPCReply` with a validator and retries | ⬜ |
| [M] | Lore indexing, multilingual RAG with a visibility filter, critique and retry, adaptive routing | ⬜ |
| [M] | Turn graph in LangGraph: dispatch → workers → finalize; SQLite checkpoints; NPC memory; `interrupt` for deals and the accusation | ⬜ |
| [M] | Intent classifier (notebook, baselines, threshold) and a fast path | ⬜ |
| [S] | MCP server and `MCPToolProvider`, `secret_guard` and `audit_hook` hooks, ledger | ⬜ |

**Result:** players can talk to NPCs freely without breaking the plot.

## Week 4: interface and art

| | Task | Status |
|---|---|---|
| [M] | Main menu, casebook, game screen in two modes (see decision 11), notebook, presenting evidence, accusation screen | ⬜ |
| [M] | Pause menu, save and load, settings, full screen, voice input | ⬜ |
| [M] | All assets generated with `gen_assets.py`; hotspots marked up | ⬜ |
| [S] | Sound (storm, paper, footsteps), highlight animations | ⬜ |

**Result:** the game looks and plays like a game.

## Week 5: safety, evals, localisation, telemetry

| | Task | Status |
|---|---|---|
| [M] | Adversarial and other datasets, deepeval, a calibrated LLM judge, `EVAL_REPORT.md` | ⬜ |
| [M] | German localisation: UI, strings and NPC sheets for both cases (lore stays English); LLM judge for German quality | ⬜ |
| [M] | `hs validate-case --strict`: fails when a language listed in `case.yaml` is not fully translated; CI runs it for every case, so no incomplete translation reaches a release. Without `--strict` it only reports, as now | ⬜ |
| [M] | Telemetry (events, OpenTelemetry, JSONL) and in-game dashboard: Case Report, Under the Hood, spoiler-free Progress | ⬜ |
| [S] | Bot player; click heat map | ⬜ |

**Result:** metrics are measured, the German version exists, the dashboard is in the game.

## Week 6: release

| | Task | Status |
|---|---|---|
| [M] | CI green on 3 operating systems; first-start check of model server, model file and microphone, with hints | ⬜ |
| [M] | Benchmark of the model profiles → final system requirements | ⬜ |
| [M] | Playtest with 3–5 people → fixes → data for the dashboard | ⬜ |
| [M] | Windows build (exe with bundled `llama-server`), tested on a clean machine | ⬜ |
| [M] | README (install on 3 OSes), ARCHITECTURE, CASE_AUTHORING, AI_ACT_MEMO, CREDITS | ⬜ |
| [M] | Live demo rehearsal and a 3–5 minute backup video | ⬜ |
| [S] | Web presentation of the architecture: turn graph, RAG, safety layers, metrics | ⬜ |
| [S] | A/B test on latency with a hypothesis test | ⬜ |

**Result:** ready to hand in.

## If time allows (in priority order)

1. A user folder for custom cases (mods)
2. Reputation and Conscience carried across cases
3. Art style consistency check with a CNN
4. Clustering of playthroughs
5. Tracking the player's lies
6. Case II
7. Linux and macOS builds
