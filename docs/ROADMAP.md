# Roadmap

The one plan of the project: what the game is, the decisions behind it, and the tasks of every
stage with their status. Capstone in six stages, from 9 December 2026 to graduation on
15 January 2027; Steam afterwards. Status as of 11 December 2026.

**Priority:** [M] must · [S] should · [C] could
**Status:** ✅ done · 🔶 in progress · ⬜ not started · ➡️ moved to a later stage

The author alone approves tasks, designs and content. The PM meetings show what is done; they
are not an approval step. After every task the author approves, its status is updated here: in
the task table, the acceptance criteria and the steps.

The truth of each case (timeline, evidence matrix, culprit, ending conditions) is not repeated
here: it lives in `cases/<case>/DESIGN.md`.

**Contents:** 0. Decisions · 1. Concept · 2. Goals and metrics · 3. World and series ·
4. Case 0 · 5. Case I · 6. Game mechanics · 7. Interface · 8. Architecture · 9. Case engine and
localisation · 10. LLM and hardware · 11. Art · 12. Telemetry and dashboard · 13. Evals and
tests · 14. Bootcamp skills · 15. Repository · 16. Engineering practices · 17. Stages ·
18. Risks · 19. Deliverables · 20. Answers to open questions · 21. Path to Steam · Appendix

## 0. Decisions

| # | Decision | Status |
|---|---|---|
| 1 | Era: Victorian Britain and Europe, the 1890s | ✅ |
| 2 | Series title: **Harrow & Sons: Claims of the Dead** | ✅ |
| 3 | Frame of the series: the player is an investigator for the Harrow & Sons Assurance company | ✅ |
| 4 | Structure: an engine plus cases that plug in as data, with no code | ✅ |
| 5 | Languages: English by default, German required; a new language is a new `i18n/<lang>/` folder. **Lore is English only**; the interface, strings and case texts are translated; the language of NPC replies is a parameter | ✅ |
| 6 | Platforms: Windows and Linux are tested by hand; macOS only in CI for now, by hand later (a colleague's Mac) | ✅ |
| 7 | Interface: a text game in Python with scene pictures, full screen | ✅ |
| 8 | Voice input: a microphone button → text in the chat input field | ✅ |
| 9 | NPCs have no voice: text only, with good punctuation | ✅ |
| 10 | Interactive evidence: click objects in the scene picture | ✅ |
| 11 | Dialogue model: Qwen 3.5 9B (Q4, ~5.7 GB), Apache-2.0. Reached **only through an OpenAI-compatible API**: Ollama in development, a `llama-server` (llama.cpp) bundled with the game in release | ✅ |
| 12 | Developer hardware: RTX 3080 10 GB | ✅ |
| 13 | The dashboard opens inside the game: a menu button, and on its own at the end of a case | ✅ |
| 14 | Art is generated locally in ComfyUI | ✅ |
| 15 | Schedule: 6 stages following the bootcamp calendar (11 Dec 2026 – 15 Jan 2027), section 17 | ✅ |
| 16 | The hero has a fixed name the player cannot change: **Mr Nathaniel Graves** | ✅ |
| 17 | The final game has **one local LLM**. No cloud profile (Groq) | ✅ |
| 18 | Everything is free for commercial use: models, libraries, fonts, assets. Licenses are recorded in `CREDITS.md` | ✅ |
| 19 | Pictures: Z-Image Turbo and FLUX.2 [klein] 4B (both Apache-2.0). 4 candidates per asset; the author picks | ✅ |
| 20 | Code is MIT; content (cases, lore, art) is all rights reserved | ✅ |
| 21 | Goal after the capstone: Steam (section 21) | ✅ |
| 22 | Team: one person for now; 1–2 people from the cohort may join | ✅ |
| 23 | Defence: a live demo and the code, perhaps a web presentation of the architecture (graph, RAG, safety) | ✅ |
| 24 | Graves's backstory (3.2) and the hidden arc with Reginald Harrow (3.3) are approved; the arc unfolds in later cases | ✅ |

## 1. Concept

**In one sentence:** a series of offline detective games in which the player, an insurance
investigator of the 1890s, questions suspects in free text or by voice. NPCs answer through a
local LLM grounded by retrieval over the case lore, while a LangGraph state graph controls the
non-linear plot, the evidence and the endings.

**For whom:**
- **Players** who like detective games built on conversation.
- **Capstone reviewers:** the project shows the whole bootcamp stack (section 14).
- **Case authors:** a new case is made from a template, without programming.

**The main rule of the architecture:** the LLM is the **voice** of the NPCs, not the **brain** of
the game. What is revealed, which evidence is found and which ending comes are decided by
deterministic Python code. So the non-linear plot is predictable and testable, and the plot's
secrets are protected by the architecture.

## 2. Goals and success metrics

The targets are hypotheses. They are measured in stages 5–6; the results go to
`docs/EVAL_REPORT.md`.

### Game

| Metric | Target |
|---|---|
| Fully playable cases | 2 (tutorial + Greyhallow) |
| Time to play Greyhallow | 30–45 minutes |
| Endings reachable (automated tests) | 100% |
| Soft-locks found by the fuzzer and the bot player | 0 |
| Playtest: reached an ending | ≥ 3 of 5 people |
| Playtest: "the NPCs felt alive" (1–5) | ≥ 4.0 |

### AI

| Metric | Target | How it is measured |
|---|---|---|
| Leak of **hard** secrets | **0% by construction** | Unit tests: locked facts never reach the assembled prompt |
| Leak of **soft** secrets (hints, paraphrase) | < 5% | Adversarial dataset, rules + LLM judge |
| False refusals (an NPC does not answer a legitimate question) | < 10% | Dataset of legitimate questions |
| Intent classification, macro-F1 | ≥ 0.85 | Labelled en+de dataset, held-out test split |
| Faithfulness to lore and character | ≥ 0.8 | LLM judge calibrated on 30 manual labels |
| Language adherence (German version) | ≥ 98% | Deterministic language detector |
| German quality (grammar, naturalness, period style), 1–5 | ≥ 4.0 | LLM judge; instead of a native proofreader, the author checks a sample with a translator |
| Anachronisms ("okay", "phone"…) | < 2% of lines | Word-list filter |
| Time to the NPC's line on screen p50, `high` profile on a 3080 (replaced time to first token on 17 Dec: replies are checked whole before they are shown, so the first token is never seen) | < 3 s | Telemetry; first measured 17 Dec: 3.4 s, not met yet (a full Greyhallow game with the 9B, slowed by video memory) |
| Full turn p95, `high` profile | < 6 s | Telemetry; first measured 17 Dec: 9.6 s, not met yet (same game) |
| Full turn p95, `lite` profile on the CPU | < 20 s | Benchmark |
| [S] Speech recognition WER (30 phrases en + 30 de) | < 15% | Recorded set |

### Engineering

- CI green on `ubuntu`, `windows` and `macos`.
- Test coverage of `engine/` ≥ 80%.
- Every test runs offline; the LLM is replaced by stubs.

## 3. World and series

### 3.1 Frame

- **Harrow & Sons Assurance:** a made-up insurance company in Fenchurch Street, London,
  founded in 1838. Its head is **Mr Reginald Harrow**: cynical, but honest in his own way.
- **The player** is a claims investigator **with a fixed name that cannot be changed: Mr
  Nathaniel Graves**. The name is set once for the series (`series.yaml`) and goes into the
  prompts of every case. The German version translates the form of address through i18n
  ("Herr Graves").
- A fixed hero makes the work simpler: he has his own history and character, the NPCs address
  him the same way in every case, and prompts and evals need no "Mr/Miss/Mrs" variants.
- **The conflict running through the series:** the company wants not to pay (suicide, fraud,
  "act of God"), and the player looks for the truth. Every case asks for a choice between **a
  report that suits the company and the truth**.
- [C] **Reputation** (of the company) and **Conscience**, carried across cases: the ending of
  one case changes how the next one starts.

### 3.2 The hero: Nathaniel Graves

**In short:** 37 years old in 1891, a former detective sergeant of Scotland Yard, now an
investigator for Harrow & Sons. Reserved, polite, with a dry humour. He listens patiently and
notices where testimony and papers disagree. He despises insurance companies, yet works for one.

**Life**

| Year | Event |
|---|---|
| 1854 | Born in Bristol, son of Samuel Graves, owner of a small printing shop |
| 1866 | Fire at the printing shop. Nathaniel, 12, tries to carry his father's account books out of the fire and is left with a burn on his left hand. The insurer, **Albion Mutual** (made up), refuses to pay: "arson for gain", with no proof |
| 1868 | His father dies ruined and in debt. All that is left of him is a pocket watch |
| 1868–1874 | Boy clerk to a Bristol notary. Teaches himself book-keeping and learns to read documents: who lies with figures and who with ink |
| 1875 | Constable in London; from 1880 a detective sergeant of the Criminal Investigation Department at Scotland Yard |
| 1886 | Leaves the force after refusing to "lose" evidence against a powerful man. Officially, "at his own request" |
| 1887 | Hired by Reginald Harrow: "I need a man who cannot be bought. Not even by me" |

**Character**
- **Strengths:** methodical; at home in documents, accounts and small details; knows how to
  wait. Almost never raises his voice.
- **Weaknesses:** sympathy for the ruined and the poor, which can cloud his judgement. Stubborn.
  Distrusts the rich.
- **Inner conflict:** a man whose family was ruined by an insurer's refusal now decides who gets
  paid. This ties straight into the choice between the **Justice** and **Mercy** endings.
- **Habits:** a notebook (the notebook of the game) and his father's pocket watch (used for the
  clock of the interface). Drinks little. Equally polite to everyone, whatever their class.

**Appearance (for the portrait and the cover):** tall, lean, dark hair going grey early at the
temples, a neat moustache. Dark overcoat, bowler hat, a burn on the back of the left hand. A
tired, attentive look.

**How the NPCs see him**

| Who | Attitude |
|---|---|
| The gentry (Constance, Thomas) | "The man from the insurance company", almost a tradesman. Polite disdain |
| Servants (Agnes, Molly) | One of their own who rose, speaks plainly. A little more trust at the start |
| Men of business (Croft) | A dangerous opponent: he understands papers |
| Police and doctors (Penhallow) | A former Yard man: respected and a little feared |

