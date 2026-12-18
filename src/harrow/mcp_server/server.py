"""The game master's console: an MCP server over the saved games, for development only.

A developer, or an MCP client such as Claude Code, looks into a playthrough in `saves.sqlite`
while testing. Every tool but `list_games` takes the `thread_id` of a playthrough and reads its
latest checkpoint. The tools give ids and English texts, and never a locked secret: an NPC's
facts are listed only once unlocked, the notebook holds only what was told, and the solution of
the case is never read. The turn graph does not go through this server; the game does not need
it, and the release build leaves it out.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Literal, cast

from fastmcp import FastMCP
from fastmcp.exceptions import ToolError
from langchain_core.runnables import RunnableConfig
from langgraph.types import StateSnapshot
from pydantic import BaseModel

from harrow.agents.graph import TurnGraph, turn_graph
from harrow.engine.cases.schema import CANONICAL_LANGUAGE, Case
from harrow.engine.conditions import holds
from harrow.engine.notebook import statements
from harrow.engine.state import CaseState
from harrow.engine.values import Id, clock_from_minutes
from harrow.game import question, save_problems
from harrow.saves import Saves

type Waiting = Literal["deal", "accusation"]


class GameRow(BaseModel):
    thread_id: str
    case: Id
    turn: int
    over: bool
    waiting_on: Waiting | None
    """The question the game waits on before it goes on, if any."""
    saved_at: str | None


class StateView(BaseModel):
    case: Id
    scene: Id
    clock: str
    notebook: list[Id]
    flags: list[Id]
    trust: dict[Id, int]
    pressure: dict[Id, int]
    talking_to: Id | None
    caught_lies: list[Id]
    accused: Id | None
    ending: Id | None
    """The ending reached, once the case is over."""


class FactView(BaseModel):
    id: Id
    topic: Id
    knowledge: str
    """What the NPC knows, in English, as the model's prompt has it."""
    told: bool
    lie: bool
    caught: bool


class EvidenceView(BaseModel):
    id: Id
    name: str
    description: str
    in_notebook: bool
    collected: bool
    """Taken at least once, even if put back since."""
    found_at: list[str]
    """`scene/hotspot` for an object, `npc/fact` for testimony."""


class EvidenceLine(BaseModel):
    id: Id
    name: str


class StatementLine(BaseModel):
    npc: Id
    fact: Id
    text: str
    caught: bool
    thought: str | None
    """Graves's thought on a caught lie."""


class NotebookView(BaseModel):
    evidence: list[EvidenceLine]
    statements: list[StatementLine]


@dataclass(frozen=True)
class SavedGame:
    thread_id: str
    case: Case
    snapshot: StateSnapshot

    @property
    def state(self) -> CaseState:
        return CaseState.model_validate(self.snapshot.values["state"])

    @property
    def waiting_on(self) -> Waiting | None:
        waiting = question(self.snapshot)
        return None if waiting is None else waiting["kind"]

    def text(self, key: str) -> str:
        return self.case.texts[CANONICAL_LANGUAGE].get(key, key)


@dataclass(frozen=True)
class Console:
    saves: Saves
    cases: Mapping[Id, Case]
    graph: TurnGraph

    async def games(self) -> list[SavedGame]:
        games: list[SavedGame] = []
        for thread_id, case_id in await self.saves.playthroughs():
            if case_id in self.cases:
                snapshot = await self.graph.aget_state(config(thread_id))
                if snapshot.values:
                    games.append(SavedGame(thread_id, self.cases[case_id], snapshot))
        return games

    async def game(self, thread_id: str) -> SavedGame:
        """The playthrough as of its latest checkpoint; `ToolError` if there is none, or if its
        case is not here or no longer fits the save."""
        case_id = dict(await self.saves.playthroughs()).get(thread_id)
        if case_id is None:
            raise ToolError(f"no saved game '{thread_id}'; list_games shows them")
        case = self.cases.get(case_id)
        if case is None:
            raise ToolError(f"the case '{case_id}' of '{thread_id}' is not loaded")
        snapshot = await self.graph.aget_state(config(thread_id))
        if not snapshot.values:
            raise ToolError(f"'{thread_id}' has not played a turn yet")
        problems = save_problems(case, snapshot.values)
        if problems:
            raise ToolError(f"'{thread_id}' no longer fits the case: {'; '.join(problems)}")
        return SavedGame(thread_id, case, snapshot)


