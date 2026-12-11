# Architecture

How Harrow & Sons: Claims of the Dead is put together. One rule shapes everything here:
**the LLM is the voice, not the brain.** A deterministic Python engine owns the plot, the
evidence and the endings; the local model only puts into words what the engine has already
decided. Everything runs on the player's machine, with no network.

This is the short version written in stage 2 (December 2026). It grows in stage 5. The plan and
the reasons behind each decision are in [ROADMAP.md](ROADMAP.md), section 8.

In the diagrams, solid boxes exist now and dashed boxes are planned, with the stage that brings
them.

## 1. Overview

```mermaid
flowchart TB
    player(["Player: mouse, keyboard, voice"])

    subgraph game["Game process (Python 3.14)"]
        ui["Interface: NiceGUI in a pywebview window<br/>prototype now, real screens in stage 4"]
        voice["voice: microphone + whisper.cpp on the CPU"]
        turns["agents: LangGraph turn graph<br/>stage 3"]
        engine["engine: rules, clock, conditions, endings<br/>no LLM, no I/O"]
        knowledge["knowledge: lore retrieval + NPC memory<br/>stage 3"]
        llm["llm: OpenAI-compatible client"]
        telemetry["telemetry: events, OpenTelemetry spans<br/>stage 3"]
    end

    cases[("case folders<br/>YAML, lore, i18n, art")]
    server["Model server: llama-server (release)<br/>or Ollama (development)"]
    sqlite[("SQLite: checkpoints, events, ledger, memory<br/>stage 3")]

    player --> ui
    player --> voice --> ui
    ui --> turns
    turns --> engine
    turns --> knowledge
    turns --> llm --> server
    turns --> telemetry --> sqlite
    turns --> sqlite
    cases --> engine
    cases --> knowledge

    classDef planned stroke-dasharray: 5 5
    class turns,knowledge,telemetry,sqlite planned
```

| Package | What it does | Status |
|---|---|---|
| `harrow.engine` | Case state, actions, conditions, effects, endings; loading and checking case folders | done (stage 2) |
| `harrow.llm` | Streams replies through the OpenAI-compatible API; checks that the model is loaded | done (stage 1) |
| `harrow.llama_server` | Starts the bundled `llama-server` on a free local port with a random key, stops it on exit | done (stage 1) |
| `harrow.voice` | Records the microphone; whisper.cpp turns speech into text, no audio files | done (stage 1) |
| `harrow.i18n` | `t(key)`: interface and case texts in the current language, English as the fallback | done (stage 1) |
| `harrow.play_text` | Developer console: play any case to any ending without the LLM | done (stage 2) |
| `harrow.prototype` | Stage-1 technical prototype: one scene, voice input, one NPC | done (stage 1) |
| `agents`, `knowledge`, `telemetry`, `mcp_server` | The turn graph, retrieval, memory, telemetry, game-state tools | stage 3 |

## 2. The engine

The engine is pure, deterministic Python, type-checked in strict mode. It has one entry point:

```python
act(case, state, action) -> CaseState   # or raises RefusedError
```

`CaseState` is an immutable Pydantic model: the clock, the scene, trust and pressure for every
NPC, flags, the notebook, revealed facts, the accusation and the random seed. Every action
returns a new state. A seed and a list of actions always give the same game, so any game can be
replayed exactly.

```mermaid
flowchart LR
    action["Action<br/>move · examine · take · put_back<br/>talk · present · accept · decline · accuse"]
    act{"act(case, state, action)"}
    refused["RefusedError<br/>(not possible now)"]
    rules["rules<br/>time costs, night, tactics,<br/>search risk, refusals"]
    facts["facts by topic<br/>only unlocked ones are revealed"]
    effects["effects<br/>set_flag, trust, pressure"]
    state["new CaseState"]
    ending["case.ending(state)<br/>first ending whose condition holds"]

    action --> act
    act -->|refused| refused
    act --> rules --> facts --> effects --> state
    state -->|"case.is_over(state)"| ending
```

**The engine, not the model, decides what an NPC tells.** A line of dialogue has a topic (an
NPC, a piece of evidence or a case subject) and a tactic (ask, persuade, press, rude). The engine
reveals the facts on that topic whose unlock conditions hold. From stage 3 the model is told
"reveal fact X now" and only words it, so a game plays the same with and without the LLM.

Everything that plays the game goes through the same `act`:

```mermaid
flowchart LR
    console["hs play-text<br/>developer console"]
    golden["golden paths<br/>playthroughs/*.yaml"]
    fuzzer["fuzzer<br/>validate-case --fuzz N"]
    turn["turn graph<br/>stage 3"]
    bot["bot player<br/>stage 5"]
    act{{"engine.act"}}

    console --> act
    golden --> act
    fuzzer --> act
    turn --> act
    bot --> act

    classDef planned stroke-dasharray: 5 5
    class turn,bot planned
```

## 3. Cases are data

A case is a folder of YAML and Markdown; it has no code of its own. Logic refers only to ids;
every text the player sees lives in `i18n/<lang>/`.

