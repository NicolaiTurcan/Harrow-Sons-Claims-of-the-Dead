import asyncio
import json
import math
from collections.abc import AsyncIterator, Sequence
from io import StringIO
from pathlib import Path

import pytest
from pydantic import ValidationError
from pydantic_ai.messages import ModelMessage, ModelResponse, TextPart
from pydantic_ai.models.function import AgentInfo, FunctionModel

from harrow.agents.intent import (
    MODEL_FILE,
    IntentModel,
    IntentModelError,
    LineReader,
    Meaning,
    TopicPicker,
    instructions,
    open_line_reader,
    suspect_texts,
    topic_texts,
)
from harrow.agents.npc_prompt import NpcTurn, Spoken
from harrow.agents.turn import TurnContext, Understood
from harrow.engine.actions import Line, Talk
from harrow.engine.cases.loader import load_case
from harrow.engine.cases.schema import Case
from harrow.engine.conditions import SUICIDE
from harrow.evals import INTENTS, IntentLabel
from harrow.game import Game, Games
from harrow.knowledge.chunks import Chunk
from harrow.llm import PROFILES, LLMClient, LLMConfig, LLMUnavailableError
from harrow.paths import CASES_DIR
from harrow.play_text import play_text
from harrow.saves import Saves, open_saves

CASES = sorted(path for path in CASES_DIR.iterdir() if (path / "case.yaml").is_file())
MANOR = Path(__file__).parent / "cases" / "manor"

# A four-dimensional classifier: each axis is one intent, sure far above the threshold.
ASK, RUDE, ACCUSE, PRESS = ([1.0 if i == axis else 0.0 for i in range(4)] for axis in range(4))
UNSURE = [1.0, 1.0, 1.0, 1.0]


def small_model(**changes: object) -> IntentModel:
    fields: dict[str, object] = {
        "embedding_model": "embedder",
        "embedding_gguf": "Embedder-Q8_0.gguf",
        "embedding_size": 4,
        "classes": ["ask", "rude", "accuse", "press"],
        "weights": [[10.0 if i == row else 0.0 for i in range(4)] for row in range(4)],
        "bias": [0.0] * 4,
        "threshold": 0.7,
        "topic_threshold": 1.0,
        "topic_margin": 0.0,
    }
    return IntentModel.model_validate(fields | changes)


@pytest.fixture(scope="module")
def manor() -> Case:
    return load_case(MANOR)


# ---------------------------------------------------------------- the exported model


def test_the_shipped_model_knows_every_intent_and_the_embedding_model_it_needs() -> None:
    model = IntentModel.model_validate_json(MODEL_FILE.read_text(encoding="utf-8"))

    assert sorted(model.classes) == sorted(INTENTS)
    for profile in PROFILES.values():
        assert model.serves(profile.ollama_embedding_model)
        assert model.serves(Path(profile.embedding_gguf_file).stem)  # as llama-server names it


