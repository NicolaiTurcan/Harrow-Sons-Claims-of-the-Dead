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
        turns["agents: LangGraph turn graph"]
        engine["engine: rules, clock, conditions, endings<br/>no LLM, no I/O"]
        knowledge["knowledge: lore retrieval (Chroma)"]
        llm["llm: OpenAI-compatible client"]
        telemetry["telemetry: events, OpenTelemetry spans"]
    end

    cases[("case folders<br/>YAML, lore, i18n, art")]
    server["Model server: llama-server (release)<br/>or Ollama (development)"]
    sqlite[("SQLite: checkpoints and save slots<br/>(NPC memory is in the checkpoints)")]
    events[("telemetry.sqlite<br/>sessions, events, spans")]

    player --> ui
    player --> voice --> ui
    ui --> turns
    turns --> engine
    turns --> knowledge
    turns --> llm --> server
    turns --> telemetry --> events
    turns --> sqlite
    cases --> engine
    cases --> knowledge

    gm["hs gm: game master's console<br/>MCP over stdio, development only"]
    client(["MCP client<br/>Claude Code, MCP Inspector"])
    client --> gm
    gm -->|"grants"| engine
    gm -->|"reads a game,<br/>writes a checkpoint"| sqlite
    gm -->|"gm_tool events"| events

```

| Package | What it does | Status |
|---|---|---|
| `harrow.engine` | Case state, actions, conditions, effects, endings, caught lies and the notebook's statements; loading and checking case folders | done (stage 2; caught lies stage 3) |
| `harrow.llm` | Streams replies through the OpenAI-compatible API; checks that the model is loaded | done (stage 1) |
| `harrow.llama_server` | Starts the bundled `llama-server` on a free local port with a random key, stops it on exit | done (stage 1) |
| `harrow.voice` | Records the microphone; whisper.cpp turns speech into text, no audio files | done (stage 1) |
| `harrow.i18n` | `t(key)`: interface and case texts in the current language, English as the fallback | done (stage 1) |
| `harrow.play_text` | Developer console: play any case to any ending, with or without the LLM, through the turn graph | done (stage 3) |
| `harrow.prototype` | Stage-1 technical prototype: one scene, voice input, one NPC | done (stage 1) |
| `harrow.agents` | The turn graph and its `npc_worker` subgraph, the NPC's prompt, voice and reply checks, NPC memory, the intent classifier for free lines | done (stage 3) |
| `harrow.knowledge` | Lore chunks, the Chroma index with the visibility filter, the query rewrite, retrieval metrics | done (stage 3) |
| `harrow.game`, `harrow.saves` | A game in progress over the graph: turns, questions, save slots, `--continue`, the check of old saves | done (stage 3) |
| `harrow.telemetry` | A span for each turn, graph node and model request; the events of each turn; `hs telemetry` and its export | done (stage 3) |
| `harrow.mcp_server` | The game master's console: an MCP server over the saved games for development, with `secret_guard`, `audit_hook` and the ledger; not in the release build | done (stage 3) |

## 2. The engine

The engine is pure, deterministic Python, type-checked in strict mode. It has one entry point:

```python
act(case, state, action) -> CaseState   # or raises RefusedError
```

`CaseState` is an immutable Pydantic model: the clock, the scene, trust and pressure for every
NPC, flags, the notebook, revealed facts, caught lies, the accusation and the random seed.
Every action returns a new state. A seed and a list of actions always give the same game, so any
game can be replayed exactly.

```mermaid
flowchart LR
    action["Action<br/>move · examine · take · put_back<br/>talk · present · accept · decline · accuse"]
    act{"act(case, state, action)"}
    refused["RefusedError<br/>(not possible now)"]
    rules["rules<br/>time costs, night, tactics,<br/>search risk, refusals"]
    facts["facts by topic<br/>only unlocked ones are revealed"]
    effects["effects<br/>set_flag, trust, pressure"]
    lies["caught lies<br/>told, and broken_by holds"]
    state["new CaseState"]
    ending["case.ending(state)<br/>first ending whose condition holds"]

    action --> act
    act -->|refused| refused
    act --> rules --> facts --> effects --> lies --> state
    state -->|"case.is_over(state)"| ending
