"""Value types shared by the case files and the game state: ids, clock times, one-key mappings."""

import re
from collections.abc import Mapping
from typing import Annotated, cast

from pydantic import BaseModel, BeforeValidator, ConfigDict, StringConstraints

STRICT = ConfigDict(frozen=True, extra="forbid", validate_by_name=True, validate_by_alias=True)
"""Config for everything read from a case file: immutable, and an unknown field is an error."""

ID_PATTERN = r"^[a-z][a-z0-9_]*$"

type Id = Annotated[str, StringConstraints(pattern=ID_PATTERN)]
"""A snake_case name that logic uses to refer to a scene, NPC, evidence, flag, fact or ending."""

CLOCK_PATTERN = re.compile(r"^(?:day ([1-9]\d*), )?([01]?\d|2[0-3]):([0-5]\d)$")
DAY = 24 * 60


def minutes_from_clock(value: object) -> int:
    """Turn "HH:MM" (the first day) or "day 2, HH:MM" into minutes since the first midnight.

    Unquoted times in YAML are not strings: PyYAML reads 21:30 as the base-60 number 1290 and
    09:30 as text, so a number here means the quotes were forgotten.
    """
    if not isinstance(value, str):
        raise ValueError(f'write the time as a quoted "HH:MM" string, not {value!r}')
    match = CLOCK_PATTERN.match(value)
    if match is None:
        raise ValueError(
            f'"{value}" is not a time; use "HH:MM" on the first day, "day 2, HH:MM" after it'
        )
    day = int(match[1] or 1)
    return (day - 1) * DAY + int(match[2]) * 60 + int(match[3])


def clock_from_minutes(minutes: int) -> str:
    day, minute_of_day = divmod(minutes, DAY)
    time = f"{minute_of_day // 60:02d}:{minute_of_day % 60:02d}"
    return f"day {day + 1}, {time}" if day else time


type ClockTime = Annotated[int, BeforeValidator(minutes_from_clock)]
"""A time, written "HH:MM" or "day 2, HH:MM" in YAML, kept as minutes since the first midnight."""


def minutes_of_day(value: object) -> int:
    minutes = minutes_from_clock(value)
    if minutes >= DAY:
        raise ValueError(f'"{value}" names a day; a time of day is written "HH:MM"')
    return minutes


type TimeOfDay = Annotated[int, BeforeValidator(minutes_of_day)]
"""A time on any day, written "HH:MM", kept as minutes since midnight."""


def single_key(value: object) -> str | None:
    """The kind of a one-key YAML mapping such as `{flag: x}`, for Pydantic's `Discriminator`.

    A bare string (`always`) is its own kind. An already built model answers with its only
    field, so conditions and effects can also be written in Python.
    """
    if isinstance(value, str):
        return value
    if isinstance(value, BaseModel):
        name, field = next(iter(type(value).model_fields.items()))
        return field.alias or name
    if isinstance(value, Mapping):
        keys = list(cast(Mapping[object, object], value))
        if len(keys) == 1 and isinstance(keys[0], str):
            return keys[0]
    return None
