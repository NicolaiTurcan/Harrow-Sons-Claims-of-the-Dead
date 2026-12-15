import json
from collections.abc import Sequence
from pathlib import Path

import httpx2
import pydantic_ai
import pytest
from pydantic_ai.messages import (
    ModelMessage,
    ModelResponse,
    TextPart,
)
from pydantic_ai.models.function import AgentInfo, FunctionModel

from harrow.agents.npc_prompt import NpcTurn
from harrow.agents.npc_voice import MAX_RETRIES, NpcVoice
from harrow.engine.actions import Line, Talk, act
from harrow.engine.cases.loader import load_case
from harrow.engine.cases.schema import Case
from harrow.i18n import set_language, t, use_case
from harrow.knowledge.index import build_index
from harrow.knowledge.retrieval import LoreSearch
from harrow.llm import LLMClient, LLMConfig
from harrow.paths import CASES_DIR

pytestmark = pytest.mark.anyio

MANOR = Path(__file__).parent / "cases" / "manor"
GOOD = {"text": '"I served the master his brandy at ten, sir."', "emotion": "nervous"}
BAD = {"text": "*bows* Okay, sir.", "emotion": "neutral"}


@pytest.fixture(scope="module")
def manor() -> Case:
    return load_case(MANOR)


@pytest.fixture
def turn(manor: Case) -> NpcTurn:
    set_language("en")
    use_case(manor)
    state = manor.first_state()
    after = act(manor, state, Talk(talk=Line(npc="hobbs", topic="the_night")))
    return NpcTurn(manor, "hobbs", state, after, "Where were you last night?", "en")


class Scripted:
    """A model that gives its replies in turn and keeps every request it gets."""

    def __init__(self, *replies: dict[str, str]) -> None:
        self.replies = list(replies)
        self.requests: list[list[ModelMessage]] = []

    def __call__(self, messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        self.requests.append(messages)
        reply = self.replies[min(len(self.requests), len(self.replies)) - 1]
        return ModelResponse(parts=[TextPart(json.dumps(reply))])


def voice_of(script: Scripted) -> NpcVoice:
    return NpcVoice(FunctionModel(script, profile={"supports_json_schema_output": True}))


async def test_a_good_reply_is_shown_tidied_with_its_emotion(turn: NpcTurn) -> None:
    spoken = await voice_of(Scripted(GOOD)).reply(turn)

    assert (spoken.text, spoken.emotion) == (
        "I served the master his brandy at ten, sir.",
        "nervous",
    )
    assert spoken.failure is None


async def test_a_bad_reply_goes_back_with_the_reasons(turn: NpcTurn) -> None:
    script = Scripted(BAD, GOOD)

    spoken = await voice_of(script).reply(turn)

    assert spoken.text == "I served the master his brandy at ten, sir."
    feedback = str(script.requests[1][-1].parts)  # the validator's reasons, sent to the model
    assert "no stage directions" in feedback
    assert "1891" in feedback


async def test_after_the_last_retry_the_npc_says_the_fixed_line_and_graves_notes_the_fact(
    turn: NpcTurn,
) -> None:
    script = Scripted(BAD)

    spoken = await voice_of(script).reply(turn)

    assert len(script.requests) == 1 + MAX_RETRIES
    assert spoken.text == t("ui.dialogue.lost_thread")
    assert spoken.notes == (t("case.npcs.hobbs.facts.served_brandy.notebook"),)
    assert spoken.failure is not None


async def test_a_reply_that_breaks_the_schema_is_retried(turn: NpcTurn) -> None:
    spoken = await voice_of(Scripted({"text": "Yes, sir."}, GOOD)).reply(turn)

    assert spoken.emotion == "nervous"


async def test_without_a_model_server_the_story_goes_on(turn: NpcTurn) -> None:
    def refuse(request: httpx2.Request) -> httpx2.Response:
        raise httpx2.ConnectError("connection refused", request=request)

    http = httpx2.AsyncClient(transport=httpx2.MockTransport(refuse))
    client = LLMClient(LLMConfig(base_url="http://model.test/v1"), http_client=http)

    spoken = await NpcVoice(client.chat_model()).reply(turn)

    assert spoken.text == t("ui.dialogue.lost_thread")
    assert spoken.notes == (t("case.npcs.hobbs.facts.served_brandy.notebook"),)


async def same_meaning(texts: Sequence[str]) -> list[list[float]]:
    return [[1.0, 0.0] for _ in texts]


async def test_the_lore_found_for_the_line_reaches_the_model(manor: Case, turn: NpcTurn) -> None:
    index = await build_index(manor, same_meaning, "fake", cache_dir=None)
    script = Scripted(GOOD)
    voice = NpcVoice(
        FunctionModel(script, profile={"supports_json_schema_output": True}), LoreSearch(index)
    )

    spoken = await voice.reply(turn)

    instructions = str(script.requests[0][0])
    assert "Hobbs, as he knows himself: Service" in instructions
    assert "The Manor: The pantry" in instructions
    assert spoken.lore is not None
    assert spoken.lore.route == "retrieve"
    assert {hit.chunk.visibility for hit in spoken.lore.hits} == {"public", "npc:hobbs"}


async def test_the_server_gets_the_schema_with_thinking_off(turn: NpcTurn) -> None:
    sent: list[dict[str, object]] = []

    def answer(request: httpx2.Request) -> httpx2.Response:
        sent.append(json.loads(request.content))
        message = {"role": "assistant", "content": json.dumps(GOOD)}
        return httpx2.Response(
            200,
            json={
                "id": "c1",
                "object": "chat.completion",
                "created": 0,
                "model": "qwen3.5:4b",
                "choices": [{"index": 0, "finish_reason": "stop", "message": message}],
            },
        )

    http = httpx2.AsyncClient(transport=httpx2.MockTransport(answer))
    config = LLMConfig(base_url="http://model.test/v1", model="qwen3.5:4b")
    spoken = await NpcVoice(LLMClient(config, http_client=http).chat_model()).reply(turn)

    assert spoken.emotion == "nervous"
    body = sent[0]
    assert body["model"] == "qwen3.5:4b"
    assert body["reasoning_effort"] == "none"
    response_format = json.dumps(body["response_format"])
    assert '"type": "json_schema"' in response_format
    assert '"name": "NPCReply"' in response_format
    assert '"enum": ["neutral", "nervous", "angry", "sad"]' in response_format


def test_pydantic_ai_never_shows_its_banner_or_checks_for_updates() -> None:
    assert pydantic_ai.BANNER_ENABLED is False


@pytest.mark.llm
@pytest.mark.parametrize("language", ["en", "de"])
async def test_every_greyhallow_npc_answers_through_the_real_model(language: str) -> None:
    """Needs Ollama with the high profile's model: uv run pytest -m llm"""
    case = load_case(CASES_DIR / "01_greyhallow")
    set_language(language)
    use_case(case)
    voice = NpcVoice(LLMClient(LLMConfig()).chat_model())
    question = {
        "en": "What can you tell me about last night?",
        "de": "Was wissen Sie über letzte Nacht?",
    }[language]
    for npc_id, npc in case.npcs.items():
        state = case.first_state().model_copy(update={"scene": npc.scene})
        after = act(case, state, Talk(talk=Line(npc=npc_id, topic="the_night")))

        spoken = await voice.reply(NpcTurn(case, npc_id, state, after, question, language))

        assert spoken.failure is None, (npc_id, spoken.failure)
