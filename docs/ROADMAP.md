# Roadmap

Plan for the capstone in six stages, from 9 December 2026 to graduation on 15 January 2027.
Status as of 11 December 2026.

**Priority:** [M] must · [S] should · [C] could
**Status:** ✅ done · 🔶 in progress · ⬜ not started · ➡️ moved to a later stage

## Calendar

The stages follow the bootcamp schedule. The vacation (19 December – 3 January) is a break from
the bootcamp, not from the project: stages 3 and 4 run there at a lighter pace.

| Stage | Dates | Focus | Checkpoint |
|---|---|---|---|
| 1 | 9–13 Dec | Foundation and technical prototype | Capstone kickoff, 11 Dec |
| 2 | 14–18 Dec | Lore, game engine and case content | PM meeting 1, 16 Dec: show the lore and the engine. 18 Dec, last day before the vacation: every ending reachable without the LLM |
| 3 | 19–26 Dec (vacation) | LLM agents and telemetry | Free conversation with NPCs |
| 4 | 27 Dec – 3 Jan (vacation) | Interface and art | The game looks and plays like a game |
| 5 | 4–8 Jan | Safety, evals, localisation, dashboard | PM meeting 2, 6 Jan. **Midterm presentation, 8 Jan:** the whole game in English, first metrics, first build |
| 6 | 9–13 Jan | Release and rehearsal | PM meeting 3, 13 Jan: release candidate, demo rehearsed |
| | 14–15 Jan | | Mock presentation, 14 Jan; graduation, 15 Jan |

Nothing was cut when the schedule moved the end from late January to 15 January. Instead, some
tasks moved to an earlier stage:

- lore and the tutorial script: stage 1 → stage 2, done there and approved by the author on 11 Dec;
- telemetry events, OpenTelemetry spans and JSONL export: stage 5 → stage 3, written together
  with the turn graph;
- drafts of the eval datasets: stage 5 → stage 4, written while ComfyUI generates art;
- `tools/translate_case.py` and draft German case texts: stage 5 → stage 4;
- the first Windows build of the whole game: stage 6 → stage 5, before the midterm;
- drafts of `ARCHITECTURE.md` and `AI_ACT_MEMO.md`: stage 6 → stage 5, as midterm material;
- [S] the latency A/B test: stage 6 → stage 5, with the eval run.

There is no buffer week any more. The [S] and [C] tasks are the buffer: when a stage falls
behind, they go first.

## Stage 1: foundation and prototype

| | Task | Status |
|---|---|---|
| [M] | Repository, uv, CI on Windows, Linux and macOS, ruff, pyright, pre-commit, Claude Code hooks and skills | ✅ |
| [M] | **Technical prototype:** full-screen NiceGUI window → scene picture with clickable polygons → voice → whisper → input field → reply from Qwen 3.5 9B streamed through the OpenAI-compatible API (Ollama now, the same code against `llama-server` later). Checked on Windows and Linux | ✅ |
| [M] | **Packaging check:** build the prototype into an exe together with `llama-server` and run it on a clean machine. If it does not build, we find out now, not in stage 6 | ✅ |
| [M] | Pydantic case schemas, condition language, case loader, i18n with English fallback | ✅ |
| [M] | World bible, true timeline and evidence matrix for the main case; script of the tutorial case. Moved to stage 2 | ✅ done in stage 2, 11 Dec |
| [S] | Art style guide and first generations in ComfyUI | ✅ |

**Result:** the prototype works and the schemas are agreed. The lore moved to stage 2 and was done there on 11 Dec.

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

1. Order: prototype → packaging → schemas. Lore runs in parallel and may slip into stage 2.
2. Lore: Claude drafts in English, the author edits and approves.
3. The prototype is half production code: `harrow.llm` and `harrow.voice` are written properly
   with types and tests; the screen itself is throwaway. The real interface comes in stage 4.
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
11. Screen layout for stage 4, decided after testing the prototype:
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
      with the graph in stage 3.
    - Cases are written by the developer only, so there is no format version. Player-made
      cases are out of scope until after graduation.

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
| 12 | Lore of the main case and the tutorial script are approved | ✅ moved to stage 2; approved by the author 11 Dec |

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
- The schedule ends on 15 January with no buffer week. Tasks moved to earlier stages, the [S]
  and [C] tasks give way first, and the midterm on 8 January is the checkpoint: by then the
  whole game must play in English.
- The response time was measured on a fast 8-core CPU; weak laptops without a GPU will be
  slower.

Resolved in stage 1: switching off thinking in `llama-server` (the same request field as in
Ollama) and native libraries in the exe (PyInstaller finds whisper.cpp, ggml and PortAudio).

### Steps

