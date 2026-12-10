import asyncio
from pathlib import Path
from typing import Any

import httpx2
import pytest
from nicegui import ui
from nicegui.testing.user_simulation import user_simulation

from harrow.engine.cases.loader import load_case
from harrow.i18n import use_case
from harrow.llm import LLMClient, LLMConfig
from harrow.prototype import PrototypeOptions, build_page
from harrow.voice import Transcriber, VoiceConfig

pytestmark = pytest.mark.anyio

GREYHALLOW = Path(__file__).parents[1] / "cases" / "01_greyhallow"
CONFIG = LLMConfig(base_url="http://model.test/v1", model="qwen3.5:4b")

MODELS = {"object": "list", "data": [{"id": CONFIG.model, "object": "model", "created": 0}]}
ONE_TOKEN = {
    "id": "c1",
    "object": "chat.completion",
    "created": 0,
    "model": CONFIG.model,
    "choices": [
        {
            "index": 0,
            "message": {"role": "assistant", "content": "Sir"},
            "finish_reason": "length",
        }
    ],
}


class SilentWhisper:
    def transcribe(self, media: Any, **params: Any) -> list[Any]:  # matches SpeechModel
        return []


def slowly_loading_server(loaded: asyncio.Event) -> LLMClient:
    """A model server that lists the model at once but answers only after `loaded` is set."""

    async def answer(request: httpx2.Request) -> httpx2.Response:
        if request.url.path.endswith("/models"):
            return httpx2.Response(200, json=MODELS)
        await loaded.wait()
        return httpx2.Response(200, json=ONE_TOKEN)

    transport = httpx2.MockTransport(answer)
    return LLMClient(CONFIG, http_client=httpx2.AsyncClient(transport=transport))


async def test_player_can_ask_only_once_the_model_is_ready() -> None:
    loaded = asyncio.Event()
    llm = slowly_loading_server(loaded)
    transcriber = Transcriber(VoiceConfig(), load_model=lambda _: SilentWhisper())
    options = PrototypeOptions(
        case_folder=GREYHALLOW, llm=CONFIG, voice=VoiceConfig(), language="en", browser=True
    )
    case = load_case(GREYHALLOW)
    use_case(case)

    def page() -> None:
        build_page("study", case.scenes["study"], llm, None, transcriber, options)

    async with user_simulation(page) as user:
        await user.open("/")
        await user.should_see(f"Loading {CONFIG.model}")
        controls = [*user.find(ui.input).elements, *user.find(ui.button).elements]
        assert not any(control.enabled for control in controls)

        loaded.set()
        await user.should_see("Ready.")
        assert all(control.enabled for control in controls)
