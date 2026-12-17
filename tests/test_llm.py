import json
from collections.abc import Callable

import httpx2
import pytest
from openai.types.chat import ChatCompletionMessageParam
from pydantic_ai import Agent

from harrow.llm import LLMClient, LLMConfig, LLMUnavailableError

pytestmark = pytest.mark.anyio

CONFIG = LLMConfig(base_url="http://model.test/v1", model="qwen3.5:4b")
QUESTION: list[ChatCompletionMessageParam] = [{"role": "user", "content": "Where were you?"}]

type Handler = Callable[[httpx2.Request], httpx2.Response]


def make_client(handler: Handler) -> LLMClient:
    return LLMClient(
        CONFIG, http_client=httpx2.AsyncClient(transport=httpx2.MockTransport(handler))
    )


def sse(*deltas: dict[str, str]) -> httpx2.Response:
    events = [
        {
            "id": "c1",
            "object": "chat.completion.chunk",
            "created": 0,
            "model": CONFIG.model,
            "choices": [{"index": 0, "delta": delta, "finish_reason": None}],
        }
        for delta in deltas
    ]
    body = "".join(f"data: {json.dumps(event)}\n\n" for event in events) + "data: [DONE]\n\n"
    return httpx2.Response(200, headers={"content-type": "text/event-stream"}, text=body)


async def collect(client: LLMClient) -> str:
    return "".join([piece async for piece in client.stream_reply(QUESTION)])


async def test_stream_reply_joins_text_pieces_and_turns_thinking_off() -> None:
    sent: list[dict[str, object]] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        sent.append(json.loads(request.content))
        return sse({"role": "assistant"}, {"content": "At my "}, {"content": "club, sir."})

    assert await collect(make_client(handler)) == "At my club, sir."
    assert sent[0]["model"] == "qwen3.5:4b"
    assert sent[0]["reasoning_effort"] == "none"


async def test_missing_server_raises_clear_error() -> None:
    def handler(request: httpx2.Request) -> httpx2.Response:
        raise httpx2.ConnectError("connection refused", request=request)

    with pytest.raises(
        LLMUnavailableError, match=r"No model server is running at http://model\.test"
    ):
        await collect(make_client(handler))


async def test_unknown_model_error_says_how_to_pull_it() -> None:
    def handler(request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(404, json={"error": {"message": "model not found"}})

    with pytest.raises(LLMUnavailableError, match=r"ollama pull qwen3\.5:4b"):
        await collect(make_client(handler))


async def test_warm_up_sends_the_npc_prompt_for_one_token_without_thinking() -> None:
    sent: list[dict[str, object]] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        sent.append(json.loads(request.content))
        message = {"role": "assistant", "content": "Hi"}
        choice = {"index": 0, "message": message, "finish_reason": "length"}
        completion = {"id": "c1", "object": "chat.completion", "created": 0, "model": CONFIG.model}
        return httpx2.Response(200, json={**completion, "choices": [choice]})

    await make_client(handler).warm_up([{"role": "system", "content": "You are Molly."}])

    messages = sent[0]["messages"]
    assert isinstance(messages, list)
    assert messages[0] == {"role": "system", "content": "You are Molly."}
    assert sent[0]["max_tokens"] == 1
    assert sent[0]["reasoning_effort"] == "none"


async def test_the_chat_model_limits_replies_in_the_field_ollama_reads() -> None:
    sent: list[dict[str, object]] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        sent.append(json.loads(request.content))
        message = {"role": "assistant", "content": "Yes."}
        choice = {"index": 0, "message": message, "finish_reason": "stop"}
        completion = {"id": "c1", "object": "chat.completion", "created": 0, "model": CONFIG.model}
        return httpx2.Response(200, json={**completion, "choices": [choice]})

    agent = Agent(make_client(handler).chat_model())
    await agent.run("Were you there?", model_settings={"max_tokens": 64})

    assert sent[0]["max_tokens"] == 64
    assert "max_completion_tokens" not in sent[0]
    assert sent[0]["reasoning_effort"] == "none"


@pytest.mark.parametrize(
    ("served", "ready"),
    [(["qwen3.5:9b", "qwen3.5:4b"], True), (["qwen3.5:9b"], False)],
)
async def test_ensure_ready_checks_the_model_is_served(served: list[str], ready: bool) -> None:
    def handler(request: httpx2.Request) -> httpx2.Response:
        models = [{"id": name, "object": "model", "created": 0, "owned_by": "x"} for name in served]
        return httpx2.Response(200, json={"object": "list", "data": models})

    client = make_client(handler)
    if ready:
        await client.ensure_ready()
    else:
        with pytest.raises(LLMUnavailableError, match=r"does not have 'qwen3\.5:4b'"):
            await client.ensure_ready()


async def test_embed_returns_the_vectors_in_the_order_of_the_texts() -> None:
    sent: list[dict[str, object]] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        sent.append(json.loads(request.content))
        data = [
            {"object": "embedding", "index": 1, "embedding": [0.0, 1.0]},
            {"object": "embedding", "index": 0, "embedding": [1.0, 0.0]},
        ]
        return httpx2.Response(200, json={"object": "list", "data": data, "model": CONFIG.model})

    vectors = await make_client(handler).embed(["first", "second"])

    assert vectors == [[1.0, 0.0], [0.0, 1.0]]
    body = {"model": CONFIG.model, "input": ["first", "second"], "encoding_format": "float"}
    assert sent == [body]


async def test_embed_without_a_server_raises_a_clear_error() -> None:
    def handler(request: httpx2.Request) -> httpx2.Response:
        raise httpx2.ConnectError("connection refused", request=request)

    with pytest.raises(LLMUnavailableError, match="No model server is running"):
        await make_client(handler).embed(["text"])
