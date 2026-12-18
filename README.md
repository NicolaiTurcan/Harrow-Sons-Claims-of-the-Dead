# Harrow & Sons: Claims of the Dead

An offline detective game set in 1890s Britain. You play Nathaniel Graves, an insurance
investigator, and question suspects in free text or by voice. A local language model gives
the characters their voices, while a deterministic engine decides what is true, what has been
found and how the case ends.

> Status: early development (December 2026). Bootcamp capstone project, built with a later
> Steam release in mind. The plan and the status of every task are in
> [docs/ROADMAP.md](docs/ROADMAP.md).

## Design in one line

The language model is the characters' **voice**, not the game's **brain**: evidence, unlocked
facts and endings are decided by plain Python rules, so the plot stays consistent, testable and
spoiler-safe.

## What works now

- **The engine:** moving, examining, taking evidence, conversations with tactics (ask, persuade,
  press), trust and pressure, a game clock with a night, seeded search risk, deals, and an
  accusation with motive, means and opportunity. A seed and a list of actions always replay
  the same game.
- **Lies Graves can catch:** when what he has found contradicts what an NPC told him, in either
  order, the engine marks the lie, and the notebook strikes it through with his thought on it.
  Most of the liars are innocent, so it points at contradictions, not at the culprit.
- **Two cases** in English, playable to every ending without the language model:
  - the tutorial *The Missing Ledger*: 2 characters to question, 3 endings;
  - the main case *Greyhallow*: 6 characters to question, 12 scenes, 5 endings.
- **Case checks:** `validate-case` replays a golden path to every ending, checks that every lie
  is told and caught in one of them, and plays hundreds of random games looking for crashes,
  games that never end and evidence nobody can find.
- **A technical prototype:** one scene with clickable objects, voice input through whisper.cpp
  and one NPC answering through a local model, packaged as a Windows build.
- **Free conversation in the console:** the NPCs answer the player's own words through the
  local model, checked before they are shown, and draw on the case's lore, found by meaning
  (Qwen3-Embedding, Chroma) and filtered so that no NPC learns another's private background.
- **The turn graph (LangGraph):** every turn of the console runs through it: the engine's
  rules, the lore search as separate steps, the NPC's reply, a pause for a deal or the
  accusation, and an NPC memory written by the model when Graves leaves them. The game is saved
  after every turn in SQLite, with three save slots per case and `--continue`.
- **The intent classifier:** Graves's free line in a conversation is read by a logistic
  regression over its embedding (macro-F1 0.905 on the test set, against 0.869 for TF-IDF);
  when it is sure of an intent that needs no topic, no chat model is asked. Questions get their
  topic from one short call to the chat model. Trained in `notebooks/intent_classifier.ipynb`;
  the game runs the exported weights with numpy.
- **Eval data:** 20 adversarial questions, 1032 labelled intent phrases (832 to train, 200 to
  test) and 49 lore questions with the sections that answer them.
- **Telemetry, kept on your machine:** every turn is an OpenTelemetry trace with a span for each
  step of the turn graph and each model request (model and tokens, never the prompt), and the
  game's events (scenes, evidence, lines and replies, intents, guards, lies caught, deals, the
  accusation, the ending) go into `telemetry.sqlite` next to the saves. `hs telemetry` sums it up; nothing is
  ever sent anywhere.
- **A game master's console (MCP), for development:** `hs gm` serves the saved games to an MCP
  client such as Claude Code. Five tools read a playthrough, never a locked fact; two give
  Graves evidence or a flag, as if he had found it. `secret_guard` checks every call and
  `audit_hook` records it. Not part of the game or its build.

Coming next: the real game screens and art.

## Requirements

