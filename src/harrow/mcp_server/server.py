"""The game master's console: an MCP server over the saved games, for development only.

A developer, or an MCP client such as Claude Code, looks into a playthrough in `saves.sqlite`
while testing. Every tool but `list_games` takes the `thread_id` of a playthrough and reads its
latest checkpoint. The tools give ids and English texts, and never a locked secret: an NPC's
facts are listed only once unlocked, the notebook holds only what was told, and the solution of
the case is never read.

Two tools write: `give_evidence` and `set_flag` give Graves what he could have got himself (see
`harrow.engine.gm`) and add a checkpoint to the thread, so the game plays on from there. A call
repeated right after it returns the first result and writes nothing. Use them on a game that is
not running.

`secret_guard` checks every call before its tool runs, and the answer of every tool that reads;
`audit_hook` records every call, allowed or refused, in the telemetry (see
`harrow.mcp_server.hooks`).

The turn graph does not go through this server; the game does not need it, and the release
build leaves it out.
"""

import asyncio
import logging
import sqlite3
from collections.abc import Mapping
from pathlib import Path

from fastmcp import FastMCP
from fastmcp.server.middleware import Middleware

from harrow.agents.graph import turn_graph
from harrow.engine.cases.loader import load_case
from harrow.engine.cases.problems import CaseError
from harrow.engine.cases.schema import Case
from harrow.engine.values import Id
from harrow.mcp_server.console import (
    Console,
    EvidenceView,
    FactView,
    GameRow,
    GrantView,
    NotebookView,
    StateView,
    evidence_view,
    game_row,
    notebook_view,
    state_view,
    unlocked_facts,
)
from harrow.mcp_server.hooks import AuditHook, SecretGuard
from harrow.saves import Saves, open_saves
from harrow.telemetry.store import TelemetryStore, open_telemetry

log = logging.getLogger(__name__)


def gm_server(
    saves: Saves, cases: Mapping[Id, Case], telemetry: TelemetryStore | None = None
) -> FastMCP:
    """The console over `saves`, for the games of `cases` (by case id); with `telemetry`, every
    call is recorded there."""
    console = Console(saves, cases, turn_graph(saves.checkpointer))
    hooks: list[Middleware] = [SecretGuard(console)]
    if telemetry is not None:
        hooks.insert(0, AuditHook(console, telemetry))
    server = FastMCP("harrow-gm", instructions=__doc__, middleware=hooks)

    @server.tool
    async def list_games() -> list[GameRow]:
        """Every saved playthrough: its thread id, case, turns played, whether it is over and
        what question it waits on."""
        return [game_row(game) for game in await console.games()]

    @server.tool
    async def get_case_state(thread_id: str) -> StateView:
        """Where Graves is, the clock, the notebook, the flags, trust and pressure, the lies he
        caught and the ending, once the case is over."""
        game = await console.game(thread_id)
        return state_view(game.case, game.state)

    @server.tool
    async def list_unlocked_facts(thread_id: str, npc_id: str) -> list[FactView]:
        """The facts the NPC would tell now, and those already told; never a locked one."""
        return unlocked_facts(await console.game(thread_id), npc_id)

    @server.tool
    async def check_evidence(thread_id: str, evidence_id: str) -> EvidenceView:
        """A piece of evidence: its text, whether Graves has it and where it is found."""
        return evidence_view(await console.game(thread_id), evidence_id)

    @server.tool
    async def get_notebook(thread_id: str) -> NotebookView:
        """Graves's notebook: the evidence in it and what the NPCs told, caught lies marked."""
        return notebook_view(await console.game(thread_id))

    @server.tool
    async def give_evidence(thread_id: str, evidence_id: str) -> GrantView:
        """Put evidence into Graves's notebook, as if he had taken it: its effects on taking
        apply the first time, and a lie it breaks is caught. The clock does not move."""
        return await console.grant(thread_id, "give_evidence", evidence_id)

    @server.tool
    async def set_flag(thread_id: str, flag: str) -> GrantView:
        """Set a flag that some effect of the case sets, as if Graves had done it; a lie it
        breaks is caught. The clock does not move."""
        return await console.grant(thread_id, "set_flag", flag)

    return server


def run_console(cases_folder: Path, saves: Path, telemetry: Path | None) -> int:
    """`hs gm`: serve the console over stdio until the client closes it. Stdout carries the
    protocol, so every message goes to stderr."""
    logging.basicConfig(level=logging.WARNING)
    cases = console_cases(cases_folder)
    if not cases:
        log.error("No case loads from %s", cases_folder)
        return 1
    asyncio.run(serve(cases, saves, telemetry))
    return 0


def console_cases(folder: Path) -> dict[Id, Case]:
    """Every case in `folder`, by its id; one that does not load is left out with a warning."""
    cases: dict[Id, Case] = {}
    for case_folder in sorted(folder.iterdir()):
        if not (case_folder / "case.yaml").is_file():
            continue
        try:
            case = load_case(case_folder)
        except CaseError as exc:
            log.warning("The case in %s is left out: %s", case_folder, exc)
            continue
        cases[case.manifest.id] = case
    return cases


async def serve(cases: Mapping[Id, Case], saves: Path, telemetry: Path | None) -> None:
    store = None if telemetry is None else open_store(telemetry)
    try:
        async with open_saves(saves) as opened:
            await gm_server(opened, cases, store).run_stdio_async(show_banner=False)
    finally:
        if store is not None:
            store.close()


def open_store(path: Path) -> TelemetryStore | None:
    """The telemetry in `path`; None, with a warning, if it cannot be opened."""
    try:
        return open_telemetry(path)
    except (sqlite3.Error, OSError) as exc:
        log.warning("The console's calls are not recorded: %s", exc)
        return None
