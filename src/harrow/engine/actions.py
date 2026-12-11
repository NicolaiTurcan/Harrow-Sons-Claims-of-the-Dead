"""What the player can do, and how each action changes a `CaseState`.

Golden paths, the fuzzer and the developer console all play through `act`. An action is a
one-key mapping, like an effect:

    - move: pantry
    - examine: key_hook
    - take: receipt
    - put_back: receipt

Every action costs the minutes `case.yaml` gives it, except taking and putting back evidence.
"""

from typing import Annotated, assert_never

from pydantic import BaseModel, Discriminator, Tag

from harrow.engine.cases.schema import Case, Hotspot
from harrow.engine.conditions import holds
from harrow.engine.effects import apply
from harrow.engine.state import CaseState
from harrow.engine.values import STRICT, Id, single_key


class RefusedError(Exception):
    """The action is not possible now. The message says why, for the developer console."""


class Move(BaseModel):
    model_config = STRICT
    move: Id


class Examine(BaseModel):
    model_config = STRICT
    examine: Id


class Take(BaseModel):
    """Keep the evidence of an examined object in the notebook."""

    model_config = STRICT
    take: Id


class PutBack(BaseModel):
    """Return evidence from the notebook to the object it came from."""

    model_config = STRICT
    put_back: Id


type Action = Annotated[
    Annotated[Move, Tag("move")]
    | Annotated[Examine, Tag("examine")]
    | Annotated[Take, Tag("take")]
    | Annotated[PutBack, Tag("put_back")],
    Discriminator(
        single_key,
        custom_error_type="action",
        custom_error_message="an action is a mapping with one key: move, examine, take, put_back",
    ),
]


def act(case: Case, state: CaseState, action: Action) -> CaseState:
    """The state after the player does `action`; `RefusedError` if it cannot be done now."""
    if case.is_over(state):
        raise RefusedError("the case is over")
    match action:
        case Move(move=scene_id):
            return move(case, state, scene_id)
        case Examine(examine=hotspot_id):
            return examine(case, state, hotspot_id)
        case Take(take=evidence_id):
            return take(case, state, evidence_id)
        case PutBack(put_back=evidence_id):
            return put_back(case, state, evidence_id)
        case _:
            assert_never(action)


def move(case: Case, state: CaseState, scene_id: Id) -> CaseState:
    scene = case.scenes.get(scene_id)
    if scene is None or not holds(scene.available_when, state):
        raise RefusedError(f"scene '{scene_id}' is not open to Graves")
    if scene_id == state.scene:
        raise RefusedError(f"Graves is already in '{scene_id}'")
    state = state.model_copy(update={"scene": scene_id, "visited": state.visited | {scene_id}})
    return spend(case, state, case.manifest.costs.move)


def examine(case: Case, state: CaseState, hotspot_id: Id) -> CaseState:
    hotspot = case.scenes[state.scene].hotspot(hotspot_id)
    if hotspot is None or not holds(hotspot.available_when, state):
        raise RefusedError(f"there is no '{hotspot_id}' to examine here")
    if hotspot_id not in state.examined:
        state = apply(hotspot.on_examine, state)
        state = state.model_copy(update={"examined": state.examined | {hotspot_id}})
    return spend(case, state, case.manifest.costs.examine)


def take(case: Case, state: CaseState, evidence_id: Id) -> CaseState:
    if evidence_id in state.notebook:
        raise RefusedError(f"'{evidence_id}' is already in the notebook")
    source = source_here(case, state, evidence_id)
    if source is None or source.id not in state.examined:
        raise RefusedError(f"examine the object that holds '{evidence_id}' here first")
    if evidence_id not in state.collected:
        state = apply(case.evidence[evidence_id].on_collect, state)
    return state.model_copy(
        update={
            "notebook": state.notebook | {evidence_id},
            "collected": state.collected | {evidence_id},
        }
    )


def put_back(case: Case, state: CaseState, evidence_id: Id) -> CaseState:
    if evidence_id not in state.notebook:
        raise RefusedError(f"'{evidence_id}' is not in the notebook")
    if source_here(case, state, evidence_id) is None:
        raise RefusedError(f"'{evidence_id}' can only go back where it was found")
    return state.model_copy(update={"notebook": state.notebook - {evidence_id}})


def source_here(case: Case, state: CaseState, evidence_id: Id) -> Hotspot | None:
    """The object in the current scene that holds this evidence, if Graves can see it now."""
    return next(
        (
            hotspot
            for hotspot in case.scenes[state.scene].hotspots
            if hotspot.evidence == evidence_id and holds(hotspot.available_when, state)
        ),
        None,
    )


def spend(case: Case, state: CaseState, minutes: int) -> CaseState:
    return state.model_copy(update={"clock": case.manifest.later(state.clock, minutes)})
