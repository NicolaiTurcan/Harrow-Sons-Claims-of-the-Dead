"""What the player has done and found so far: the facts that conditions read and effects change."""

from collections.abc import Mapping

from pydantic import BaseModel, ConfigDict, Field

from harrow.engine.values import Id

TRUST_RANGE = (0, 100)
"""Trust and pressure always stay within these bounds, inclusive."""


class Presentation(BaseModel):
    """A piece of evidence shown to an NPC."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    evidence: Id
    npc: Id

    def __hash__(self) -> int:  # frozen models hash already; this tells type checkers so
        return hash((self.evidence, self.npc))


class CaseState(BaseModel):
    """One moment of a case. Immutable: every change produces a new state.

    `trust` and `pressure` hold every NPC of the case; the case builds the first state.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    clock: int = Field(ge=0, description="minutes since midnight of the first day")
    scene: Id
    """Where Graves is now."""
    trust: Mapping[Id, int]
    pressure: Mapping[Id, int]
    flags: frozenset[Id] = frozenset()
    notebook: frozenset[Id] = frozenset()
    """Evidence in the notebook now."""
    collected: frozenset[Id] = frozenset()
    """Evidence ever taken, even if put back since: its `on_collect` effects apply once."""
    examined: frozenset[Id] = frozenset()
    """Hotspots examined at least once: their `on_examine` effects apply once."""
    presented: frozenset[Presentation] = frozenset()
    visited: frozenset[Id] = frozenset()
    accused: Id | None = None
    cited: frozenset[Id] = frozenset()
