"""The model turns a line that found nothing into a standalone search query.

"And what did she do then?" finds no lore on its own; with the last lines of the conversation the
model can name who "she" is. The query is always English, like the lore, so a German line finds
English sections too.
"""

import logging
from collections.abc import Sequence

from pydantic import BaseModel, ConfigDict, Field
from pydantic_ai import Agent, NativeOutput
from pydantic_ai.exceptions import AgentRunError
from pydantic_ai.models import Model

from harrow.llm import LLMUnavailableError

INSTRUCTIONS = """\
You help search the background notes of a detective story set in a Cornish country house in 1891:
the house and its rooms, the family, the servants, the island, the village, mining and everyday
life of the time.

Rewrite the investigator's last line as one short standalone search query in English. Name the
people, places and things the line means, using the conversation to resolve words such as "he",
"she", "it" or "then". Keep only what is asked; add nothing else."""

log = logging.getLogger(__name__)


class SearchQuery(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: str = Field(description="A short standalone search query in English.")


class QueryRewriter:
    """A `Rewrite` through the chat model: a short JSON call; on failure the search stops."""

    def __init__(self, model: Model) -> None:
        self.agent = Agent(model, output_type=NativeOutput(SearchQuery), instructions=INSTRUCTIONS)

    async def __call__(self, words: str, recent: Sequence[str]) -> str | None:
        conversation = "\n".join(recent)
        prompt = f"The conversation:\n{conversation}\n\n" if recent else ""
        try:
            result = await self.agent.run(
                f"{prompt}The investigator's last line: {words}",
                model_settings={"temperature": 0.0, "max_tokens": 64},
            )
        except (AgentRunError, LLMUnavailableError) as exc:
            log.warning("The search query was not rewritten: %s", exc)
            return None
        # The small model sometimes wraps the query in quotes or leaves a brace of the JSON.
        return result.output.query.strip(" \t\n\"'{}") or None
