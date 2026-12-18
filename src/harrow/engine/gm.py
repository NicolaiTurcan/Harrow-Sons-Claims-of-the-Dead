"""The game master's grants: evidence or a flag given to Graves, as if he had got it himself.

They serve the console for development (`hs gm`), never the game. A grant gives a state the
rules could reach: evidence goes into the notebook through `collect`, with its `on_collect`
effects the first time, wherever Graves is; then a lie the grant breaks is caught. The clock does
not move. A grant the case cannot take raises `RefusedError` with the reason.
"""

from harrow.engine.actions import RefusedError, catch_lies, collect
from harrow.engine.cases.checks import flags_set
from harrow.engine.cases.schema import Case
from harrow.engine.state import CaseState
from harrow.engine.values import Id


def give_evidence(case: Case, state: CaseState, evidence_id: Id) -> CaseState:
    refuse_when_over(case, state)
    if evidence_id not in case.evidence:
        raise RefusedError(f"unknown evidence '{evidence_id}'")
    if evidence_id in state.notebook:
        raise RefusedError(f"'{evidence_id}' is already in the notebook")
    return catch_lies(case, collect(case, state, evidence_id))


def set_flag(case: Case, state: CaseState, flag: Id) -> CaseState:
    refuse_when_over(case, state)
    if flag not in flags_set(case):
        raise RefusedError(f"no effect of the case sets the flag '{flag}'")
    if flag in state.flags:
        raise RefusedError(f"the flag '{flag}' is already set")
    return catch_lies(case, state.model_copy(update={"flags": state.flags | {flag}}))


def refuse_when_over(case: Case, state: CaseState) -> None:
    if case.is_over(state):
        raise RefusedError("the case is over")
