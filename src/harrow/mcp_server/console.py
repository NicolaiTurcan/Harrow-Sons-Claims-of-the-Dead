"""What the game master's console sees and does: the saved games, the views it gives of them, the
checks of `secret_guard` and the grants, written through the ledger.
"""

import asyncio
import json
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Literal, cast

from fastmcp.exceptions import ToolError
from langchain_core.runnables import RunnableConfig
from langgraph.types import StateSnapshot
from pydantic import BaseModel

from harrow.agents.graph import TurnGraph, TurnUpdate, offer_now
from harrow.agents.turn import as_json
from harrow.engine.actions import RefusedError
from harrow.engine.cases.schema import CANONICAL_LANGUAGE, Case
from harrow.engine.conditions import holds
from harrow.engine.gm import give_evidence, set_flag
from harrow.engine.notebook import statements
from harrow.engine.state import CaseState
from harrow.engine.values import Id, clock_from_minutes
from harrow.game import question, save_problems
from harrow.saves import Saves

type Waiting = Literal["deal", "accusation"]
type Grant = Callable[[Case, CaseState, Id], CaseState]

GRANTS: dict[str, Grant] = {"give_evidence": give_evidence, "set_flag": set_flag}
TARGETS = {"give_evidence": "evidence_id", "set_flag": "flag"}
"""The argument each grant takes its target from."""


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


class GrantView(BaseModel):
    tool: str
    target: Id
    checkpoint_id: str
    """The checkpoint the grant wrote; the game plays on from it."""
    caught_lies: list[Id]
    """The lies the grant caught."""
    state: StateView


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
        """The question asked, or the deal the next run of the game will ask about."""
        waiting = question(self.snapshot)
        if waiting is not None:
            return waiting["kind"]
        return "deal" if "deal_pause" in self.snapshot.next else None

    @property
    def checkpoint_id(self) -> str:
        return checkpoint_of(self.snapshot.config)

    @property
    def parent_id(self) -> str | None:
        parent = self.snapshot.parent_config
        return None if parent is None else checkpoint_of(parent)

    def text(self, key: str) -> str:
        return self.case.texts[CANONICAL_LANGUAGE].get(key, key)


@dataclass(frozen=True)
class Console:
    saves: Saves
    cases: Mapping[Id, Case]
    graph: TurnGraph
    writing: asyncio.Lock = field(default_factory=asyncio.Lock)
    """Held by `secret_guard` from its check to the end of a grant: one write at a time, so
    two calls cannot grant from the same checkpoint."""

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

    async def turn(self, thread_id: str) -> int:
        """The turns played in the thread; 0 if there is no such game."""
        return turn_of(await self.graph.aget_state(config(thread_id)))

    async def check(self, tool: str, arguments: Mapping[str, object]) -> None:
        """`secret_guard` before a tool runs: `ToolError` with the reason, if refused. Only known
        ids; a grant only if the engine would take it, on a game that is not over, waits on no
        question and has finished its turn. A grant repeated at once is let through first: the
        ledger answers it."""
        thread_id = arguments.get("thread_id")
        if not isinstance(thread_id, str):
            return
        game = await self.game(thread_id)
        case = game.case
        npc_id = arguments.get("npc_id")
        if isinstance(npc_id, str) and npc_id not in case.npcs:
            raise ToolError(f"no NPC '{npc_id}' in the case '{case.manifest.id}'")
        evidence_id = arguments.get("evidence_id")
        if isinstance(evidence_id, str) and evidence_id not in case.evidence:
            raise ToolError(f"no evidence '{evidence_id}' in the case '{case.manifest.id}'")
        target = arguments.get(TARGETS.get(tool, ""))
        if tool not in GRANTS or not isinstance(target, str):
            return
        if await self.repeated(game, tool, target) is not None:
            return
        refuse_unfinished(game)
        try:
            GRANTS[tool](case, game.state, target)
        except RefusedError as error:
            raise ToolError(str(error)) from error

    async def check_answer(self, arguments: Mapping[str, object], answer: object) -> None:
        """`secret_guard` after a tool: `ToolError` if the answer holds the text of a locked
        fact. The tools never give one; this stops a mistake in them from reaching the client."""
        thread_id = arguments.get("thread_id")
        if not isinstance(thread_id, str):
            return
        said = json.dumps(answer, ensure_ascii=False)
        locked = locked_texts(await self.game(thread_id))
        if any(json.dumps(text, ensure_ascii=False)[1:-1] in said for text in locked):
            raise ToolError("the answer would give away a locked fact; it is withheld")

    async def grant(self, thread_id: str, tool: str, target: Id) -> GrantView:
        """Apply a grant `secret_guard` let through to the latest checkpoint and write the next
        one. Repeated at once, it returns the first result from the ledger and writes nothing."""
        game = await self.game(thread_id)
        repeated = await self.repeated(game, tool, target)
        if repeated is not None:
            return repeated
        after = GRANTS[tool](game.case, game.state, target)
        update = TurnUpdate(state=as_json(after), offer=offer_now(game.case, after))
        written = await self.graph.aupdate_state(config(thread_id), update, as_node="finalize")
        view = GrantView(
            tool=tool,
            target=target,
            checkpoint_id=checkpoint_of(written),
            caught_lies=sorted(after.broken - game.state.broken),
            state=state_view(game.case, after),
        )
        key = ledger_key(thread_id, game.checkpoint_id, tool, target)
        stored = await self.saves.put_ledger(key, thread_id, tool, view.model_dump_json())
        return GrantView.model_validate_json(stored)

    async def repeated(self, game: SavedGame, tool: str, target: Id) -> GrantView | None:
        """The result of this same grant, if it wrote the game's latest checkpoint."""
        if game.parent_id is None:
            return None
        key = ledger_key(game.thread_id, game.parent_id, tool, target)
        stored = await self.saves.ledger_result(key)
        if stored is None:
            return None
        view = GrantView.model_validate_json(stored)
        return view if view.checkpoint_id == game.checkpoint_id else None