def config(thread_id: str) -> RunnableConfig:
    return {"configurable": {"thread_id": thread_id}}


def gm_server(saves: Saves, cases: Mapping[Id, Case]) -> FastMCP:
    """The console over `saves`, for the games of `cases` (by case id)."""
    console = Console(saves, cases, turn_graph(saves.checkpointer))
    server = FastMCP("harrow-gm", instructions=__doc__)

    @server.tool
    async def list_games() -> list[GameRow]:
        """Every saved playthrough: its thread id, case, turns played, whether it is over and
        what question it waits on."""
        return [game_row(game) for game in await console.games()]

    @server.tool
    async def get_case_state(thread_id: str) -> StateView:
        """Where Graves is, the clock, the notebook, the flags, trust and pressure, the lies he
        caught and the ending, once the case is over."""
        return state_view(await console.game(thread_id))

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

    return server


def game_row(game: SavedGame) -> GameRow:
    values = cast(dict[str, object], game.snapshot.values)
    turn = values.get("turn")
    return GameRow(
        thread_id=game.thread_id,
        case=game.case.manifest.id,
        turn=turn if isinstance(turn, int) else 0,
        over=game.case.is_over(game.state),
        waiting_on=game.waiting_on,
        saved_at=game.snapshot.created_at,
    )


def state_view(game: SavedGame) -> StateView:
    case, state = game.case, game.state
    over = case.is_over(state)
    return StateView(
        case=case.manifest.id,
        scene=state.scene,
        clock=clock_from_minutes(state.clock),
        notebook=sorted(state.notebook),
        flags=sorted(state.flags),
        trust=dict(state.trust),
        pressure=dict(state.pressure),
        talking_to=state.talking_to,
        caught_lies=sorted(state.broken),
        accused=state.accused,
        ending=case.ending(state).id if over else None,
    )


def unlocked_facts(game: SavedGame, npc_id: str) -> list[FactView]:
    npc = game.case.npcs.get(npc_id)
    if npc is None:
        raise ToolError(f"no NPC '{npc_id}' in the case '{game.case.manifest.id}'")
    state = game.state
    return [
        FactView(
            id=fact.id,
            topic=fact.topic,
            knowledge=fact.knowledge,
            told=fact.id in state.revealed,
            lie=fact.broken_by is not None,
            caught=fact.id in state.broken,
        )
        for fact in npc.facts
        if fact.id in state.revealed or holds(fact.unlock, state)
    ]


def evidence_view(game: SavedGame, evidence_id: str) -> EvidenceView:
    case, state = game.case, game.state
    if evidence_id not in case.evidence:
        raise ToolError(f"no evidence '{evidence_id}' in the case '{case.manifest.id}'")
    objects = [
        f"{scene_id}/{hotspot.id}"
        for scene_id, scene in case.scenes.items()
        for hotspot in scene.hotspots
        if hotspot.evidence == evidence_id
    ]
    testimony = [
        f"{npc_id}/{fact.id}"
        for npc_id, npc in case.npcs.items()
        for fact in npc.facts
        if fact.evidence == evidence_id
    ]
    return EvidenceView(
        id=evidence_id,
        name=game.text(f"evidence.{evidence_id}.name"),
        description=game.text(f"evidence.{evidence_id}.description"),
        in_notebook=evidence_id in state.notebook,
        collected=evidence_id in state.collected,
        found_at=objects + testimony,
    )


def notebook_view(game: SavedGame) -> NotebookView:
    state = game.state
    return NotebookView(
        evidence=[
            EvidenceLine(id=evidence_id, name=game.text(f"evidence.{evidence_id}.name"))
            for evidence_id in sorted(state.notebook)
        ],
        statements=[
            StatementLine(
                npc=entry.npc,
                fact=entry.fact,
                text=game.text(f"{entry.key}.notebook"),
                caught=entry.broken,
                thought=game.text(f"{entry.key}.broken") if entry.broken else None,
            )
            for entry in statements(game.case, state)
        ],
    )
