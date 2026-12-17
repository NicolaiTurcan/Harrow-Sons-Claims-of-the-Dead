"""The `npc_worker` subgraph: a line to an NPC, or evidence shown, from the rules to the reply.

    apply_rules → route_retrieval ─ direct ──────────────────────────────┐
                        └ retrieve → retrieve → critique ─ good enough ──┤
                                         ▲          └ weak ─ rewrite_query
                                         └───────────────────────┘       ▼
                                                                  generate_reply

The engine plays the turn first, so the model only words what the rules decided. A weak search
gets one rewritten query and one more search, never more. Without a model the worker stops after
the rules; without the embedding model the NPC replies without lore.
"""

import logging
from typing import Literal, NotRequired, TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.runtime import Runtime

from harrow.agents.memory import Memory, Said, empty_memory, exchanges
from harrow.agents.npc_prompt import HERO, HISTORY_LINES, NpcTurn, lore_subject, npc_name
from harrow.agents.turn import (
    Found,
    FoundChunk,
    Json,
    LoreReport,
    Reply,
    TurnContext,
    action_of,
    as_json,
    case_state,
)
from harrow.engine.actions import Present, RefusedError, Talk, act
from harrow.engine.values import Id
from harrow.knowledge.index import Hit
from harrow.knowledge.retrieval import LoreSearch, Route, is_small_talk, query_for
from harrow.llm import LLMUnavailableError
from harrow.telemetry.tracing import traced, traced_async

log = logging.getLogger(__name__)


class WorkerState(TypedDict):
    # Shared with the turn graph.
    action: Json
    words: str
    before: Json
    state: Json
    memory: dict[Id, Memory]
    reply: Reply | None
    refused: str | None
    # The worker's own, new on every turn.
    route: NotRequired[Route | None]
    """None when there is no lore to search."""
    queries: NotRequired[list[str]]
    found: NotRequired[list[Found]]
    """The last search, best first."""
    failed: NotRequired[bool]
    """The embedding model did not answer: no more searches."""
    best: NotRequired[float | None]
    again: NotRequired[bool]
    """Whether to search once more, with the query rewritten."""


class WorkerUpdate(TypedDict, total=False):
    state: Json
    memory: dict[Id, Memory]
    reply: Reply | None
    refused: str | None
    route: Route | None
    queries: list[str]
    found: list[Found]
    failed: bool
    best: float | None
    again: bool


type Context = Runtime[TurnContext]


def apply_rules(state: WorkerState, runtime: Context) -> WorkerUpdate:
    case = runtime.context.case
    try:
        after = act(case, case_state(state["state"]), action_of(state["action"]))
    except RefusedError as exc:
        return {"refused": str(exc)}
    return {"state": as_json(after)}


def after_rules(state: WorkerState, runtime: Context) -> Literal["route_retrieval", "__end__"]:
    """The model speaks only for a line it can answer: not refused, not rude, with words."""
    action = action_of(state["action"])
    rude = isinstance(action, Talk) and action.talk.tactic == "rude"
    answerable = state["refused"] is None and not rude and bool(state["words"].strip())
    return "route_retrieval" if answerable and runtime.context.speak is not None else "__end__"


def route_retrieval(state: WorkerState, runtime: Context) -> WorkerUpdate:
    """Small talk needs no lore; anything else searches with the words and their subject."""
    if runtime.context.lore is None:
        return {"route": None}
    if is_small_talk(state["words"]):
        return {"route": "direct"}
    query = query_for(state["words"], lore_subject(npc_turn(state, runtime.context)))
    return {"route": "retrieve", "queries": [query]}


def after_route(state: WorkerState) -> Literal["retrieve", "generate_reply"]:
    return "retrieve" if state.get("queries") else "generate_reply"


async def retrieve(state: WorkerState, runtime: Context) -> WorkerUpdate:
    lore = needed(runtime.context.lore)
    queries = state.get("queries", [])
    try:
        found = await lore.search(queries[-1], listener_of(state))
    except LLMUnavailableError as exc:
        log.warning("No lore for %s: %s", listener_of(state), exc)
        return {"found": [], "failed": True}
    return {"found": [Found(id=hit.chunk.id, score=hit.score) for hit in found]}


def critique(state: WorkerState, runtime: Context) -> WorkerUpdate:
    """A weak best hit gets one more try with a rewritten query, if the model can rewrite."""
    lore = needed(runtime.context.lore)
    found = hits(lore, state.get("found", []))
    first = len(state.get("queries", [])) == 1
    can_retry = first and lore.rewrite is not None and not state.get("failed", False)
    return {
        "best": found[0].score if found else None,
        "again": can_retry and not lore.good(found),
    }


