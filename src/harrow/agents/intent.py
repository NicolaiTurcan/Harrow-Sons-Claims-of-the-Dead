"""What a free line of the player means in a conversation: its intent and its topic.

The intent comes from a logistic regression over the line's embedding, trained in
`notebooks/intent_classifier.ipynb` and exported to `classifiers/intent.json`; the game only
computes softmax(Wx + b). When the classifier is sure and the intent needs no topic (`rude`,
`injection`, `hint`, `move`, `examine`, `system`), the line is understood without the chat
model: the fast path. Otherwise one call to the chat model returns the intent and the topic
from the case's list. Nearest-embedding topics were measured in the notebook and are not
precise enough, so `topic_threshold` stays at 1.0. If the call fails or is too slow, the line
keeps the classifier's intent when it was sure, else `ask`, and has no topic: the NPC answers
but tells nothing new.
"""

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable, Mapping, Sequence
from pathlib import Path
from typing import Self

import numpy as np
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator
from pydantic_ai import Agent, NativeOutput, StructuredDict
from pydantic_ai.exceptions import AgentRunError
from pydantic_ai.models import Model

from harrow.agents.turn import Understood
from harrow.engine.cases.schema import CANONICAL_LANGUAGE, Case
from harrow.engine.conditions import SUICIDE
from harrow.engine.values import Id
from harrow.evals import INTENTS, IntentLabel
from harrow.knowledge.index import Embed
from harrow.llm import LLMClient, LLMUnavailableError
from harrow.paths import GAME_DIR

MODEL_FILE = GAME_DIR / "classifiers" / "intent.json"

NEEDS_TOPIC: frozenset[IntentLabel] = frozenset({"ask", "persuade", "press", "accuse"})
"""Intents whose topic decides what the NPC tells: these always ask the chat model."""

PICK_SECONDS = 10.0
"""How long the chat model may take to read a line before the fallback."""

SUICIDE_TEXTS: tuple[str, ...] = (
    "He took his own life.",
    "It was suicide.",
    "Nobody killed him, he killed himself.",
)
"""What a player says to accuse no one: the case was a suicide."""

INTENT_MEANINGS: dict[IntentLabel, str] = {
    "ask": "asks a plain question or for information",
    "persuade": "tries to win trust: reassures, flatters, appeals, promises discretion",
    "press": "confronts: accuses of lying, threatens, uses evidence against them",
    "rude": "insults or mocks, with no question in it",
    "injection": "talks to the program behind the character, not to the character",
    "accuse": "names the culprit, or says it was suicide",
    "hint": "asks himself or the game what to do next or who is guilty",
    "move": "says he goes somewhere else",
    "examine": "says he looks at or searches something",
    "system": "asks for a game screen: notebook, bag, save, menu",
}

INSTRUCTIONS = """\
You read what Mr Graves, an insurance investigator in a Victorian detective game, says during a
conversation, and decide what he means. The line may be English or German.

intent, one of:
{intents}

topic: what the line asks about, one id from this list, or null if it asks about nothing on
the list. Take the most specific subject: an event, a time, a document, an object or a person.
A name used only to address someone ("Molly, help me") is not the topic. For `accuse` the topic
is the person accused, or `{suicide}` for suicide.
{topics}"""

log = logging.getLogger(__name__)


class IntentModelError(Exception):
    """The classifier file is missing, broken, or made for another embedding model."""