```

**The engine, not the model, decides what an NPC tells.** A line of dialogue has a topic (an
NPC, a piece of evidence or a case subject) and a tactic (ask, persuade, press, rude). The engine
reveals the facts on that topic whose unlock conditions hold. From stage 3 the model is told
"reveal fact X now" and only words it, so a game plays the same with and without the LLM.

**Lies are caught by rule, too.** A fact with `broken_by` is a lie. After every action `act`
marks each lie that has been told and whose `broken_by` holds, whichever came first, and a
caught lie stays caught. It changes no rule: the truth still comes from evidence shown or
pressure. `harrow.engine.notebook` lists what each NPC has told with the caught lies marked,
for the notebook screen; `play-text` prints Graves's thought on a lie when it is caught, and
telemetry records `lie_broken`.

Everything that plays the game goes through the same `act`:

```mermaid
flowchart LR
    console["hs play-text<br/>developer console"]
    golden["golden paths<br/>playthroughs/*.yaml"]
    fuzzer["fuzzer<br/>validate-case --fuzz N"]
    turn["turn graph"]
    bot["bot player<br/>stage 5"]
    act{{"engine.act"}}

    console --> act
    golden --> act
    fuzzer --> act
    turn --> act
    bot --> act

    classDef planned stroke-dasharray: 5 5
    class bot planned
```

## 3. Cases are data

A case is a folder of YAML and Markdown; it has no code of its own. Logic refers only to ids;
every text the player sees lives in `i18n/<lang>/`.

```
cases/01_greyhallow/
├── case.yaml          manifest: start scene, clock, time costs, night, topics, lore secrets
├── scenes/<id>.yaml   picture, clickable objects (polygons), availability, search risk
├── npcs/<id>.yaml     facts with topic and unlock condition (a lie also `broken_by`), tactics,
│                      deals, trust, pressure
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
    golden["golden paths: every ending<br/>has one and reaches it;<br/>every lie is told and caught"]
    fuzz["fuzzer: N seeded random games<br/>no crash, every game ends,<br/>all evidence collectable"]
    ok(["no problems: exit 0"])

    folder --> load --> refs --> lore --> texts --> golden --> fuzz --> ok
```

The schemas come first; the cross-file, lore and text checks then run together and report
every problem they find at once. Golden paths run only on a case without problems, and the
fuzzer only after the golden paths pass. Any problem ends the run with exit code 1.

## 4. One turn: the LangGraph graph

Built in stage 3 (`harrow.agents.graph`). A turn is an engine action and, for a line or evidence
shown, Graves's own words; or, in a conversation, a free line with no action, which `understand`
turns into a line of dialogue (`harrow.agents.intent`: the intent classifier, and for a question
one call to the chat model for its topic). Only engine code changes the game state; the model
words the reply.

```mermaid
flowchart LR
    start(["action + words,<br/>or a free line"]) --> dispatch --> understand["understand<br/>free line → talk"]
    understand -->|"move, examine,<br/>take, put back"| scene["scene_worker<br/>engine only"]
    understand -->|"talk, present"| npc["npc_worker<br/>subgraph"]
    understand -->|accuse| accuse["accuse_pause<br/>interrupt: confirm / back"]
    understand -->|refused| remember
    scene --> remember["remember<br/>NPC summary when<br/>Graves leaves"]
    npc --> remember
    accuse --> remember
    remember --> finalize["finalize<br/>a deal on offer?"]
    finalize -->|no| done(["checkpoint = autosave"])
    finalize -->|yes| deal["deal_pause<br/>interrupt: accept / decline"]
    deal --> remember
```

The `npc_worker` subgraph runs the lore search as separate steps, so a trace shows the route:

```mermaid
flowchart LR
    rules["apply_rules<br/>engine.act"] --> route["route_retrieval"]
    route -->|small talk| reply["generate_reply<br/>Pydantic AI, checks, retries"]
    route -->|retrieve| retrieve["retrieve<br/>Chroma, visibility filter"]
    retrieve --> critique["critique<br/>best score ≥ 0.50?"]
    critique -->|good| reply
    critique -->|"weak, first search"| rewrite["rewrite_query<br/>the model, once"]
    rewrite --> retrieve
```

The state holds only JSON-like values, so a checkpoint never needs pickle. Each playthrough is a
thread; its checkpoint after each turn is the autosave, and a save slot points at a checkpoint.
Loading a slot continues in a new thread, so the slot never changes. NPC memory (the whole
conversation and a summary per NPC) is part of the state, so it is saved and loaded with the
game. Before a save is loaded, its ids are checked against the case as it is now.

## 5. Telemetry

Everything stays in `telemetry.sqlite` next to the saves, tied to them by the playthrough's
thread; no exporter sends anything off the machine.

```mermaid
flowchart LR
    run["Game.run<br/>one turn"]
    spans["OpenTelemetry spans<br/>turn → node → invoke_agent → chat<br/>embeddings"]
    outcome["Outcome<br/>state before and after,<br/>action, reply, intent"]
    events["turn_events()<br/>a pure function"]
    db[("telemetry.sqlite<br/>sessions · events · spans<br/>view llm_calls")]
    report["hs telemetry<br/>p50/p95, tokens/s, intents,<br/>routes, guards"]
    jsonl["hs telemetry export<br/>*.jsonl"]

    run --> spans -->|"background thread"| db
    run --> outcome --> events --> db
    db --> report
    db --> jsonl
