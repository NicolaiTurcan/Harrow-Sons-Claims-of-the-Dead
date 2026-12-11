---
name: grill-me
description: Interview the user relentlessly about a task, feature or design before any code is written, one question at a time, until every open decision is resolved. Use when the user says "grill me", "/grill-me", "допроси меня", "задай вопросы", or hands over a large or vague task and wants to be questioned first.
---

# Grill me

Goal: a shared, written understanding of the task before implementation starts. During the
grilling you are the interrogator, not the implementer: write no code and change no files.
Speak Russian.

## 1. Read before asking
Read the parts of `docs/ROADMAP.md` and the code that the task touches. Never ask what the repo can
answer; state what you found instead ("В `engine/rules.py` доверие уже ограничено 0–100, оставляем так?").

## 2. Map the decision tree
List the open decisions privately: scope, behaviour, data and file formats, UI, edge cases,
failure modes, tests, definition of done. Order them so decisions that others depend on come first.

## 3. One question at a time
Each question has:
- one sentence of context;
- the question;
- 2–4 concrete options;
- your recommendation and the reason.

Use AskUserQuestion when the options are discrete. Wait for the answer before the next question.

## 4. Push back
Challenge an answer when it contradicts `docs/ROADMAP.md`, an earlier answer, the deadline (midterm on
8 January 2027, graduation on 15 January 2027), the license rule (free for commercial use only)
or the principle "LLM is the voice, not the brain". Ask "why" when an answer has no reason. Name scope creep and offer what to cut.

Probe the edges that this project tends to forget: German output, a slow or missing model server,
save/load in the middle of a turn, a soft-lock with no way to an ending, offline CI, Windows vs
Linux paths, and players on 8 GB of VRAM.

## 5. Finish
Stop when no open decisions remain or the user says stop. Then give a summary in Russian:
- decisions made;
- out of scope;
- acceptance criteria, each one testable;
- open risks;
- implementation steps in order.

Ask whether to record the decisions in `docs/ROADMAP.md`. Do not start implementing until the user says so.
