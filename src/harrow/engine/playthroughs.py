"""A recorded game: its seed and actions, written like this:

    seed: 7
    ending: justice
    actions:
      - move: pantry
      - talk: {npc: widow, topic: receipt, tactic: press}

The developer console saves one with `save`. A golden path is such a file with its ending, in
`cases/<case>/playthroughs/<ending>.yaml`.
"""

from collections.abc import Mapping
from typing import cast

from pydantic import BaseModel

from harrow.engine.actions import Action, act
from harrow.engine.cases.schema import Case
from harrow.engine.state import CaseState
from harrow.engine.values import STRICT, Id


class Playthrough(BaseModel):
    model_config = STRICT

    seed: int = 0
    ending: Id | None = None
    """The ending the actions reach; None for a game that is not over."""
    actions: list[Action]


def replay(case: Case, playthrough: Playthrough) -> CaseState:
    """The state after the actions; `RefusedError` if one of them is not possible."""
    state = case.first_state(playthrough.seed)
    for action in playthrough.actions:
        state = act(case, state, action)
    return state


def action_yaml(action: Action) -> str:
    """One action on one line, such as `talk: {npc: widow, topic: receipt, tactic: press}`.
    Fields left at their default are left out. Every value is an id, so nothing needs quotes."""
    ((kind, value),) = action.model_dump(mode="json", exclude_defaults=True).items()
    if isinstance(value, Mapping):
        fields = cast(Mapping[str, str], value)
        inline = ", ".join(f"{key}: {field}" for key, field in fields.items())
        return f"{kind}: {{{inline}}}"
    return f"{kind}: {value}"


def playthrough_yaml(playthrough: Playthrough) -> str:
    lines = [f"seed: {playthrough.seed}"]
    if playthrough.ending is not None:
        lines.append(f"ending: {playthrough.ending}")
    lines.append("actions:" if playthrough.actions else "actions: []")
    lines += [f"  - {action_yaml(action)}" for action in playthrough.actions]
    return "\n".join(lines) + "\n"