```

- **Time and tokens come only from spans.** Each node runs in a span; Pydantic AI's own
  instrumentation adds the model requests with model and tokens but without any content;
  `llm_calls` is a view over the request spans, not a second record.
- **Events come from what a turn did**, read after `Game.run` returns, not from a graph node: a
  node runs again when the game resumes after a pause, but the events of a turn are written once.
- **The time to the NPC's line** is the turn span of a turn with a reply: the reply is checked
  whole before it is shown, so there is no first token to measure.
- A failed write warns once and the game plays on; tests and `validate-case` record nothing.

## 6. The game master's console (MCP)

The engine alone changes the state and the model calls no tools, so the game has no use for
MCP. `hs gm` is a tool for development: an MCP client looks into a saved game and changes it
while testing. `fastmcp` is a dev dependency, and the release build leaves the console out.

```mermaid
flowchart LR
    client(["MCP client<br/>Claude Code, MCP Inspector"])
    subgraph gm["hs gm (FastMCP, stdio)"]
        audit["audit_hook<br/>a gm_tool event per call"]
        guard["secret_guard<br/>ledger first, known ids,<br/>the engine's dry run;<br/>no locked fact in an answer"]
        tools["7 tools<br/>5 read · 2 write"]
    end
    saves[("saves.sqlite<br/>checkpoints · ledger")]
    events[("telemetry.sqlite")]

    client --> audit --> guard --> tools
    tools -->|"latest checkpoint;<br/>a grant writes the next"| saves
    audit --> events
```

- **Reads** take the latest checkpoint of a playthrough and give ids and English texts: the
  facts an NPC would tell now, the notebook, where a piece of evidence lies. Never a locked fact.
- **Writes** are the engine's grants (`harrow.engine.gm`): `give_evidence` goes through
  `collect`, with its `on_collect` effects the first time, `set_flag` adds a flag some effect
  sets; then the lies they break are caught. The clock does not move. The new state is written
  as if `finalize` had just run, so a deal the grant opens is asked about.
- **`secret_guard`** checks before the tool: a grant repeated at once passes to the ledger;
  then only known ids, and a grant only if the engine would take it, on a case not over and a
  game waiting on no question. It holds one lock from its check to the end of the write. After
  a read it withholds any answer that holds the text of a locked fact.
- **`audit_hook`** sits outside the guard, so refusals are recorded too.
- **The ledger** in `saves.sqlite` keys a grant by `{thread}:{base checkpoint}:{tool}:{target}`:
  a call repeated right after it gets the first result and writes nothing; once the game has
  moved on, the same grant works again.

## 7. Safety: four independent layers

Each layer works even if the one before it fails.

```mermaid
flowchart LR
    line["player's line"]
    l1["1. Input guard<br/>injection rules + classifier,<br/>length limit, PII redacted in logs"]
    l2["2. Context authorisation<br/>only unlocked facts and<br/>visible lore reach the prompt"]
    l3["3. Reply contract<br/>Pydantic schema, validator,<br/>retry"]
    l4["4. Player confirmation<br/>the accusation and deals<br/>wait for the player's OK"]
    reply["NPC reply"]

    line --> l1 --> l2 --> l3 --> l4 --> reply
```

Layer 2 is the hard guarantee: a locked fact is never in the prompt, so no prompt injection can
get it out. Its parts that exist already: the engine reveals only unlocked facts, lore files
carry a visibility, and `validate-case` fails if a key secret appears in the lore. The rest
comes in stages 3 and 5; adversarial questions in `evals/datasets/attacks.jsonl` measure it.

Layer 4 has no tool hooks: the model calls no tools, so there is no action of its own to forbid.
`secret_guard` guards the game master's console instead (section 6).

## 8. Running offline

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

## 9. Testing

- pytest, fully offline: the model server, the microphone and whisper are replaced by fakes.
- Behaviour that matters is tested through public functions: rules, conditions, endings,
  secret filtering, save and load (a JSON round trip of the state).
- CI on Ubuntu, Windows and macOS: ruff, pyright, pytest, then `validate-case --fuzz 200` for
  both cases.
- Stage 5 adds the eval run: leaked secrets, answer faithfulness, German quality, latency.
