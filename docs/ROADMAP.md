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
| [M] | **Technical prototype:** full-screen NiceGUI window → scene picture with clickable polygons → voice → whisper → input field → reply from Qwen 3.5 9B streamed through the OpenAI-compatible API (Ollama now, the same code against `llama-server` later). Checked on Windows and Linux | 🔶 |
| [M] | **Packaging check:** build the prototype into an exe together with `llama-server` and run it on a clean machine. If it does not build, we find out now, not in week 6 | ⬜ |
| [M] | Pydantic case schemas, condition language, case loader, i18n with English fallback | ⬜ |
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
- 19 offline tests; ruff, pyright and CI are green.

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
10. Qwen's "thinking" mode is switched off: it costs seconds per line of dialogue.
11. Screen layout for week 4, decided after testing the prototype:
    - **Investigation** scenes have no chat. Clicking an object opens a pop-up with a close-up
      and a description. The player either keeps it in the notebook or puts it back.
    - Every scene has more clickable objects than evidence, so clicking everything does not
      solve the case.
    - **Interrogation** scenes show the NPC painted into the scene at full height, with the
      dialogue box at the bottom of the screen. A portrait card in the dialogue box shows the
      NPC's emotion.

### Acceptance criteria

| # | Criterion | Status |
|---|---|---|
| 1 | `hs prototype` opens a full-screen window, F11 toggles it, `--browser` is the fallback | 🔶 browser mode works; without WebView2 the game falls back to the browser by itself. The native window is still to be checked |
| 2 | Hover highlights the glass, a click shows its description; polygons are stored as 0–1 fractions | ✅ |
| 3 | Hold the mic button, release it, and the text (en/de) appears in the input field | ✅ English tested live; German not yet tested by voice |
| 4 | The reply streams and time to first words is shown; works with 9B and 4B; `--lang de` answers in German | ✅ |
| 5 | Model server off → a clear message, no crash | ✅ covered by tests |
| 6 | The same code works with `llama-server`; only the URL changes | ⬜ |
| 7 | The exe starts `llama-server` on a free port and stops it on exit, leaving no processes behind | ⬜ |
| 8 | The exe runs in Windows Sandbox (4B on the CPU); response time recorded | ⬜ |
| 9 | Window and streaming work in WSL Ubuntu | ⬜ |
| 10 | Schemas, condition language and loader are tested; `t()` falls back to English | ⬜ |
| 11 | ruff, pyright, pytest and CI are green | ✅ |
| 12 | Lore of the main case and the tutorial script are approved (may move to week 2) | ⬜ |

### Risks

- Switching off Qwen's thinking works differently in Ollama and `llama-server`. Solved for
  Ollama; still to check for `llama-server`.
- Players on Windows 10 may lack Microsoft Edge WebView2, which the game window needs. The game
  falls back to the browser for now. The release will ship Microsoft's free WebView2
  installer.
- pywebview in WSLg needs GTK or Qt.
- ComfyUI and Qwen do not fit into 10 GB of VRAM together. This only matters during
  development, because art is generated in advance.
- Native libraries (whisper.cpp, ggml) inside the exe; SmartScreen warnings on an unsigned exe.

### Steps

1. Environment ✅
2. Dependencies and `harrow.llm` ✅
3. Generate the study scene ✅
4. `harrow.voice` and `hs prototype` ✅
5. `llama-server`, exe and Windows Sandbox ⬜
6. WSL check ⬜
7. Schemas, conditions, loader, i18n ⬜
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