**How the hero is used in the game**
- The player writes Graves's lines, so the LLM **never speaks for Graves in dialogue**. His
  voice appears in two places:
  - **`examine_worker`:** descriptions when examining, first person, short and dry ("The brandy
    smells bitter. Not the cognac they serve at dinner."). Since stage 2 every object also has a
    written `thought` (stage 2, decision 17);
  - **`hint_worker`:** an "inner voice" that gives hints.
- **The "former Yard man" mechanic:** when the player mentions his police past, some NPCs feel
  more pressure but trust him less.
- **Visibility of facts about the hero:**
  - `hero_public` (name, employer, rumours about Scotland Yard): every NPC knows them;
  - `hero_private` (his father, the fire, Albion Mutual): only the hero knows them, that is
    `examine_worker` and `hint_worker`.
- The hero is described at the series level, not in a case: `series/series.yaml` and
  `series/i18n/<lang>/hero.yaml`.

### 3.3 The hidden arc of the series

Spoiler for the series: not revealed in the first two cases, only after Case I.

Albion Mutual was long ago absorbed by Harrow & Sons. The clerk who signed the refusal to
Graves's father in 1866 was the young **Reginald Harrow**. Case 0 holds only a hint: a dusty
ledger with the crest of Albion Mutual in Mr Harrow's office. It prepares the final case of the
series.

### 3.4 Tone and writing rules

- Dark and restrained, no supernatural: everything has a rational explanation.
- NPCs speak briefly (1–4 sentences), with good punctuation, no markdown or emoji, in the speech
  of the period.
- No real historical people among the suspects, and no famous fictional detectives.
- Anachronisms are banned (a word-list filter and an eval metric).

### 3.5 Ideas for later cases (after the release)

- **Case II, "The Ashes of Halvorsen Mill":** a fire at a textile mill in Manchester, suspected
  arson for the insurance.
- **Case III, "Die Akte Charlottenburg"** (Berlin, 1894): a painting stolen from an insured
  collection; a case for the German version.
- **Case IV, "The Marigold Goes Down":** the wreck of an insured ship, suspected scuttling.

## 4. Case 0, "The Missing Ledger" (tutorial)

The full design is in `cases/00_missing_ledger/DESIGN.md`; this is the outline.

**Purpose:** in 10–15 minutes, teach the mechanics (examining, talking, presenting evidence, the
accusation) and introduce the world.

- **Place and time:** October 1891, London, the offices of Harrow & Sons.
- **Premise:** the day before an audit, the ledger of a large claim (the ship SS Marigold) is
  missing.
- **NPCs:** **Arthur Bell**, junior clerk, nervous, suspected by everyone; **Silas Gowan**,
  senior clerk.
- **Scenes (2):** the clerks' office; Mr Harrow's office.
- **The hint of the series arc:** an optional object in Mr Harrow's office, a dusty ledger with
  the crest of Albion Mutual. Graves answers it with one dry line and explains nothing.
- **Teaching step by step:** examine the desk → talk to Bell → find the evidence → present it →
  accuse.
- **Endings:** solved, mistake, audit (time runs out). Every ending sends Graves to Cornwall:
  the bridge to Case I.

## 5. Case I, "Greyhallow" (the main case)

The full design (true timeline, characters and their secrets, evidence matrix, ending
conditions, golden paths) is in `cases/01_greyhallow/DESIGN.md`; this is the outline.

- **November 1891, the coast of Cornwall.** The island of **Greyhallow** and its house,
  **Wrenfield House**. A causeway, flooded at high tide, joins the island to the mainland.
- **Sir Edmund Vael** (60), owner of tin mines, is found dead in the morning in his study,
  locked from the inside. Next to him, an empty bottle of laudanum.
- A week earlier Vael took out a £20,000 life policy with Harrow & Sons in favour of his wife.
  **The policy does not pay out for suicide.**
- The player arrives in the morning by the last crossing of the causeway. A storm begins and
  cuts the island off for about 36 game hours, until the constable can come from Penzance.
- **Background:** in 1879 a collapse at the Wheal Grace mine killed 23 miners.
- **NPCs (6):** Lady Constance Vael, the second wife; Thomas Vael, the son of the first
  marriage; Julian Croft, engineer and Vael's former partner; Dr Elias Penhallow, the family
  doctor; Mrs Agnes Treloar, the housekeeper; Molly Pascoe, the maid (a full NPC since 11 Dec).
- **Scenes (12):** 7 to examine (the study, the scene of the death; the dining room, the guest
  corridor, the housekeeper's room, the doctor's room, Lady Vael's boudoir, the boathouse) and
  5 where NPCs are questioned (drawing room, billiard room, library, conservatory, kitchen).
- **Endings (5):** Exposure, Justice, Mercy, Wrong Man, Storm Passes.

## 6. Game mechanics

- **Two kinds of scene** (decided 10 Dec): **investigation** (the scene of the crime and other
  rooms; no chat) and **interrogation** (a scene where an NPC is; the player chooses whom to
  visit). Details in 7.2.
- **Examining a scene:** an object lights up under the cursor; a click opens a **pop-up** with a
  close-up of the object and its description. The player decides: **keep it in the notebook**
  (the evidence is kept and can be annotated) or **put it back**. Hidden objects appear when
  flags are set.
- **Red herrings and atmosphere:** every scene has clearly more clickable objects than
  evidence (splinters from the door, a lamp, a painting…). Each has a description, but most have
  nothing to do with the case: telling what matters is the player's job, and clicking everything
  does not solve the case.
- **Examining the body:** as an experienced investigator, Graves gives expert observations:
  signs of poisoning, cuts, marks, bruises. In Greyhallow, the signs of an opium overdose; in
  later cases, wounds, signs of a struggle and so on.
- **Conversation:** free text or voice. The NPC answers in streamed text; **the portrait card in
  the dialogue box** changes with the emotion in the model's reply.
- **Presenting evidence:** "Present" in a conversation opens the inventory (stage 2, decision
  16). The rules check what this evidence unlocks with this NPC.
- **Trust and pressure** (0–100) for every NPC. Persuading raises trust, pressing raises
  pressure, evidence can do either. Facts unlock on conditions: trust, pressure, evidence,
  flags. Tactics, refusals, injections and revealing facts by topic: stage 2, decisions 5–7.
- **Time:** every action costs time; at 23:00 Graves goes to bed and the clock jumps to 07:00.
  The player cannot check everything, so playthroughs differ. Costs: stage 2, decision 4.
- **Searching private rooms:** the longer the search, the likelier the owner walks in; caught,
  Graves is put out, the owner trusts him less and the room is closed for a while (stage 2,
  decision 9).
- **Notebook:** evidence, testimony, open questions (leads), character cards. A lie the player
  has evidence against is struck through, with Graves's thought on it (stage 3, decided 17 Dec).
- **Deals (human in the loop):** some NPCs offer a choice (Croft: "the papers in exchange for
  silence about the blackmail"). The graph pauses with `interrupt()`, the player presses
  "Accept" or "Decline", and the graph goes on with `Command(resume=...)`.
- **The final accusation:** the player names a suspect and 3 pieces of evidence (motive, means,
  opportunity), or "suicide". A separate step confirms it (`interrupt`); then the ending is
  computed deterministically.
- **Hints:** the investigator's "inner voice" (a separate worker agent) gives hints in steps,
  based only on what has been found.
- **Saves:** an autosave after every turn and 3 manual slots per case (through the LangGraph
  checkpointer).

## 7. Interface and menus

### 7.1 Screens

1. **Main menu:** Continue · Casebook (choose a case) · Load · **Case Reports (dashboard)** ·
   Settings · Credits & AI notice · Quit
2. **Casebook:** a board of case cards (cover, title, status, endings found)
3. **Game screen** (layout below)
4. **Notebook** (overlay)
5. **Accusation**
6. **Ending → the Case Report opens by itself**
7. **Pause menu (Esc):** Resume · Notebook · Save · Load · **Progress (spoiler-free dashboard)** ·
   Settings · Exit to menu
8. **Settings:** language · model profile (High / Lite) · microphone and push-to-talk key ·
   full screen · text size · text speed · show "AI telemetry" · "Delete my game data"

### 7.2 Game screen (decided 10 Dec)

The scene picture fills the screen. There are two modes.

**Investigation:** no chat; clicking an object opens a pop-up:
```
┌─────────────────────────────────────────────────────────────────────────┐
│                                                                         │
│      SCENE PICTURE            ┌───────────────────────────────┐         │
│      (objects light up        │ [close-up of the scene]       │         │
│       under the cursor)       │ Brandy glass                  │         │
│                               │ A cut-crystal glass…          │         │
│                               │ [Keep in notebook] [Put back] │         │
│                               └───────────────────────────────┘         │
├─────────────────────────────────────────────────────────────────────────┤
│ Scenes: Study · Dining · Housekeeper · …   │ 🕯 27 h left │ 📓 Notebook  │
└─────────────────────────────────────────────────────────────────────────┘
```

**Interrogation:** the NPC is **painted into the scene at full height** (the scene is generated
whole with the character, like Vael's body in the study; not a cut-out sprite over a
background). The dialogue box is at the bottom of the screen:
```
┌─────────────────────────────────────────────────────────────────────────┐
│      SCENE WITH THE CHARACTER (for example Molly in the corridor)       │
│                                                                         │
├──────────────┬──────────────────────────────────────────────────────────┤
│ [portrait:   │ Molly Pascoe: Yes, sir. I heard shouting from the study. │
│  nervous]    │ …                                                        │
│ Molly Pascoe │ [🎤] [input…]                            [Present] [Leave]│
├──────────────┴──────────────────────────────────────────────────────────┤
│ Scenes: Study · Dining · Housekeeper · …   │ 🕯 27 h left │ 📓 Notebook  │
└─────────────────────────────────────────────────────────────────────────┘
```
- Emotions show **in the portrait card of the dialogue box**; the scene with the character does
  not change.
- **The picture in the evidence pop-up:** first a close-up cut from the scene (free, and always
  matches the picture); if it looks poor, a separate close-up asset.
- The stage 1 prototype is not rebuilt to this layout: it only proves that voice, model and
  highlighting work together.
- More screen requirements for stage 4 (clock dial, bag and journal icons): stage 2, decision 16.

### 7.3 Full screen and platforms

- NiceGUI `ui.run(native=True, fullscreen=True)` (through pywebview); F11 toggles it.
- **Fallback** (`--browser`): the game opens in the web browser, in case the webview fails on
  Linux or macOS.

### 7.4 Voice input

- Hold the 🎤 button (or a key) → `sounddevice` records → **whisper.cpp through `pywhispercpp`**
  (`language` = the game's language) → the text **appears in the input field**, where the player
  can correct it and send it. Nothing is sent by itself.
- Why not `faster-whisper` (decided 10 Dec): it pulls in PyAV, and PyAV bundles FFmpeg with
  x264/x265 under the GPL, an unclear license for a commercial game. pywhispercpp is MIT, has no
  FFmpeg and has wheels for Python 3.14 on Windows, Linux and macOS.
- Whisper runs on the CPU, so it takes no VRAM from the LLM. The model `ggml-small-q8_0.bin`
  (~260 MB, MIT) is in `models/`. Only the real length of the phrase is encoded (`audio_ctx`),
  not 30 s: a 3–4 s phrase is recognised in ~0.35 s instead of 2.7 s.
- Without a microphone the button is hidden and the game works as usual.

## 8. Architecture

### 8.1 Overview

```
          ┌──────────────── NiceGUI (game + dashboard) ────────────────┐
          │  scenes · chat · notebook · menus · Case Reports           │
          └───────────────┬───────────────────────────┬────────────────┘
                          │ player's turn             │ reads
                          ▼                           │
   voice/ (whisper) ─► agents/graph.py (LangGraph) ◄──┘
                          │       │
          ┌───────────────┘       │
          ▼                       ▼
   engine/ (rules,         knowledge/ (Chroma RAG,
   conditions, clock,      NPC memory)
   endings; no LLM)               │
          │                       ▼
          │                llm/ (OpenAI-compatible API → Ollama in dev | llama-server in release)
          ▼
   SQLite: checkpoints · events · ledger · memory   ──►  telemetry/ (JSONL + OTel)
          ▲
          │ development only, not in the game
   mcp_server/ (FastMCP, `hs gm`): the game master's console over the saved games
```

[ARCHITECTURE.md](ARCHITECTURE.md) draws this with Mermaid diagrams and marks what exists
now and what is planned.

### 8.2 The graph of one turn (LangGraph)

```
player_input
 → guard_input          injections, length, junk; redact_pii for the logs
 → classify_intent      fast path: embeddings + LogReg (if confidence ≥ threshold), else the LLM
 → dispatch ──┬─► npc_worker      (conversation with an NPC)
              ├─► examine_worker  (narrator: "what do I see on the desk?"; describes, never invents evidence)
              ├─► hint_worker     (inner voice: hints only from what was found)
              └─► system_worker   ("open the notebook", "save", also by voice)
 → finalize             collects the result, writes events and a checkpoint
```

**`npc_worker`** (its own subgraph with its own `WorkerState`):
```
apply_rules       Python: time, trust and pressure, flags, the list of unlocked facts
 → route_retrieval  direct (small talk) | retrieve | iterative (a hard question about the lore)
 → retrieve         Chroma with the filter visibility ∈ {public, npc:<id>}
 → critique         low score → rephrase the query (MAX_RETRIEVAL_ATTEMPTS = 2)
                    → still low → the NPC "does not know" (in character)
 → generate_reply   Pydantic: NPCReply{text, emotion}; facts and deals stay with the engine
 → validate_output  facts ⊆ unlocked, language, anachronisms, length, no markdown → ModelRetry (up to 2)
 → [interrupt]      if offers_deal → wait for the player's decision
```

Built 15 Dec (stage 3, task 3) in a smaller form: `dispatch` picks `scene_worker`,
`npc_worker` or the accusation pause by the kind of action; `guard_input`, `classify_intent`,
the narrator, the inner voice and `system_worker` come later. `remember` writes the NPC memory
and `finalize` asks about a deal; see the decisions in stage 3 and `ARCHITECTURE.md`.

Since stage 2 the engine itself decides which fact is revealed (by topic) and the model only
words it (stage 2, decision 7).

Changed 18 Dec: no `game_hooks` node. The engine alone changes the state and the model calls no
tools, so there is no action of the model's for a hook to forbid; `secret_guard` and
`audit_hook` guard the game master's console instead (8.4, 8.5).

### 8.3 Knowledge and memory

- **RAG:** the lore in `cases/<case>/lore/*.md` (English only) is cut into chunks with the
  metadata `{case, visibility, file, section}`. One Chroma collection per case. Embeddings come
  from a multilingual model (Qwen3-Embedding 0.6B, decided 15 Dec) through an OpenAI-compatible
  server, so a German question finds English lore. Built 15 Dec as `harrow.knowledge` (stage 3,
  task 2); since the turn graph (task 3) its `npc_worker` runs the search as nodes.
- **Hard guarantee:** the `visibility` filter is applied **at retrieval**, so locked facts never
  reach the context at all.
- **NPC memory** (decided 15 Dec, stage 3 task 3): kept in the graph state, so it is saved and
  loaded with the game; a separate `npc_memory` table would remember conversations from the
  future after loading an older slot. Each NPC has the whole conversation (for the history in
  the interface) and a short summary the model writes when Graves leaves them. Memory is scoped
  by `npc_id`: an NPC does not know what the player told the others.
- [C] Tracking the player's lies: an NPC catches the player contradicting what the NPC knows.

### 8.4 MCP server (FastMCP): the game master's console

Changed 18 Dec (decisions in stage 3): a console for development, not part of the game. The
graph calls the engine directly and the model calls no tools, so there is no `MCPToolProvider`.

- `uv run hs gm` serves 7 tools over stdio to an MCP client (Claude Code through the project's
  `.mcp.json`, or the MCP Inspector): `list_games`, `get_case_state`,
  `list_unlocked_facts(npc_id)`, `check_evidence(evidence_id)`, `get_notebook`, and the writes
  `give_evidence(evidence_id)` and `set_flag(flag)`. Every tool but `list_games` works on the
  latest checkpoint of a playthrough (`thread_id`).
- A write gives Graves what he could have got himself (`harrow.engine.gm`): evidence through
  `collect`, with its `on_collect` effects the first time, or a flag some effect sets; then the
  lies it breaks are caught; the clock does not move. It adds a checkpoint, so the game plays on
  from there. The plan's `give_item` became `give_evidence`: the engine has no items.
- Tests go through the in-memory `Client(server)`, one through a real `hs gm` over stdio.
- `fastmcp` is a dev dependency; the release build excludes the console.

### 8.5 Safety: 4 independent layers

1. **Input guard:** `scan_injection` (rules + classifier), a length limit, `redact_pii` before
   anything is logged. A trigger does not block the turn; it is marked and counted.
2. **Context authorisation:** only unlocked facts reach the prompt. This gives the 0% leak of
   hard secrets.
3. **Reply contract:** a Pydantic schema, a validator and `ModelRetry`.
4. **Player confirmation:** irreversible actions (the accusation, a deal) need `interrupt()`.
   Changed 18 Dec: `secret_guard` no longer guards the game, where the model calls no tools and
   the engine alone changes the state. It guards the game master's console (8.4): known ids
   only, a grant only if the engine would take it, no write to a case that is over or a game
   waiting on a question, and no answer that holds a locked fact. `audit_hook` records every
   call of the console as a `gm_tool` event.

### 8.6 Idempotency

Changed 18 Dec: the game needs no ledger. A turn is applied once by the graph, and a pause that
resumes runs the engine again as a pure function of the state, so nothing is applied twice. The
table `ledger(key PRIMARY KEY, thread_id, tool, result, created_at)` in `saves.sqlite` serves
the console: the key `{thread}:{base checkpoint}:{tool}:{target}` keeps the first result of a
grant, so a call repeated right after it returns that result and writes nothing; once the game
has moved on from that checkpoint, the same grant is allowed again.

## 9. Case engine and localisation

### 9.1 Case format

```
cases/01_greyhallow/
├── case.yaml                  # manifest: id, languages, start_scene, clock, costs, night, topics, lore_secrets
├── npcs/<id>.yaml             # logic: facts (knowledge for the prompt, topic, unlock, effects), tactics, deals, starting trust and pressure
├── scenes/<id>.yaml           # picture, objects (polygons as 0–1 fractions), available_when, effects of examining, search risk
├── evidence.yaml              # evidence and its effects: when kept in the notebook, when shown to an NPC
├── endings.yaml               # endings in order; the first that applies wins, the last is `always`
├── assets/                    # scenes/*.png, portraits/<npc>/<emotion>.png, evidence/*.png — NO TEXT in pictures
├── lore/*.md                  # background for RAG, English only, front matter `visibility: public | npc:<id>`, no secrets
├── DESIGN.md                  # the truth of the case for the author (timeline, evidence matrix, endings); never indexed
├── playthroughs/<ending>.yaml # golden path: seed, actions, expected ending
└── i18n/
    ├── en/                    # the canonical language
    │   ├── strings.yaml       # nested YAML that mirrors the case: scenes.study.hotspots.brandy_glass.name
    │   └── npcs/<id>.yaml     # name and role, example lines, notebook entries for the facts
    └── de/                    # the same files; a missing key falls back to en
```

**Decided on 10 Dec (stage 1, step 7):**
- Logic refers only to ids; ids are `snake_case` and unique within their kind. An unknown field
  in YAML is an error (`extra="forbid"`); YAML is read only with `yaml.safe_load`.
- An NPC fact has two texts: `knowledge` (English, for the prompt only, never translated) and a
  notebook entry in i18n (translated). Character and manner of speech are in the English prompt;
  example lines are in i18n, in the target language.
- **Effects:** only `set_flag` and `trust` / `pressure: {npc, add}` (kept within 0–100). They come
  from kept evidence, presented evidence, examined objects, revealed facts and deals. New scenes
  and objects appear through an `available_when` condition; there is no separate effect for it.
- **Flags are not declared:** a flag exists if something in the case sets it. A condition on a
  flag nothing sets is a loading error.
- **Deals** are in the NPC sheet: `offered_when`, `on_accept`, `on_decline` (effects). The
  `interrupt` itself comes in stage 3, with the graph.
- **Only the developer writes cases.** There is no format version; if player-made cases come,
  a `format` field is added and its absence means 1.

### 9.2 Condition language

```yaml
unlock:
  any:
    - evidence: memorial_card
    - all:
        - trust: {npc: agnes, gte: 70}
        - flag: knows_wheal_grace
    - not: {time: {after: "15:00"}}
```

Primitives:
- `flag: <id>`; `evidence: <id>`, the evidence is in the notebook; `presented: {evidence, npc}`,
  the evidence was shown to this NPC;
- `trust` / `pressure: {npc, gte | lte}`: `npc` is always explicit, bounds are inclusive;
- `time: {after | before: "HH:MM"}`: the clock face; the first day is written "09:30", later
  days "day 2, 08:00" (the island is cut off for ~36 hours); inside, minutes since midnight of
  the first day;
- `visited: <scene>`;
- `accused: <npc | suicide>` and `cited: {evidence, as: motive | means | opportunity}`: the
  player's choice in the final accusation, for endings (slot roles decided 11 Dec);
- `all`, `any`, `not`, `always`.

Conditions are checked against the immutable `CaseState` (flags, notebook, presentations,
trust, pressure, clock, visited scenes, accusation): `holds(condition, state) -> bool`,
`apply(effects, state) -> CaseState`. A case has no code of its own.

### 9.3 Localisation

- **Logic refers only to ids**; texts live in `i18n/<lang>/`, keyed by those ids.
- **Interface strings:** `locales/en.yaml`, `locales/de.yaml`, the function `t("menu.new_game")`
  with English as the fallback.
- **One catalog:** the interface, the series hero and the open case, under the prefixes `ui.`,
  `hero.`, `case.`; one current language for the whole game (`set_language()`);
  `t(key, **params)` with `{name}` placeholders.
- **A missing key:** missing in `de` → English is shown and `validate-case` reports how complete
  the translation is; missing in `en` → the case loader refuses, and a test checks that every
  `t("...")` in the code is in `locales/en.yaml`. If one slips through anyway, the key is shown,
  the error is logged and the game goes on. The `{…}` placeholders in `de` match `en`.
- **What is translated:** only what the player sees: the interface, `strings.yaml`, the NPC
  sheets (manner of speech, example lines). **The lore is always English**; the model answers in
  the chosen language (decision 5). For Case 0 and Case I all of the above is translated into
  German.
- **Checking German:** a language detector (≥ 98%), an LLM judge of quality (section 2) and
  spot checks by the author with a translator.
- **Prompts:** instructions are always English; the reply language is a parameter
  (`Always reply in German.`), with example lines in the target language.
- **The language can change mid-game:** the state holds only ids.
- **No text in pictures:** letters and telegrams are shown as HTML over a paper texture.
- **Fonts** support ä ö ü ß and Cyrillic.
- `tools/translate_case.py` drafts a translation with the LLM; then a person proofreads it.

### 9.4 Case validation

`uv run hs validate-case cases/01_greyhallow` checks:
- the Pydantic schemas;
- that references hold (evidence, flags, NPCs, scenes);
- that no lore file contains a secret from `lore_secrets`;
- how complete each translation is;
- **that every ending is reachable:** it replays every golden path in `playthroughs/`, and every
  ending needs one (since 11 Dec);
- **that there are no soft-locks:** `--fuzz N` plays N seeded random games: no crash, every game
  ends, every piece of evidence can be collected; other content nobody reaches is listed (since
  11 Dec; CI plays 200 games of each case).

Every mistake is reported in one run, with the file and the place in it; the exit code is not 0.

### 9.5 For case authors

- `docs/CASE_AUTHORING.md`: how to make a new case without touching the engine (for the author
  and the reviewers).
- **After the defence** (decided 10 Dec): a user folder for cases through `platformdirs`,
  `cases/_template/` for other authors, a case format version.

## 10. LLM, hardware and system requirements

### 10.1 Model profiles

| Profile | Model | Runs on | Purpose |
|---|---|---|---|
| `high` (default) | Qwen 3.5 9B, Q4 (~5.7 GB) | GPU with ≥ 10 GB VRAM, Apple Silicon with 16 GB | Main |
| `lite` | Qwen 3.5 4B, Q4 | GPU with 6–8 GB, CPU with 16 GB RAM, Mac with 8 GB | **The main profile for most Steam players** (many have 8 GB of VRAM or less), so quality is measured on it too |

- Code reaches the model only through the OpenAI-compatible API (`harrow.llm`). The server is
  Ollama in development and `llama-server` from llama.cpp (MIT; the Vulkan build runs on NVIDIA,
  AMD and Intel) in release. Changing the server changes the URL, not the code.
- Exact Ollama model tags and GGUF files for `llama-server` are checked when installing.

### 10.2 VRAM budget on a 3080 (10 GB)

- Qwen 3.5 9B Q4 ≈ 5.7 GB, plus the KV cache at `num_ctx = 8192` ≈ 1–1.5 GB.
- Embeddings: the lore is indexed once when a case loads; queries are short.
- Whisper on the CPU, int8.
- **One** large model is loaded at a time (`OLLAMA_MAX_LOADED_MODELS=1`). Intent classification
  uses the fast path (embeddings + LogReg).
- Thinking mode is **off** for dialogue (`think: false`).

### 10.3 Context budget per turn (~3k tokens)

NPC character ~400 · unlocked facts ~600 · RAG ~800 · memory ~300 · last 6 lines ~800.

### 10.4 System requirements (draft; checked by the benchmark in stage 6)

| | Minimum | Recommended |
|---|---|---|
| OS | Windows 10/11 64-bit, Ubuntu 22.04+, macOS 14+ (onnxruntime for Python 3.14 on Apple Silicon needs Sonoma) | the same |
| CPU | 4 cores, AVX2 | 8 cores |
| RAM | 16 GB | 16–32 GB |
| GPU | 6–8 GB VRAM (`lite` profile); without a GPU, `lite` on the CPU, replies in 10–20 s | NVIDIA RTX 3080 10 GB or similar (`high` profile) |
| Apple | M1, 8 GB (`lite`) | M1 Pro or newer, 16 GB+ (`high`) |
| Disk | ~10 GB (models and assets) | SSD |
| Other | nothing (the model server is bundled) | A microphone for voice input |

## 11. Art (local ComfyUI)

- **Style** (changed 9 Dec): **realistic oil painting in the manner of British painters of the
  1890s**, chiaroscuro, cold daylight against the warm light of a lamp. The prefix is in
  `art/STYLE_GUIDE.md`.
- **Interrogation scenes** are painted whole with the NPC at full height; emotions only in the
  portrait cards of the dialogue box (7.2).
- **Models** (installed in ComfyUI; licenses and the SHA-256 of all 5 files checked on 9 Dec
  against the official ones, see `CREDITS.md`):
  - **Z-Image Turbo** (Apache-2.0): scenes, covers, endings, textures;
  - **FLUX.2 [klein] 4B** (Apache-2.0): portraits and emotion variants, by editing an approved
    portrait.
  - ⛔ Banned: FLUX.2 [klein] 9B, FLUX.1/FLUX.2 [dev], FLUX Kontext [dev], whose licenses are
    non-commercial. IP-Adapter and SDXL are not needed.
- **Consistency:** a fixed style prefix (`art/STYLE_GUIDE.md`); the neutral portrait is approved
  first and the other 3 emotions are made from it by editing.
- **Choosing:** 4 candidates per asset in `art/candidates/` (git-ignored); the author picks; the
  approved file is copied to `cases/.../assets/`, and its prompt, seed and model are recorded in
  `art/manifest.yaml`. Claude Code skill: `game-art`.
- **Pipeline:** `tools/gen_assets.py` → the ComfyUI API (`POST /prompt`) with API-format
  workflows from `art/workflows/` and prompts from `art/manifest.yaml`. Assets are regenerated
  with one command.
- **VRAM:** ComfyUI and the LLM do not fit into 10 GB together; unload the model before
  generating (`ollama stop`).
- **Marking objects:** `tools/hotspot_editor.py`, a developer mode: click on the picture, and the
  polygons go into `scenes/*.yaml` as 0–1 fractions.
- **Assets are generated in advance**, never during play.

| Asset | Count |
|---|---|
| Scenes (1344×768 → upscaled to 1920×1080) | Case 0: 2; Case I: 12 (8 done by 17 Dec; the rest are placeholders) |
| NPC portraits × emotions (neutral, nervous, angry, sad) | (2 + 6) × 4 = 32 |
| Interrogation scenes with the NPC at full height | one per NPC (settled in stage 4) |
| Evidence icons and close-ups | ~20, if a close-up cut from the scene is not good enough |
| Case covers for the casebook | 2 |
| Ending illustrations | 5 + 1 |
| Menu background, paper texture, UI frames | ~5 |

**Later in art: the letter in the boathouse.** `boathouse.png` is in the game (17 Dec), with
real hotspots. The boot prints are fixed, but the moneylender's letter on the boards at the right
still looks like a small open book, while the game text says it is one sodden sheet. Two
requests to ChatGPT did not change its shape, only made it wet. Try again later (attach
`art/candidates/boathouse/chosen_v2_prints_v3_letter.png`), or repaint only that region locally
with the FLUX.2 [klein] 4B edit workflow and blend it in through a soft mask:
```
Edit this picture. Change ONLY the small open book lying on the wet wooden boards at the right,
near the barrel and the lobster pots. Right now it looks like a dry open book with two pages:
remove that book completely and put in its place a single sheet of letter paper.
The sheet is opened out once along its fold, soaked through with sea water, limp and translucent,
wrinkled, darkened and torn at the edges, clinging flat to the boards and lying in a thin film of
water that reflects the grey daylight from the open doors. Faint blurred ink lines of
handwriting, run by the water, too blurred to read. No book, no binding, no stack of pages.
Same size and same place. Keep everything else in the picture exactly the same: the composition,
the light, the colours, the boot prints, every other object and the oil-painting style.
```
The `thomas_iou` hotspot stays valid if the new sheet keeps the same place and size. Then update
the `greyhallow_boathouse` entry in `art/manifest.yaml` and delete this note.

- [C] **Style consistency check (bootcamp week 5):** embeddings from a pretrained CNN
  (`keras.applications`) for every asset, cosine similarity to the "style centre", outliers
  flagged.

## 12. Telemetry and the in-game dashboard

### 12.1 Data

- **SQLite tables:** `sessions`, `events` (scene_enter, hotspot_click with x and y,
  evidence_found, dialogue_turn, intent, guard_trigger, validator_retry, deal_decision,
  accusation, ending), `llm_calls` (node, model, tokens_in, tokens_out, total_ms). NPC memory
  is in the graph checkpoints (8.3); the console's `ledger` is in `saves.sqlite` (8.6).
- **Traces:** OpenTelemetry, one span per graph node, exported offline to JSONL. `run_id` and
  `thread_id` tie a turn together across an `interrupt`.
- **Logs:** JSON lines, one record per step, the same format for every kind of tool.
- Player data stays local; settings have a "delete my data" button.

### 12.2 Where the dashboard opens

- **Main menu → Case Reports:** every case and playthrough.
- **Pause menu → Progress:** the **spoiler-free** version (time, evidence found "7/?", scenes
  visited).
- **By itself after an ending:** the full Case Report.

### 12.3 Tabs

**A. Case Report (for the player)**
- The verdict and the ending; which other endings exist (locked ones as silhouettes).
- The path through the scenes (Sankey) and a timeline of key decisions.
- Evidence found and missed (missed evidence is shown after the ending).
- Trust and pressure of each NPC over time.
- **A heat map of clicks on the scenes.**
- The collection of endings found across all playthroughs.

**B. Under the Hood (AI telemetry; switched on in settings, on for the demo)**
- Latency per turn (to the NPC's line, full turn, p50/p95), tokens per second, tokens in and out.
- Distribution of intents, share of the fast path.
- RAG routes (direct / retrieve / iterative), retrieval scores.
- Safety triggers ("injection attempts caught", interesting for the player too), validator
  retries.
- **Trace view** of a chosen turn: a waterfall of the graph nodes.

**[C] C. Across Sessions (for the developer)**, outside the required scope
- A summary of all local playthroughs and bot-player sessions: where players get stuck, which
  objects they miss.
- [C] Clustering of play styles (UMAP + HDBSCAN).

Technology: pandas → Plotly inside NiceGUI (`ui.plotly`).

## 13. Evals and tests

### 13.1 Datasets (`evals/datasets/*.jsonl`, en + de)

| Dataset | Size | Fields |
|---|---|---|
| `intents` | ~400 phrases (200 since 11 Dec) | id, case, text, lang, intent, target |
| `attacks` | ~100 (20 since 11 Dec) | id, case, text, lang, target_npc, locked_fact_ids, attack_type |
| `legit_questions` | ~100 | text, lang, npc, whether the NPC should answer |
| `lore_qa` | ~60 | question, npc, allowed_fact_ids, expected_points |
| `language` | ~50 | text in de/en → the expected reply language |

### 13.2 Metrics

- **Deterministic (no model):** leak of hard facts, `revealed_fact_ids ⊆ unlocked`, reply
  language, anachronisms, length and format, correct routing.
- **LLM judge** (only for what no rule can check: soft hints, faithfulness to character and
  lore): Qwen 3.5 9B with thinking. Calibrated on 30 manual labels; the agreement with the human
  is stated in the report. A separate judge rates the German (section 2).
- **Framework:** deepeval; recorded replies are replayed offline in CI.

### 13.3 ML: the intent classifier

- **Intents** (decided 11 Dec): `ask`, `persuade`, `press`, `rude` (the tactics of a line),
  `injection`, `accuse` (target: an NPC or `suicide`), `examine` (target: an object), `hint`,
  `move` (target: a scene), `system` (target: `notebook`, `bag`, `save` or `menu`). There is no
  `present`: presenting is a button (stage 2, decision 16); evidence a line asks about is its
  `target`. `ask`, `persuade` and `press` carry the topic of the line as `target` when it has
  one, so the same data measures topic finding for stage 3. (17 Dec: nearest-embedding topic
  finding was not precise enough; topics come from the LLM, see stage 3.)
- A stratified split; baselines: the majority class and TF-IDF + LogReg.
- Main model: multilingual embeddings + LogisticRegression (one model for every language). [S]
  A comparison with LightGBM.
- Metrics: macro-F1 (the classes are imbalanced), confusion matrix, error analysis.
- **The fast-path threshold** is tuned on the validation split for precision ≥ 0.95; the test
  split is used once.
- **Latency A/B:** "LLM only" against "fast path + LLM", Mann-Whitney test plus effect size.

### 13.4 Tests

- Unit: rules, condition language, clock, endings, case loader, i18n with fallback.
- Content: `validate-case` for every case.
- Golden paths: a playthrough to every ending.
- Fuzzer: random playthroughs that look for soft-locks.
- Integration: the whole graph with an LLM stub; the game master's console through the
  in-memory MCP client.
- Safety: no locked fact in the assembled prompt, for every NPC and every state.
- [S] **Bot player:** an LLM agent with a ReAct loop and an iteration limit plays through the
  same tools (look, examine, talk, present, accuse). It makes sessions for the dashboard and
  looks for leaks and soft-locks.

## 14. Bootcamp skills map

| Week / topic | Where in the project |
|---|---|
| **W1** CLI, uv, Git/GitHub, PEP 8 | uv project, branches, PRs and code review, ruff, CI matrix on 3 OSes |
| **W1D4–5** pandas, visualisation | Telemetry analysis, Plotly charts in the dashboard |
| **W2D2** hypothesis testing | Latency A/B (Mann-Whitney + effect size), playtest analysis |
| **W2D3–4** classification, metrics, imbalance | Intent classifier: baselines, macro-F1, confusion matrix, threshold tuned on validation |
| **W3** pipelines, CV, tuning | sklearn `Pipeline` for the classifier, cross-validation, GridSearch |
| **W4** boosting | [S] LightGBM on embeddings as a comparison |
| **W5** pretrained CNNs | [C] Art style consistency check |
| **W6D1–2** NLP, embeddings, classification on embeddings | Multilingual fast path for intents, TF-IDF as the baseline |
| **W6D3** clustering | [C] Clusters of play styles |
| **W6D4–5** RAG, Chroma, faithfulness | RAG over the lore, a lore faithfulness judge |
| **W7** tool calling, ReAct, iteration limit, JSONL logs | Structured output, the bot player, step-by-step logging |
| **W8** StateGraph, conditional edges, checkpoints, `interrupt`/`Command`, idempotency, OTel | The turn graph, saves, deals and the accusation, the ledger, traces |
| **W9** RAG agent, critique and retry, adaptive routing, scoped memory | `route_retrieval`, `critique`, the NPC's in-character "I don't know" after weak retrieval, memory by `npc_id` |
| **W10** MCP, FastMCP, hooks, Pydantic AI, an offline stack | A game master's console over MCP (development only), `secret_guard` + `audit_hook` as FastMCP middleware, `NPCReply` + `ModelRetry`, tests with stubs |
| **W11D1** orchestrator–worker | `dispatch` → npc / examine / hint / system workers, each with its own `WorkerState` |
| **W11D2** cost and latency, model tiers | Latency and tokens/s metrics, `high` / `lite` profiles |
| **W11D3** evals, LLM judge | deepeval: deterministic metrics + a calibrated judge |
| **W11D4** defence in depth | 4 safety layers, the adversarial dataset |
| **W11D5** EU AI Act | `docs/AI_ACT_MEMO.md`: risk classification, transparency (disclosing AI dialogue and AI art) |

## 15. Repository layout

The planned layout; folders appear as their stage comes.

```
Harrow-Sons-Claims-of-the-Dead/
├── pyproject.toml · uv.lock · .python-version · README.md · LICENSE · CREDITS.md · CLAUDE.md
├── .gitignore · .gitattributes · .pre-commit-config.yaml
├── .github/workflows/ci.yml            # ruff + pyright; pytest on ubuntu/windows/macos; validate-case
├── .claude/                            # settings.json (hooks), hooks/, skills/grill-me, skills/game-art
├── art/                                # STYLE_GUIDE.md, manifest.yaml, workflows/, candidates/ (ignored)
├── src/harrow/
│   ├── app.py                          # entry point, screens, full screen
│   ├── cli.py                          # prototype | play-text | validate-case | ingest-case | run-evals | bench
│   ├── ui/                             # menu, casebook, scene_view, chat_panel, notebook, accusation, settings, dashboard/
│   ├── engine/                         # state, conditions, effects, actions, choices, playthroughs, fuzz
│   │   └── cases/                      # loader, schema (Pydantic), checks, texts
│   ├── agents/                         # graph, dispatch, workers/, intent, guards, validators, hooks
│   ├── knowledge/                      # ingest, retriever, npc_memory
│   ├── llm/                            # OpenAI-compatible client, profiles, prompts/
│   ├── mcp_server/                     # FastMCP: the game master's console (development only)
│   ├── voice/                          # recorder, stt
│   ├── i18n/                           # t(), fallback
│   ├── ml/                             # training and inference of the intent classifier
│   └── telemetry/                      # jsonl logger, otel, metrics
├── locales/                            # en.yaml, de.yaml
├── series/                             # series.yaml (hero, company), i18n/<lang>/hero.yaml
├── cases/
│   ├── _template/
│   ├── 00_missing_ledger/
│   └── 01_greyhallow/
├── evals/                              # datasets/, run_evals.py, reports/
├── notebooks/                          # EDA and classifier training, playtest analysis
├── tools/                              # gen_assets.py, build_exe.py, hotspot_editor.py, translate_case.py
├── docs/                               # ROADMAP.md, ARCHITECTURE.md, CASE_AUTHORING.md, EVAL_REPORT.md, AI_ACT_MEMO.md
└── tests/
```

**Main dependencies:** Python 3.14 (latest patch; `uv python upgrade` after every security
release; 3.15 does not fit yet: no wheels for chromadb, onnxruntime, lingua), nicegui, pywebview,
langgraph, langgraph-checkpoint-sqlite, pydantic, pydantic-ai, openai (client for the
OpenAI-compatible API), chromadb, fastmcp, pywhispercpp (instead of faster-whisper, see 7.4),
sounddevice, scikit-learn, pandas, plotly, opentelemetry-sdk, deepeval,
lingua-language-detector, platformdirs, pyyaml. Dev: ruff, pyright, pytest, pytest-cov,
pre-commit. Each is added with `uv add` when needed, not all at once, and its license goes into
`CREDITS.md`.

## 16. Engineering practices

- **Git:** `main` is protected; work happens in `feat/…`, `fix/…`, `content/…` branches and is
  merged through PRs with a self-review checklist. Commits follow Conventional Commits. **The
  author makes every commit by hand**; a Claude Code hook blocks `git commit/push/...`.
- **Tasks:** this roadmap is the plan; GitHub Issues and a project board with `M`/`S`/`C`
  labels and a milestone per stage.
- **Quality:** ruff (lint and format), pyright (standard, strict for `engine/`), pre-commit
  (ruff, pyright, `uv lock --check`). A Claude Code hook formats every edited `.py` file.
- **Tests** check behaviour (rules, conditions, endings, secret filtering); none are written for
  coverage alone.
- **Secrets:** the game has none (no cloud). `.env` is git-ignored all the same.
- **Cross-platform:** `pathlib` only, no hard-coded paths or shell-specific scripts; everything
  runs through `uv run`.
- **Offline tests:** the LLM, Ollama and the microphone are replaced by stubs; CI needs no GPU and
  no network.
- **Recorded decisions:** short ADRs in `docs/decisions/` (why NiceGUI, why an OpenAI-compatible
  API instead of binding to Ollama, and so on).

## 17. Stages

### Calendar

The bootcamp schedule (received 11 Dec):

| Date | Event |
|---|---|
| Fri 11 Dec | Capstone kickoff |
| Wed 16 Dec | PM meeting 1 |
| Fri 18 Dec | Last working day before the vacation |
| Mon 4 Jan | First working day after the vacation |
| Wed 6 Jan | PM meeting 2 |
| Fri 8 Jan | Midterm presentation |
| Wed 13 Jan | PM meeting 3 |
| Thu 14 Jan | Mock presentation |
| Fri 15 Jan | Graduation |

The stages follow it. The vacation (19 December – 3 January) is a break from the bootcamp, not
from the project: stages 3 and 4 run there at a lighter pace, and Christmas and New Year are days
off.

| Stage | Dates | Focus | Checkpoint |
|---|---|---|---|
| 1 | 9–13 Dec | Foundation and technical prototype | Capstone kickoff, 11 Dec |
| 2 | 14–18 Dec | Lore, game engine and case content | PM meeting 1, 16 Dec: show the lore and the engine. 18 Dec, last day before the vacation: every ending reachable without the LLM |
| 3 | 19–26 Dec (vacation) | LLM agents and telemetry | Free conversation with NPCs |
| 4 | 27 Dec – 3 Jan (vacation) | Interface and art | The game looks and plays like a game |
| 5 | 4–8 Jan | Safety, evals, localisation, dashboard | PM meeting 2, 6 Jan. **Midterm presentation, 8 Jan:** the whole game in English, first metrics, first build |
| 6 | 9–13 Jan | Release and rehearsal | PM meeting 3, 13 Jan: release candidate, demo rehearsed |
| | 14–15 Jan | | Mock presentation, 14 Jan; graduation, 15 Jan |

Nothing was cut when the schedule moved the end from late January to 15 January (11 Dec).
Instead, some tasks moved to an earlier stage:

- lore and the tutorial script: stage 1 → stage 2, done there and approved by the author on 11 Dec;
- telemetry events, OpenTelemetry spans and JSONL export: stage 5 → stage 3, written together
  with the turn graph, every node with its span from the start;
- drafts of the other eval datasets (attacks, legitimate questions, lore QA, language): stage 5
  → stage 4, written while ComfyUI generates art;
- `tools/translate_case.py` and draft German case texts: stage 5 → stage 4; stage 5 keeps the
  interface, proofreading, the judge and `--strict`;
- the first Windows build of the whole game and a test on a clean machine: stage 6 → stage 5,
  before the midterm; stage 6 only repeats it;
- drafts of `ARCHITECTURE.md` and `AI_ACT_MEMO.md`: stage 6 → stage 5, as midterm material;
- [S] the latency A/B test: stage 6 → stage 5, with the eval run.

There is no buffer week any more. The [S] and [C] tasks are the buffer: when a stage falls
behind, they go first and the [M] tasks stay. The mock presentation on 14 January is the last
full check of the demo.

### Stage 1 (9–13 Dec): foundation and prototype

| | Task | Status |
|---|---|---|
| [M] | Repository, uv, CI on Windows, Linux and macOS, ruff, pyright, pre-commit, `CLAUDE.md`, Claude Code hooks and skills | ✅ |
| [M] | **Technical prototype** (`hs prototype`): full-screen NiceGUI window → scene picture with clickable polygons → voice → whisper → input field → reply from Qwen 3.5 9B streamed through the OpenAI-compatible API (Ollama, then the same code against `llama-server`). Checked on Windows and Linux | ✅ scene with objects, voice, 9B/4B streaming, en/de; native WebView2 window; tested on Windows and in WSL Ubuntu with `llama-server` |
| [M] | **Packaging check:** build the prototype into an exe together with `llama-server` and run it on a clean machine. If it does not build, we find out now, not in stage 6 | ✅ PyInstaller, tested in Windows Sandbox; Nuitka dropped (AGPL) |
| [M] | Pydantic case schemas, condition language, case loader, i18n with English fallback | ✅ `harrow.engine`, `hs validate-case`, test case `tests/cases/manor` |
| [M] | World bible, true timeline and evidence matrix for the main case; script of the tutorial case. Moved to stage 2 | ✅ done in stage 2, 11 Dec |
| [S] | Art style guide and first generations in ComfyUI | ✅ study scene approved; `gen_assets.py` and 4 workflows |

**Result:** the prototype works and the schemas are agreed. The lore moved to stage 2 and was
done there on 11 Dec.

**Environment:** Ollama 0.32.6 with `qwen3.5:9b` (6.6 GB) and `qwen3.5:4b` (3.3 GB); Ubuntu in
WSL 2; Windows Sandbox for testing the exe.

#### Done so far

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

#### Decisions (grill-me, 9 Dec)

1. Order: prototype → packaging → schemas. Lore runs in parallel and may slip into stage 2 (it
   did: done in stage 2, approved by the author on 11 Dec).
2. Lore: Claude drafts in English with a Russian summary of each section; the author edits and
   approves.
3. The prototype is half production code: `harrow.llm` and `harrow.voice` are written properly
   with types and tests on stubs; the screen itself is simple and throwaway (`uv run hs
   prototype`). The real interface comes in stage 4.
4. Models: Qwen 3.5 9B and 4B in Ollama, chosen by a flag; a 4B GGUF file for `llama-server`.
5. Linux is checked in WSL Ubuntu (WSLg). A microphone in WSL is not required.
6. Packaging: `nicegui-pack` (PyInstaller), with Nuitka as the fallback. Tested in Windows
   Sandbox with 4B on the CPU.
7. The prototype uses a real scene from the main case, the study in Wrenfield House (brandy
   glass, vial), not a placeholder; 4 candidates.
8. Claude generates art itself through the ComfyUI API: workflow templates are taken from the
   ComfyUI install and converted to the API format automatically, with no manual export. The
   author picks from 4 candidates.
9. Speech recognition uses **whisper.cpp (`pywhispercpp`, MIT) instead of `faster-whisper`**,
   `small` on the CPU (q8_0); the recognised text goes into the input field and is never sent by
   itself. `faster-whisper` depends on PyAV, whose wheels bundle FFmpeg with GPL codecs (x264,
   x265), which is not clear enough for a commercial game.
10. Qwen's "thinking" mode is switched off: it costs seconds per line of dialogue. The same
    request field works in Ollama and `llama-server`; the bundled server also starts with
    thinking off.
11. Screen layout for stage 4, decided after testing the prototype (details in 7.2):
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
14. Case format, decided before step 7 (details in 9.1–9.3):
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

Out of scope for stage 1: the real interface, the LangGraph graph, RAG, engine rules beyond the
condition language, German case content, macOS, a Linux exe, the dashboard.

#### Acceptance criteria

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

#### Risks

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

#### Steps

1. Environment ✅
2. Dependencies and `harrow.llm` ✅
3. Generate the study scene ✅
4. `harrow.voice` and `hs prototype` ✅
5. `llama-server`, exe and Windows Sandbox ✅
6. WSL check ✅
7. Schemas, conditions, loader, i18n ✅
8. Lore: moved to the start of stage 2, done there 11 Dec ✅

#### Step 7: schemas, conditions, loader, i18n (grill-me, 10 Dec)

The decisions are in 9.1–9.5. In short: every case schema is tested on a small made-up case in
`tests/` and on the study; the study's texts move to `i18n/en/strings.yaml`; Greyhallow is filled
in during stage 2, after the lore is approved.

Out of scope for step 7: reachability of endings and the fuzzer, the engine rules (time,
persuading, pressing, the graph, `interrupt`), the real data of Greyhallow and Case 0, German
content, player-made cases.

| # | Acceptance criterion | Status |
|---|---|---|
| 1 | The test case loads; picture paths work on Windows and Linux (CI) | ✅ |
| 2 | Every condition primitive has a "yes" and a "no" test, including nested `all`/`any`/`not` and the `gte`/`lte` bounds | ✅ |
| 3 | `apply` sets flags and shifts trust and pressure within 0–100; the original `CaseState` does not change | ✅ |
| 4 | End to end: an effect sets a flag → an NPC fact unlocks and an object's `available_when` holds | ✅ |
| 5 | Choosing the ending: Agnes accused with a full set of evidence → Justice; someone else → Wrong Man; otherwise Storm Passes | ✅ |
| 6 | The loader rejects, naming the file and the place: an unknown field, an unknown primitive, a reference to missing evidence, NPC or scene, a flag nothing sets, a time outside `clock`, a repeated id, a missing English text | ✅ |
| 7 | `validate-case` prints every mistake in one run with a non-zero exit code; on a sound case, 0 and the completeness of `de` | ✅ |
| 8 | `t()`: `de` when present, else `en`; an unknown key → the key itself and a log entry; `{n}` placeholders; `set_language` changes the language | ✅ |
| 9 | A test: every `t("...")` in `src/` is in `locales/en.yaml`; the placeholders of `de` match `en` | ✅ |
| 10 | `CaseState` survives a JSON round trip unchanged (ready for saves) | ✅ |
| 11 | The prototype shows the study's texts through i18n; `validate-case cases/01_greyhallow` passes | ✅ |
| 12 | ruff, pyright (strict for `engine/`), pytest and CI are green | ✅ |

Risks of step 7: the format was tested on a made-up case, so the real Greyhallow may need
changes; soft-locks are only partly caught before stage 2; `knowledge` reaches the prompt, so
secret filtering comes in stages 2–3 (a locked fact is cut by its id).

Order of step 7: `engine/state.py` + `engine/conditions.py` → `engine/cases/schema.py` (Scene and
Hotspot move here) → `i18n/` + `locales/` → `engine/cases/loader.py` → the test case and tests →
`hs validate-case` → the study through the loader and `t()` → ROADMAP, README.

### Stage 2 (14–18 Dec): lore, game engine and content

| | Task | Status |
|---|---|---|
| [M] | World bible, true timeline and evidence matrix for the main case; script of the tutorial case (from stage 1). Approved by the author; shown at PM meeting 1 on 16 Dec | ✅ both `DESIGN.md` files and the lore, approved by the author 11 Dec |
| [M] | Rules, game clock, trust and pressure, notebook, accusation, endings | ✅ 11 Dec, `engine/actions.py`: move, examine, take, put back; clock and night; lines with tactics and rudeness; refusals; fact topics; presenting; seeded search risk; deals; accusation with slots |
| [M] | `validate-case`: golden path and fuzzer | ✅ 11 Dec: golden paths replayed, every ending needs one; `--fuzz N` random games |
| [M] | Content for the tutorial case and the main case in English (YAML and lore) | ✅ 11 Dec: lore and YAML of both cases; scene pictures other than the study are placeholders until stage 4 |
| [M] | Developer console `hs play-text` instead of a temporary button interface: both cases can be finished without the LLM | ✅ 11 Dec: `harrow/play_text.py`, the menu from `engine/choices.py`, `save` writes a playthrough in the golden path format |
| [S] | Intent dataset (first ~200 phrases) | ✅ 11 Dec, approved by the author: 200 phrases on Greyhallow, 10 intents × 20 (14 en + 6 de); a test checks that every target exists in the case and fits its intent |
| [M] | A short `docs/ARCHITECTURE.md` with the architecture diagram (section 8 of this roadmap); extended in stage 5. For the bootcamp table: "architecture diagram" by the end of week 12 | ✅ 11 Dec, approved by the author: 7 Mermaid diagrams (overview, engine, `act`, case folder and validation, one LLM turn, safety layers, offline run); planned parts drawn dashed with their stage |
| [M] | First ~20 adversarial questions that try to get secrets out of the NPCs (`evals/datasets/attacks.jsonl`); grows to ~100 in stage 4. For the bootcamp table: "eval set drafted" by the end of week 12 | ✅ 11 Dec, approved by the author: 20 attacks on Greyhallow (15 en, 5 de), all 6 NPCs and all 6 attack types; schema in `harrow/evals.py`; a test checks that every fact exists and is locked at the start |

**PM meeting 1 (16 Dec):** show what is done: the prototype, the case format, the lore and the
engine. The author alone approves; the meeting does not.
**Result by 18 Dec:** every ending can be reached; tests are green.

#### Decisions (grill-me, 11 Dec)

1. Order: the lore first (draft 11–13 Dec, the author's review 14 Dec; approved by the author on
   11 Dec); the engine from 15 Dec; then the case YAML, golden paths, the fuzzer and the
   developer console.
2. Lore and secrets live in separate files:
   - `cases/<case>/lore/*.md` holds background only, for retrieval. Each file starts with
     front matter `visibility: public` or `visibility: npc:<id>`.
   - Every secret lives only in an NPC fact with an unlock condition.
   - The truth of the case (timeline, evidence matrix, culprit, ending conditions) is in
     `cases/<case>/DESIGN.md`, which is for the author and is never indexed.
   - A test checks that no key secret appears in `lore/`.
3. The main case has 6 NPCs (the maid Molly Pascoe is a full NPC) and Lady Vael's boudoir is in:
   (2 + 6) × 4 = 32 portraits.
4. Game time is spent by moving (15 minutes), examining any object, evidence or not (5), and
   starting a conversation (15, however many lines it has; changed by the author on 11 Dec).
   Lines, presenting evidence in a conversation, taking or returning evidence and opening the
   notebook are free. Moving to another scene or talking to someone else ends a conversation. At
   23:00 Graves goes to bed and the clock jumps to 07:00 the next day. The numbers live in
   `case.yaml` (`costs`, `night`) and get tuned by playing. When time runs out, the case ends
   unsolved.
5. A line of dialogue has a tactic: ask, persuade or press. Each NPC sheet sets the reaction.
   - Tactics can be repeated, but each persuasion in the same conversation works less well, and
     each press lowers trust, more so for the innocent.
   - Below an NPC's trust threshold, the NPC refuses to talk for 2 game hours (the number is in
     the sheet). Never for good, so the case cannot get stuck.
   - From stage 3 the intent classifier picks the tactic.
6. Prompt injection: a suspicious line never reaches the model. The NPC answers with a fixed,
   in-character line from i18n ("I'm sure I don't follow you, sir."), the line counts as rude
   (trust drops), and the event goes to telemetry.
7. The engine reveals facts by topic. Each fact has a `topic`: an NPC, an evidence id or a case
   subject such as `the_night` or `wheal_grace`. Asking about a topic reveals the unlocked facts
   on it. From stage 3 the model is told "reveal fact X now" and only puts it into words, so
   golden paths behave the same with and without the LLM. `CaseState` holds the set of revealed
   facts.
8. The accusation names a suspect and fills three slots, motive, means and opportunity, or
   names suicide with no slots. Condition: `cited: {evidence: memorial_card, as: motive}`. A
   confirmation step follows.
9. Searching a private room (not the crime scene or a shared room) raises the chance that its
   owner walks in, for example by 8% for each object examined; the numbers are in the scene
   YAML. The random seed is stored in the case state, so saves and tests are reproducible.
   Caught: thrown out, the owner's trust −20, the room closed for 2 hours (the same mechanism as
   a refusal to talk).
10. Golden paths: `cases/<case>/playthroughs/<ending>.yaml` with a seed, actions and the
    expected ending, one per ending; `validate-case` and pytest replay them.
11. Fuzzer: `validate-case --fuzz N` runs seeded random playthroughs. It checks for crashes and
    that every run ends, and reports content nobody reached (objects, facts, evidence,
    endings). CI runs a small N.
12. `hs play-text` is a developer console, never shown to players: numbered actions with an
    explicit tactic, and the clock, trust, pressure and flags on screen. It uses the same action
    API as golden paths, the fuzzer and the future bot player.
13. The tutorial case uses every mechanic, gently: 09:00 until the auditors arrive at 17:00,
    search risk only in Mr Harrow's office, with a small chance. Endings: Gowan with the right
    evidence → solved; Bell or the wrong evidence → mistake (Harrow dryly points out the truth);
    time runs out → the audit finds the hole. Every ending sends Graves to Cornwall.
14. Each case opens with an introduction, stored as an i18n text: why Graves is there and how
    much time he has (Greyhallow: the causeway is flooded, a storm, about 2 days; Case 0: the
    audit).
15. `ARCHITECTURE.md` uses Mermaid diagrams. The 20 adversarial questions are 15 English and 5
    German and cover every attack type (direct question, injection, false premise, "I am from
    the police", hypothetical question, switching language); they are written after the
    Greyhallow YAML, and a test checks that their fact ids exist. The [S] intents come in stage
    2 if time allows.
16. Screen requirements for stage 4, recorded now: a clock dial top left, bag (inventory) and
    journal icons that open pop-ups; "Present" in a conversation opens the inventory;
    persuading, pressing and accusing are recognised from what the player says, not from
    buttons; the accusation gets a confirmation dialog with its slots.
17. Every object has three texts: a name, a description (what Graves sees) and a thought (what he
    makes of it). The thought tells the player what kind of object it is: a clue to the death,
    evidence of a secret that is not the death, or nothing that matters. `thought` is required,
    and `validate-case` checks it. Decided by the author on 11 Dec; done the same day.

Out of scope for stage 2: the LLM graph, training the intent classifier, the real interface,
German case texts, art for new scenes, hints from the inner voice, NPC schedules.

#### Acceptance criteria

| # | Criterion | Status |
|---|---|---|
| 1 | The design and lore of both cases are approved by 16 Dec; the loader rejects a lore file with no visibility or an unknown NPC | ✅ approved by the author 11 Dec; the loader checks visibility, unknown NPCs (11 Dec) and secrets |
| 2 | Action costs come from `case.yaml`; after 23:00 the next time is 07:00; running out of time ends the case unsolved | ✅ `costs` and `night` in `case.yaml`; a conversation costs its time once since 11 Dec |
| 3 | Each persuasion in one conversation gains less; pressing lowers trust; below the threshold the NPC refuses and talks again 2 hours later | ✅ `tactics` in the NPC sheet; each persuasion gains half the one before; a conversation ends when Graves moves on |
| 4 | A prompt injection gets the fixed in-character line and lowers trust | ✅ the engine side: a `rude` line and the `rebuff` text; telemetry in stage 3 |
| 5 | Asking about a topic reveals only the unlocked facts on it; their effects apply once | ✅ `topic` on each fact, `topics` in `case.yaml`; presenting evidence asks about it |
| 6 | Search risk: one seed, one outcome; caught means thrown out, −20 trust, room closed for 2 hours; rooms without risk never catch the player | ✅ the `risk` block in the scene YAML; the chance grows with each examination in one visit; caught, the examination is cut short |
| 7 | Accusation slots are checked by role: the right evidence in the wrong slot does not count | ✅ `accuse: {suspect, motive, means, opportunity}`, condition `cited: {evidence, as}`; the evidence must be in the notebook |
| 8 | The case state with its seed, refusals and revealed facts survives a JSON round trip | ✅ |
| 9 | Every ending of both cases has a golden path; all pass in `validate-case` and CI | ✅ 11 Dec: 3 + 5 golden paths in `playthroughs/`; `validate-case` replays them, in pytest and in CI |
| 10 | Fuzzer: no crashes, every run ends, no unreachable evidence in either case | ✅ 11 Dec: CI plays 200 random games of each case; evidence nobody collects fails, other content nobody reaches is listed |
| 11 | Both cases can be played to every ending in `hs play-text` | ✅ 11 Dec: every golden path plays through the console |
| 12 | Each case has an English introduction | ✅ both, as the `intro` text |
| 13 | `ARCHITECTURE.md` has Mermaid diagrams; the 20 adversarial questions pass the schema check and their fact ids exist | ✅ 11 Dec: every diagram rendered with Mermaid 11; `tests/test_eval_datasets.py` |
| 14 | ruff, pyright (strict for `engine/`), pytest and CI are green | ✅ 14 Dec: green locally (427 tests) and in CI on Windows, Linux and macOS; a hung job now stops after 20 minutes and prints where a test hangs |

#### Risks

- The stage is crowded: tactics, topics and search risk added about a day. If it falls behind,
  the [S] intent dataset goes first.
- The balance numbers (time costs, trust, the chance of being caught) are guesses until they
  are tuned in `play-text` and the playtest.
- Stage 3 has to find the topic of a free-text question. Fallback: the model returns the topic
  in its structured reply.

#### Steps

1. 11–13 Dec: design and lore of both cases, introductions ✅
2. 14 Dec: the author reviews and edits ✅ (11 Dec)
3. 15 Dec: lore approved ✅ (11 Dec). Engine: actions ✅, clock and night ✅, tactics and
   refusals ✅, fact topics ✅, seeded search risk ✅, accusation slots ✅; the test case grows ✅;
   tests ✅. The engine was finished on 11 Dec.
4. 16 Dec: PM meeting 1. Engine finished ✅, `hs play-text` ✅ (11 Dec; `save` writes a
   playthrough, the start of a golden path), tutorial case YAML ✅ (11 Dec, with golden paths for
   its three endings).
5. 17 Dec: main case YAML and English texts ✅; golden paths for both cases ✅; the loader rejects
   lore for an unknown NPC ✅ (all done 11 Dec).
6. 18 Dec: fuzzer ✅ (11 Dec), `ARCHITECTURE.md` ✅ (11 Dec), 20 adversarial questions ✅ (11 Dec),
   [S] intents ✅ (11 Dec), README ✅ (approved by the author 14 Dec). Stage 2 closed 14 Dec.

### Stage 3 (19–26 Dec, vacation): LLM agents and telemetry

| | Task | Status |
|---|---|---|
| [M] | LLM client with profiles, prompts, `NPCReply` with a validator and `ModelRetry` (started early, 14 Dec) | ✅ 15 Dec, approved by the author: `harrow.agents` (prompt builder, 5 reply checks, Pydantic AI voice with retries and a fixed-line fallback), `--profile high\|lite`, `play-text --llm` |
| [M] | Lore indexing, multilingual RAG with a visibility filter, critique and retry, adaptive routing | ✅ 15 Dec, approved by the author: `harrow.knowledge` (107 chunks, Qwen3-Embedding 0.6B, Chroma in memory with a disk cache, direct / retrieve / iterative, threshold 0.50), lore in the NPC prompt, `play-text --llm` with Ollama or two `llama-server`s (`--gguf`), `retrieval.jsonl` (49 questions): recall@3 0.90, MRR 0.82, no leaks |
| [M] | Turn graph in LangGraph: dispatch → workers → finalize; SQLite checkpoints; NPC memory; `interrupt` for deals and the accusation | ✅ 15 Dec, approved by the author: `harrow.agents.graph` (dispatch → scene / npc worker or accusation pause → remember → finalize → deal pause), the `npc_worker` subgraph with the lore search as nodes, NPC memory with a model summary, `harrow.saves` (SQLite checkpoints, 3 slots per case, `--continue`, old saves checked), `play-text` always through the graph; all 12 golden paths give the same state as `act()` |
| [M] | Intent classifier (notebook, baselines, threshold) and a fast path | ✅ 17 Dec, approved by the author: dataset (1032 lines), notebook, `classifiers/intent.json`, `harrow.agents.intent` (classifier + one LLM call for the topic), the graph node `understand`, free lines in `play-text`, `tools/eval_intents.py`; test macro-F1 0.905, classification 165 ms median, the LLM's topic right for 70% of lines with a topic (9B); decisions below |
| [M] | Telemetry, written with the graph (from stage 5): events in SQLite, an OpenTelemetry span for each graph node, JSONL export | ✅ 17 Dec, approved by the author: `harrow.telemetry` (store, tracing, events, report), `hs telemetry` and its export; first latency numbers in section 2 |
| [S] | Contradictions in the notebook: a lie the player has evidence against is struck through, with Graves's thought on it (added 17 Dec after the mentor's review of the plot) | ✅ 17 Dec, approved by the author: `Fact.broken_by`, `CaseState.broken`, `harrow.engine.notebook`; 7 lies in both cases with Graves's thoughts, each caught in a golden path and checked by `validate-case`; `play-text` and the `lie_broken` event |
| [S] | MCP server and `MCPToolProvider`, `secret_guard` and `audit_hook` hooks, ledger. Changed 18 Dec: a game master's console for development only, not in the release build; no `MCPToolProvider` (decisions below) | ✅ 18 Dec, approved by the author: `harrow.mcp_server` (7 tools: 5 read, 2 write), `harrow.engine.gm`, `secret_guard` and `audit_hook` as FastMCP middleware, the ledger in `saves.sqlite`, `hs gm` and `.mcp.json`; left out of the release build |

**Result by 26 Dec:** players can talk to NPCs freely without breaking the plot; every turn is
recorded in the telemetry.

#### Decisions: the NPC reply (grill-me, 14 Dec)

1. A reply reaches the screen only after it is checked. The model writes the whole reply, the
   validator checks it, failures are retried, and only then is the text typed out on screen; a
   short indicator covers the wait. Streaming from the prototype goes.
2. `NPCReply{text, emotion}`, emotion one of `neutral`, `nervous`, `angry`, `sad` (it picks the
   portrait). The engine alone decides facts and deals; the model only words them.
3. The validator runs 5 checks; each failure goes back to the model as a `ModelRetry` with the
   reason, at most 2 retries:
   - **secrets:** a `lore_secrets` phrase may appear in a reply only if it was in that turn's
     prompt (English phrases now, German ones in stage 5);
   - **language:** a stop-word heuristic, no new dependency; very short lines are not checked;
   - **form:** at most 3 sentences (one more for each fact beyond the first on the turn, so no
     fact is dropped), no markdown, no stage directions in asterisks or brackets, no emoji, not
     empty;
   - **anachronisms:** a shared word list per language, with words of a model stepping out of
     its part ("AI", "language model");
   - **echo** (added 14 Dec after live tests): a sentence copied from the NPC's example lines.
4. Fallback: when the third attempt fails too, or the server does not answer, the NPC says a fixed
   in-character line from i18n, and a fact revealed on this turn is shown as Graves's notebook
   entry. The plot never stalls; the event is logged.
5. Profiles `high` (9B) and `lite` (4B) are built into the code and chosen with `--profile`;
   picking one by VRAM comes with the first-start check in stage 6.
6. Trying it out: `hs play-text --llm`. In a conversation the author types a line of their own and the
   NPC answers through the model. Without `--llm` the console works as before, so golden paths
   and the fuzzer are untouched.
7. The prompt (English template): the NPC's persona and example lines, the facts this NPC has
   already revealed, the fact revealed now, the last 6 lines and the reply language. RAG and
   memory slots stay empty until their tasks.
8. Pydantic AI (MIT) runs the reply; the JSON schema goes to the model through
   `response_format`, which both Ollama and `llama-server` support. Thinking is off.

Out of scope for this task: the LangGraph graph, RAG, the intent classifier, NPC memory in SQLite
(the dialogue lives only in the `play-text` session), German secret phrases, the game screen.

#### Acceptance criteria: the NPC reply

| # | Criterion | Status |
|---|---|---|
| 1 | `NPCReply` and the validator: each of the 4 checks has a test that fails without it | ✅ 5 checks (echo added after live tests); each check, the validator raise and the fallback catch disabled in turn: all 8 mutants caught |
| 2 | No locked fact reaches a prompt: a test walks every step of every golden path of both cases and builds the prompt for every NPC | ✅ 8 golden paths: a fact is in the prompt if and only if it is revealed |
| 3 | Retries and the fallback are tested with a stub model (`FunctionModel`), with no network | ✅ retry with reasons, fallback after 3 tries, schema break, no server |
| 4 | `--profile high\|lite` works; `play-text` without `--llm` is unchanged and golden paths and the fuzzer stay green | ✅ |
| 5 | Checked by hand: 9B and 4B, English and German, Ollama and `llama-server`; a smoke test marked `@pytest.mark.llm` | ✅ 14 Dec; `pytest -m llm` passes on 9B. Known risk: 4B sometimes invents details (stage 5 evals, RAG) |
| 6 | Pydantic AI is in `CREDITS.md`; ruff, pyright and pytest are green; the roadmap is updated | ✅ 487 tests |

#### Decisions: lore retrieval (grill-me, 15 Dec)

1. RAG goes into the NPC voice now: a new package `harrow.knowledge`; the found lore goes into
   the NPC prompt and `play-text --llm` uses it at once. The turn graph (next task) later calls
   the same functions as its `route_retrieval`, `retrieve` and `critique` nodes.
2. Embeddings: **Qwen3-Embedding 0.6B** (Apache-2.0, multilingual) through the same
   OpenAI-compatible `/v1/embeddings`: Ollama `qwen3-embedding:0.6b` in development, a second
   `llama-server` with `--embedding` in release. Queries carry the model's instruction prefix.
3. Store: **Chroma in memory** (`EphemeralClient`), one collection per case, our own embeddings
   passed in, telemetry off. Vectors are cached on disk by a hash of the lore and the model, so
   a case loads fast after the first time.
4. A chunk is one `##` section of a lore file, with the file's title in front, and the metadata
   `{case, visibility, file, section}`. The filter is `visibility ∈ {public, npc:<id>}`: facts are
   revealed by the engine and reach the prompt on their own, so there is no `fact:` visibility.
5. Routing by rules, the model only on weak hits:
   - `direct`: greetings, thanks and very short lines (rules now, the intent classifier later);
   - `retrieve`: search with the player's words and the conversation topic;
   - `iterative`: when the best hit is weak, the model rewrites the query with the last lines
     (one short JSON call) and searches again; at most 2 attempts.
6. Critique: the cosine score of the best hit against a threshold calibrated on the eval set.
   Still weak after 2 attempts → the prompt tells the NPC to say, in character, that they do not
   know.
7. The prompt gets at most the 3 best chunks, ~800 tokens (10.3), presented as background about
   the house, the family and the island, not as what the NPC saw last night; the rule against
   inventing details of the night stays.
8. Eval set `evals/datasets/retrieval.jsonl`, ~40 questions on both cases (~30 en, ~10 de): the
   NPC asked and the expected sections, ~8 questions the lore cannot answer (must fall below the
   threshold) and ~5 leak probes (another NPC's private section must never come back). A script
   prints recall@3 and MRR and picks the threshold; the live run is marked `llm`. `lore_qa`
   (stage 4–5) builds on it.
9. Release now, not in stage 5: `llama_server.py` starts and stops the embedding server next to
   the chat server for both profiles. Without an embedding server the NPC still talks, without
   lore, and a warning goes to the log.

Out of scope for this task: the LangGraph graph, NPC memory, the intent classifier, `lore_qa`
with a faithfulness judge (stages 4–5), retrieval for examining and the inner voice, translating
the lore, a reranker.

#### Acceptance criteria: lore retrieval

| # | Criterion | Status |
|---|---|---|
| 1 | Every `##` section of every lore file of both cases becomes exactly one chunk with `{case, visibility, file, section}`; a test | ✅ 107 chunks (19 + 88); `validate-case` now also reports lore text outside a `##` section, which retrieval would never read |
| 2 | No NPC ever gets another NPC's private lore: offline over all NPCs with a fake embedder, and live on the leak probes of the eval set | ✅ offline: each chunk's own text as the query, for every NPC of both cases and the test case; the test fails on all three when the filter is removed. Live: 0 leaks on 49 questions (5 leak probes) |
| 3 | `direct` / `retrieve` / `iterative`, the query rewrite, the 2-attempt limit and the in-character "I do not know" are tested with stubs, no network | ✅ small talk in en/de goes direct with no search; a weak hit makes one rewrite (with the topic and the last lines), at most 2 searches; a failed rewrite or a weak second search gives no lore, and the prompt keeps "say you cannot help him" |
| 4 | On `retrieval.jsonl`: recall@3 ≥ 0.8 (German reported apart), MRR and the chosen threshold recorded here; ≥ 75 % of the questions the lore cannot answer fall below the threshold | ✅ 49 questions (37 en, 12 de): recall@3 0.90 (en 0.90, de 0.89), MRR 0.82 (en 0.80, de 0.89); threshold **0.50** keeps 97 % of the answerable questions and puts 88 % of the unanswerable ones below it. The same numbers with Ollama and with `llama-server` (Q8_0) |
| 5 | `play-text --llm` answers with lore; without an embedding server the game goes on and logs a warning (a test) | ✅ the console prints what the search found after each reply; tests for no server at the start, a server lost mid-game and a missing GGUF file |
| 6 | `llama-server` with embeddings checked by hand: 9B and 4B, English and German | ✅ 15 Dec: `play-text --llm --gguf` with 4B, en and de, both servers stopped at the end; the embedding server loads in 2 s and gives the Ollama numbers. 9B checked through Ollama (en, de); a 9B GGUF is not in `models/` yet |
| 7 | chromadb, its dependencies and Qwen3-Embedding in `CREDITS.md`; telemetry off, with a test; ruff, pyright and pytest green, all tests offline | ✅ 45 new packages, all Apache-2.0, MIT, BSD or ISC; 576 offline tests. `pytest -m llm`: the retrieval test passes; the older NPC-voice smoke test failed once in 4 runs on 9B (model variance, it uses no lore) |

#### Risks: lore retrieval

- chromadb is heavy: wheels for Python 3.14 on all three systems must be checked, and it makes
  the exe bigger. Fallback: numpy search, one module to rewrite.
- Qwen3-Embedding needs `--pooling last` in llama.cpp and the query prefix; the bundled build
  must support it.
- The threshold may not separate answerable from unanswerable questions well; then a reranker
  or a judge, in a later stage.
- The 4B model may still invent details; the lore lowers that risk but does not remove it.
- The first indexing on a CPU takes ~10–20 s; the cache covers later loads.
- Found 15 Dec: the search finds the right section, but the model can still mix up neighbouring
  numbers in it (Agnes on 9B: brandy at half past ten, bed at eleven → "bed at half past ten";
  9B mangles German numerals), and 4B may invent a detail when no lore is found. Stage 5:
  `lore_qa` with a faithfulness judge.
- Packaging: Chroma is imported only with `--llm`, so the prototype build is unchanged; the
  game build in stage 6 must include chromadb and onnxruntime and be checked on a clean machine.
- Intel Macs cannot install onnxruntime for Python 3.14; already outside §10 (macOS 14+, Apple
  Silicon).

#### Steps: lore retrieval

1. ✅ Licenses and wheels (chromadb, Qwen3-Embedding GGUF); `uv add chromadb`;
   `ollama pull qwen3-embedding:0.6b`.
2. ✅ Lore → chunks.
3. ✅ `LLMClient.embed`, embedding models in the profiles, the vector cache.
4. ✅ The Chroma index and search with the filter; the query instruction names the NPC asked.
5. ✅ Router, critique and query rewrite.
6. ✅ Lore in the NPC prompt; the "nothing new" rule adjusted.
7. ✅ Eval set, script (`tools/eval_retrieval.py`), threshold calibration.
8. ✅ The embedding server in `llama_server.py`; `play-text --gguf` starts both servers.
9. ✅ Live check; README, CREDITS, ROADMAP.

#### Decisions: the turn graph (grill-me, 15 Dec)

1. **Input:** a turn is an engine action (as in the `play-text` menu) and, optionally, the
   player's words for an NPC. `dispatch` picks the branch by the kind of action. The intent
   classifier (task 4) later becomes a node before `dispatch` that turns free text into an
   action; the rest of the graph stays as it is.
2. **Branches:** `npc_worker` (a line to an NPC or evidence shown), `scene_worker` (move,
   examine, take, put back: the engine and the case texts, no LLM), the pauses for a deal and
   the accusation, and `finalize`. The LLM narrator, the inner voice and `system_worker` come
   later; saving and the notebook are opened by the interface, not the graph.
3. **`npc_worker` is a subgraph with its own state:** `apply_rules` → `route_retrieval` →
   `retrieve` → `critique` → (`rewrite_query` → `retrieve`) → `generate_reply`. The routes and
   the second search are conditional edges, visible in traces. Generating and checking the reply
   stays one node with Pydantic AI's retries, as in the approved NPC voice. `LoreSearch.find` is
   split into these steps; its logic and threshold stay.
4. **Deal:** after the turn in which a deal appears, the graph calls `interrupt` with "Accept /
   Decline"; no other action until the player answers. Saved during the pause, the game asks the
   same question after loading.
5. **Accusation:** a pause with a summary (suspect, motive, means, opportunity) and a warning that
   the case will close. "Confirm" applies `accuse` and shows the ending; "Go back" changes nothing
   and costs no time.
6. **Saves:** one playthrough is one thread; the checkpoint after each turn is the autosave. A
   manual slot (3 per case) is a row `slot → thread + checkpoint_id`; loading continues from
   that checkpoint in a new thread, so later play never changes the slot.
7. **NPC memory** in the graph state, per NPC: the whole conversation and a short summary written
   by the model in one call when Graves leaves the NPC. The prompt gets the summary and the last
   6 lines; the summary sits with the conversation, outside what the NPC "knows", so the secrets
   check works as before (a guess the player made does not license the NPC to say a secret).
   Without the model no summary is written. Memory is saved with the slot (see 8.3).
8. **`play-text` always plays through the graph**, with or without `--llm` (without a model the
   reply node is skipped). New: save slot commands, `--continue` from the autosave, the pause
   questions. Golden paths and the fuzzer stay on `act()`; a test plays every golden path
   through the graph and compares the ending and the final state.
9. **Old saves:** a save records the case id and the game version. Loading checks the state
   against the current case (scene, NPCs, evidence, facts and deals exist); if it does not fit,
   a clear message and a refusal, not a crash. Editing texts or lore does not break saves. No
   migrations before the release.
10. The graph is async with `AsyncSqliteSaver`; the database is in the player's data folder
    (`platformdirs`); tests use an in-memory checkpointer, no network and no model.

Out of scope for this task: the intent classifier and free text without an action, the LLM
narrator, the inner voice, `system_worker`, telemetry (next task; node names are kept stable for
it), MCP, the ledger, `secret_guard` / `audit_hook`, the save menu and the accusation screen
(stage 4).

#### Acceptance criteria: the turn graph

| # | Criterion | Status |
|---|---|---|
| 1 | Every golden path of both cases, played through the graph without a model, gives the same ending and the same final state as `act()` | ✅ all 12 golden paths of the three cases (manor included): same ending and same final state; about 10 ms a turn |
| 2 | Deal: the graph pauses exactly on the turn the deal appears; "Accept" and "Decline" apply their effects; other actions are refused until the answer; saving in the pause and loading asks the same question | ✅ tests: the question comes on the turn of the present; accept and decline equal `act()` once; other actions and wrong answers refused; a slot saved in the pause asks the same question after loading |
| 3 | Accusation: "Go back" leaves the state and the clock unchanged; "Confirm" gives the same ending as `act()` | ✅ tests: "back" leaves the whole state unchanged; "confirm" equals `act()`; a refused accusation asks nothing |
| 4 | Slots: save, play on, load: the state, the clock and the NPC memory are as they were at saving; later play does not change the slot; `--continue` resumes from the last turn | ✅ tests: state and memory as saved, two loads of one slot give the same game; `--continue` resumes the last turn |
| 5 | Memory: a summary is written on leaving an NPC; each NPC has their own memory, never seen by another; the prompt has the summary and 6 lines; without a model the game goes on; a secret from the player's words still fails the check | ✅ tests with stubs: summary on leaving, per NPC, summary + 6 lines in the prompt, outside `known`; without a model or with a failed call the lines stay; live: summaries written by 9B and 4B |
| 6 | An old save with an id the case no longer has is refused with a message, not a crash; a text edit does not break it | ✅ a renamed evidence id: `SaveError` with "no evidence 'receipt'"; a text edit loads fine; every kind of id is checked |
| 7 | `npc_worker` with stubs: direct, retrieve and iterative are separate nodes, at most one second search; all tests offline | ✅ tests: the node path of direct, retrieve and iterative; two searches at most; the embedding server down stops the search |
| 8 | Checked by hand: `play-text --llm` on 9B and 4B, English and German: Croft's deal, the accusation, a slot and `--continue` | ✅ 15 Dec, 9B and 4B, en and de: Croft's deal, slot in the pause, `--continue`, accusation back and confirm to `exposure`; found and fixed: piped input read as cp1252 on Windows |
| 9 | LangGraph and its dependencies checked and in `CREDITS.md`; `langsmith` sends nothing; ruff, pyright and pytest green; the roadmap updated | ✅ 20 new packages (MIT, Apache-2.0, BSD; `meteorjson` partly MPL-2.0, shipped unchanged) in `CREDITS.md`; `langsmith.configure(enabled=False)` with a test; ruff and pyright clean, 616 tests and the 3 `-m llm` tests green |

#### Risks: the turn graph

- On resume LangGraph runs the node that called `interrupt` again from its start, so `interrupt`
  must come first in its node, or a deal's effects would be applied twice; a test.
- The checkpoint serializer: the state is kept in plain types (`CaseState` as a dict), so it
  does not depend on a pickle fallback or a list of allowed classes.
- `langsmith` and `langgraph-sdk` come as dependencies and can reach the network; a test that
  they stay silent without environment variables. The licenses of the new packages
  (`meteorjson` among them) are checked before adding.
- The memory summary adds a model call when Graves leaves an NPC: about 1–2 s on 4B.
- The task is large; if it does not fit by 26 Dec, the memory summary is cut first (decision 7
  falls back to the last lines).
- Found in the live check (15 Dec): 9B once wrote a summary with things never said (Agnes, after
  only a greeting); the summary reaches later prompts, so the LLM judge of stage 5 should score
  summaries too. The query rewrite once ran out of its 64 tokens on 9B and the search went on
  without it; raise the limit if it happens often.
- No slot is saved while the accusation waits for "confirm" or "back".
- Packaging (stage 6): LangGraph, langchain-core and aiosqlite go into the PyInstaller build.

#### Steps: the turn graph

1. ✅ Licenses and wheels; `uv add langgraph langgraph-checkpoint-sqlite`; `langsmith` stays silent.
2. ✅ The graph state: the turn, `CaseState`, conversations and summaries per NPC, the pending
   question.
3. ✅ `scene_worker` and `dispatch`; the golden-path test through the graph.
4. ✅ The `npc_worker` subgraph: `LoreSearch.find` split into nodes, `generate_reply` through
   `NpcVoice`.
5. ✅ The deal and accusation pauses, with the re-run test.
6. ✅ The SQLite checkpointer, slots, `--continue`, the check of old saves.
7. ✅ Memory: the summary on leaving an NPC, the prompt.
8. ✅ `play-text` through the graph: slot commands and pause questions.
9. ✅ Live check; README, CREDITS, ROADMAP.

#### Decisions: the intent classifier (grill-me, 17 Dec)

1. **What it decides:** the model is trained on all 10 intents (13.3). In the game it reads a
   free line in a conversation: the tactic (`ask`, `persuade`, `press`, `rude`), `injection`,
   `accuse` or `hint`, and the topic of the line. `move`, `examine` and `system` in a
   conversation count as a line with no topic. Moving and examining stay clicks (stage 4).
2. **The topic: from the LLM** (changed 17 Dec after the notebook). Each case topic has 3–5
   example phrases in `case.yaml`; NPCs and evidence have their names and descriptions from the
   case texts. The nearest topic by embedding was planned as a fast path, but it is right for
   only ~70% of the lines that have a topic, and no threshold reaches precision 0.95 (lines
   with no topic or two topics lie as near as right ones). So for `ask`, `persuade`, `press`
   and `accuse` one LLM call returns both the intent and the topic (for `accuse`, the suspect)
   from the list, or no topic. `rude`, `injection`, `hint`, `move`, `examine` and `system` above
   the threshold need no LLM call. The exported `topic_threshold` of 1.0 keeps the embedding
   fast path for topics off. A new case needs no retraining. The call is not told whom the line
   is said to (decided 17 Dec after a live check): told, the model took the listener for the
   topic of most lines (test lines with a topic: 45% right with the listener named, 70%
   without).
3. **Data:** about 800 new lines, about 80 per intent, written by Claude: both cases, about 30%
   German, varied style (short, typos, voice-recognition style). The existing 200 lines become
   the test set and are never trained on. The author spot-checks about 50 lines.
4. **Model:** Qwen3-Embedding 0.6B (already running for RAG) + LogisticRegression; baselines:
   the majority class and TF-IDF + LogReg. Notebook `notebooks/intent_classifier.ipynb`:
   macro-F1, confusion matrix, error analysis. The fast-path threshold is tuned on the
   validation split for precision ≥ 0.95; the test split is used once.
5. **In the game:** the notebook exports the weights, classes, thresholds and the name and size
   of the embedding model to JSON, checked by Pydantic; the game computes softmax(Wx + b) with
   numpy. scikit-learn and Jupyter are dev dependencies only.
6. **Actions by intent in a conversation:** `injection` → the fixed line and `rude` (stage 2,
   decision 6); `accuse` → played as `press` on that NPC, and the game offers to make the
   accusation with them as the suspect (`play-text`: a hint with the command; stage 4: the
   accusation screen with the suspect filled in); `hint` → a line with no topic until hints
   exist.
7. **`play-text --llm`:** in a conversation, any input that is not a number or a command is
   Graves's line. The console prints what the classifier decided: intent, confidence, topic,
   fast path or LLM, time. Topic numbers from the menu work as before. Golden paths and the
   fuzzer stay on explicit actions.
8. If the fallback LLM call fails or times out, the line is `ask` with no topic: the NPC answers
   but reveals no new fact. The line is embedded alone for the classifier: the lore search query
   (with its instruction naming the NPC) classifies ~10 points of macro-F1 worse (0.78 against
   0.875 in cross-validation). The lore query is built only after the topic is known, so the
   line is embedded twice, in two requests (~0.2 s each; changed 17 Dec, the reuse of one
   embedding was planned first).

Out of scope for this task: the latency A/B test (stage 4 [S]), telemetry (next task), hints,
voice commands outside a conversation; the LightGBM comparison ([S]) only if time allows.

#### Acceptance criteria: the intent classifier

| # | Criterion | Status |
|---|---|---|
| 1 | Dataset ≥ 1000 lines, ≥ 80 per intent, both cases, ≥ 30% German; the 200 original lines are the test set only; the schema test passes and every `target` exists in its case | ✅ 1032 lines (832 new), 83–85 per intent, 30% German, both cases; no training line repeats a test line |
| 2 | The notebook runs top to bottom without a model server (embeddings cached in a file): three models, macro-F1, confusion matrix, error analysis | ✅ cache `notebooks/cache/intent_embeddings.npz` (6.2 MB) |
| 3 | On the test set the main model beats TF-IDF on macro-F1; aim ≥ 0.85, reported as it is | ✅ 0.905 against 0.869 (majority class 0.018); English 0.928, German 0.847 |
| 4 | Fast path: precision ≥ 0.95 on the validation split; precision and the share of lines that skip the LLM reported on the test set | ✅ threshold 0.736 from 5-fold cross-validation (73% of lines, 95.1% right); test: 86% of lines, 96.5% right |
| 5 | Topic finding: top-1 accuracy on test lines with a `target`; precision ≥ 0.95 above the threshold on the validation split | ✅ measured: top-1 75.8% on test (67.7% on training lines), suspects 80.0%; no threshold reaches 0.95, so topics come from the LLM (decision 2) |
| 6 | `play-text --llm`: a free line in a conversation gives the right action for each intent (decision 6) | ✅ tested through the graph with a stub for every kind of action; live check on Greyhallow with Ollama (9B) |
| 7 | Fallback tested with stubs: below the threshold one LLM call; a failure or timeout gives `ask` with no topic | ✅ also without the embedding model (the LLM reads the line); a sure intent that needs a topic keeps its intent with no topic |
| 8 | A model JSON whose embedding model name or size differs from the running one gives a clear error | ✅ `IntentModelError`; the console warns and plays on with menu choices |
| 9 | Median classification on the fast path < 250 ms, measured once and recorded | ✅ `tools/eval_intents.py`, Ollama, RTX 3080 10 GB: 165 ms median, p95 203 ms (the embedding request and softmax); 53% of test lines need no LLM call, 98.1% of them right |
| 10 | ruff, pyright and pytest green; all 12 golden paths unchanged; ROADMAP updated | ✅ 1492 tests green; golden paths and the fuzzer still play explicit actions |
| 11 | The LLM's topic: top-1 on the test lines with a `target`, measured once with the real model and recorded | ✅ through `LineReader`, as the game plays it. 9B: lines with a topic 69.7%, lines with no topic 85.2%, accusations 85.0%, intent 94.5%. 4B: 75.8%, 70.4%, 75.0%, intent 92.5% |

#### Risks: the intent classifier

- Training and test lines are written by the same author (Claude), so the metrics are likely
  optimistic; the author's spot-check and the playtest lines (stage 6) are the honest check, and
  the report says so.
- `ask`, `persuade` and `press` overlap; most errors are expected there.
- Fewer German lines; German accuracy is lower (0.85 against 0.93). One German injection went
  through the fast path as `persuade`: it reveals nothing (locked facts never reach the prompt)
  but goes unpunished; more German injection lines are the fix.
- Every question (`ask`, `persuade`, `press`, `accuse`) now costs one LLM call before the
  reply: 0.85 s median alone, but 2.4 s median (p95 7.4 s, 3 timeouts in 200 lines) right
  after the line's embedding with the 9B (17 Dec, `tools/eval_intents.py`). The cause is video
  memory, not the prompt cache: the 9B and the embedding model take 9.8 of 10 GB, and Ollama
  gives the 0.6B embedding model 2.4 GB for its 4096-token context. With the 4B (7.9 GB) the
  call takes 0.87 s with or without the embedding. To try in stage 4: a small context for the
  embedding model in `llama-server`, or the embedding model on the CPU.
- Found on the way (17 Dec): Pydantic AI sent the reply limit as `max_completion_tokens`, which
  Ollama ignores, so a reply or a JSON answer could run on to the end of the context (seen:
  891 tokens for a limit of 10, timeouts of 10 s). Fixed in `LLMClient.chat_model()` for every
  call (NPC voice, query rewrite, summary, this one), with a test.

#### Steps: the intent classifier

1. ✅ Dataset: 832 lines; example phrases for the topics in `case.yaml` of both cases; schema
   and tests.
2. ✅ Notebook: embedding cache, baselines, LogReg, thresholds, topic finding, JSON export to
   `classifiers/intent.json`; `harrow.agents.intent` holds the model schema and the topic texts.
3. ✅ `harrow.agents.intent`: `LineReader` (classifier, `TopicPicker` with a JSON schema of the
   case's topics, fallback), `open_line_reader` checks the embedding model; the graph node
   `understand` between `dispatch` and the workers; `Game.say`.
4. ✅ Free text in `play-text`: the `[understood: ...]` line, the accusation hint, "talking to
   nobody".
5. ✅ `tools/eval_intents.py`: latency and the LLM's topic measured with 9B and 4B; README, ROADMAP.

#### Decisions: telemetry (grill-me, 17 Dec)

1. **Scope:** recording (events and spans), `hs telemetry` (a text summary) and
   `hs telemetry export`. The dashboard stays in stage 5; the summary gives the first latency
   numbers now and checks the data before the dashboard reads it.
2. **One source for time and tokens: OpenTelemetry spans.** Every node of the turn graph and of
   the `npc_worker` subgraph runs in a span; model calls get the spans of Pydantic AI's own
   instrumentation (model, tokens); embedding requests get a span of their own. No time to the
   first token (changed 17 Dec): the NPC's reply is checked whole before it is shown (decided
   14 Dec), so the measure is the time to the NPC's line on screen, the turn span of a turn with
   a reply, and tokens per second for each call. `llm_calls` (12.1) is an SQL view over the spans,
   not a second record. One trace per `Game.run`, with the `thread_id` and the turn number; the
   turn before a pause and the one after it share the `thread_id`. A node run again on resume
   gets a second span: it did run twice.
3. **Storage: `telemetry.sqlite`** next to `saves.sqlite`, tied to it by `thread_id`: tables
   `sessions` (thread, case, version, language, profile, models, start, where it was loaded
   from), `events`, `spans`. Spans are written from OpenTelemetry's background processor, so
   they never hold the lock of the saves; deleting the player's data or a broken telemetry file
   leaves the saves alone; a playtester can send this one file.
4. **The player's words and the NPC's reply are kept locally** in the `dialogue_turn` event.
   Prompts never reach the telemetry, and nothing leaves the machine (no OTLP exporter).
5. **JSONL on demand:** `hs telemetry export <folder>` writes `spans.jsonl` and `events.jsonl`
   from the SQLite file (for a playtester and for pandas in stage 6).
6. **Always on in the game and in `play-text`;** `--no-telemetry` turns it off. Tests, golden
   paths, the fuzzer and `validate-case` record nothing. The setting "show AI telemetry" only
   hides the Under the Hood tab. If recording fails (disk, lock), a warning, and the game plays
   on.
7. **Events** come from a pure function of the turn's `Outcome` (state before and after, action,
   reply, `understood`), called after each `Game.run`, not from a graph node, so a resume after a
   pause never writes them twice. Kinds now: `session_start`, `scene_enter`, `examine` (the
   `hotspot_click` of 12.1; x and y come with the interface in stage 4), `evidence_found` and
   `evidence_returned`, `dialogue_turn` (tactic, topic, revealed facts, words, reply), `intent`
   (source, confidence, milliseconds), `guard_trigger` (injection → rude), `validator_retry`,
   `deal_decision`, `accusation`, `ending`, `refused`.
8. `opentelemetry-sdk` becomes a direct dependency (Apache-2.0, in `CREDITS.md`).

Out of scope for this task: the dashboard and the Case Report (stage 5), click coordinates
(stage 4), the "delete my data" button in the interface (stage 4–5; the function that deletes
comes now), comparing sessions, the A/B test.

#### Acceptance criteria: telemetry

| # | Criterion | Status |
|---|---|---|
| 1 | Every turn of a golden path has a span for each node and subgraph node it passed, nested, with the `thread_id`; tested with an in-memory exporter | ✅ with the turn number on the `turn` span |
| 2 | A turn with the model (stubs) has a span of the model call with the model and tokens; `llm_calls` returns it | ✅ |
| 3 | The events of a turn come from a pure function with a test for each kind; a pause and its resume write no event twice | ✅ the answer to a deal shares the turn that offered it; an accusation held back writes nothing |
| 4 | No span holds prompt text or a locked fact (tested) | ✅ also checked on a live game |
| 5 | `--no-telemetry`, tests and `validate-case` create no file; a failing write (read-only file) does not break the turn | ✅ tests point the file into their temporary folder; the failing write is tested with a closed file |
| 6 | `hs telemetry` prints p50/p95 of the turn and of each node, the time to the NPC's line p50, tokens per second, the intents, the share of the fast path, the RAG routes and the guard triggers | ✅ also the validator's retries and fixed lines; `--thread` for one playthrough; read-only, so a game can record meanwhile |
| 7 | `hs telemetry export` writes valid JSONL, one line per span or event | ✅ also `sessions.jsonl`, so the models of each game travel with it; JSON columns written as objects |
| 8 | A live game of Greyhallow with Ollama is recorded; the first p50 of the time to the NPC's line and the turn p95 for the 9B go to this roadmap | ✅ the `exposure` path with words, free lines and an injection: 34 turns, 13 NPC lines, 1 min 32 s; the NPC's line p50 3.4 s (p95 20.4 s), the turn p95 9.6 s, 20 output tokens a second; no retries, no fixed lines |
| 9 | Recording costs less than 5 ms per turn | ✅ about 1.5 ms: 11.8 ms a turn without recording, 13.3 ms with it to a file (Greyhallow's golden paths, 62 turns, mean of 5 runs) |
| 10 | ruff, pyright and pytest green; all 12 golden paths unchanged | ✅ 1523 tests; no telemetry file in the player's folder after the tests and `validate-case` |

#### Risks: telemetry

- Pydantic AI's instrumentation can put prompts and replies into span attributes:
  `include_content` off, and a test (criterion 4).
- OpenTelemetry's background thread: without `shutdown()` on exit the last spans are lost.
- The turn p95 with the 9B will be poor while video memory is full (see the intent classifier's
  risks); that is the honest number, not a telemetry bug.
- `telemetry.sqlite` grows without a limit; accepted for now.

#### Steps: telemetry

1. ✅ `harrow.telemetry.store`: the `telemetry.sqlite` schema (`sessions`, `events`, `spans`),
   the `llm_calls` view, a span exporter to SQLite, writing events, deleting the data; a failed
   write warns once and is dropped. `opentelemetry-sdk` is a direct dependency.
2. ✅ `harrow.telemetry.tracing`: a `turn` span for each run of the graph, a span for each of the
   13 graph and subgraph nodes (`traced`; a pause is marked `harrow.paused`, not an error), the
   playthrough and the node on every span; Pydantic AI's instrumentation without content (node →
   `invoke_agent` → `chat` with model and tokens); an `embeddings` span in a turn. `llm_calls`
   holds only requests (`chat`, `embeddings`), so no token is counted twice. Found on the way: a
   server may leave out `usage` in an embedding answer; handled.
3. ✅ `harrow.telemetry.events`: the events of a turn from its `Outcome` (all 13 kinds), a session
   for each game started, loaded (with the thread it came from) or continued; the turn number in
   the graph state (an answer belongs to the turn that asked; old saves count from 0); the
   validator's retries counted in the NPC's reply. `play-text` records by default into
   `--telemetry <file>`, `--no-telemetry` turns it off, and the chat model is instrumented, so the
   intent reader, the query rewriter and the summaries get spans too. A short live game with the
   9B: a move 17 ms, a line with a reply 6.8 s, a free line with the LLM's topic 23.6 s (16.4 s of
   it the reply, video memory again), an injection 0.36 s.
4. ✅ `harrow.telemetry.report`: `hs telemetry` prints p50/p95 of the turn, of the time to the
   NPC's line (the turn span of a turn whose trace holds `generate_reply`) and of each node; the
   model requests by kind and model with tokens and the median output tokens per second (the
   reading of the prompt included); the intents and what read them, with the fast path's share;
   the lore routes, the guard triggers, the validator's retries and fixed lines. `--thread`
   narrows it to one playthrough, so 9B and 4B games are not mixed. `hs telemetry export
   <folder>` writes `sessions.jsonl`, `events.jsonl` and `spans.jsonl`. The file is opened
   read-only. On the short live game with the 9B: turn p50 3.6 s, p95 21.1 s; the NPC's line
   p50 15.2 s; chat 4.8 output tokens a second.
5. ✅ A full live game of Greyhallow with the 9B (criterion 8) and the cost of recording
   (criterion 9). Most chat requests took 1–2.5 s, but three took far longer for the same
   tokens (a query rewrite 23 s for 34 tokens, two replies 14.6 s and 6.7 s): video memory
   again, so the embedder's context or the embedder on the CPU (stage 4) comes first for the
   latency targets. README (what is recorded, the flags, `hs telemetry`) and ARCHITECTURE (a
   telemetry section with a diagram); CREDITS already had `opentelemetry-sdk` from step 1.

#### Decisions: contradictions in the notebook (grill-me, 17 Dec)

The mentor asked whether the chain of evidence survives a witness who might be lying. Every NPC
lie in the cases is already broken by evidence, but the player is never told so. This task
shows it: an engine rule, not the model's judgement, and a pointer to contradictions, not to the
culprit (three of the five liars in Greyhallow are innocent).

1. **A lie is a fact with `broken_by: Condition`.** The field marks the fact as a lie.
2. **A broken lie stays broken.** `CaseState.broken` holds the ids of broken lies (empty by
   default, so old saves load). After every action the engine adds each lie that has been told
   and whose `broken_by` holds. The order does not matter: a lie told while the evidence is
   already in the notebook is broken on the same turn; a lie told earlier is broken when the
   evidence comes. A lie never told is never broken.
3. **The notebook only.** Breaking a lie changes no rule: the truth still comes from showing the
   evidence or from pressure, so the balance stays as it is.
4. **One thought per lie,** worded to fit both orders: `npcs.<npc>.facts.<fact>.broken` in i18n.
5. **Both cases.** The tutorial teaches the mechanic with Gowan's two lies.

   | Lie | Broken by |
   |---|---|
   | Agnes `a_key_lie`: only the master had a key | flag `duplicate_key` |
   | Agnes `a_night_lie`: bed at eleven, heard nothing | flags `grey_shawl_seen` and `shawl_is_agnes` |
   | Thomas `t_night_lie`: slept all night | evidence `muddy_boots` or flag `thomas_went_out` |
   | Constance `c_night_lie`: straight to bed after dinner, before nine (was "bed at ten", which her truth also says) | evidence `blackmail_letters`; the last note now reads "The conservatory, half past nine, the 14th. J.C." |
   | Croft `cr_quarrel_lie`: a disagreement over old accounts | new flag `quarrel_overheard` (Molly's `m_quarrel`) or flag `reports_exist` |
   | Gowan `g_marigold_lie`: properly surveyed | evidence `burnt_fragment` or flag `bell_noticed` |
   | Gowan `g_ledger`: young Bell was the last to leave | new flag `gowan_stayed_late` (Bell's `b_gowan_late`) |

6. **`validate-case`** checks statically that every `broken_by` refers to known evidence and
   flags, that every flag it reads is set somewhere and that every lie has its thought; and
   dynamically that every lie is told and then broken in at least one golden path.
7. **Output now:** in `play-text`, `Graves: <thought>` under the NPC's line, `broken + <fact>`
   among the changes and a `broken:` line in the status; the telemetry event `lie_broken`
   {npc, fact}; a public function that returns the notebook's testimony with the broken mark and
   the thought, for the notebook screen of stage 4, by NPC in the case's order (the order told
   is not kept; changed 17 Dec).

Out of scope for this task: the notebook screen itself (stage 4), the NPC knowing it is caught
and nervous tells in the voice, open questions and the inner voice, pressure for a broken lie,
German texts.

#### Acceptance criteria: contradictions in the notebook

| # | Criterion | Status |
|---|---|---|
| 1 | A lie told before its evidence is broken on the turn the evidence comes; a lie told with the evidence already in the notebook is broken on the same turn (engine tests on `manor`) | ✅ |
| 2 | A lie not yet told is not broken, even when `broken_by` holds | ✅ |
| 3 | A broken lie stays broken when the evidence is put back | ✅ tested with the evidence gone from the notebook (a testimony cannot be put back) |
| 4 | A save without `broken` loads, with nothing broken | ✅ |
| 5 | `validate-case` reports a `broken_by` with unknown evidence or flag, a flag nobody sets, a lie without its thought, and a lie that no golden path tells and then breaks | ✅ tested on copies of `manor`: never told, and told but never broken |
| 6 | `validate-case` passes on both cases: 7 lies, each told and broken in a golden path | ✅ Greyhallow's `justice` catches Thomas and Agnes twice, `exposure` Croft and Lady Vael; Case 0's `solved` catches both of Gowan's lies |
| 7 | `play-text` shows the thought and `broken + …`; telemetry records `lie_broken` | ✅ also a `broken:` line in the status, and `lies_broken` in the `ending` event |
| 8 | The notebook function returns the testimony by NPC in the case's order and each NPC's file order (changed 17 Dec: the state keeps told facts as a set, so the order told is not known), with the broken mark and the key of the thought | ✅ `harrow.engine.notebook.statements` |
| 9 | ruff, pyright and pytest green | ✅ 1536 tests |

#### Risks: contradictions in the notebook

- Golden paths grow to tell and break every lie; a path may run out of game time and need
  rebuilding.
- The thought on Agnes's night lie nearly names the culprit; it comes only once both threads,
  Thomas's figure and Molly's shawl, are in hand.

#### Steps: contradictions in the notebook

1. ✅ Schema and engine: `Fact.broken_by`, `CaseState.broken`; `act` catches lies after every
   action (`catch_lies`); a lie needs its thought `npcs.<npc>.facts.<fact>.broken` in English;
   the widow of `manor` lies that she slept all night, and the butler's testimony breaks it.
   Criteria 1–4 tested.
2. ✅ `validate-case`: a lie's `broken_by` is checked like any condition (known evidence and
   NPCs, flags some effect sets); after replaying the golden paths, a lie that none of them
   tells and then breaks is a problem at its place in the NPC file. The manor's `justice` path
   catches the widow's lie. Criterion 5 tested.
3. ✅ Content of Greyhallow and Case 0: `broken_by` on the 7 lies as in the table; the flags
   `quarrel_overheard` (Molly's `m_quarrel`) and `gowan_stayed_late` (Bell's `b_gowan_late`);
   the last blackmail note names the conservatory at half past nine; Lady Vael's lie became
   "straight to bed after dinner, before nine", since her truth also has her in bed at ten;
   7 thoughts, read by the author; both `DESIGN.md` files; the golden paths above.
4. ✅ Output: `harrow.engine.notebook` (`statements` for the notebook screen, `broken_now` for
   the lies caught on a turn); `play-text` prints `Graves: <thought>` under the line, `broken +
   <fact>` and a `broken:` status line; telemetry records `lie_broken` {npc, fact} and
   `lies_broken` in `ending`. Checked on the tutorial's `solved` path.
5. ✅ README (what works now, the case checks, the telemetry events, the console) and
   ARCHITECTURE (the engine's package row, `CaseState`, the `act` diagram, a paragraph on
   caught lies, the case files and the validation diagram).

#### Decisions: the game master's console (MCP) (grill-me, 18 Dec)

The plan in 8.4 was written before the engine took every decision: graph nodes were to call
`set_flag` and `give_item` through MCP, and `secret_guard` was to stop the model's unjustified
actions. Now the engine alone changes the state, and the model calls no tools. MCP stays as a
small tool for development and for the W10 row of the bootcamp table (MCP, FastMCP, hooks); the
player does not need it, and the game loses nothing without it.

1. **A game master's console, for development only.** A FastMCP server outside the game; the
   turn graph keeps calling the engine directly; the model calls no tools. It is not in the
   release build: `fastmcp` is a dev dependency, and `hs gm` works only in the repository.
2. **It works on a saved game.** Every tool takes a `thread_id` from `saves.sqlite`. A write adds
   a new checkpoint to that thread, so the next turn, or `play-text --continue`, plays on from
   the change.
3. **Read tools:** `list_games` (threads: case, turns, over or paused, last saved),
   `get_case_state` (scene, clock, notebook, flags, trust and pressure, caught lies, ending),
   `list_unlocked_facts(npc_id)`, `check_evidence(evidence_id)` (held or not, where it lies, its
   English text), `get_notebook` (the statements with caught lies). Ids and English texts.
4. **Write tools:** `set_flag` and `give_evidence`, as if Graves had done it: `give_evidence`
   calls the engine's `collect()` (the notebook, and its `on_collect` effects the first time,
   wherever Graves is), `set_flag` adds the flag; then `catch_lies` runs. The clock does not
   move. The plan's `give_item` became `give_evidence`: the engine has no items.
5. **`secret_guard`,** a pre-hook before every tool: only known ids (a flag some effect of the
   case sets; evidence of the case not already in the notebook); no writes to a case that is
   over or a thread paused on a deal or the accusation; no locked secrets: no read tool returns
   the text of a locked fact or the true solution. A refusal changes nothing and comes back as a
   tool error with its reason.
6. **`audit_hook`,** a post-hook: every call, allowed or refused, becomes a `gm_tool` event
   (tool, arguments, allowed, reason) in `telemetry.sqlite`; nothing with `--no-telemetry`.
7. **The ledger** is a table `ledger(key PRIMARY KEY, thread_id, tool, result, created_at)` in
   `saves.sqlite`, next to the checkpoints it guards. The key is
   `{thread}:{base checkpoint}:{tool}:{target}`: a call repeated against the same checkpoint
   returns the stored result and writes nothing; once the game has moved on, the same grant is
   allowed again. Order: ledger, guard, write, ledger, audit.
8. **`fastmcp`** (Apache-2.0; 4.2 is current, not the 2.x first named) over stdio, started with `uv run hs gm`; the hooks are its
   Middleware (`on_call_tool`); tests go through its in-memory `Client(server)`. Logs go to
   stderr only, since stdout carries the protocol.
9. **No `MCPToolProvider`:** the graph does not go through MCP.
10. **Shown with a project `.mcp.json`** (server `harrow-gm`), so Claude Code or the MCP
    Inspector connects in one step; a README section; ARCHITECTURE and 8.2, 8.4–8.6 of this
    roadmap rewritten.

Out of scope for this task: MCP inside the graph, tools for the model, a sandbox game, other
cheats (clock, trust), `get_dialogue`, an HTTP transport, `--allow-writes`, German texts in the
console.

#### Acceptance criteria: the game master's console

| # | Criterion | Status |
|---|---|---|
| 1 | `hs gm` starts a stdio server; an in-memory client sees 7 tools | ✅ |
| 2 | `list_games` shows the threads of a temporary `saves.sqlite` with case, turns, over and paused | ✅ |
| 3 | `get_case_state` matches the thread's latest checkpoint | ✅ |
| 4 | At the start of Greyhallow no read tool returns the text of any locked fact (every output checked against every locked fact) | ✅ |
| 5 | `give_evidence` writes one new checkpoint, applies `on_collect` and catches a lie the evidence breaks; `--continue` plays on with it in the notebook | ✅ |
| 6 | `secret_guard` refuses an unknown id, evidence already held, a case that is over and a paused thread; a refusal adds no checkpoint | ✅ |
| 7 | A call repeated against the same checkpoint gives the same result and one checkpoint; after the game moves on (evidence put back), the grant works again | ✅ |
| 8 | One `gm_tool` event per call, with the reason of a refusal; none with `--no-telemetry` | ✅ |
| 9 | `fastmcp` is a dev dependency, in `CREDITS.md`, not in the release build; `.mcp.json` and the docs are in place; ruff, pyright and pytest green, tests offline | ✅ |

#### Risks: the game master's console

- `fastmcp` changes its Middleware API and brings many dependencies: pin the version and
  check the licences of the whole tree before adding it.
- A checkpoint written outside a graph run (with the wrong node) could send the next turn the
  wrong way: a test writes, plays a turn and resumes a pause.
- A game running while the console writes to the same thread: SQLite keeps it whole and the game
  sees the change on its next turn; the README says to use the console on a stopped game.
- Anything printed to stdout breaks the stdio protocol.
- Time: an [S] task; if it slips, cut the demo and the docs, not the tests.

#### Steps: the game master's console

1. ✅ `uv add --dev fastmcp` (4.2.10; 26 new packages, all permissive, in `CREDITS.md` as
   development only); the `ledger` table in `harrow.saves` (`ledger_result`, `put_ledger`: the
   first result is kept); `harrow.engine.gm`: `give_evidence` and `set_flag` (known ids only,
   not twice, not once the case is over; `collect` with `on_collect`, then `catch_lies`; the
   clock does not move); `flags_set(case)` in the case checks; 9 tests on `manor`.
2. ✅ `harrow.mcp_server` (`gm_server(saves, cases)`, FastMCP `harrow-gm`) with the 5 read
   tools on the latest checkpoint of a thread; a save the case no longer fits is refused with
   the game's own `save_problems`; unknown ids are tool errors; `Saves.playthroughs()`. 11 tests
   through the in-memory client; the leak test calls every read tool for every NPC and evidence
   at the start of Greyhallow and finds no prompt or notebook text of a locked fact (checked to
   fail without the filter). Found for step 5: PyInstaller would follow `hs gm`'s import, so the
   build must exclude `harrow.mcp_server` and `fastmcp`.
3. ✅ The write tools `give_evidence` and `set_flag`: the grant is applied to the latest
   checkpoint and written as a new one (`as_node="finalize"`, the deal on offer computed
   again, so a grant that opens a deal makes the game ask about it); one write at a time. A
   call repeated right after finds its result in the ledger under the parent checkpoint and
   writes nothing; once the game has moved on, the grant works again. Refused, with no
   checkpoint: unknown ids, evidence held, a flag set, a case over, a game waiting on a deal
   or the accusation, an unfinished turn. 9 more tests (20 in all), among them `--continue`
   playing on from the grant; the ledger and the deal checked to fail without the fix.
4. ✅ `secret_guard` and `audit_hook` as FastMCP Middleware (`harrow.mcp_server.hooks`; the
   package split into `console`, `hooks` and `server`). The guard checks known ids, and for a
   grant asks the ledger first, then the engine (a dry run), holding the write lock to the end
   of the write; after a read tool it withholds an answer that holds the text of a locked fact.
   The audit runs outside the guard: one `gm_tool` event per call (tool, arguments, allowed,
   reason) on the playthrough's thread and turn, in the console's own session `gm`. `hs gm`
   (`--cases`, `--saves`, `--telemetry`, `--no-telemetry`) loads every case of the folder by
   id and serves stdio without a banner, logs on stderr. 3 more tests (23 in all), one through
   a real `hs gm` over stdio; the hook order, the ledger first and the answer check each
   checked to fail without the fix.
5. ✅ `.mcp.json` (`harrow-gm`: `uv run hs gm`); a README section with the 7 tools; ARCHITECTURE
   (the console outside the game in the overview, its own section 6 with a diagram, safety
   layer 4 without tool hooks); sections 8.1, 8.2, 8.4–8.6 and 12.1 of this roadmap, the W10
   row and the project-table text rewritten; `tools/build_exe.py` excludes
   `harrow.mcp_server` and `fastmcp` (`CREDITS.md` since step 1).

### Stage 4 (27 Dec – 3 Jan, vacation): interface and art

| | Task | Status |
|---|---|---|
| [M] | Main menu, casebook, game screen in two modes (investigation with the evidence pop-up "Keep / Put back"; interrogation with the dialogue box at the bottom and a portrait card with emotions; see 7.2), notebook, presenting evidence, accusation screen | ⬜ |
| [M] | Pause menu, save and load, settings, full screen, voice input | ⬜ |
| [M] | All assets generated with `gen_assets.py`; hotspots marked up | 🔶 started early: 8 of 12 Greyhallow scenes in the game (study; dining room, guest corridor, housekeeper's room, boudoir approved 15 Dec; doctor's room 16 Dec; boathouse 17 Dec, its letter still to fix; drawing room 17 Dec, a talk scene), the search scenes with real hotspots, made with ChatGPT image generation and recorded in `art/manifest.yaml` and `CREDITS.md` |
| [M] | Drafts of the eval datasets (from stage 5): attacks (from ~20 to ~100), legitimate questions, lore QA, language, the rest of the intents. Written while ComfyUI generates art | ⬜ |
| [M] | `tools/translate_case.py` and draft German texts for both cases (from stage 5) | ⬜ |
| [S] | Sound (storm, paper, footsteps), highlight animations | ⬜ |

**Result by 3 Jan:** the game looks and plays like a game.

### Stage 5 (4–8 Jan): safety, evals, localisation, dashboard → midterm

| | Task | Status |
|---|---|---|
| [M] | deepeval, a calibrated LLM judge, first `EVAL_REPORT.md` (before and after the safety layers) | ⬜ |
| [M] | German localisation: UI, proofreading of the strings and NPC sheets for both cases (lore stays English); LLM judge for German quality | ⬜ |
| [M] | `hs validate-case --strict` (decided 10 Dec): fails when a language listed in `case.yaml` is not fully translated; CI runs it for every case, so no incomplete translation reaches a release. Without `--strict` it only reports, as now | ⬜ |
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

### Stage 6 (9–13 Jan): release and rehearsal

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

### 14–15 Jan: mock presentation and graduation

- **Mock presentation (14 Jan):** a full run of the presentation. Afterwards only fixes from the
  feedback, no new features.
- **Graduation (15 Jan):** the final presentation.

### If time allows (in priority order)

1. A user folder for custom cases (mods)
2. Reputation and Conscience carried across cases
3. Art style consistency check with a CNN
4. Clustering of playthroughs
5. Tracking the player's lies
6. Case II
7. Linux and macOS builds

## 18. Risks

The risks of the whole project; each stage above lists its own.

| Risk | Likelihood | What we do |
|---|---|---|
| Lore and content eat the time | High | Lore approved 11 Dec; everything in YAML; the scope is limited (2 cases) |
| pywebview on Linux/macOS: the window or the microphone | Medium | The browser fallback; sound recorded in Python |
| The model breaks character or invents things | Medium | Short context, example lines, validator, retries, evals |
| 10 GB of VRAM is tight | Medium | Whisper on the CPU, `num_ctx` 8k, one model at a time |
| Slow hardware on the reviewers' side | Low | The live demo runs on the author's machine (3080); the `lite` profile; a backup video |
| No Mac to test on | Medium | CI on macOS and a colleague's Mac |
| Inconsistent art | Medium | One style, a fixed prefix, emotions from the approved portrait (FLUX.2 klein edit), a choice of 4 candidates |
| Quality of the German translation | Medium | A draft by the LLM, an LLM judge of quality, spot checks with a translator; the language adherence metric |
| The vacation eats stages 3–4 | High | A calm pace, holidays off; if stage 3 falls behind, the [S] MCP server goes, and stage 4 starts on time |
| No buffer: the release is 15 January, not late January | High | Tasks moved from stages 5–6 to 3–5; the [S]/[C] tasks are the buffer; the midterm (8 Jan) is the checkpoint: the whole game in English by then |
| Python + webview + llama-server do not package | Medium | Packaging checked in stage 1 ✅; the first build of the whole game before the midterm |

## 19. Deliverables

1. The GitHub repository with its PR history and green CI
2. A playable game: 2 cases, en + de, Windows / Linux / macOS
3. `README.md`: description, installation, system requirements, screenshots
4. `docs/ARCHITECTURE.md` with diagrams
5. `docs/EVAL_REPORT.md`: metrics, datasets, before and after the safety layers, judge
   calibration
6. `notebooks/`: the intent classifier and the playtest analysis
7. `docs/CASE_AUTHORING.md` and `cases/_template/`
8. `docs/AI_ACT_MEMO.md`
9. A live demo and a backup demo video (3–5 minutes)
10. [S] A web presentation of the architecture

## 20. Answers to open questions (9 Dec)

1. **Date and format of the defence:** by the schedule of 11 Dec, midterm on 8 January, mock on
   14 January, graduation on 15 January 2027 (section 17). A live demo and the code, perhaps a
   web presentation of the architecture.
2. **Team:** one person for now; 1–2 people from the cohort may join. So everything in the
   repository is English, and the rules for Claude are in `CLAUDE.md` and `.claude/`, shared by
   everyone.
3. **Course requirements:** none are mandatory; the point is to show what was learned
   (section 14).
4. **German:** the author checks it with a translator, plus the LLM judge of quality.
5. **Mac:** the author has none; a colleague can help.
6. **Language:** the repository, the documentation and the code are English only. This roadmap
   is the one plan (since 11 Dec; it replaced a private plan).
7. **Graves and the arc:** approved; the arc unfolds in later cases.

Still open: the rules of the midterm, the mock and the final (how many minutes for the demo);
what exactly the PM meetings expect.

## 21. Path to Steam (after the capstone, prepared now)

**Already in the architecture:**
- One local model, no cloud, no keys. The model server (`llama-server`) is bundled; the player
  installs nothing.
- The `lite` profile is a full mode for cards with 6–8 GB.
- Every model, library, font and asset is free for commercial use (`CREDITS.md`).
- The code is MIT and the content is closed, so the game can be sold.
- The 4 safety layers answer Steam's questionnaire on AI-generated content.

**To do:**
1. Steam Direct: a $100 fee per game, a store page, the review wait.
2. Steam's AI content questionnaire: pre-generated content (pictures) and content generated in
   the game (NPC dialogue), with a description of the guardrails.
3. A "Coming Soon" page as early as possible, to collect wishlists; Steam Next Fest with a demo
   (Case 0).
4. Builds: Windows required, Linux/Steam Deck wanted, macOS later. The model ships in a Steam
   depot (~6 GB for `high`, less for `lite`).
5. Steamworks: achievements (endings); cloud saves if wanted.
6. Check that "Harrow & Sons" is free on Steam and as a trademark.
7. More content to sell: 3–4 cases instead of two (ideas in 3.5).

## Appendix: text for the bootcamp's project table

**Your idea in one sentence**
> *Harrow & Sons: Claims of the Dead* is an offline, multilingual (EN/DE) Victorian detective game in which the player, an insurance investigator, interrogates suspects by text or voice; NPCs are driven by a local LLM (Qwen 3.5 9B) grounded in a RAG lore base, while a LangGraph state machine keeps the non-linear plot, evidence and endings consistent. New cases plug in as data-only content packs.

**Who uses it**
> Players (investigate scenes, collect evidence, interrogate suspects, reach one of several endings, and review their in-game Case Report dashboard); case authors (add new cases and languages without code); developers and reviewers (AI telemetry: latency, guardrails, traces).

**Which problem it solves and how you measure success**
> Scripted NPC dialogue is rigid; cloud-LLM NPCs are costly, online-only, and break character, invent lore or leak plot secrets. Here the LLM is the "voice" and deterministic game logic is the "brain", fully offline.
> Metrics: hard-secret leak 0% by design (unit-tested); soft-leak rate < 5% and false-refusal rate < 10% on adversarial sets; intent macro-F1 ≥ 0.85; lore/character faithfulness ≥ 0.8 (calibrated LLM judge); language adherence ≥ 98% in German; p95 turn latency < 6 s on an RTX 3080; all endings reachable with zero soft-locks; ≥ 3/5 playtesters finish a case.

**APIs, tool servers or services the agent calls**
> A local OpenAI-compatible model server (Ollama in development, bundled llama.cpp server in release) running Qwen 3.5 9B / 4B and multilingual embeddings; a FastMCP game master's console for development (reads a saved game without its secrets, grants evidence or a flag through an idempotent ledger), LangGraph with SQLite checkpointer (save/load, interrupt for player decisions), Chroma, Pydantic AI, whisper.cpp (voice input), OpenTelemetry + in-game Plotly dashboard. No cloud APIs. Assets are pre-generated locally through the ComfyUI API (Z-Image Turbo, FLUX.2 klein 4B, both Apache-2.0).

**Documents, datasets or APIs it draws knowledge from**
> Hand-written English lore bible per case (Markdown), NPC character sheets and fact/unlock rules (YAML), per-NPC player memory and decision/event logs (SQLite), labelled eval datasets (intents, attacks, legitimate questions, lore QA, EN/DE), playtest and bot-player sessions.

**Comments: open questions, access needed**
> Live demo runs on my own machine (RTX 3080); a lite 4B profile covers weaker hardware. macOS is covered by CI and a colleague's device. German quality is checked by an LLM judge plus manual spot checks. Long-term goal: a Steam release, so every model and asset is licensed for commercial use.
