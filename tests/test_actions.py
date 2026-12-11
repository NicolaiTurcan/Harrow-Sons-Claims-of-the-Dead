from pathlib import Path

import pytest
from pydantic import TypeAdapter

from harrow.engine.actions import Action, Examine, RefusedError, act
from harrow.engine.cases.loader import load_case
from harrow.engine.cases.schema import Case
from harrow.engine.state import CaseState
from harrow.engine.values import clock_from_minutes, minutes_from_clock

MANOR = Path(__file__).parent / "cases" / "manor"
ACTIONS = TypeAdapter(list[Action])


@pytest.fixture(scope="module")
def manor() -> Case:
    return load_case(MANOR)


def play(case: Case, steps: list[object], state: CaseState | None = None) -> CaseState:
    state = state or case.first_state()
    for action in ACTIONS.validate_python(steps):
        state = act(case, state, action)
    return state


def at(case: Case, clock: str) -> CaseState:
    return case.first_state().model_copy(update={"clock": minutes_from_clock(clock)})


def test_each_action_costs_its_minutes(manor: Case) -> None:
    state = play(manor, [{"examine": "rug"}, {"move": "pantry"}, {"examine": "key_hook"}])

    assert clock_from_minutes(state.clock) == "08:35"  # 10 + 15 + 10 minutes from 08:00
    assert state.scene == "pantry"
    assert state.visited == {"library", "pantry"}


def test_taking_and_putting_back_evidence_is_free(manor: Case) -> None:
    examined = play(manor, [{"examine": "decanter"}])
    taken = play(manor, [{"take": "poisoned_decanter"}], examined)
    returned = play(manor, [{"put_back": "poisoned_decanter"}], taken)

    assert taken.notebook == {"poisoned_decanter"}
    assert returned.notebook == set()
    assert examined.clock == taken.clock == returned.clock


def test_effects_of_examining_and_collecting_apply_once(manor: Case) -> None:
    state = play(
        manor,
        [
            {"examine": "rug"},
            {"examine": "rug"},
            {"examine": "decanter"},
            {"take": "poisoned_decanter"},
            {"put_back": "poisoned_decanter"},
            {"take": "poisoned_decanter"},
        ],
    )

    assert state.pressure["widow"] == 15  # 10 at the start, +5 for the rug once
    assert state.trust["hobbs"] == 30  # 40 at the start, -10 for the decanter once
    assert state.notebook == {"poisoned_decanter"}


def test_examining_opens_hidden_objects(manor: Case) -> None:
    state = play(
        manor,
        [{"move": "pantry"}, {"examine": "key_hook"}, {"move": "library"}, {"examine": "drawer"}],
    )

    assert state.examined == {"key_hook", "drawer"}


@pytest.mark.parametrize(
    ("steps", "reason"),
    [
        ([{"move": "cellar"}], "scene 'cellar' is not open"),
        ([{"move": "library"}], "already in 'library'"),
        ([{"examine": "key_hook"}], "no 'key_hook' to examine here"),  # it is in the pantry
        ([{"examine": "drawer"}], "no 'drawer' to examine here"),  # hidden until the key
        ([{"take": "poisoned_decanter"}], "examine the object"),
        (
            [{"examine": "decanter"}, {"move": "pantry"}, {"take": "poisoned_decanter"}],
            "examine the object",
        ),
        (
            [{"examine": "decanter"}, {"take": "poisoned_decanter"}, {"take": "poisoned_decanter"}],
            "already in the notebook",
        ),
        ([{"put_back": "poisoned_decanter"}], "not in the notebook"),
        (
            [
                {"examine": "decanter"},
                {"take": "poisoned_decanter"},
                {"move": "pantry"},
                {"put_back": "poisoned_decanter"},
            ],
            "only go back where it was found",
        ),
    ],
)
def test_impossible_action_is_refused(manor: Case, steps: list[object], reason: str) -> None:
    *before, last = steps

    with pytest.raises(RefusedError, match=reason):
        play(manor, [last], play(manor, before))


@pytest.mark.parametrize(
    ("clock", "minutes", "after"),
    [
        ("21:40", 15, "21:55"),
        ("21:50", 10, "day 2, 07:00"),  # work that ends at bedtime ends in bed
        ("21:55", 15, "day 2, 07:00"),
    ],
)
def test_work_past_bedtime_ends_in_bed(manor: Case, clock: str, minutes: int, after: str) -> None:
    assert clock_from_minutes(manor.manifest.later(minutes_from_clock(clock), minutes)) == after


def test_graves_sleeps_after_the_last_action_of_the_day(manor: Case) -> None:
    state = play(manor, [{"move": "pantry"}], at(manor, "21:50"))

    assert clock_from_minutes(state.clock) == "day 2, 07:00"


def test_running_out_of_time_ends_the_case_unsolved(manor: Case) -> None:
    state = play(manor, [{"examine": "rug"}], at(manor, "day 2, 11:55"))

    assert manor.is_over(state)
    assert manor.ending(state).id == "unsolved"
    with pytest.raises(RefusedError, match="the case is over"):
        act(manor, state, Examine(examine="rug"))


def test_case_state_survives_a_json_round_trip(manor: Case) -> None:
    state = play(manor, [{"examine": "decanter"}, {"take": "poisoned_decanter"}])

    assert CaseState.model_validate_json(state.model_dump_json()) == state
