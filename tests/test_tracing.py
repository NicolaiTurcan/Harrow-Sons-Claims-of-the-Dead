import json
from collections.abc import AsyncIterator, Iterator
from pathlib import Path

import httpx2
import pytest
from opentelemetry.sdk.trace import ReadableSpan, TracerProvider
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from opentelemetry.trace import StatusCode
from pydantic_ai.messages import ModelMessage, ModelResponse, TextPart
from pydantic_ai.models.function import AgentInfo, FunctionModel

from harrow.agents.npc_voice import NpcVoice
from harrow.agents.turn import TurnContext
from harrow.engine.actions import Accept, Accusation, Accuse, Line, Talk
from harrow.engine.cases.loader import load_case
from harrow.engine.cases.schema import Case
from harrow.engine.playthroughs import PLAYTHROUGHS_DIR, read_playthrough
from harrow.game import Games
from harrow.i18n import set_language, use_case
from harrow.llm import LLMClient, LLMConfig
from harrow.saves import Saves, open_saves
from harrow.telemetry.events import Telemetry
from harrow.telemetry.store import (
    NODE_ATTRIBUTE,
    THREAD_ATTRIBUTE,
    TURN_ATTRIBUTE,
    SqliteSpanExporter,
    open_telemetry,
)
from harrow.telemetry.tracing import (
    PAUSED_ATTRIBUTE,
    instrumented,
    tracer_provider,
    turn_span,
)

pytestmark = pytest.mark.anyio

MANOR = Path(__file__).parent / "cases" / "manor"
WORDS = "Where were you last night?"
REPLY = {"text": '"I served the master his brandy at ten, sir."', "emotion": "nervous"}
WORKER_NODES = {"apply_rules", "route_retrieval", "generate_reply"}


@pytest.fixture(scope="module")
def manor() -> Case:
    return load_case(MANOR)


@pytest.fixture
async def saves() -> AsyncIterator[Saves]:
    async with open_saves(":memory:") as opened:
        yield opened


@pytest.fixture
def exporter() -> Iterator[InMemorySpanExporter]:
    exporter = InMemorySpanExporter()
    yield exporter
    exporter.shutdown()


@pytest.fixture
def provider(exporter: InMemorySpanExporter) -> Iterator[TracerProvider]:
    provider = tracer_provider(exporter, batch=False)
    yield provider
    provider.shutdown()