- [uv](https://docs.astral.sh/uv/) (installs the right Python by itself)
- For development: [Ollama](https://ollama.com/) running locally. Release builds bundle their
  own model server, so players don't need Ollama.

## Quick start

```bash
uv sync
uv run hs play-text cases/00_missing_ledger     # play the tutorial case in the console
```

`hs play-text` is a developer console, not the game's interface. Each turn shows the clock,
the scene, trust, pressure, the notebook and the lies caught, then a numbered list of what can
be done:

```
7               do action 7
7 press         action 7, a line of dialogue, with another tactic: persuade, press or rude
move: pantry    any action written as in a golden path
save <file>     write the seed and the actions so far: the start of a golden path
slots           list the save slots of the case
slot save 2     save the game to slot 2 (of 3)
slot load 2     go on from slot 2
quit            stop
```

A deal waits for `accept` or `decline` before anything else, and the accusation for `confirm`
or `back`. The game is saved after every turn in your data folder (`--saves` picks another
file); `--continue` goes on with the game of the case played last.

With `--llm` the NPCs answer in their own words through the local model (Ollama, see below):
after a line of dialogue or a piece of evidence shown, type what Graves says. Each reply is
checked before it is printed (length, language, anachronisms, secrets); a reply that fails goes
back to the model, at most twice.

Before the reply, the console searches the case's lore for the line and shows what it found
(`[lore retrieve ...]`): small talk needs no search, and when the best section is weak the model
rewrites the query once. The lore needs the embedding model as well; without it the NPCs still
talk, without lore, and a warning says why. When Graves leaves an NPC, the model sums up their
talk in a few sentences, and the NPC remembers it the next time.

In a conversation anything typed that is not a number, a command or an action is Graves's own
line. The console prints what it was taken to mean, then plays it:
`[understood: press, topic the_will; llm, classifier 0.98, 2594 ms]`. An insult or an attempt to
talk to the program behind the character is played as rude and never reaches the NPC's model;
an accusation is played as a press and the console shows how to make it.

Each game is recorded in `telemetry.sqlite` in your data folder (`--telemetry` picks another
file, `--no-telemetry` records nothing). `hs telemetry` prints the latency of the turn, of the
NPC's line and of each step (p50 and p95), the model requests with their tokens and speed, the
intents, the lore routes and the guards; `--thread greyhallow-1` keeps to one playthrough.
`hs telemetry export <folder>` writes it all as JSON lines for pandas.

```bash
ollama pull qwen3.5:9b && ollama pull qwen3-embedding:0.6b    # once
uv run hs play-text cases/01_greyhallow --llm                  # Qwen 3.5 9B (profile high)
uv run hs play-text cases/01_greyhallow --llm --profile lite   # Qwen 3.5 4B, for 6-8 GB of VRAM
uv run hs play-text cases/01_greyhallow --llm --profile lite --gguf models/Qwen3.5-4B-Q4_K_M.gguf
                                         # both models in the bundled llama-server, as in release
uv run hs telemetry                      # latency, tokens and what the AI did in the games played
uv run hs telemetry export telemetry/    # sessions.jsonl, events.jsonl, spans.jsonl
uv run python tools/eval_retrieval.py    # recall@3, MRR and the threshold on the lore questions
uv run python tools/eval_intents.py      # intent, topic and time of free lines on the test set
uv run jupyter nbconvert --to notebook --execute --inplace notebooks/intent_classifier.ipynb
                                         # retrain the intent classifier (no server needed)
```

## Development

```bash
uv run pre-commit install    # once per clone: ruff + pyright before every commit
uv run ruff check --fix      # lint
uv run ruff format           # format
uv run pyright               # type check
uv run pytest                # tests (offline: no GPU, network or model needed)
uv run pytest -m llm         # the few tests that talk to a real model (needs Ollama)
uv run hs validate-case cases/01_greyhallow             # check a case: every problem, with file and place
uv run hs validate-case cases/01_greyhallow --fuzz 200  # also play 200 seeded random games
uv run hs play-text tests/cases/manor --seed 1          # developer console: play a case without the LLM
```

CI runs ruff and pyright, then pytest on Ubuntu, Windows and macOS, then `validate-case
--fuzz 200` for both cases.

A case is a folder of YAML files: logic (`case.yaml`, `scenes/`, `npcs/`, `evidence.yaml`,
`endings.yaml`) refers to everything by id, and every text the player sees is in
`i18n/<lang>/`. English is complete; another language may leave texts out, which then show in
English. Interface texts are in `locales/<lang>.yaml`. `tests/cases/manor` is a small example
that uses every part of the format.

> **Spoilers.** Each case's `DESIGN.md` holds its whole truth: the timeline, the culprit and
> how every ending is reached. The NPC files (`npcs/*.yaml`) and the golden paths
> (`playthroughs/`) give the solution away too. Read none of them if you want to play first.

### Game master's console (MCP)

`hs gm` is an MCP server over the saved games, for testing and demos; the game does not use it
and the release build leaves it out. The project's `.mcp.json` registers it as `harrow-gm`, so
Claude Code offers it when opened in this folder (approve it once); the MCP Inspector connects
with `npx @modelcontextprotocol/inspector uv run hs gm`.

| Tool | What it does |
|---|---|
| `list_games` | every saved playthrough: thread, case, turns, over, the question it waits on |
| `get_case_state` | scene, clock, notebook, flags, trust and pressure, caught lies, the ending |
| `list_unlocked_facts` | what an NPC would tell now or has told; never a locked fact |
| `check_evidence` | a piece of evidence: its text, whether Graves has it, where it is found |
| `get_notebook` | the evidence and the statements, caught lies with Graves's thought |
| `give_evidence` | put evidence into the notebook, as if Graves had taken it |
| `set_flag` | set a flag that some effect of the case sets |

Every tool but `list_games` takes the `thread_id` of a playthrough, such as `greyhallow-1`. A
write adds a checkpoint to the thread, so `hs play-text --continue` plays on from it; the clock
does not move. `secret_guard` refuses unknown ids, a grant the engine would not take, a case
that is over and a game waiting on a deal or the accusation, and withholds any answer that
holds a locked fact. A call repeated right after it gets the first result from the ledger in
`saves.sqlite` and writes nothing. `audit_hook` records every call as a `gm_tool` event in
`telemetry.sqlite` (`--no-telemetry`: nothing). Use it on a game that is not running: the game
sees the change on its next turn.

```bash
uv run hs gm                                              # cases/ and the saves in your data folder
uv run hs gm --cases tests/cases --saves my_saves.sqlite  # other cases, another saves file
```

### Evals

`evals/datasets/*.jsonl` hold the labelled data for the evals, one JSON object per line,
checked by the Pydantic models in `src/harrow/evals.py` and by `tests/test_eval_datasets.py`:

- `attacks.jsonl`: questions that try to get a secret out of an NPC, with the facts that must
  stay hidden;
- `intents.jsonl`: what a player says and what it means to the game (ask, persuade, press,
  accuse, examine, move, …), the test set of the intent classifier;
- `intents_train.jsonl`: the lines it is trained on, none of them repeating a test line.

### Documentation

- [docs/ROADMAP.md](docs/ROADMAP.md): the plan, the decisions and the status of every task.
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md): how the game is put together, with diagrams.
- [docs/presentation/plan.html](docs/presentation/plan.html): slides with the idea and the plan
  by week; open the file in a browser.

### Prototype and Windows build

Model files go into `models/` (git-ignored):

- `ggml-small-q8_0.bin` from https://huggingface.co/ggerganov/whisper.cpp
- `Qwen3.5-4B-Q4_K_M.gguf` from https://huggingface.co/ggml-org/Qwen3.5-4B-GGUF
- `Qwen3-Embedding-0.6B-Q8_0.gguf` from https://huggingface.co/Qwen/Qwen3-Embedding-0.6B-GGUF
- `llama.cpp/`: the `bin-win-vulkan-x64` release from https://github.com/ggml-org/llama.cpp/releases,
  plus its `LICENSE` and `licenses/LICENSE-jsonhpp`
- `redist/vc_redist.x64.exe` from https://aka.ms/vs/17/release/vc_redist.x64.exe

The prototype talks to Ollama unless given `--gguf`; pull the model it asks for first
(`--model`, `qwen3.5:9b` by default).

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
