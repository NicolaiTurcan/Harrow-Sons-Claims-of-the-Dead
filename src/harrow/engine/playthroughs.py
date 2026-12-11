"""A recorded game: its seed and actions, written like this:

    seed: 7
    ending: justice
    actions:
      - move: pantry
      - talk: {npc: widow, topic: receipt, tactic: press}

The developer console saves one with `save`. A golden path is such a file with its ending, in
`cases/<case>/playthroughs/`; `validate-case` replays them all, and every ending needs one.
"""

from collections.abc import Mapping
from pathlib import Path
from typing import cast

import yaml
from pydantic import BaseModel, ValidationError

from harrow.engine.actions import Action, RefusedError, act
from harrow.engine.cases.loader import location
from harrow.engine.cases.problems import Problem
from harrow.engine.cases.schema import Case
from harrow.engine.state import CaseState
from harrow.engine.values import STRICT, Id

PLAYTHROUGHS_DIR = "playthroughs"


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


def check_playthroughs(case: Case) -> list[Problem]:
    """Replay every golden path of the case: each must reach the ending it names, and every
    ending must be reached by one."""
    problems: list[Problem] = []
    reached: set[str] = set()
    for path in sorted((case.folder / PLAYTHROUGHS_DIR).glob("*.yaml")):
        file = f"{PLAYTHROUGHS_DIR}/{path.name}"
        playthrough = read_playthrough(path, file, problems)
        if playthrough is None:
            continue
        ending = reached_ending(case, playthrough, file, problems)
        if ending is not None:
            reached.add(ending)
    missing = "missing: every ending needs a golden path"
    problems += [
        Problem(f"{PLAYTHROUGHS_DIR}/{ending.id}.yaml", "", missing)
        for ending in case.endings
        if ending.id not in reached
    ]
    return problems


def read_playthrough(path: Path, file: str, problems: list[Problem]) -> Playthrough | None:
    try:
        return Playthrough.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))
    except yaml.YAMLError as exc:
        problems.append(Problem(file, "", f"not valid YAML: {exc}"))
    except ValidationError as exc:
        problems += [Problem(file, location("", e["loc"]), e["msg"]) for e in exc.errors()]
    return None


def reached_ending(
    case: Case, playthrough: Playthrough, file: str, problems: list[Problem]
) -> str | None:
    """The ending the golden path reaches, if it is the one it names; otherwise a problem."""
    state = case.first_state(playthrough.seed)
    for index, action in enumerate(playthrough.actions):
        try:
            state = act(case, state, action)
        except RefusedError as exc:
            problems.append(Problem(file, f"actions[{index}]", f"refused: {exc}"))
            return None
    if not case.is_over(state):
        problems.append(Problem(file, "actions", "the case is not over after the last action"))
        return None
    ending = case.ending(state).id
    if ending != playthrough.ending:
        problems.append(Problem(file, "ending", f"the actions reach '{ending}' instead"))
        return None
    return ending
