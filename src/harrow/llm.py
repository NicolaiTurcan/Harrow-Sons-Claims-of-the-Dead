"""Talk to the local model through its OpenAI-compatible API.

Ollama serves the model during development; the game ships llama.cpp's `llama-server`.
Both speak the same API, so only `LLMConfig.base_url` changes between them.
"""

from collections.abc import AsyncIterator, Sequence

import httpx2
import openai
from openai.types.chat import ChatCompletionMessageParam
from pydantic import BaseModel, ConfigDict

OLLAMA_URL = "http://127.0.0.1:11434/v1"


class LLMConfig(BaseModel):
    """Where the model server is and how to sample from it."""

    model_config = ConfigDict(frozen=True)

    base_url: str = OLLAMA_URL
    model: str = "qwen3.5:9b"
    temperature: float = 0.7
    top_p: float = 0.8
    max_tokens: int = 512
    connect_timeout: float = 3.0
    read_timeout: float = 120.0


class LLMUnavailableError(Exception):
    """The model server is not running, too slow, or does not have the model."""


class LLMClient:
    """Streams chat replies from the local model."""

    def __init__(self, config: LLMConfig, http_client: httpx2.AsyncClient | None = None) -> None:
        self.config = config
        self._client = openai.AsyncOpenAI(
            base_url=config.base_url,
            api_key="local",  # Local servers ignore the key; the SDK refuses to run without one.
            timeout=httpx2.Timeout(config.read_timeout, connect=config.connect_timeout),
            max_retries=0,
            http_client=http_client,
        )

    async def ensure_ready(self) -> None:
        """Raise `LLMUnavailableError` unless the server is up and has the configured model."""
        try:
            served = [model.id async for model in self._client.models.list()]
        except (openai.APIError, httpx2.TransportError) as exc:
            raise self._unavailable(exc) from exc
        if self.config.model not in served:
            raise LLMUnavailableError(self._missing_model_message())

    async def warm_up(self) -> None:
        """Ask for a single token, so the server loads the model before the player speaks.

        The first request after start-up waits for the model to load (about 5 s for 9B).
        """
        try:
            await self._client.chat.completions.create(
                model=self.config.model,
                messages=[{"role": "user", "content": "Hello"}],
                max_tokens=1,
                reasoning_effort="none",
            )
        except (openai.APIError, httpx2.TransportError) as exc:
            raise self._unavailable(exc) from exc

    async def stream_reply(
        self, messages: Sequence[ChatCompletionMessageParam]
    ) -> AsyncIterator[str]:
        """Yield the reply text piece by piece as the model writes it."""
        try:
            stream = await self._client.chat.completions.create(
                model=self.config.model,
                messages=list(messages),
                stream=True,
                temperature=self.config.temperature,
                top_p=self.config.top_p,
                max_tokens=self.config.max_tokens,
                # Qwen 3.5 thinks before answering by default, which costs seconds per line of
                # dialogue. Ollama switches it off only through this field.
                reasoning_effort="none",
            )
            async for chunk in stream:
                if chunk.choices and (text := chunk.choices[0].delta.content):
                    yield text
        except (openai.APIError, httpx2.TransportError) as exc:
            raise self._unavailable(exc) from exc

    def _unavailable(self, exc: Exception) -> LLMUnavailableError:
        url = self.config.base_url
        match exc:
            case openai.APITimeoutError() | httpx2.TimeoutException():
                seconds = self.config.read_timeout
                message = f"The model server at {url} did not answer within {seconds:.0f} s."
            case openai.APIConnectionError() | httpx2.TransportError():
                message = f"No model server is running at {url}."
            case openai.NotFoundError():
                message = self._missing_model_message()
            case _:
                message = f"The model server at {url} failed: {exc}"
        return LLMUnavailableError(message)

    def _missing_model_message(self) -> str:
        model = self.config.model
        return (
            f"The model server at {self.config.base_url} does not have '{model}'. "
            f"With Ollama, run: ollama pull {model}"
        )
