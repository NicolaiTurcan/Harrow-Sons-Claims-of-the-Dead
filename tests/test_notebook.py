from pathlib import Path

import pytest
from pydantic import TypeAdapter

from harrow.engine.actions import Action, act
from harrow.engine.cases.loader import load_case
from harrow.engine.cases.schema import Case
from harrow.engine.notebook import Statement, broken_now, statements
from harrow.engine.state import CaseState

MANOR = Path(__file__).parent / "cases" / "manor"
ACTIONS = TypeAdapter(list[Action])
PERSUADE_HOBBS = {"talk": {"npc": "hobbs", "topic": "widow", "tactic": "persuade"}}
ASK_WIDOW = {"talk": {"npc": "widow", "topic": "the_night"}}


@pytest.fixture(scope="module")
def manor() -> Case:
    return load_case(MANOR)


def play(case: Case, steps: list[object], state: CaseState | None = None) -> CaseState:
    state = state or case.first_state()
    for action in ACTIONS.validate_python(steps):
        state = act(case, state, action)
    return state


def test_the_notebook_holds_what_was_told_with_the_caught_lies_marked(manor: Case) -> None:
    lied = play(manor, [{"move": "pantry"}, ASK_WIDOW])
    caught = play(manor, [{"move": "library"}, PERSUADE_HOBBS, PERSUADE_HOBBS], lied)

    assert statements(manor, lied) == [Statement("widow", "slept_lie")]
    assert statements(manor, caught) == [
        Statement("hobbs", "saw_widow"),  # the case's NPCs in order, not the order told
        Statement("widow", "slept_lie", broken=True),
    ]
    assert statements(manor, caught)[1].key == "npcs.widow.facts.slept_lie"


def test_only_the_turn_that_catches_a_lie_reports_it(manor: Case) -> None:
    before = play(manor, [PERSUADE_HOBBS])
    after = play(manor, [PERSUADE_HOBBS], before)
    lied = play(manor, [{"move": "pantry"}, ASK_WIDOW], after)
    again = play(manor, [ASK_WIDOW], lied)

    assert broken_now(manor, before, after) == []  # the evidence came, but no lie was told yet
    assert broken_now(manor, after, lied) == [Statement("widow", "slept_lie", broken=True)]
    assert broken_now(manor, lied, again) == []
