"""Talk to the local model through its OpenAI-compatible API.

Ollama serves the model during development; the game ships llama.cpp's `llama-server`.
Both speak the same API, so only `LLMConfig.base_url` changes between them.
"""

from collections.abc import AsyncIterator, Sequence
from typing import TYPE_CHECKING, Literal

import httpx2
import openai
from openai.types.chat import ChatCompletionMessageParam
from pydantic import BaseModel, ConfigDict

if TYPE_CHECKING:
    from pydantic_ai.models.openai import OpenAIChatModel

OLLAMA_URL = "http://127.0.0.1:11434/v1"

type ProfileName = Literal["high", "lite"]


class Profile(BaseModel):
    """The models the game runs, under their Ollama tags and as GGUF files for llama-server.

    The chat model voices the NPCs; the small embedding model finds the lore they draw on.
    """

    model_config = ConfigDict(frozen=True)

    ollama_model: str
    gguf_file: str
    """File name in the game's `models/` folder."""
    ollama_embedding_model: str = "qwen3-embedding:0.6b"
    embedding_gguf_file: str = "Qwen3-Embedding-0.6B-Q8_0.gguf"


PROFILES: dict[ProfileName, Profile] = {
    # GPUs with 10 GB of VRAM or more, Apple Silicon with 16 GB.
    "high": Profile(ollama_model="qwen3.5:9b", gguf_file="Qwen3.5-9B-Q4_K_M.gguf"),
    # GPUs with 6-8 GB, CPUs with 16 GB of RAM: most Steam players. The release ships this one.
    "lite": Profile(ollama_model="qwen3.5:4b", gguf_file="Qwen3.5-4B-Q4_K_M.gguf"),
}


class LLMConfig(BaseModel):
    """Where the model server is and how to sample from it."""

    model_config = ConfigDict(frozen=True)

    base_url: str = OLLAMA_URL
    model: str = PROFILES["high"].ollama_model
    api_key: str = "local"  # Ollama ignores it; the bundled llama-server gets a random one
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
            api_key=config.api_key,
            timeout=httpx2.Timeout(config.read_timeout, connect=config.connect_timeout),
            max_retries=0,
            http_client=http_client,
        )

    def chat_model(self) -> OpenAIChatModel:
        """The same server for Pydantic AI, through this client and its timeouts."""
        # Imported here: Pydantic AI takes about a second to load, and most commands never
        # talk to a model.
        from pydantic_ai.models.openai import OpenAIChatModel, OpenAIChatModelSettings
        from pydantic_ai.profiles.openai import OpenAIModelProfile
        from pydantic_ai.providers.openai import OpenAIProvider

        settings = OpenAIChatModelSettings(
            temperature=self.config.temperature,
            top_p=self.config.top_p,
            max_tokens=self.config.max_tokens,
            openai_reasoning_effort="none",  # see `stream_reply`
        )
        provider = OpenAIProvider(openai_client=self._client)
        # Pydantic AI sends the limit as `max_completion_tokens`, which Ollama ignores: a reply,
        # or a JSON answer the model pads with blank lines, then runs to the end of the context.
        # Ollama and llama-server both read `max_tokens`.
        profile = OpenAIModelProfile(openai_chat_supports_max_completion_tokens=False)
        return OpenAIChatModel(
            self.config.model, provider=provider, settings=settings, profile=profile
        )

    async def ensure_ready(self) -> None:
        """Raise `LLMUnavailableError` unless the server is up and has the configured model."""
        try:
            served = [model.id async for model in self._client.models.list()]
        except (openai.APIError, httpx2.TransportError) as exc:
            raise self._unavailable(exc) from exc
        if self.config.model not in served:
            raise LLMUnavailableError(self._missing_model_message())

    async def warm_up(self, messages: Sequence[ChatCompletionMessageParam]) -> None:
        """Ask for a single token, so the slow first request happens before the player speaks.

        The first request waits for the model to load (about 5 s for 9B in Ollama), and on a
        new machine for the GPU to compile its shaders (about 20 s with llama-server on
        Vulkan). Sending the NPC's real prompt also leaves it in the server's prompt cache.
        """
        try:
            await self._client.chat.completions.create(
                model=self.config.model,
                messages=[*messages, {"role": "user", "content": "Hello"}],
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

    async def embed(self, texts: Sequence[str]) -> list[list[float]]:
        """One vector per text, in order, from the configured embedding model; in a turn, in a
        span with the model and the tokens."""
        # The turn graph loads the tracing; outside a game this module stays light.
        from harrow.telemetry.tracing import current_tracer

        model = self.config.model
        attributes = {"gen_ai.operation.name": "embeddings", "gen_ai.request.model": model}
        tracer = current_tracer()
        with tracer.start_as_current_span(f"embeddings {model}", attributes=attributes) as span:
            try:
                response = await self._client.embeddings.create(
                    model=model, input=list(texts), encoding_format="float"
                )
            except (openai.APIError, httpx2.TransportError) as exc:
                raise self._unavailable(exc) from exc
            # The type says `usage` is always there, but a server may leave it out.
            if response.usage is not None:
                span.set_attribute("gen_ai.usage.input_tokens", response.usage.prompt_tokens)
        return [item.embedding for item in sorted(response.data, key=lambda item: item.index)]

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
