"""A game in progress, played through the turn graph and saved after every turn.

The interface and the developer console go through `Games` and `Game` only: start a game,
continue the last one, play a turn, answer the question the graph waits on, save to a slot and
load from one. A save made before the case changed is checked first; one the case no longer
fits is refused with a message instead of breaking the game later.
"""

from collections.abc import Set
from dataclasses import dataclass
from typing import Literal, cast

from langchain_core.runnables import RunnableConfig
from langgraph.types import Command, StateSnapshot
from opentelemetry.trace import Tracer
from pydantic import ValidationError

from harrow.agents.graph import (
    Choice,
    TurnInput,
    TurnState,
    first_turn_state,
    turn_graph,
    turn_number,
)
from harrow.agents.memory import Memory, empty_memory
from harrow.agents.turn import (
    Question,
    Reply,
    TurnContext,
    Understood,
    action_json,
    action_of,
    case_state,
)
from harrow.engine.actions import Action, RefusedError
from harrow.engine.cases.schema import Case
from harrow.engine.conditions import SUICIDE
from harrow.engine.state import CaseState
from harrow.engine.values import Id
from harrow.saves import Saves
from harrow.telemetry.events import Telemetry
from harrow.telemetry.store import TURN_ATTRIBUTE
from harrow.telemetry.tracing import NO_TRACER, turn_span

ANSWERS: dict[Literal["deal", "accusation"], tuple[Choice, ...]] = {
    "deal": ("accept", "decline"),
    "accusation": ("confirm", "back"),
}


class SaveError(Exception):
    """A save that cannot be loaded; the message says why, for the player."""


@dataclass(frozen=True)
class Outcome:
    """What a turn did, for the interface."""

    before: CaseState
    after: CaseState
    action: Action | None
    reply: Reply | None
    refused: str | None
    question: Question | None
    """What the game waits for the player to answer before anything else."""
    understood: Understood | None = None
    """What a free line was taken to mean."""
    words: str = ""
    """Graves's own words on this turn."""
    turn: int = 0
    """The number of the turn in its game."""


class Game:
    """One playthrough: a thread of the turn graph."""

    def __init__(self, games: Games, thread_id: str) -> None:
        self.games = games
        self.thread_id = thread_id

    @property
    def config(self) -> RunnableConfig:
        return {"configurable": {"thread_id": self.thread_id}}

    async def snapshot(self) -> StateSnapshot:
        return await self.games.graph.aget_state(self.config)

    async def state(self) -> CaseState:
        return case_state(values(await self.snapshot())["state"])

    async def memory(self, npc_id: Id) -> Memory:
        return values(await self.snapshot())["memory"].get(npc_id, empty_memory())

    async def question(self) -> Question | None:
        return question(await self.snapshot())

    async def play(self, action: Action, words: str = "") -> Outcome:
        """One turn; `RefusedError` while a question waits for its answer."""
        await self.check_no_question()
        return await self.run(TurnInput(action=action_json(action), words=words))

    async def say(self, words: str) -> Outcome:
        """A free line to the NPC Graves talks to; the models decide what it means."""
        await self.check_no_question()
        return await self.run(TurnInput(action=None, words=words))

    async def check_no_question(self) -> None:
        if (waiting := await self.question()) is not None:
            raise RefusedError(f"answer first: {', '.join(ANSWERS[waiting['kind']])}")

    async def answer(self, choice: Choice) -> Outcome:
        """Answer the question the game waits on; `RefusedError` if this is not an answer."""
        waiting = await self.question()
        if waiting is None:
            raise RefusedError("nothing to answer now")
        if choice not in ANSWERS[waiting["kind"]]:
            raise RefusedError(f"answer {' or '.join(ANSWERS[waiting['kind']])}")
        return await self.run(Command(resume=choice))

    async def run(self, given: TurnInput | Command[Choice]) -> Outcome:
        before = await self.state()
        with turn_span(self.games.tracer, self.thread_id) as span:
            await self.games.graph.ainvoke(given, self.config, context=self.games.context)
            snapshot = await self.snapshot()
            turn = values(snapshot)
            span.set_attribute(TURN_ATTRIBUTE, turn_number(turn))
        action = turn["action"]
        outcome = Outcome(
            before=case_state(turn["before"]) if turn["before"] is not None else before,
            after=case_state(turn["state"]),
            action=action_of(action) if action is not None else None,
            reply=turn["reply"],
            refused=turn["refused"],
            question=question(snapshot),
            understood=turn.get("understood"),
            words=turn["words"],
            turn=turn_number(turn),
        )
        if self.games.telemetry is not None:
            self.games.telemetry.record(self.games.case, self.thread_id, outcome)
        return outcome

    async def settle(self) -> None:
        """Finish a turn that stopped half-way, as when the game was closed during the model's
        reply, or reach the question of a loaded save. It records no events: the turn that
        stopped half-way has lost its outcome."""
        snapshot = await self.snapshot()
        if snapshot.next and question(snapshot) is None:
            with turn_span(self.games.tracer, self.thread_id) as span:
                await self.games.graph.ainvoke(None, self.config, context=self.games.context)
                span.set_attribute(TURN_ATTRIBUTE, turn_number(values(await self.snapshot())))


