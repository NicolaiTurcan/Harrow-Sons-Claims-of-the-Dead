# Harrow & Sons: Claims of the Dead

Offline Victorian detective game and bootcamp capstone, built to ship on Steam later. A local LLM
(Qwen 3.5) voices the NPCs; a deterministic Python engine (LangGraph graph + rules) owns the plot,
evidence and endings.

## Working with the user
- Talk to the user in Russian. Everything in the repo is English: code, comments, docs, YAML, commit messages you suggest.
- The project plan is `docs/ROADMAP.md`, the one source of tasks, decisions and statuses (English, like the rest of the repo). Read it for context. After each task the user approves, update its status there: task table, acceptance criteria and steps. Only the user approves; PM meetings only show progress.
- The user makes every commit by hand. Never run `git commit/push/tag/merge/rebase/reset` (a hook blocks them). Leave changes in the working tree and suggest a Conventional Commits message.
- Unclear or large task: ask first, or use the `grill-me` skill.

## Commands
```bash
uv sync                      # install / update the environment
uv add <pkg>                 # runtime dep;  uv add --dev <pkg> for tooling. Never pip, never edit uv.lock
uv run hs                    # game CLI
uv run ruff check --fix && uv run ruff format
uv run pyright
uv run pytest
```
Run ruff, pyright and pytest before calling a task done; report failures as they are.

## Code
- Python 3.14 (latest patch; `uv python upgrade` after each security release), `src/harrow/` layout, absolute imports. Type hints on everything; pyright passes (strict for `engine/`). No `Any` or `# type: ignore` without a comment saying why.
- Fix ruff findings instead of silencing them. A hook formats and lint-fixes each edited `.py` file.
- Pydantic models for everything loaded from YAML/JSON and for every LLM output.
- `pathlib` only, no hard-coded paths or OS-specific shell calls: must run on Windows, Linux, macOS.
- Small functions with plain names. No speculative abstractions, dead code or commented-out code.
- **LLM is the voice, not the brain.** Game state changes only in engine code. Locked facts never reach a prompt.
- Models are reached only through the OpenAI-compatible client in `harrow.llm` (Ollama in dev, bundled llama.cpp server in release). No cloud APIs in the game.

## Tests
- pytest, fully offline: no network, GPU, model server or microphone. Use fakes and stubs. Tests that need a real model are marked `@pytest.mark.llm`.
- Test behaviour that matters (rules, unlock conditions, endings, secret filtering, parsing, save/load) through public functions. No tests written for coverage, for trivial code or for third-party libraries.
- A bug fix comes with a test that fails without the fix.

## Licensing
- Every model, library, font and asset must be free for commercial use. Check the license before adding; record it in `CREDITS.md`.
- Banned: FLUX.1/FLUX.2 [dev], FLUX.2 [klein] 9B, FLUX Kontext [dev], anything non-commercial or unclear.
- Code is MIT; game content (cases, series, lore, art, audio) is all rights reserved.
