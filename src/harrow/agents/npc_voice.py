"""The NPC's voice: the model puts the engine's turn into words, checked before anyone sees them.

With a `LoreSearch`, the lore found for the player's line goes into the prompt first. The model
returns an `NPCReply` as JSON. The checks in `reply_checks` send a bad line back with
the reasons, at most `MAX_RETRIES` times. When every attempt fails, or the model server does not
answer, the NPC says a fixed line and Graves's notebook shows what the turn revealed, so the
story goes on without the model.
"""

import logging
from dataclasses import dataclass, replace
from typing import Literal

import pydantic_ai
from pydantic import BaseModel, ConfigDict, Field
from pydantic_ai import Agent, ModelRetry, NativeOutput, RunContext
from pydantic_ai.exceptions import AgentRunError
from pydantic_ai.models import Model

from harrow.agents.npc_prompt import (
    HISTORY_LINES,
    NpcPrompt,
    NpcTurn,
    lore_subject,
    npc_prompt,
)
from harrow.agents.reply_checks import problems, tidy
from harrow.i18n import t
from harrow.knowledge.retrieval import Lore, LoreSearch

# On the first run in a terminal Pydantic AI prints a banner, and after it checks the internet
# for a newer version once a day. The game is offline and never calls home.
pydantic_ai.BANNER_ENABLED = False

MAX_RETRIES = 2

type Emotion = Literal["neutral", "nervous", "angry", "sad"]

log = logging.getLogger(__name__)


class NPCReply(BaseModel):
    """One line of an NPC, as the model writes it."""

    model_config = ConfigDict(extra="forbid")

    text: str = Field(description="What you say to Mr Graves, in character.")
    emotion: Emotion = Field(description="How you feel now; it picks your portrait.")


@dataclass(frozen=True)
class Spoken:
    """What the player sees for the NPC's line."""

    text: str
    emotion: Emotion
    notes: tuple[str, ...] = ()
    """Notebook entries for the facts of this turn, shown only when the model failed."""
    failure: str | None = None
    """Why the fixed line was used instead of the model's, for the log."""
    lore: Lore | None = None
    """What the lore search did for the line, for the log and the developer console."""


@dataclass(frozen=True)
class ReplyRules:
    """What one run of the agent is checked against."""

    prompt: NpcPrompt
    language: str
    secrets: tuple[str, ...]


class NpcVoice:
    """Speaks for every NPC of a case through one model."""

    def __init__(self, model: Model, lore: LoreSearch | None = None) -> None:
        self.lore = lore
        self.agent = Agent(
            model,
            output_type=NativeOutput(NPCReply),
            deps_type=ReplyRules,
            retries={"output": MAX_RETRIES},
        )
        self.agent.instructions(instructions)
        self.agent.output_validator(check)

    async def reply(self, turn: NpcTurn) -> Spoken:
        lore = await self.find_lore(turn)
        chunks = [hit.chunk for hit in lore.hits] if lore is not None else []
        prompt = npc_prompt(turn, chunks)
        secrets = tuple(turn.case.manifest.lore_secrets)
        rules = ReplyRules(prompt=prompt, language=turn.language, secrets=secrets)
        try:
            result = await self.agent.run(turn.words, deps=rules)
        except AgentRunError as exc:
            log.warning("%s gets the fixed line: %s", turn.npc_id, exc)
            return replace(fallback(turn, prompt, str(exc)), lore=lore)
        return Spoken(text=result.output.text, emotion=result.output.emotion, lore=lore)

    async def find_lore(self, turn: NpcTurn) -> Lore | None:
        if self.lore is None:
            return None
        recent = [f"{line.speaker}: {line.text}" for line in turn.history[-HISTORY_LINES:]]
        return await self.lore.find(turn.npc_id, turn.words, lore_subject(turn), recent)


def instructions(context: RunContext[ReplyRules]) -> str:
    return context.deps.prompt.instructions


def check(context: RunContext[ReplyRules], reply: NPCReply) -> NPCReply:
    """The tidied reply, or `ModelRetry` with every reason it fails."""
    rules = context.deps
    text = tidy(reply.text)
    reasons = problems(
        text,
        language=rules.language,
        secrets=rules.secrets,
        context=rules.prompt.known,
        examples=rules.prompt.examples,
        max_sentences=rules.prompt.max_sentences,
    )
    if reasons:
        raise ModelRetry(" ".join(reasons))
    return reply.model_copy(update={"text": text})


def fallback(turn: NpcTurn, prompt: NpcPrompt, failure: str) -> Spoken:
    notes = tuple(
        t(f"case.npcs.{turn.npc_id}.facts.{fact.id}.notebook") for fact in prompt.told_now
    )
    return Spoken(
        text=t("ui.dialogue.lost_thread"), emotion="neutral", notes=notes, failure=failure
    )
