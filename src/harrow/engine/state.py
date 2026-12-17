"""What the player has done and found so far: the facts that conditions read and effects change."""

from collections.abc import Mapping
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from harrow.engine.values import Id

type Role = Literal["motive", "means", "opportunity"]
"""A slot of the accusation that a piece of evidence fills."""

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

    seed: int = 0
    """With `rolls`, decides the next chance: one seed and the same actions, one outcome."""
    rolls: int = Field(default=0, ge=0)
    """Chances rolled so far."""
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
    revealed: frozenset[Id] = frozenset()
    """Facts the NPCs have told: their effects apply once."""
    broken: frozenset[Id] = frozenset()
    """Lies told and then caught by what Graves found. A lie stays caught, even if the evidence
    goes back where it was."""
    refusing: Mapping[Id, int] = Field(default_factory=dict[Id, int])
    """NPCs who will not talk until this clock."""
    talking_to: Id | None = None
    """The NPC of the conversation going on; moving to another scene ends it."""
    persuasions: int = Field(default=0, ge=0)
    """Persuasions so far in this conversation: each one gains half the trust of the one before."""
    searches: int = Field(default=0, ge=0)
    """Examinations in this scene since Graves came in: the search risk grows with each."""
    closed: Mapping[Id, int] = Field(default_factory=dict[Id, int])
    """Scenes Graves may not enter until this clock, after he was caught searching them."""
    visited: frozenset[Id] = frozenset()
    accused: Id | None = None
    answered: frozenset[Id] = frozenset()
    """Deals the player has accepted or declined."""
    cited: Mapping[Role, Id] = Field(default_factory=dict[Role, Id])
    """The evidence in each slot of the accusation."""
