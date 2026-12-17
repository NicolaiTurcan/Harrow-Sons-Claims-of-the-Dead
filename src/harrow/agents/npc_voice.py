"""The NPC's voice: the model puts the engine's turn into words, checked before anyone sees them.

The lore the turn graph found for the player's line goes into the prompt. The model returns an
`NPCReply` as JSON. The checks in `reply_checks` send a bad line back with the reasons, at most
`MAX_RETRIES` times. When every attempt fails, or the model server does not
answer, the NPC says a fixed line and Graves's notebook shows what the turn revealed, so the
story goes on without the model.
"""

import logging
from collections.abc import Sequence
from dataclasses import dataclass

import pydantic_ai
from pydantic import BaseModel, ConfigDict, Field
from pydantic_ai import Agent, ModelRetry, NativeOutput, RunContext, capture_run_messages
from pydantic_ai.exceptions import AgentRunError
from pydantic_ai.messages import ModelMessage, ModelRequest, RetryFeedbackPart
from pydantic_ai.models import Model

from harrow.agents.npc_prompt import Emotion, NpcPrompt, NpcTurn, Spoken, npc_prompt
from harrow.agents.reply_checks import problems, tidy
from harrow.i18n import t
from harrow.knowledge.chunks import Chunk

# On the first run in a terminal Pydantic AI prints a banner, and after it checks the internet
# for a newer version once a day. The game is offline and never calls home.
pydantic_ai.BANNER_ENABLED = False

MAX_RETRIES = 2

log = logging.getLogger(__name__)


class NPCReply(BaseModel):
    """One line of an NPC, as the model writes it."""

    model_config = ConfigDict(extra="forbid")

    text: str = Field(description="What you say to Mr Graves, in character.")
    emotion: Emotion = Field(description="How you feel now; it picks your portrait.")


@dataclass(frozen=True)
class ReplyRules:
    """What one run of the agent is checked against."""

    prompt: NpcPrompt
    language: str
    secrets: tuple[str, ...]


class NpcVoice:
    """Speaks for every NPC of a case through one model."""

    def __init__(self, model: Model) -> None:
        self.agent = Agent(
            model,
            output_type=NativeOutput(NPCReply),
            deps_type=ReplyRules,
            retries={"output": MAX_RETRIES},
        )
        self.agent.instructions(instructions)
        self.agent.output_validator(check)

    async def reply(self, turn: NpcTurn, lore: Sequence[Chunk] = ()) -> Spoken:
        """The NPC's checked line for the turn, drawing on `lore`; the fixed line if the model
        fails."""
        prompt = npc_prompt(turn, lore)
        secrets = tuple(turn.case.manifest.lore_secrets)
        rules = ReplyRules(prompt=prompt, language=turn.language, secrets=secrets)
        with capture_run_messages() as messages:
            try:
                result = await self.agent.run(turn.words, deps=rules)
            except AgentRunError as exc:
                log.warning("%s gets the fixed line: %s", turn.npc_id, exc)
                return fallback(turn, prompt, str(exc), retries(messages))
        output = result.output
        return Spoken(text=output.text, emotion=output.emotion, retries=retries(messages))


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


def retries(messages: list[ModelMessage]) -> int:
    """How many times a run sent a line back to the model with the reasons it failed."""
    return sum(
        isinstance(part, RetryFeedbackPart)
        for message in messages
        if isinstance(message, ModelRequest)
        for part in message.parts
    )


def fallback(turn: NpcTurn, prompt: NpcPrompt, failure: str, retried: int = 0) -> Spoken:
    notes = tuple(
        t(f"case.npcs.{turn.npc_id}.facts.{fact.id}.notebook") for fact in prompt.told_now
    )
    return Spoken(
        text=t("ui.dialogue.lost_thread"),
        emotion="neutral",
        notes=notes,
        failure=failure,
        retries=retried,
    )