1. Environment ✅
2. Dependencies and `harrow.llm` ✅
3. Generate the study scene ✅
4. `harrow.voice` and `hs prototype` ✅
5. `llama-server`, exe and Windows Sandbox ✅
6. WSL check ✅
7. Schemas, conditions, loader, i18n ✅
8. Lore: moved to the start of stage 2, done there 11 Dec ✅

## Stage 2 (14–18 Dec): lore, game engine and content

| | Task | Status |
|---|---|---|
| [M] | World bible, true timeline and evidence matrix for the main case; script of the tutorial case (from stage 1). Approved by the author; shown at PM meeting 1 on 16 Dec | ✅ approved by the author 11 Dec |
| [M] | Rules, game clock, trust and pressure, notebook, accusation, endings | ✅ 11 Dec |
| [M] | `validate-case`: golden path and fuzzer | ✅ 11 Dec: golden paths replayed, every ending needs one; `--fuzz N` random games |
| [M] | Content for the tutorial case and the main case in English (YAML and lore) | ✅ 11 Dec: lore and YAML of both cases; scene pictures other than the study are placeholders until stage 4 |
| [M] | Developer console `hs play-text` instead of a temporary button interface: both cases can be finished without the LLM | ✅ 11 Dec |
| [S] | Intent dataset (first ~200 phrases) | ⬜ |
| [M] | A short `docs/ARCHITECTURE.md` with the architecture diagram; extended in stage 5 | ⬜ |
| [M] | First ~20 adversarial questions that try to get secrets out of the NPCs (`evals/datasets/attacks.jsonl`); grows to ~100 in stage 4 | ⬜ |

**PM meeting 1 (16 Dec):** show what is done: the prototype, the case format, the lore and the
engine. The author alone approves; the meeting does not.
**Result by 18 Dec:** every ending can be reached; tests are green.

### Decisions

1. Order: the lore first, approved by the author (11 Dec); the engine from 15 Dec; then the case
   YAML, golden paths, the fuzzer and the developer console.
2. Lore and secrets live in separate files:
   - `cases/<case>/lore/*.md` holds background only, for retrieval. Each file starts with
     front matter `visibility: public` or `visibility: npc:<id>`.
   - Every secret lives only in an NPC fact with an unlock condition.
   - The truth of the case (timeline, evidence matrix, culprit, ending conditions) is in
     `cases/<case>/DESIGN.md`, which is for the author and is never indexed.
   - A test checks that no key secret appears in `lore/`.
3. The main case has 6 NPCs (the maid Molly Pascoe is a full NPC) and 7 scenes (Lady Vael's
   boudoir is in).
4. Game time is spent by moving (15 minutes), examining any object, evidence or not (5), and
   starting a conversation (15, however many lines it has; changed by the author on 11 Dec).
   Lines, presenting evidence in a conversation, taking or returning evidence and opening the
   notebook are free. Moving to another scene or talking to someone else ends a conversation. At
   23:00 Graves goes to bed and the clock jumps to 07:00 the next day. The numbers live in
   `case.yaml` and get tuned by playing. When time runs out, the case ends unsolved.
5. A line of dialogue has a tactic: ask, persuade or press. Each NPC sheet sets the reaction.
   - Tactics can be repeated, but each persuasion in the same conversation works less well, and
     each press lowers trust, more so for the innocent.
   - Below an NPC's trust threshold, the NPC refuses to talk for 2 game hours. Never for good,
     so the case cannot get stuck.
   - From stage 3 the intent classifier picks the tactic.
6. Prompt injection: a suspicious line never reaches the model. The NPC answers with a fixed,
   in-character line from i18n, trust drops, and the event goes to telemetry.
7. The engine reveals facts by topic. Each fact has a `topic`: an NPC, an evidence id or a case
   subject such as `the_night`. Asking about a topic reveals the unlocked facts on it. From
   stage 3 the model is told which fact to reveal and only puts it into words, so golden paths
   behave the same with and without the LLM.
8. The accusation names a suspect and fills three slots, motive, means and opportunity, or
   names suicide with no slots. Condition: `cited: {evidence: memorial_card, as: motive}`. A
   confirmation step follows.
9. Searching a private room (not the crime scene or a shared room) raises the chance that its
   owner walks in, for example by 8% for each object examined; the numbers are in the scene YAML. The
   random seed is stored in the case state, so saves and tests are reproducible. Caught: thrown
   out, the owner's trust −20, the room closed for 2 hours.
10. Golden paths: `cases/<case>/playthroughs/<ending>.yaml` with a seed, actions and the
    expected ending, one per ending; `validate-case` and pytest replay them.
11. Fuzzer: `validate-case --fuzz N` runs seeded random playthroughs. It checks for crashes and
    that every run ends, and reports content nobody reached. CI runs a small N.
12. `hs play-text` is a developer console, never shown to players: numbered actions with an
    explicit tactic, and the clock, trust, pressure and flags on screen. It uses the same action
    API as golden paths, the fuzzer and the future bot player.