def refuse_unfinished(game: SavedGame) -> None:
    """A grant waits until the game has answered its question and finished its turn."""
    if game.case.is_over(game.state):
        raise ToolError("the case is over")
    match game.waiting_on:
        case "deal":
            raise ToolError("the game waits on a deal; answer it in the game first")
        case "accusation":
            raise ToolError("the game waits on the accusation; answer it in the game first")
        case None:
            if game.snapshot.next:
                raise ToolError("a turn has not finished; continue the game first")


def config(thread_id: str) -> RunnableConfig:
    return {"configurable": {"thread_id": thread_id}}


def checkpoint_of(config: RunnableConfig) -> str:
    checkpoint_id = config.get("configurable", {}).get("checkpoint_id")
    if not isinstance(checkpoint_id, str):
        raise RuntimeError("a saved game's config names its checkpoint")
    return checkpoint_id


def ledger_key(thread_id: str, checkpoint_id: str, tool: str, target: Id) -> str:
    return f"{thread_id}:{checkpoint_id}:{tool}:{target}"


def turn_of(snapshot: StateSnapshot) -> int:
    turn = cast(dict[str, object], snapshot.values).get("turn") if snapshot.values else None
    return turn if isinstance(turn, int) else 0


def locked_texts(game: SavedGame) -> list[str]:
    """The English texts of every fact not told and not unlocked now."""
    state, texts = game.state, game.case.texts[CANONICAL_LANGUAGE]
    locked: list[str] = []
    for npc_id, npc in game.case.npcs.items():
        for fact in npc.facts:
            if fact.id in state.revealed or holds(fact.unlock, state):
                continue
            key = f"npcs.{npc_id}.facts.{fact.id}"
            locked.append(fact.knowledge)
            told = (f"{key}.notebook", f"{key}.broken")
            locked += [texts[text] for text in told if text in texts]
    return locked


def game_row(game: SavedGame) -> GameRow:
    return GameRow(
        thread_id=game.thread_id,
        case=game.case.manifest.id,
        turn=turn_of(game.snapshot),
        over=game.case.is_over(game.state),
        waiting_on=game.waiting_on,
        saved_at=game.snapshot.created_at,
    )


def state_view(case: Case, state: CaseState) -> StateView:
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
    npc = game.case.npcs[npc_id]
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
