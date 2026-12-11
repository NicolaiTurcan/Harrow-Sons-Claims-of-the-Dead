"""The condition language of case files and its evaluation against a `CaseState`.

A condition is a one-key YAML mapping, or the word `always`:

    any:
      - evidence: memorial_card
      - all:
          - trust: {npc: agnes, gte: 70}
          - flag: knows_wheal_grace
      - not: {time: {after: "15:00"}}

Case files hold no code, only these conditions, so the engine alone decides what they mean.
"""

from typing import Annotated, Literal, Self, assert_never

from pydantic import BaseModel, Discriminator, Field, Tag, model_validator

from harrow.engine.state import TRUST_RANGE, CaseState, Presentation, Role
from harrow.engine.values import STRICT, ClockTime, Id, single_key

LOW, HIGH = TRUST_RANGE
SUICIDE = "suicide"
"""The verdict `accused: suicide`: the player reports that nobody killed the victim."""


class Threshold(BaseModel):
    """Bounds on one NPC's trust or pressure, inclusive."""

    model_config = STRICT

    npc: Id
    gte: int | None = Field(default=None, ge=LOW, le=HIGH)
    lte: int | None = Field(default=None, ge=LOW, le=HIGH)

    @model_validator(mode="after")
    def has_a_bound(self) -> Self:
        if self.gte is None and self.lte is None:
            raise ValueError("give gte, lte or both")
        return self

    def admits(self, value: int) -> bool:
        return (self.gte is None or value >= self.gte) and (self.lte is None or value <= self.lte)


class TimeWindow(BaseModel):
    """`after` includes its minute, `before` does not, so the two split the day cleanly."""

    model_config = STRICT

    after: ClockTime | None = None
    before: ClockTime | None = None

    @model_validator(mode="after")
    def has_a_bound(self) -> Self:
        if self.after is None and self.before is None:
            raise ValueError("give after, before or both")
        if self.after is not None and self.before is not None and self.after >= self.before:
            raise ValueError("after must be earlier than before")
        return self

    def admits(self, clock: int) -> bool:
        return (self.after is None or clock >= self.after) and (
            self.before is None or clock < self.before
        )


class FlagSet(BaseModel):
    model_config = STRICT
    flag: Id


class InNotebook(BaseModel):
    model_config = STRICT
    evidence: Id


class WasPresented(BaseModel):
    model_config = STRICT
    presented: Presentation


class TrustIn(BaseModel):
    model_config = STRICT
    trust: Threshold


class PressureIn(BaseModel):
    model_config = STRICT
    pressure: Threshold


class TimeIn(BaseModel):
    model_config = STRICT
    time: TimeWindow


class WasVisited(BaseModel):
    model_config = STRICT
    visited: Id


class IsAccused(BaseModel):
    """The player's final accusation names this NPC, or `suicide`."""

    model_config = STRICT
    accused: Id


class Citation(BaseModel):
    """`{evidence: memorial_card, as: motive}`: evidence in one slot of the accusation."""

    model_config = STRICT

    evidence: Id
    as_: Role = Field(alias="as")


class IsCited(BaseModel):
    """The final accusation puts this evidence in this slot; another slot does not count."""

    model_config = STRICT
    cited: Citation


class AllOf(BaseModel):
    model_config = STRICT
    all_: list[Condition] = Field(alias="all", min_length=1)


class AnyOf(BaseModel):
    model_config = STRICT
    any_: list[Condition] = Field(alias="any", min_length=1)


class NoneOf(BaseModel):
    model_config = STRICT
    not_: Condition = Field(alias="not")


KINDS = (
    "always, flag, evidence, presented, trust, pressure, time, visited, accused, cited, "
    "all, any, not"
)

type Condition = Annotated[
    Annotated[Literal["always"], Tag("always")]
    | Annotated[FlagSet, Tag("flag")]
    | Annotated[InNotebook, Tag("evidence")]
    | Annotated[WasPresented, Tag("presented")]
    | Annotated[TrustIn, Tag("trust")]
    | Annotated[PressureIn, Tag("pressure")]
    | Annotated[TimeIn, Tag("time")]
    | Annotated[WasVisited, Tag("visited")]
    | Annotated[IsAccused, Tag("accused")]
    | Annotated[IsCited, Tag("cited")]
    | Annotated[AllOf, Tag("all")]
    | Annotated[AnyOf, Tag("any")]
    | Annotated[NoneOf, Tag("not")],
    Discriminator(
        single_key,
        custom_error_type="condition",
        custom_error_message=f"a condition is `always` or a mapping with one key: {KINDS}",
    ),
]


def holds(condition: Condition, state: CaseState) -> bool:
    match condition:
        case "always":
            return True
        case FlagSet(flag=flag):
            return flag in state.flags
        case InNotebook(evidence=evidence):
            return evidence in state.notebook
        case WasPresented(presented=presentation):
            return presentation in state.presented
        case TrustIn(trust=threshold):
            return threshold.admits(state.trust[threshold.npc])
        case PressureIn(pressure=threshold):
            return threshold.admits(state.pressure[threshold.npc])
        case TimeIn(time=window):
            return window.admits(state.clock)
        case WasVisited(visited=scene):
            return scene in state.visited
        case IsAccused(accused=suspect):
            return state.accused == suspect
        case IsCited(cited=citation):
            return state.cited.get(citation.as_) == citation.evidence
        case AllOf(all_=parts):
            return all(holds(part, state) for part in parts)
        case AnyOf(any_=parts):
            return any(holds(part, state) for part in parts)
        case NoneOf(not_=inner):
            return not holds(inner, state)
        case _:
            assert_never(condition)
