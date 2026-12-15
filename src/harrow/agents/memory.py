"""What an NPC remembers of Graves: the whole conversation, and a summary the model writes when
Graves leaves them.

The memory lives in the turn graph's state, so it is saved and loaded with the game: after an
older save is loaded, nobody remembers a conversation from its future. Each NPC has their own, so
nobody knows what Graves told the others. The prompt gets the summary and the last lines; the
summary stays out of what the NPC "knows", so the secret check works as before.
"""

from collections.abc import Awaitable, Callable, Sequence
from typing import TypedDict

from harrow.agents.npc_prompt import Exchange

type Summarize = Callable[[str, str, Sequence[Exchange]], Awaitable[str | None]]
"""A new summary from the NPC's name, the old summary and the lines since; None if it failed."""


class Said(TypedDict):
    """One line of a conversation, in the graph state."""

    speaker: str
    text: str


class Memory(TypedDict):
    """What one NPC remembers."""

    lines: list[Said]
    """The whole conversation, for the history in the interface."""
    summary: str
    summarized: int
    """How many of the lines the summary covers."""


def empty_memory() -> Memory:
    return {"lines": [], "summary": "", "summarized": 0}


def exchanges(lines: Sequence[Said]) -> tuple[Exchange, ...]:
    return tuple(Exchange(line["speaker"], line["text"]) for line in lines)


def needs_summary(memory: Memory | None) -> bool:
    return memory is not None and len(memory["lines"]) > memory["summarized"]
