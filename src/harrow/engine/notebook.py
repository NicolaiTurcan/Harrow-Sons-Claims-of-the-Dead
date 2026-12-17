"""What the NPCs have told Graves, for the notebook: each fact told so far, and the lies he caught.

The notebook screen draws these entries; it never decides what is a lie. A caught lie is struck
through, with Graves's thought on it under it.
"""

from dataclasses import dataclass

from harrow.engine.cases.schema import Case
from harrow.engine.state import CaseState
from harrow.engine.values import Id


@dataclass(frozen=True)
class Statement:
    """One fact an NPC told. Its texts sit under `key`: `.notebook`, what Graves wrote down, and
    for a lie he caught, `.broken`, his thought on it."""

    npc: Id
    fact: Id
    broken: bool = False

    @property
    def key(self) -> str:
        return f"npcs.{self.npc}.facts.{self.fact}"


def statements(case: Case, state: CaseState) -> list[Statement]:
    """The facts told so far, by NPC in the case's order, each NPC's in the order of their file."""
    return [
        Statement(npc_id, fact.id, fact.id in state.broken)
        for npc_id, npc in case.npcs.items()
        for fact in npc.facts
        if fact.id in state.revealed
    ]


def broken_now(case: Case, before: CaseState, after: CaseState) -> list[Statement]:
    """The lies caught between `before` and `after`, in the same order."""
    return [
        entry
        for entry in statements(case, after)
        if entry.broken and entry.fact not in before.broken
    ]
