"""The model writes what an NPC remembers when Graves leaves them (see `harrow.agents.memory`)."""

import logging
from collections.abc import Sequence

from pydantic import BaseModel, ConfigDict, Field
from pydantic_ai import Agent, NativeOutput
from pydantic_ai.exceptions import AgentRunError
from pydantic_ai.models import Model

from harrow.agents.npc_prompt import Exchange
from harrow.llm import LLMUnavailableError

INSTRUCTIONS = """\
You keep the memory of a character in a detective story set in a Cornish country house in 1891.
Mr Graves, an insurance investigator, has been talking to them.

Write what the character will remember of their talks with him: at most three short sentences in
English, in the third person. Say what he asked about, what the character told him, and how the
character feels about him now. Keep names, times and places exactly as they were said. Add
nothing that was not said."""

log = logging.getLogger(__name__)


class Summary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str = Field(description="At most three short sentences in English.")


class Summarizer:
    """A `Summarize` through the chat model: one short call; on failure the old summary stays."""

    def __init__(self, model: Model) -> None:
        self.agent = Agent(model, output_type=NativeOutput(Summary), instructions=INSTRUCTIONS)

    async def __call__(self, name: str, summary: str, lines: Sequence[Exchange]) -> str | None:
        earlier = f"What {name} remembered before:\n{summary}\n\n" if summary else ""
        said = "\n".join(f"{line.speaker}: {line.text}" for line in lines)
        try:
            result = await self.agent.run(
                f"The character: {name}.\n\n{earlier}What was said since:\n{said}",
                model_settings={"temperature": 0.0, "max_tokens": 160},
            )
        except (AgentRunError, LLMUnavailableError) as exc:
            log.warning("%s keeps the old summary: %s", name, exc)
            return None
        return result.output.text.strip() or None