class Games:
    """Every game of one case in the saves; with `telemetry`, every turn is traced and its
    events recorded."""

    def __init__(
        self, context: TurnContext, saves: Saves, telemetry: Telemetry | None = None
    ) -> None:
        self.context = context
        self.saves = saves
        self.telemetry = telemetry
        self.graph = turn_graph(saves.checkpointer)

    @property
    def case(self) -> Case:
        return self.context.case

    @property
    def tracer(self) -> Tracer:
        return NO_TRACER if self.telemetry is None else self.telemetry.tracer

    async def new(self, seed: int) -> Game:
        return await self.start(first_turn_state(self.case, seed))

    async def last(self) -> Game | None:
        """The game played last, to continue it; `SaveError` if the case no longer fits it."""
        thread_id = await self.saves.latest_thread(self.case.manifest.id)
        if thread_id is None:
            return None
        game = Game(self, thread_id)
        snapshot = await game.snapshot()
        if not snapshot.values:
            return None
        self.check(snapshot.values)
        self.begin(game, turn_number(values(snapshot)), loaded_from=None)
        await game.settle()
        return game

    async def save(self, game: Game, slot: int) -> None:
        """Save to a slot, also while a deal waits for its answer; not during an accusation,
        which closes the case either way."""
        snapshot = await game.snapshot()
        waiting = question(snapshot)
        if waiting is not None and waiting["kind"] == "accusation":
            raise RefusedError("confirm or go back before saving")
        checkpoint_id = snapshot.config.get("configurable", {}).get("checkpoint_id")
        if not isinstance(checkpoint_id, str):
            raise RefusedError("nothing to save yet")
        await self.saves.put_slot(self.case.manifest.id, slot, game.thread_id, checkpoint_id)

    async def load(self, slot: int) -> Game:
        """The game of the slot, in a new thread; `SaveError` if the slot is empty or the case
        no longer fits it."""
        saved = await self.saves.slot(self.case.manifest.id, slot)
        if saved is None:
            raise SaveError(f"slot {slot} is empty")
        config: RunnableConfig = {
            "configurable": {"thread_id": saved.thread_id, "checkpoint_id": saved.checkpoint_id}
        }
        snapshot = await self.graph.aget_state(config)
        if not snapshot.values:
            raise SaveError(f"slot {slot} points at a game that is gone")
        self.check(snapshot.values)
        return await self.start(cast(TurnState, snapshot.values), loaded_from=saved.thread_id)

    async def start(self, turn: TurnState, loaded_from: str | None = None) -> Game:
        """A new thread from `turn`, as if a turn had just ended there: a deal on offer is
        asked about again."""
        game = Game(self, await self.saves.new_thread(self.case.manifest.id))
        await self.graph.aupdate_state(game.config, dict(turn), as_node="finalize")
        self.begin(game, turn_number(turn), loaded_from)
        await game.settle()
        return game

    def begin(self, game: Game, turn: int, loaded_from: str | None) -> None:
        """The telemetry's session for a game started, loaded or continued."""
        if self.telemetry is not None:
            language = self.context.language
            self.telemetry.start(self.case, language, game.thread_id, turn, loaded_from)

    def check(self, saved: dict[str, object]) -> None:
        problems = save_problems(self.case, saved)
        if problems:
            raise SaveError(
                f"This save no longer fits the case '{self.case.manifest.id}', which has "
                f"changed since: {'; '.join(problems)}."
            )


def save_problems(case: Case, saved: dict[str, object]) -> list[str]:
    """Why a saved game cannot go on in the case as it is now: ids the case no longer has.
    Texts and lore may change freely; they are not in the save."""
    try:
        state = CaseState.model_validate(saved.get("state"))
    except ValidationError as exc:
        return [f"the saved state does not load: {exc.errors()[0]['msg']}"]
    hotspots = {hotspot.id for scene in case.scenes.values() for hotspot in scene.hotspots}
    facts = {fact.id for npc in case.npcs.values() for fact in npc.facts}
    deals = {deal.id for npc in case.npcs.values() for deal in npc.deals}
    memory = saved.get("memory")
    remembered = set(cast(dict[str, object], memory)) if isinstance(memory, dict) else set()
    checks: list[tuple[str, Set[str], Set[str]]] = [
        ("scene", {state.scene} | state.visited | set(state.closed), set(case.scenes)),
        (
            "NPC",
            set(state.trust) | set(state.pressure) | set(state.refusing) | remembered,
            set(case.npcs),
        ),
        (
            "evidence",
            state.notebook | state.collected | set(state.cited.values()),
            set(case.evidence),
        ),
        ("object", set(state.examined), hotspots),
        ("fact", set(state.revealed), facts),
        ("deal", state.answered | offered(saved), deals),
    ]
    if state.talking_to is not None:
        checks.append(("NPC", {state.talking_to}, set(case.npcs)))
    if state.accused is not None:
        checks.append(("suspect", {state.accused}, set(case.npcs) | {SUICIDE}))
    problems = [
        f"no {kind} '{missing}'"
        for kind, saved_ids, known in checks
        for missing in sorted(saved_ids - known)
    ]
    problems += [
        f"NPC '{npc}' is missing from the save" for npc in sorted(set(case.npcs) - set(state.trust))
    ]
    return problems


def offered(saved: dict[str, object]) -> set[str]:
    """The deal a save waits on an answer for, if any."""
    offer = saved.get("offer")
    deal = cast(dict[str, object], offer).get("deal") if isinstance(offer, dict) else None
    return {deal} if isinstance(deal, str) else set()


def values(snapshot: StateSnapshot) -> TurnState:
    return cast(TurnState, snapshot.values)


def question(snapshot: StateSnapshot) -> Question | None:
    """The question an interrupt waits on, if any."""
    for interrupt in snapshot.interrupts:
        return cast(Question, interrupt.value)
    return None
