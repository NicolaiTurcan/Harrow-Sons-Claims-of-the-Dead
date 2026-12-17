"""The graph of one turn: an action in; the new state, the NPC's line and any question out.

    dispatch → understand ─┬─ scene_worker ──┐
                           ├─ npc_worker ────┼─► remember → finalize ─┬─► END
                           ├─ accuse_pause ──┘        ▲               └─► deal_pause
                           └─ (refused) ──────────────┤
                                                      └───────────────────────┘

- `understand` turns a free line, words with no action, into a line of dialogue to the NPC
  Graves talks to: the intent classifier and the chat model pick its tactic and topic (see
  `harrow.agents.intent`). An action chosen in the interface passes through unchanged.
- The kind of action picks the worker: moving, examining, taking and putting back go to
  `scene_worker` (the engine only); a line or evidence shown goes to `npc_worker` (the engine,
  the lore and the model, see `harrow.agents.npc_worker`); the accusation waits for the player
  to confirm it, because it closes the case.
- `remember` writes the NPC's summary when Graves leaves them.
- `finalize` looks for a deal on offer; `deal_pause` waits for "accept" or "decline" before the
  game goes on.

A pause is LangGraph's `interrupt`: the thread waits, saved, until `Command(resume=...)`. On
resume the paused node runs again from its start, so the engine's work in it is a pure function
of the state: it gives the same result twice and applies nothing on its own.

Each playthrough is a thread; its checkpoint after each turn is the autosave.
"""

from typing import Literal, TypedDict

import langsmith
from langgraph.graph import START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.runtime import Runtime
from langgraph.types import Checkpointer, interrupt

from harrow.agents.memory import Memory, exchanges, needs_summary
from harrow.agents.npc_prompt import npc_name
from harrow.agents.npc_worker import npc_worker
from harrow.agents.turn import (
    AccusationQuestion,
    DealQuestion,
    Json,
    Reply,
    TurnContext,
    Understood,
    action_json,
    action_of,
    as_json,
    case_state,
)
from harrow.engine.actions import (
    Accept,
    Accuse,
    Decline,
    Line,
    Present,
    RefusedError,
    Talk,
    act,
)
from harrow.engine.cases.schema import Case
from harrow.engine.choices import is_possible
from harrow.engine.state import CaseState
from harrow.engine.values import Id
from harrow.telemetry.tracing import traced, traced_async

# LangGraph brings LangSmith, which sends traces to the cloud when an environment variable asks
# for it. The game is offline: no variable on a player's machine may switch that on.
langsmith.configure(enabled=False)

type Choice = Literal["accept", "decline", "confirm", "back"]
"""An answer to a question: a deal is accepted or declined, an accusation confirmed or not."""


class TurnInput(TypedDict):
    """What the player does on a turn: an action, or with None a free line of `words`."""

    action: Json | None
    words: str


class TurnState(TypedDict):
    state: Json
    """The `CaseState` after the last turn."""
    turn: int
    """Turns played in this game; the answer to a question belongs to the turn that asked it.
    Saves made before it was counted lack it."""
    memory: dict[Id, Memory]
    action: Json | None
    """The action of this turn."""
    words: str
    """Graves's own words with a line or evidence shown; empty without them."""
    understood: Understood | None
    """What a free line of this turn was taken to mean."""
    before: Json | None
    """The `CaseState` before this turn's action, for the report."""
    reply: Reply | None
    refused: str | None
    """Why the engine refused the action; the state is unchanged then."""
    offer: DealQuestion | None
    """The deal on offer, which the game asks about before anything else."""


class TurnUpdate(TypedDict, total=False):
    state: Json
    turn: int
    memory: dict[Id, Memory]
    action: Json | None
    words: str
    understood: Understood | None
    before: Json | None
    reply: Reply | None
    refused: str | None
    offer: DealQuestion | None


type Context = Runtime[TurnContext]


def first_turn_state(case: Case, seed: int) -> TurnState:
    """A new game: the case's first state, nobody remembers anything yet."""
    state = case.first_state(seed)
    return TurnState(
        state=as_json(state),
        turn=0,
        memory={},
        action=None,
        words="",
        understood=None,
        before=None,
        reply=None,
        refused=None,
        offer=offer_now(case, state),
    )


def dispatch(state: TurnState) -> TurnUpdate:
    return {
        "turn": turn_number(state) + 1,
        "before": state["state"],
        "reply": None,
        "refused": None,
        "understood": None,
    }


def turn_number(state: TurnState) -> int:
    """The turns played so far; 0 in a save made before they were counted."""
    return state.get("turn", 0)


async def understand(state: TurnState, runtime: Context) -> TurnUpdate:
    """A free line becomes a line of dialogue to the NPC Graves is talking to."""
    if state["action"] is not None:
        return {}
    listener = case_state(state["state"]).talking_to
    read = runtime.context.understand
    if read is None:
        return {"refused": "a free line needs the models"}
    if listener is None:
        return {"refused": "Graves is talking to nobody: choose whom to talk to first"}
    if not state["words"].strip():
        return {"refused": "Graves says nothing"}
    understood = await read(state["words"])
    return {"action": action_json(line_action(understood, listener)), "understood": understood}


def line_action(understood: Understood, listener: Id) -> Talk:
    """How the engine plays a free line (ROADMAP, stage 3, the intent classifier, decision 6):
    a tactic with its topic; an injection as a rude line; an accusation as a press on the
    accused; anything else as a question with no topic."""
    match understood["intent"]:
        case "ask" | "persuade" | "press" as tactic:
            line = Line(npc=listener, topic=understood["topic"], tactic=tactic)
        case "rude" | "injection":
            line = Line(npc=listener, tactic="rude")
        case "accuse":
            line = Line(npc=listener, topic=understood["topic"], tactic="press")
        case _:
            line = Line(npc=listener)
    return Talk(talk=line)