```
cases/01_greyhallow/
├── case.yaml          manifest: start scene, clock, time costs, night, topics, lore secrets
├── scenes/<id>.yaml   picture, clickable objects (polygons), availability, search risk
├── npcs/<id>.yaml     facts with topic and unlock condition, tactics, deals, trust, pressure
├── evidence.yaml      evidence and its effects when kept or shown
├── endings.yaml       endings in order; the first that holds wins, the last is `always`
├── lore/*.md          background for retrieval, each file `visibility: public | npc:<id>`
├── playthroughs/      one golden path per ending: seed, actions, expected ending
├── i18n/en, i18n/de   player-visible texts; German falls back to English
└── DESIGN.md          the truth of the case, for the author only; never indexed
```

Conditions (`flag`, `evidence`, `presented`, `trust`, `pressure`, `time`, `visited`, `accused`,
`cited`, with `all`, `any`, `not`) and effects (`set_flag`, `trust`, `pressure`) are a small
declarative language, read with `yaml.safe_load` into Pydantic models that forbid unknown
fields.

### Validation

`uv run hs validate-case <folder>` runs in CI for both cases. Each problem names the file and the
place in it:

```mermaid
flowchart TB
    folder[("case folder")]
    load["load: Pydantic schemas<br/>for every file"]
    refs["cross-file checks: references, flags,<br/>times, endings, evidence sources"]
    lore["lore check: no key secret<br/>in any lore file"]
    texts["texts: English complete,<br/>German coverage, placeholders"]
    golden["golden paths: every ending<br/>has one and reaches it"]
    fuzz["fuzzer: N seeded random games<br/>no crash, every game ends,<br/>all evidence collectable"]
    ok(["no problems: exit 0"])

    folder --> load --> refs --> lore --> texts --> golden --> fuzz --> ok
```

The schemas come first; the cross-file, lore and text checks then run together and report
every problem they find at once. Golden paths run only on a case without problems, and the
fuzzer only after the golden paths pass. Any problem ends the run with exit code 1.

## 4. One turn with the LLM (stage 3)

Planned in [ROADMAP.md](ROADMAP.md), section 8.2. The player's line goes through a LangGraph
graph; only engine code changes the game state.

```mermaid
sequenceDiagram
    actor P as Player
    participant G as guard_input
    participant C as classify_intent
    participant E as engine.act
    participant R as retrieve (lore)
    participant M as model (Qwen 3.5)
    participant V as validate_output
    participant F as finalize

    P->>G: "Where were you at nine last night?"
    G->>C: clean line (an injection is answered in character and counts as rude)
    C->>E: talk {npc, topic, tactic}
    E-->>R: new state + facts unlocked for this NPC
    R-->>M: lore chunks filtered by visibility
    M->>V: NPCReply {text, emotion, revealed_fact_ids}
    V-->>M: retry (up to 2) if a fact is not allowed, wrong language, too long
    V->>F: checked reply
    F->>P: the NPC speaks
    F-->>F: event, checkpoint
```

The routing between direct answers, retrieval and iterative retrieval, the critique step and
the deal interrupt are described in the roadmap.

## 5. Safety: four independent layers

Each layer works even if the one before it fails.

```mermaid
flowchart LR
    line["player's line"]
    l1["1. Input guard<br/>injection rules + classifier,<br/>length limit, PII redacted in logs"]
    l2["2. Context authorisation<br/>only unlocked facts and<br/>visible lore reach the prompt"]
    l3["3. Reply contract<br/>Pydantic schema, validator,<br/>retry"]
    l4["4. Game hooks<br/>secret_guard; the accusation<br/>and deals need the player's OK"]
    reply["NPC reply"]

    line --> l1 --> l2 --> l3 --> l4 --> reply
```

Layer 2 is the hard guarantee: a locked fact is never in the prompt, so no prompt injection can
get it out. Its parts that exist already: the engine reveals only unlocked facts, lore files
carry a visibility, and `validate-case` fails if a key secret appears in the lore. The rest
comes in stages 3 and 5; adversarial questions in `evals/datasets/attacks.jsonl` measure it.

## 6. Running offline

```mermaid
flowchart LR
    subgraph machine["Player's machine"]
        game["Game"]
        srv["llama-server<br/>127.0.0.1, free port,<br/>random API key"]
        gguf[("Qwen 3.5 GGUF<br/>9B high · 4B lite")]
        whisper[("whisper.cpp model")]
    end

    game -->|OpenAI-compatible API| srv --> gguf
    game --> whisper
```

- The game starts the server itself, waits for the model to load, and stops it on exit. On
  Windows a job object also stops it if the game crashes.
- Development uses Ollama behind the same API: changing servers changes a URL, not the code.
- Thinking mode is off for dialogue; one model is loaded at a time.

## 7. Testing

- pytest, fully offline: the model server, the microphone and whisper are replaced by fakes.
- Behaviour that matters is tested through public functions: rules, conditions, endings,
  secret filtering, save and load (a JSON round trip of the state).
- CI on Ubuntu, Windows and macOS: ruff, pyright, pytest, then `validate-case --fuzz 200` for
  both cases.
- Stage 5 adds the eval run: leaked secrets, answer faithfulness, German quality, latency.