@pytest.mark.parametrize(
    "changes",
    [
        {"weights": [[1.0] * 4]},  # one row for four classes
        {"bias": [0.0]},
        {"embedding_size": 5},  # rows shorter than the embedding
        {"classes": ["ask", "rude", "accuse", "shout"]},  # not an intent
    ],
)
def test_a_model_file_that_does_not_fit_together_is_refused(changes: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        small_model(**changes)


def test_probabilities_favour_the_class_whose_weights_point_like_the_line() -> None:
    model = small_model()

    near_ask = model.probabilities([3.0, 0.3, 0.0, 0.0])
    scaled = model.probabilities([30.0, 3.0, 0.0, 0.0])

    assert max(near_ask, key=near_ask.__getitem__) == "ask"
    assert math.isclose(sum(near_ask.values()), 1.0)
    assert near_ask == pytest.approx(scaled)  # the vector's length does not matter


@pytest.mark.parametrize("folder", CASES, ids=lambda path: path.name)
def test_every_topic_of_a_case_has_texts_and_nothing_else_does(folder: Path) -> None:
    case = load_case(folder)

    found = topic_texts(case)

    assert set(found) == {*case.npcs, *case.evidence, *case.manifest.topics}
    assert all(texts and all(text.strip() for text in texts) for texts in found.values())


@pytest.mark.parametrize("folder", CASES, ids=lambda path: path.name)
def test_an_accusation_can_name_any_npc_or_suicide(folder: Path) -> None:
    case = load_case(folder)

    assert set(suspect_texts(case)) == {*case.npcs, SUICIDE}


# ---------------------------------------------------------------- reading a line


class Embedder:
    """Stands in for the embedding model: a fixed vector for each line."""

    def __init__(self, vectors: dict[str, list[float]] | Exception) -> None:
        self.vectors = vectors

    async def __call__(self, texts: Sequence[str]) -> list[list[float]]:
        if isinstance(self.vectors, Exception):
            raise self.vectors
        return [self.vectors[text] for text in texts]


class Picker:
    """Stands in for the chat model: one meaning, or None as if it failed."""

    def __init__(self, meaning: Meaning | None) -> None:
        self.meaning = meaning
        self.calls: list[str] = []

    async def __call__(self, words: str) -> Meaning | None:
        self.calls.append(words)
        return self.meaning


def reader(case: Case, vector: list[float] | Exception, meaning: Meaning | None) -> LineReader:
    embed = Embedder(vector if isinstance(vector, Exception) else {"Words.": vector})
    return LineReader(case, small_model(), embed, Picker(meaning))


def picker_of(line_reader: LineReader) -> Picker:
    assert isinstance(line_reader.pick, Picker)
    return line_reader.pick


@pytest.mark.anyio
async def test_a_sure_line_that_needs_no_topic_never_asks_the_chat_model(manor: Case) -> None:
    read = reader(manor, RUDE, Meaning(intent="ask", topic="the_night"))

    understood = await read("Words.")

    assert (understood["intent"], understood["topic"], understood["source"]) == (
        "rude",
        None,
        "fast",
    )
    assert understood["confidence"] > 0.99
    assert picker_of(read).calls == []


@pytest.mark.anyio
async def test_a_question_takes_its_topic_from_the_chat_model_and_keeps_the_sure_intent(
    manor: Case,
) -> None:
    read = reader(manor, ASK, Meaning(intent="press", topic="the_night"))

    understood = await read("Words.")

    assert (understood["intent"], understood["topic"], understood["source"]) == (
        "ask",
        "the_night",
        "llm",
    )
    assert picker_of(read).calls == ["Words."]


@pytest.mark.anyio
async def test_an_unsure_line_takes_the_chat_models_intent(manor: Case) -> None:
    read = reader(manor, UNSURE, Meaning(intent="persuade", topic="widow"))

    understood = await read("Words.")

    assert (understood["intent"], understood["topic"]) == ("persuade", "widow")
    assert understood["confidence"] < small_model().threshold


@pytest.mark.parametrize(
    ("vector", "intent"),
    [(UNSURE, "ask"), (ASK, "ask"), (PRESS, "press")],
    ids=["unsure", "sure ask", "sure press"],
)
@pytest.mark.anyio
async def test_when_the_chat_model_fails_the_line_has_no_topic(
    manor: Case, vector: list[float], intent: IntentLabel
) -> None:
    understood = await reader(manor, vector, None)("Words.")

    assert (understood["intent"], understood["topic"], understood["source"]) == (
        intent,
        None,
        "fallback",
    )


@pytest.mark.anyio
async def test_without_the_embedding_model_the_chat_model_reads_the_line(manor: Case) -> None:
    read = reader(manor, LLMUnavailableError("down"), Meaning(intent="press", topic="the_night"))

    understood = await read("Words.")

    assert (understood["intent"], understood["topic"], understood["confidence"]) == (
        "press",
        "the_night",
        0.0,
    )


@pytest.mark.parametrize(
    "meaning",
    [
        Meaning(intent="ask", topic="the_weather"),  # not a topic of the case
        Meaning(intent="ask", topic=SUICIDE),  # an answer to an accusation, not a topic
        Meaning(intent="hint", topic="the_night"),  # a hint is played with no topic
    ],
)
@pytest.mark.anyio
async def test_a_topic_that_does_not_fit_is_dropped(manor: Case, meaning: Meaning) -> None:
    understood = await reader(manor, UNSURE, meaning)("Words.")

    assert understood["topic"] is None
    assert understood["suspect"] is None


@pytest.mark.parametrize(
    ("named", "topic", "suspect"),
    [("widow", "widow", "widow"), (SUICIDE, None, SUICIDE), ("the_night", None, None)],
)
@pytest.mark.anyio
async def test_an_accusation_names_its_suspect(
    manor: Case, named: str, topic: str | None, suspect: str | None
) -> None:
    read = reader(manor, ACCUSE, Meaning(intent="accuse", topic=named))

    understood = await read("Words.")

    assert (understood["intent"], understood["topic"], understood["suspect"]) == (
        "accuse",
        topic,
        suspect,
    )


# ---------------------------------------------------------------- the chat model's call


def answering(reply: dict[str, object] | Exception, delay: float = 0.0) -> FunctionModel:
    async def respond(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        await asyncio.sleep(delay)
        if isinstance(reply, Exception):
            raise reply
        return ModelResponse(parts=[TextPart(json.dumps(reply))])

    return FunctionModel(respond, profile={"supports_json_schema_output": True})


@pytest.mark.anyio
async def test_the_picker_returns_what_the_model_read(manor: Case) -> None:
    pick = TopicPicker(manor, answering({"intent": "press", "topic": "the_night"}))

    assert await pick("Where were you?") == Meaning(intent="press", topic="the_night")


@pytest.mark.parametrize(
    ("model", "seconds"),
    [
        (answering(LLMUnavailableError("No model server is running.")), 5.0),
        (answering({"intent": "dance", "topic": None}), 5.0),  # not an intent
        (answering({"intent": "ask", "topic": None}, delay=1.0), 0.01),  # too slow
    ],
    ids=["no server", "bad answer", "timeout"],
)
@pytest.mark.anyio
async def test_a_failed_or_slow_pick_gives_nothing(
    manor: Case, model: FunctionModel, seconds: float
) -> None:
    pick = TopicPicker(manor, model, seconds=seconds)

    assert await pick("Where were you?") is None


def test_the_model_is_told_every_topic_and_suicide(manor: Case) -> None:
    told = instructions(topic_texts(manor))

    for topic in [*topic_texts(manor), SUICIDE]:
        assert f"{topic}" in told


# ---------------------------------------------------------------- the embedding model it needs


class ServedEmbedder(LLMClient):
    """An embedding client whose server is never reached: vectors of a fixed size."""

    def __init__(self, model: str, size: int) -> None:
        super().__init__(LLMConfig(model=model))
        self.size = size

    async def embed(self, texts: Sequence[str]) -> list[list[float]]:
        return [[1.0] * self.size for _ in texts]


@pytest.mark.parametrize(
    ("served", "size", "error"),
    [("other-embedder", 4, "trained on the embedding model 'embedder'"), ("embedder", 8, "size 4")],
)
@pytest.mark.anyio
async def test_a_classifier_for_another_embedding_model_is_refused_clearly(
    manor: Case, tmp_path: Path, served: str, size: int, error: str
) -> None:
    path = tmp_path / "intent.json"
    path.write_text(small_model().model_dump_json(), encoding="utf-8")

    with pytest.raises(IntentModelError, match=error):
        await open_line_reader(manor, ServedEmbedder(served, size), None, path)


@pytest.mark.parametrize("served", ["embedder", "Embedder-Q8_0"], ids=["ollama", "llama-server"])
@pytest.mark.anyio
async def test_the_classifier_opens_with_its_own_embedding_model(
    manor: Case, tmp_path: Path, served: str
) -> None:
    path = tmp_path / "intent.json"
    path.write_text(small_model().model_dump_json(), encoding="utf-8")

    opened = await open_line_reader(manor, ServedEmbedder(served, 4), None, path)

    assert opened.model == small_model()


# ---------------------------------------------------------------- a free line in the game


class Understanding:
    """Stands in for the classifier and the chat model: one meaning for every line."""

    def __init__(
        self, intent: IntentLabel, topic: str | None = None, suspect: str | None = None
    ) -> None:
        self.understood = Understood(
            intent=intent,
            confidence=0.9,
            topic=topic,
            suspect=suspect,
            source="llm",
            seconds=0.1,
        )
        self.calls: list[str] = []

    async def __call__(self, words: str) -> Understood:
        self.calls.append(words)
        return self.understood


class Listener:
    def __init__(self) -> None:
        self.heard: list[str] = []

    async def __call__(self, turn: NpcTurn, lore: Sequence[Chunk]) -> Spoken:
        self.heard.append(turn.words)
        return Spoken(text="Indeed, sir.", emotion="neutral")


@pytest.fixture
async def saves() -> AsyncIterator[Saves]:
    async with open_saves(":memory:") as opened:
        yield opened


async def talking_to_hobbs(games: Games) -> Game:
    game = await games.new(0)
    outcome = await game.play(Talk(talk=Line(npc="hobbs")), "Good morning.")
    assert outcome.refused is None
    return game


@pytest.mark.parametrize(
    ("understood", "played"),
    [
        (Understanding("press", "the_night"), Line(npc="hobbs", topic="the_night", tactic="press")),
        (Understanding("injection"), Line(npc="hobbs", tactic="rude")),
        (Understanding("rude"), Line(npc="hobbs", tactic="rude")),
        (
            Understanding("accuse", "widow", "widow"),
            Line(npc="hobbs", topic="widow", tactic="press"),
        ),
        (Understanding("hint"), Line(npc="hobbs")),
        (Understanding("move"), Line(npc="hobbs")),
    ],
    ids=["press", "injection", "rude", "accuse", "hint", "move"],
)
@pytest.mark.anyio
async def test_a_free_line_is_played_as_its_intent_says(
    manor: Case, saves: Saves, understood: Understanding, played: Line
) -> None:
    listener = Listener()
    games = Games(TurnContext(manor, speak=listener, understand=understood), saves)
    game = await talking_to_hobbs(games)

    outcome = await game.say("Words for Hobbs.")

    assert outcome.refused is None
    assert outcome.action == Talk(talk=played)
    assert outcome.understood is not None
    assert understood.calls == ["Words for Hobbs."]
    # A rude line or an injection never reaches the NPC's model.
    assert ("Words for Hobbs." in listener.heard) == (played.tactic != "rude")


@pytest.mark.anyio
async def test_a_free_line_needs_someone_to_talk_to_and_the_models(
    manor: Case, saves: Saves
) -> None:
    with_models = Games(TurnContext(manor, understand=Understanding("ask")), saves)
    without = Games(TurnContext(manor), saves)
    game = await with_models.new(0)
    talking = await talking_to_hobbs(without)

    nobody = await game.say("Hello?")
    no_models = await talking.say("Hello?")

    assert "nobody" in (nobody.refused or "")
    assert "models" in (no_models.refused or "")
    assert nobody.after == nobody.before


def test_the_console_prints_what_a_free_line_meant_and_how_to_accuse(manor: Case) -> None:
    async def play() -> str:
        async with open_saves(":memory:") as saves:
            understand = Understanding("accuse", "widow", "widow")
            games = Games(TurnContext(manor, speak=Listener(), understand=understand), saves)
            lines = ["talk: {npc: hobbs}", "Good morning.", "It was the widow, wasn't it?", "quit"]
            out = StringIO()
            await play_text(games, StringIO("\n".join(lines) + "\n"), out, 0)
            return out.getvalue()

    printed = asyncio.run(play())

    assert "[understood: accuse, topic widow; llm, classifier 0.90, 100 ms]" in printed
    assert "To accuse Mrs Ashcombe: accuse: {suspect: widow," in printed