13. The tutorial case uses every mechanic, gently: 09:00 until the auditors arrive at 17:00,
    search risk only in Mr Harrow's office. Every ending sends Graves to Cornwall.
14. Each case opens with an introduction (why Graves is there and how much time he has), stored
    as an i18n text.
15. `ARCHITECTURE.md` uses Mermaid diagrams. The 20 adversarial questions are 15 English and 5
    German and cover every attack type; a test checks that their fact ids exist.
16. Screen requirements for stage 4, recorded now: a clock dial top left, bag (inventory) and
    journal icons that open pop-ups; "Present" in a conversation opens the inventory;
    persuading, pressing and accusing are recognised from what the player says, not from
    buttons; the accusation gets a confirmation dialog with its slots.
17. Every object has three texts: a name, a description (what Graves sees) and a thought (what he
    makes of it). The thought tells the player what kind of object it is: a clue to the death,
    evidence of a secret that is not the death, or nothing that matters. Decided by the author on
    11 Dec.

Out of scope for stage 2: the LLM graph, training the intent classifier, the real interface,
German case texts, art for new scenes, hints, NPC schedules.

### Acceptance criteria

| # | Criterion | Status |
|---|---|---|
| 1 | The design and lore of both cases are approved by 16 Dec; the loader rejects a lore file with no visibility or an unknown NPC | ✅ approved by the author 11 Dec; the loader checks visibility, unknown NPCs (11 Dec) and secrets |
| 2 | Action costs come from `case.yaml`; after 23:00 the next time is 07:00; running out of time ends the case unsolved | ✅ a conversation costs its time once since 11 Dec |
| 3 | Each persuasion in one conversation gains less; pressing lowers trust; below the threshold the NPC refuses and talks again 2 hours later | ✅ |
| 4 | A prompt injection gets the fixed in-character line and lowers trust | ✅ the engine side: a `rude` line and the `rebuff` text; telemetry in stage 3 |
| 5 | Asking about a topic reveals only the unlocked facts on it; their effects apply once | ✅ |
| 6 | Search risk: one seed, one outcome; caught means thrown out, −20 trust, room closed for 2 hours; rooms without risk never catch the player | ✅ |
| 7 | Accusation slots are checked by role: the right evidence in the wrong slot does not count | ✅ |
| 8 | The case state with its seed, refusals and revealed facts survives a JSON round trip | ✅ |
| 9 | Every ending of both cases has a golden path; all pass in `validate-case` and CI | ✅ 11 Dec: 3 + 5 golden paths in `playthroughs/`; `validate-case` replays them, in pytest and in CI |
| 10 | Fuzzer: no crashes, every run ends, no unreachable evidence in either case | ✅ 11 Dec: CI plays 200 random games of each case; evidence nobody collects fails, other content nobody reaches is listed |
| 11 | Both cases can be played to every ending in `hs play-text` | ✅ 11 Dec: every golden path plays through the console |
| 12 | Each case has an English introduction | ✅ both, as the `intro` text |
| 13 | `ARCHITECTURE.md` has Mermaid diagrams; the 20 adversarial questions pass the schema check and their fact ids exist | ⬜ |
| 14 | ruff, pyright (strict for `engine/`), pytest and CI are green | 🔶 green locally after every task (201 tests, 11 Dec); CI is checked by the author after a push |

### Risks

- The stage is crowded: tactics, topics and search risk added about a day. If it falls behind,
  the [S] intent dataset goes first, then the fuzzer report moves to 19–20 Dec.
- The balance numbers (time costs, trust, the chance of being caught) are guesses until they
  are tuned in `play-text` and the playtest.
- Stage 3 has to find the topic of a free-text question. Fallback: the model returns the topic
  in its structured reply.

### Steps

1. 11–13 Dec: design and lore of both cases, introductions ✅
2. 14 Dec: the author reviews and edits ✅ (11 Dec)
3. 15 Dec: lore approved ✅ (11 Dec). Engine: actions ✅, clock and night ✅, tactics and refusals ✅, fact topics ✅, seeded search risk ✅ (started 11 Dec),
   accusation slots ✅; the test case grows ✅; tests ✅. The engine was finished on 11 Dec.
4. 16 Dec: PM meeting 1. Engine finished ✅, `hs play-text` ✅ (11 Dec; `save` writes a
   playthrough, the start of a golden path), tutorial case YAML ✅ (11 Dec, with golden paths for
   its three endings).
5. 17 Dec: main case YAML and English texts ✅; golden paths for both cases ✅; the loader rejects
   lore for an unknown NPC ✅ (all done 11 Dec).
6. 18 Dec: fuzzer ✅ (11 Dec), `ARCHITECTURE.md`, 20 adversarial questions, [S] intents, ROADMAP and README.

