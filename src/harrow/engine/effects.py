"""Effects in case files (set a flag, shift trust or pressure) and how they change a `CaseState`.

New scenes and objects need no effect of their own: they appear through `available_when`
conditions on flags that effects set.
"""

from collections.abc import Mapping, Sequence
from typing import Annotated, Self, assert_never

from pydantic import BaseModel, Discriminator, Field, Tag, model_validator

from harrow.engine.state import TRUST_RANGE, CaseState
from harrow.engine.values import STRICT, Id, single_key

LOW, HIGH = TRUST_RANGE


class Shift(BaseModel):
    """Raise (or, negative, lower) one NPC's trust or pressure."""

    model_config = STRICT

    npc: Id
    add: int = Field(ge=-HIGH, le=HIGH)

    @model_validator(mode="after")
    def changes_something(self) -> Self:
        if self.add == 0:
            raise ValueError("add 0 changes nothing")
        return self


class SetFlag(BaseModel):
    model_config = STRICT
    set_flag: Id


class ShiftTrust(BaseModel):
    model_config = STRICT
    trust: Shift


class ShiftPressure(BaseModel):
    model_config = STRICT
    pressure: Shift


type Effect = Annotated[
    Annotated[SetFlag, Tag("set_flag")]
    | Annotated[ShiftTrust, Tag("trust")]
    | Annotated[ShiftPressure, Tag("pressure")],
    Discriminator(
        single_key,
        custom_error_type="effect",
        custom_error_message="an effect is a mapping with one key: set_flag, trust, pressure",
    ),
]


def apply(effects: Sequence[Effect], state: CaseState) -> CaseState:
    """The state after `effects`, in order. Trust and pressure stay within 0-100."""
    for effect in effects:
        match effect:
            case SetFlag(set_flag=flag):
                state = state.model_copy(update={"flags": state.flags | {flag}})
            case ShiftTrust(trust=shift):
                state = state.model_copy(update={"trust": shifted(state.trust, shift)})
            case ShiftPressure(pressure=shift):
                state = state.model_copy(update={"pressure": shifted(state.pressure, shift)})
            case _:
                assert_never(effect)
    return state


def shifted(values: Mapping[Id, int], shift: Shift) -> dict[Id, int]:
    return {**values, shift.npc: min(HIGH, max(LOW, values[shift.npc] + shift.add))}
