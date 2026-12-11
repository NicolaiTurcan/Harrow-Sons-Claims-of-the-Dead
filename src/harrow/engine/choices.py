"""What the player can do now: every action the engine accepts in a state.

The developer console numbers these; the fuzzer and the bot player will pick from them. The
engine itself decides what is possible: a candidate is kept only if `act` accepts it, so the
rules live in one place.

Two kinds of action are listed in one form only:
- a line of dialogue is listed with the `ask` tactic; any other tactic is possible as well;
- an accusation is listed only as `suicide`: naming an NPC takes three pieces of evidence, too
  many combinations to list.
"""

from collections.abc import Iterator

from harrow.engine.actions import (
    Accept,
    Accusation,
    Accuse,
    Action,
    Decline,
    Examine,
    Line,
    Move,
    Present,
    PutBack,
    RefusedError,
    Take,
    Talk,
    act,
)
from harrow.engine.cases.schema import Case, Npc
from harrow.engine.conditions import SUICIDE
from harrow.engine.state import CaseState, Presentation
from harrow.engine.values import Id


def choices(case: Case, state: CaseState) -> list[Action]:
    """The actions possible in `state`, in a stable order; none once the case is over."""
    return [action for action in candidates(case, state) if is_possible(case, state, action)]


def is_possible(case: Case, state: CaseState, action: Action) -> bool:
    try:
        act(case, state, action)
    except RefusedError:
        return False
    return True


def candidates(case: Case, state: CaseState) -> Iterator[Action]:
    for scene_id in case.scenes:
        yield Move(move=scene_id)
    for hotspot in case.scenes[state.scene].hotspots:
        yield Examine(examine=hotspot.id)
        if hotspot.evidence is not None:
            yield Take(take=hotspot.evidence)
    for evidence_id in sorted(state.notebook):
        yield PutBack(put_back=evidence_id)
    for npc_id, npc in case.npcs.items():
        if npc.scene != state.scene:
            continue
        yield Talk(talk=Line(npc=npc_id))
        for topic in topics(npc):
            yield Talk(talk=Line(npc=npc_id, topic=topic))
        for evidence_id in sorted(state.notebook):
            yield Present(present=Presentation(evidence=evidence_id, npc=npc_id))
        for deal in npc.deals:
            yield Accept(accept=deal.id)
            yield Decline(decline=deal.id)
    yield Accuse(accuse=Accusation(suspect=SUICIDE))


def topics(npc: Npc) -> list[Id]:
    """The topics an NPC has facts on, in the order of the NPC file. Other topics are small talk
    for the engine: they reveal nothing."""
    return list(dict.fromkeys(fact.topic for fact in npc.facts))