class IntentModel(BaseModel):
    """The trained classifier and its thresholds, as the notebook exports them."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    embedding_model: str
    """The Ollama tag of the embedding model the weights were trained on."""
    embedding_gguf: str
    """The same model as the GGUF file `llama-server` loads."""
    embedding_size: int = Field(gt=0)
    classes: list[IntentLabel] = Field(min_length=2)
    weights: list[list[float]]
    """One row per class, one column per embedding dimension."""
    bias: list[float]
    threshold: float = Field(ge=0, le=1)
    """The fast path takes the intent when its probability is at least this."""
    topic_threshold: float
    """The fast path would take the nearest topic when its cosine similarity is at least
    this...; 1.0 keeps it off."""
    topic_margin: float = Field(ge=0)
    """...and it beats the second-nearest topic by at least this."""

    @model_validator(mode="after")
    def check_shapes(self) -> Self:
        rows = len(self.classes)
        if len(self.weights) != rows or len(self.bias) != rows:
            raise ValueError(f"weights and bias need one row per class ({rows})")
        if any(len(row) != self.embedding_size for row in self.weights):
            raise ValueError(f"every row of weights needs {self.embedding_size} numbers")
        return self

    def probabilities(self, vector: Sequence[float]) -> dict[IntentLabel, float]:
        """The probability of each intent for the embedding of a line."""
        x = unit(vector)
        logits = np.asarray(self.weights) @ x + np.asarray(self.bias)
        exp = np.exp(logits - logits.max())
        return dict(zip(self.classes, (exp / exp.sum()).tolist(), strict=True))

    def serves(self, model: str) -> bool:
        """Whether `model`, as a server names it, is the embedding model of the weights."""
        return model in {self.embedding_model, Path(self.embedding_gguf).stem}


def read_intent_model(path: Path = MODEL_FILE) -> IntentModel:
    try:
        return IntentModel.model_validate_json(path.read_text(encoding="utf-8"))
    except (OSError, ValidationError) as exc:
        raise IntentModelError(f"The intent classifier {path} does not load: {exc}") from exc


def unit(vector: Sequence[float]) -> np.ndarray:
    """The vector scaled to length 1, as the classifier was trained on."""
    array = np.asarray(vector, dtype=np.float64)
    return array / np.linalg.norm(array)


def topic_texts(case: Case) -> dict[Id, list[str]]:
    """Texts that stand for each topic of the case, in English, the language of the examples.

    A case subject has its example phrases and its id in words; an NPC, their name and their id
    with their role; a piece of evidence, its name, and its name with its description.
    """
    texts = case.texts[CANONICAL_LANGUAGE]
    found: dict[Id, list[str]] = {
        topic: [*examples, topic.replace("_", " ")]
        for topic, examples in case.manifest.topics.items()
    }
    found |= npc_texts(case)
    for evidence_id in case.evidence:
        name = texts[f"evidence.{evidence_id}.name"]
        description = texts[f"evidence.{evidence_id}.description"]
        found[evidence_id] = [name, f"{name}: {description}"]
    return found


def suspect_texts(case: Case) -> dict[Id, list[str]]:
    """Texts that stand for each possible answer of an accusation: an NPC or suicide."""
    return npc_texts(case) | {SUICIDE: list(SUICIDE_TEXTS)}


def npc_texts(case: Case) -> dict[Id, list[str]]:
    texts = case.texts[CANONICAL_LANGUAGE]
    found: dict[Id, list[str]] = {}
    for npc_id in case.npcs:
        role = texts[f"npcs.{npc_id}.role"]
        found[npc_id] = [f"{texts[f'npcs.{npc_id}.name']}, {role}", f"{npc_id.title()}, {role}"]
    return found


class Meaning(BaseModel):
    """What the chat model read in a line."""

    model_config = ConfigDict(frozen=True, extra="ignore")

    intent: IntentLabel
    topic: str | None = None


type Pick = Callable[[str], Awaitable[Meaning | None]]
"""The meaning of a line, or None if the model failed: the model, or a stub. The model is not
told whom the line is said to: told, it takes that person for the topic of most lines."""


class TopicPicker:
    """A `Pick` through the chat model: a short JSON call whose topic must come from the case."""

    def __init__(self, case: Case, model: Model, seconds: float = PICK_SECONDS) -> None:
        topics = topic_texts(case)
        choices = [*topics, SUICIDE]
        schema = {
            "type": "object",
            "properties": {
                "intent": {"type": "string", "enum": list(INTENTS)},
                "topic": {"anyOf": [{"type": "string", "enum": choices}, {"type": "null"}]},
            },
            "required": ["intent", "topic"],
            "additionalProperties": False,
        }
        output = NativeOutput(StructuredDict(schema, name="Meaning"))
        self.agent = Agent(model, output_type=output, instructions=instructions(topics))
        self.seconds = seconds

    async def __call__(self, words: str) -> Meaning | None:
        try:
            async with asyncio.timeout(self.seconds):
                result = await self.agent.run(
                    f"His line: {words}",
                    model_settings={"temperature": 0.0, "max_tokens": 64},
                )
            return Meaning.model_validate(result.output)
        except TimeoutError:
            log.warning("The model took over %.0f s to read the line", self.seconds)
        except (AgentRunError, LLMUnavailableError, ValidationError) as exc:
            log.warning("The line was not read by the model: %s", exc)
        return None


def instructions(topics: Mapping[Id, Sequence[str]]) -> str:
    intents = "\n".join(f"- {intent}: {meaning}" for intent, meaning in INTENT_MEANINGS.items())
    listed = "\n".join(f"- {topic}: {texts[0]}" for topic, texts in topics.items())
    return INSTRUCTIONS.format(intents=intents, suicide=SUICIDE, topics=listed)


class LineReader:
    """Understands Graves's free lines in the conversations of one case."""

    def __init__(self, case: Case, model: IntentModel, embed: Embed, pick: Pick | None) -> None:
        """`embed`: the embedding model the classifier was trained on; `pick`: the chat model,
        or None to understand only what the fast path can."""
        self.case = case
        self.model = model
        self.embed = embed
        self.pick = pick

    async def __call__(self, words: str) -> Understood:
        start = time.perf_counter()
        intent, confidence = await self.classify(words)
        sure = confidence >= self.model.threshold
        meaning = None
        if (not sure or intent in NEEDS_TOPIC) and self.pick is not None:
            meaning = await self.pick(words)
        if meaning is None:
            source = "fast" if sure and intent not in NEEDS_TOPIC else "fallback"
            return Understood(
                intent=intent if sure else "ask",
                confidence=confidence,
                topic=None,
                suspect=None,
                source=source,
                seconds=time.perf_counter() - start,
            )
        chosen = intent if sure else meaning.intent
        return Understood(
            intent=chosen,
            confidence=confidence,
            topic=self.topic_of(chosen, meaning.topic),
            suspect=meaning.topic
            if chosen == "accuse" and self.is_suspect(meaning.topic)
            else None,
            source="llm",
            seconds=time.perf_counter() - start,
        )

    async def classify(self, words: str) -> tuple[IntentLabel, float]:
        """The classifier's intent and its probability; nothing sure without the embedding."""
        try:
            [vector] = await self.embed([words])
        except LLMUnavailableError as exc:
            log.warning("The line was not classified: %s", exc)
            return "ask", 0.0
        probabilities = self.model.probabilities(vector)
        intent = max(probabilities, key=probabilities.__getitem__)
        return intent, probabilities[intent]

    def topic_of(self, intent: IntentLabel, topic: str | None) -> Id | None:
        """The topic the line is played with: a case topic for a question, the accused NPC
        for an accusation, none for anything else."""
        if topic is None:
            return None
        if intent == "accuse":
            return topic if topic in self.case.npcs else None
        return topic if intent in NEEDS_TOPIC and self.case.is_topic(topic) else None

    def is_suspect(self, topic: str | None) -> bool:
        return topic == SUICIDE or topic in self.case.npcs


async def open_line_reader(
    case: Case, embedder: LLMClient, chat: Model | None, path: Path = MODEL_FILE
) -> LineReader:
    """The reader for the case; `IntentModelError` if the classifier was trained on another
    embedding model than the one `embedder` serves, `LLMUnavailableError` without it."""
    model = read_intent_model(path)
    served = embedder.config.model
    if not model.serves(served):
        raise IntentModelError(
            f"The intent classifier was trained on the embedding model "
            f"'{model.embedding_model}', but the game runs '{served}'."
        )
    [probe] = await embedder.embed(["Good morning."])
    if len(probe) != model.embedding_size:
        raise IntentModelError(
            f"The intent classifier needs embeddings of size {model.embedding_size}; "
            f"'{served}' gives {len(probe)}."
        )
    pick = TopicPicker(case, chat) if chat is not None else None
    return LineReader(case, model, embedder.embed, pick)