def after_understand(
    state: TurnState,
) -> Literal["scene_worker", "npc_worker", "accuse_pause", "remember"]:
    return "remember" if state["refused"] is not None else to_worker(state)


def to_worker(state: TurnState) -> Literal["scene_worker", "npc_worker", "accuse_pause"]:
    match action_of(needed_action(state)):
        case Talk() | Present():
            return "npc_worker"
        case Accuse():
            return "accuse_pause"
        case _:
            return "scene_worker"


def scene_worker(state: TurnState, runtime: Context) -> TurnUpdate:
    """Moving, examining, taking and putting back: the engine alone."""
    try:
        after = act(
            runtime.context.case, case_state(state["state"]), action_of(needed_action(state))
        )
    except RefusedError as exc:
        return {"refused": str(exc)}
    return {"state": as_json(after)}


def accuse_pause(state: TurnState, runtime: Context) -> TurnUpdate:
    """The accusation closes the case, so the player confirms it first; going back changes
    nothing and costs no time."""
    action = needed_action(state)
    try:
        after = act(runtime.context.case, case_state(state["state"]), action_of(action))
    except RefusedError as exc:
        return {"refused": str(exc)}
    accusation = action["accuse"]
    if not isinstance(accusation, dict):
        raise TypeError(f"an accusation is a mapping, not {accusation!r}")
    choice: Choice = interrupt(AccusationQuestion(kind="accusation", accusation=accusation))
    return {"state": as_json(after)} if choice == "confirm" else {}


async def remember(state: TurnState, runtime: Context) -> TurnUpdate:
    """When Graves leaves an NPC, the model sums up their talk. Without the model, or if the
    call fails, the NPC keeps only the lines."""
    summarize = runtime.context.summarize
    left = conversation_left(state)
    if summarize is None or left is None:
        return {}
    memory = state["memory"][left]
    name = npc_name(runtime.context.case, left)
    summary = await summarize(
        name, memory["summary"], exchanges(memory["lines"][memory["summarized"] :])
    )
    if summary is None:
        return {}
    remembered = Memory(lines=memory["lines"], summary=summary, summarized=len(memory["lines"]))
    return {"memory": {**state["memory"], left: remembered}}


def conversation_left(state: TurnState) -> Id | None:
    """The NPC whose conversation this turn ended, if there is anything new to remember."""
    before = state["before"]
    if before is None:
        return None
    talking_to = case_state(before).talking_to
    after = case_state(state["state"])
    if talking_to is None or talking_to == after.talking_to or after.accused is not None:
        return None
    return talking_to if needs_summary(state["memory"].get(talking_to)) else None


def finalize(state: TurnState, runtime: Context) -> TurnUpdate:
    return {"offer": offer_now(runtime.context.case, case_state(state["state"]))}


def after_finalize(state: TurnState) -> Literal["deal_pause", "__end__"]:
    return "deal_pause" if state["offer"] is not None else "__end__"


def offer_now(case: Case, state: CaseState) -> DealQuestion | None:
    """The first deal Graves can answer now, in the order of the NPC files."""
    for npc_id, npc in case.npcs.items():
        for deal in npc.deals:
            if is_possible(case, state, Accept(accept=deal.id)):
                return DealQuestion(kind="deal", npc=npc_id, deal=deal.id)
    return None


def deal_pause(state: TurnState, runtime: Context) -> TurnUpdate:
    """Nothing else happens until the player accepts or declines the deal on offer."""
    offer = state["offer"]
    if offer is None:
        raise RuntimeError("deal_pause runs only with a deal on offer")
    choice: Choice = interrupt(offer)
    deal = offer["deal"]
    action = Accept(accept=deal) if choice == "accept" else Decline(decline=deal)
    after = act(runtime.context.case, case_state(state["state"]), action)
    return {
        "before": state["state"],
        "state": as_json(after),
        "action": action_json(action),
        "words": "",
        "understood": None,
        "reply": None,
        "refused": None,
        "offer": None,
    }


def needed_action(state: TurnState) -> Json:
    action = state["action"]
    if action is None:
        raise RuntimeError("a turn starts with an action")
    return action


type TurnGraph = CompiledStateGraph[TurnState, TurnContext, TurnInput, TurnState]


def turn_graph(checkpointer: Checkpointer = None) -> TurnGraph:
    graph = StateGraph(TurnState, context_schema=TurnContext, input_schema=TurnInput)
    graph.add_node(traced(dispatch))
    graph.add_node(traced_async(understand))
    graph.add_node(traced(scene_worker))
    graph.add_node("npc_worker", npc_worker())
    graph.add_node(traced(accuse_pause))
    graph.add_node(traced_async(remember))
    graph.add_node(traced(finalize))
    graph.add_node(traced(deal_pause))
    graph.add_edge(START, "dispatch")
    graph.add_edge("dispatch", "understand")
    graph.add_conditional_edges("understand", after_understand)
    graph.add_edge("scene_worker", "remember")
    graph.add_edge("npc_worker", "remember")
    graph.add_edge("accuse_pause", "remember")
    graph.add_edge("remember", "finalize")
    graph.add_conditional_edges("finalize", after_finalize)
    graph.add_edge("deal_pause", "remember")
    return graph.compile(checkpointer=checkpointer, name="turn")
