"""What the turn graph and its workers share: what a run needs, and its state in plain types.

The state is checkpointed after every node, so it holds only JSON-like values: a `CaseState` is
kept as its JSON form, an action too. The checkpoint then never needs pickle or a list of
allowed classes, and an old save can be checked against the case before it is loaded.
"""

from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass
from typing import Literal, TypedDict

from pydantic import TypeAdapter

from harrow.agents.memory import Summarize
from harrow.agents.npc_prompt import Emotion, NpcTurn, Spoken
from harrow.engine.actions import Action
from harrow.engine.cases.schema import CANONICAL_LANGUAGE, Case
from harrow.engine.state import CaseState
from harrow.engine.values import Id
from harrow.evals import IntentLabel
from harrow.knowledge.chunks import Chunk
from harrow.knowledge.retrieval import LoreSearch, Route

type Json = dict[str, object]
"""A JSON object: a `CaseState` or an action in the graph state."""

type Speak = Callable[[NpcTurn, Sequence[Chunk]], Awaitable[Spoken]]
"""The NPC's checked line for a turn and the lore found for it: the model, or a stub."""

ACTION = TypeAdapter[Action](Action)


class Understood(TypedDict):
    """What a free line of Graves means, and how that was decided."""

    intent: IntentLabel
    confidence: float
    """The classifier's probability for its own best intent, which may differ from `intent`."""
    topic: Id | None
    """The topic the line is played with."""
    suspect: Id | None
    """For `accuse`: the NPC accused, or `suicide`."""
    source: Literal["fast", "llm", "fallback"]
    """The classifier alone; with the chat model; or without it, after it failed."""
    seconds: float


type Understand = Callable[[str], Awaitable[Understood]]
"""The meaning of a free line in a conversation: the classifier and the model, or a stub."""


@dataclass(frozen=True)
class TurnContext:
    """What every run of the graph needs and nothing saves: the case and the models.

    Without `speak` the NPCs do not talk: the engine still plays every turn. Without
    `understand` a free line, with no action, is refused.
    """

    case: Case
    language: str = CANONICAL_LANGUAGE
    speak: Speak | None = None
    lore: LoreSearch | None = None
    summarize: Summarize | None = None
    understand: Understand | None = None


class Found(TypedDict):
    """A lore chunk a search returned."""

    id: str
    score: float


class FoundChunk(TypedDict):
    file: str
    section: str
    score: float


class LoreReport(TypedDict):
    """What the lore search did for a line, for the log and the developer console."""

    route: Route
    queries: list[str]
    best: float | None
    """Score of the best hit of the last search, good enough or not."""
    used: list[FoundChunk]
    """The chunks that went into the prompt."""


class Reply(TypedDict):
    """The NPC's line, as the interface shows it."""

    npc: Id
    text: str
    emotion: Emotion
    notes: list[str]
    """Notebook entries for the facts of this turn, shown only when the model failed."""
    failure: str | None
    retries: int
    """Lines the checks sent back to the model, for the telemetry."""
    lore: LoreReport | None


class DealQuestion(TypedDict):
    kind: Literal["deal"]
    npc: Id
    deal: Id


class AccusationQuestion(TypedDict):
    kind: Literal["accusation"]
    accusation: Json


type Question = DealQuestion | AccusationQuestion
"""What the graph waits for the player to answer before the game goes on."""


def as_json(state: CaseState) -> Json:
    return state.model_dump(mode="json")


def case_state(json: Json) -> CaseState:
    return CaseState.model_validate(json)


def action_json(action: Action) -> Json:
    return action.model_dump(mode="json", exclude_defaults=True)


def action_of(json: Json) -> Action:
    return ACTION.validate_python(json)