## Stage 3 (19–26 Dec, vacation): LLM agents and telemetry

| | Task | Status |
|---|---|---|
| [M] | LLM client with profiles, prompts, `NPCReply` with a validator and retries | ⬜ |
| [M] | Lore indexing, multilingual RAG with a visibility filter, critique and retry, adaptive routing | ⬜ |
| [M] | Turn graph in LangGraph: dispatch → workers → finalize; SQLite checkpoints; NPC memory; `interrupt` for deals and the accusation | ⬜ |
| [M] | Intent classifier (notebook, baselines, threshold) and a fast path | ⬜ |
| [M] | Telemetry, written with the graph (from stage 5): events in SQLite, an OpenTelemetry span for each graph node, JSONL export | ⬜ |
| [S] | MCP server and `MCPToolProvider`, `secret_guard` and `audit_hook` hooks, ledger | ⬜ |

**Result by 26 Dec:** players can talk to NPCs freely without breaking the plot; every turn is
recorded in the telemetry.

## Stage 4 (27 Dec – 3 Jan, vacation): interface and art

| | Task | Status |
|---|---|---|
| [M] | Main menu, casebook, game screen in two modes (see decision 11), notebook, presenting evidence, accusation screen | ⬜ |
| [M] | Pause menu, save and load, settings, full screen, voice input | ⬜ |
| [M] | All assets generated with `gen_assets.py`; hotspots marked up | ⬜ |
| [M] | Drafts of the eval datasets (from stage 5): attacks (from ~20 to ~100), legitimate questions, lore QA, language, the rest of the intents. Written while ComfyUI generates art | ⬜ |
| [M] | `tools/translate_case.py` and draft German texts for both cases (from stage 5) | ⬜ |
| [S] | Sound (storm, paper, footsteps), highlight animations | ⬜ |

**Result by 3 Jan:** the game looks and plays like a game.

## Stage 5 (4–8 Jan): safety, evals, localisation, dashboard

| | Task | Status |
|---|---|---|
| [M] | deepeval, a calibrated LLM judge, first `EVAL_REPORT.md` | ⬜ |
| [M] | German localisation: UI, proofreading of the strings and NPC sheets for both cases (lore stays English); LLM judge for German quality | ⬜ |
| [M] | `hs validate-case --strict`: fails when a language listed in `case.yaml` is not fully translated; CI runs it for every case, so no incomplete translation reaches a release. Without `--strict` it only reports, as now | ⬜ |
| [M] | In-game dashboard on the telemetry data: Case Report, Under the Hood, spoiler-free Progress | ⬜ |
| [M] | First Windows build of the whole game (exe with bundled `llama-server`), tested in Windows Sandbox (from stage 6) | ⬜ |
| [M] | `ARCHITECTURE.md` extended with the turn graph, RAG and safety layers; draft `AI_ACT_MEMO.md` (from stage 6). Both are also the midterm material | ⬜ |
| [S] | Bot player; click heat map | ⬜ |
| [S] | A/B test on latency with a hypothesis test (from stage 6) | ⬜ |

**PM meeting 2 (6 Jan):** status, and what the midterm will show.
**Midterm presentation (8 Jan):** a live demo of the whole game in English with the LLM, the
architecture, the first metrics.
**Result by 8 Jan:** metrics are measured, the German version exists, the dashboard is in the
game, the game builds into an exe.

## Stage 6 (9–13 Jan): release and rehearsal

| | Task | Status |
|---|---|---|
| [M] | Playtest with 3–5 people (9–11 Jan) → fixes → data for the dashboard | ⬜ |
| [M] | CI green on 3 operating systems; first-start check of model server, model file and microphone, with hints | ⬜ |
| [M] | Benchmark of the model profiles → final system requirements | ⬜ |
| [M] | Final Windows build, tested again on a clean machine | ⬜ |
| [M] | README (install on 3 OSes), CASE_AUTHORING, CREDITS; final ARCHITECTURE, AI_ACT_MEMO and `EVAL_REPORT.md` | ⬜ |
| [M] | Live demo rehearsal and a 3–5 minute backup video, by 13 Jan | ⬜ |
| [S] | Web presentation of the architecture: turn graph, RAG, safety layers, metrics | ⬜ |

**PM meeting 3 (13 Jan):** release candidate, demo rehearsed.
**Result by 13 Jan:** ready to hand in.

## 14–15 Jan: mock presentation and graduation

- **Mock presentation (14 Jan):** a full run of the presentation. Afterwards only fixes from the
  feedback, no new features.
- **Graduation (15 Jan):** the final presentation.

## If time allows (in priority order)

1. A user folder for custom cases (mods)
2. Reputation and Conscience carried across cases
3. Art style consistency check with a CNN
4. Clustering of playthroughs
5. Tracking the player's lies
6. Case II
7. Linux and macOS builds