def after_critique(state: WorkerState) -> Literal["rewrite_query", "generate_reply"]:
    return "rewrite_query" if state.get("again") else "generate_reply"


async def rewrite_query(state: WorkerState, runtime: Context) -> WorkerUpdate:
    rewrite = needed(needed(runtime.context.lore).rewrite)
    queries = state.get("queries", [])
    memory = state["memory"].get(listener_of(state), empty_memory())
    recent = [f"{said['speaker']}: {said['text']}" for said in memory["lines"][-HISTORY_LINES:]]
    better = await rewrite(queries[-1], recent)
    if better is None:
        return {"again": False}
    return {"route": "iterative", "queries": [*queries, better], "again": True}


def after_rewrite(state: WorkerState) -> Literal["retrieve", "generate_reply"]:
    return "retrieve" if state.get("again") else "generate_reply"


async def generate_reply(state: WorkerState, runtime: Context) -> WorkerUpdate:
    """The NPC's line through the model, drawing on the lore good enough to use."""
    context = runtime.context
    speak = needed(context.speak)
    turn = npc_turn(state, context)
    lore = context.lore
    used = lore.chosen(hits(lore, state.get("found", []))) if lore is not None else ()
    spoken = await speak(turn, [hit.chunk for hit in used])
    route = state.get("route")
    report: LoreReport | None = None
    if route is not None:
        chunks = [
            FoundChunk(file=h.chunk.file, section=h.chunk.section, score=h.score) for h in used
        ]
        report = LoreReport(
            route=route, queries=state.get("queries", []), best=state.get("best"), used=chunks
        )
    reply = Reply(
        npc=turn.npc_id,
        text=spoken.text,
        emotion=spoken.emotion,
        notes=list(spoken.notes),
        failure=spoken.failure,
        retries=spoken.retries,
        lore=report,
    )
    memory = state["memory"].get(turn.npc_id, empty_memory())
    lines = [
        *memory["lines"],
        Said(speaker=HERO, text=turn.words),
        Said(speaker=npc_name(context.case, turn.npc_id), text=spoken.text),
    ]
    return {"reply": reply, "memory": {**state["memory"], turn.npc_id: {**memory, "lines": lines}}}


def needed[T](model: T | None) -> T:
    """A model that the edges route to this node only with."""
    if model is None:
        raise RuntimeError("the npc_worker took a route that needs a model it does not have")
    return model


def hits(lore: LoreSearch, found: list[Found]) -> list[Hit]:
    return [Hit(lore.index.chunk(each["id"]), each["score"]) for each in found]


def listener_of(state: WorkerState) -> Id:
    match action_of(state["action"]):
        case Talk(talk=line):
            return line.npc
        case Present(present=shown):
            return shown.npc
        case other:
            raise ValueError(f"the npc_worker got {other}")


def npc_turn(state: WorkerState, context: TurnContext) -> NpcTurn:
    npc_id = listener_of(state)
    memory = state["memory"].get(npc_id, empty_memory())
    match action_of(state["action"]):
        case Present(present=shown):
            shown_id, topic = shown.evidence, None
        case Talk(talk=line):
            shown_id, topic = None, line.topic
        case _:
            shown_id, topic = None, None
    return NpcTurn(
        case=context.case,
        npc_id=npc_id,
        before=case_state(state["before"]),
        after=case_state(state["state"]),
        words=state["words"],
        language=context.language,
        shown=shown_id,
        history=exchanges(memory["lines"]),
        topic=topic,
        summary=memory["summary"],
    )


def npc_worker() -> CompiledStateGraph[WorkerState, TurnContext]:
    graph = StateGraph(WorkerState, context_schema=TurnContext)
    graph.add_node(traced(apply_rules))
    graph.add_node(traced(route_retrieval))
    graph.add_node(traced_async(retrieve))
    graph.add_node(traced(critique))
    graph.add_node(traced_async(rewrite_query))
    graph.add_node(traced_async(generate_reply))
    graph.add_edge(START, "apply_rules")
    graph.add_conditional_edges("apply_rules", after_rules)
    graph.add_conditional_edges("route_retrieval", after_route)
    graph.add_edge("retrieve", "critique")
    graph.add_conditional_edges("critique", after_critique)
    graph.add_conditional_edges("rewrite_query", after_rewrite)
    graph.add_edge("generate_reply", END)
    return graph.compile(name="npc_worker")