class Npc:
    """A chat model that always gives the same good reply and keeps the instructions it got."""

    def __init__(self) -> None:
        self.instructions: list[str] = []

    def __call__(self, messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        self.instructions.append(info.instructions or "")
        return ModelResponse(parts=[TextPart(json.dumps(REPLY))], model_name="npc-model")


def recording(provider: TracerProvider) -> Telemetry:
    return Telemetry(open_telemetry(":memory:"), provider)


def traces(spans: tuple[ReadableSpan, ...]) -> dict[int, list[ReadableSpan]]:
    found: dict[int, list[ReadableSpan]] = {}
    for span in spans:
        assert span.context is not None
        found.setdefault(span.context.trace_id, []).append(span)
    return found


def attribute_texts(spans: tuple[ReadableSpan, ...]) -> list[str]:
    return [str(value) for span in spans for value in (span.attributes or {}).values()]


async def test_every_turn_of_a_golden_path_is_one_trace_of_nested_node_spans(
    manor: Case, saves: Saves, provider: TracerProvider, exporter: InMemorySpanExporter
) -> None:
    [path] = sorted((MANOR / PLAYTHROUGHS_DIR).glob("*.yaml"))[:1]
    playthrough = read_playthrough(path, path.name, [])
    assert playthrough is not None
    games = Games(TurnContext(manor), saves, recording(provider))
    game = await games.new(playthrough.seed)
    turns = plays = 0
    for action in playthrough.actions:
        if (await game.question()) is not None:
            await game.answer("accept" if isinstance(action, Accept) else "decline")
        else:
            await game.play(action)
            plays += 1
            if isinstance(action, Accuse):
                await game.answer("confirm")
                turns += 1
        turns += 1

    found = traces(exporter.get_finished_spans())
    assert len(found) == turns
    for spans in found.values():
        ids = {span.context.span_id for span in spans if span.context is not None}
        [root] = [span for span in spans if span.parent is None]
        assert root.name == "turn"
        assert all(span.parent.span_id in ids for span in spans if span.parent is not None)
        assert {str((span.attributes or {})[THREAD_ATTRIBUTE]) for span in spans} == {
            game.thread_id
        }
        nodes = [span for span in spans if span is not root]
        assert nodes
        assert all((span.attributes or {})[NODE_ATTRIBUTE] == span.name for span in nodes)
    roots = [span for span in exporter.get_finished_spans() if span.name == "turn"]
    numbers = {int(str((span.attributes or {})[TURN_ATTRIBUTE])) for span in roots}
    assert numbers == set(range(1, plays + 1))  # an answer runs in the turn that asked
    names = {span.name for span in exporter.get_finished_spans()}
    assert {"dispatch", "understand", "scene_worker", "remember", "finalize"} <= names


async def test_a_pause_marks_its_node_and_is_no_error(
    manor: Case, saves: Saves, provider: TracerProvider, exporter: InMemorySpanExporter
) -> None:
    games = Games(TurnContext(manor), saves, recording(provider))
    game = await games.new(0)
    await game.play(Accuse(accuse=Accusation(suspect="suicide")))

    [pause] = [span for span in exporter.get_finished_spans() if span.name == "accuse_pause"]
    assert (pause.attributes or {})[PAUSED_ATTRIBUTE] is True
    assert pause.status.status_code != StatusCode.ERROR


async def test_a_line_to_an_npc_traces_the_model_call_inside_its_node_without_any_text(
    manor: Case, saves: Saves, provider: TracerProvider, exporter: InMemorySpanExporter
) -> None:
    set_language("en")
    use_case(manor)
    npc = Npc()
    model = FunctionModel(npc, profile={"supports_json_schema_output": True})
    voice = NpcVoice(instrumented(model, provider))
    games = Games(TurnContext(manor, speak=voice.reply), saves, recording(provider))
    game = await games.new(0)

    outcome = await game.play(Talk(talk=Line(npc="hobbs", topic="the_night")), WORDS)

    assert outcome.reply is not None
    spans = exporter.get_finished_spans()
    by_id = {span.context.span_id: span for span in spans if span.context is not None}
    [call] = [
        span for span in spans if (span.attributes or {}).get("gen_ai.operation.name") == "chat"
    ]
    attributes = call.attributes or {}
    assert call.parent is not None
    run = by_id[call.parent.span_id]
    assert run.name.startswith("invoke_agent")
    assert run.parent is not None
    assert by_id[run.parent.span_id].name == "generate_reply"
    assert attributes[NODE_ATTRIBUTE] == "generate_reply"
    assert attributes[THREAD_ATTRIBUTE] == game.thread_id
    assert int(str(attributes["gen_ai.usage.input_tokens"])) > 0
    assert int(str(attributes["gen_ai.usage.output_tokens"])) > 0
    assert {span.name for span in spans} >= WORKER_NODES
    texts = attribute_texts(spans)
    secrets = [
        WORDS,
        "brandy at ten",
        *(line for line in npc.instructions[0].splitlines() if len(line) > 30),
    ]
    assert not [secret for secret in secrets if any(secret in text for text in texts)]


async def test_model_calls_reach_llm_calls_in_the_telemetry_file(manor: Case, saves: Saves) -> None:
    set_language("en")
    use_case(manor)
    store = open_telemetry(":memory:")
    provider = tracer_provider(SqliteSpanExporter(store), batch=False)
    model = FunctionModel(Npc(), profile={"supports_json_schema_output": True})
    voice = NpcVoice(instrumented(model, provider))
    games = Games(TurnContext(manor, speak=voice.reply), saves, Telemetry(store, provider))
    game = await games.new(0)
    await game.play(Talk(talk=Line(npc="hobbs", topic="the_night")), WORDS)
    provider.shutdown()

    [call] = store.connection.execute(
        "SELECT node, operation, tokens_in > 0, tokens_out > 0, thread_id FROM llm_calls"
    ).fetchall()
    assert call == ("generate_reply", "chat", 1, 1, game.thread_id)
    store.close()


async def test_an_embedding_in_a_turn_has_a_span_with_its_model_and_tokens(
    provider: TracerProvider, exporter: InMemorySpanExporter
) -> None:
    def answer(request: httpx2.Request) -> httpx2.Response:
        data = [{"object": "embedding", "index": 0, "embedding": [1.0, 0.0]}]
        usage = {"prompt_tokens": 7, "total_tokens": 7}
        return httpx2.Response(
            200, json={"object": "list", "data": data, "model": "embedder", "usage": usage}
        )

    http = httpx2.AsyncClient(transport=httpx2.MockTransport(answer))
    client = LLMClient(LLMConfig(base_url="http://model.test/v1", model="embedder"), http)

    await client.embed(["outside a turn"])
    with turn_span(provider.get_tracer("test"), "manor-1"):
        await client.embed(["Where were you?"])

    [embedding, turn] = sorted(exporter.get_finished_spans(), key=lambda span: span.name)
    assert turn.name == "turn"
    assert embedding.name == "embeddings embedder"
    assert dict(embedding.attributes or {}) == {
        "gen_ai.operation.name": "embeddings",
        "gen_ai.request.model": "embedder",
        "gen_ai.usage.input_tokens": 7,
        THREAD_ATTRIBUTE: "manor-1",
    }
