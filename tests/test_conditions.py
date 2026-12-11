import pytest
from pydantic import TypeAdapter, ValidationError

from harrow.engine.conditions import Condition, holds
from harrow.engine.effects import Effect, apply
from harrow.engine.state import CaseState, Presentation
from harrow.engine.values import clock_from_minutes

CONDITION = TypeAdapter(Condition)
EFFECTS = TypeAdapter(list[Effect])

STATE = CaseState(
    clock=10 * 60,
    scene="study",
    trust={"agnes": 60, "croft": 20},
    pressure={"agnes": 0, "croft": 75},
    flags=frozenset({"examined_lock"}),
    notebook=frozenset({"brandy_glass"}),
    presented=frozenset({Presentation(evidence="brandy_glass", npc="penhallow")}),
    visited=frozenset({"study"}),
    accused="agnes",
    cited={"motive": "memorial_card"},
)


def check(condition: object, state: CaseState = STATE) -> bool:
    return holds(CONDITION.validate_python(condition), state)


@pytest.mark.parametrize(
    ("condition", "expected"),
    [
        ("always", True),
        ({"flag": "examined_lock"}, True),
        ({"flag": "missing_vial"}, False),
        ({"evidence": "brandy_glass"}, True),
        ({"evidence": "memorial_card"}, False),  # cited, but not in the notebook
        ({"presented": {"evidence": "brandy_glass", "npc": "penhallow"}}, True),
        ({"presented": {"evidence": "brandy_glass", "npc": "agnes"}}, False),
        ({"trust": {"npc": "agnes", "gte": 60}}, True),  # bounds are inclusive
        ({"trust": {"npc": "agnes", "gte": 61}}, False),
        ({"trust": {"npc": "croft", "lte": 20}}, True),
        ({"trust": {"npc": "croft", "gte": 10, "lte": 19}}, False),
        ({"pressure": {"npc": "croft", "gte": 75}}, True),
        ({"pressure": {"npc": "agnes", "gte": 1}}, False),
        ({"time": {"after": "10:00"}}, True),  # `after` includes its minute
        ({"time": {"before": "10:00"}}, False),  # `before` does not
        ({"time": {"after": "09:00", "before": "day 2, 09:00"}}, True),
        ({"visited": "study"}, True),
        ({"visited": "boathouse"}, False),
        ({"accused": "agnes"}, True),
        ({"accused": "suicide"}, False),
        ({"cited": {"evidence": "memorial_card", "as": "motive"}}, True),
        ({"cited": {"evidence": "memorial_card", "as": "means"}}, False),  # the wrong slot
        ({"cited": {"evidence": "brandy_glass", "as": "motive"}}, False),
    ],
)
def test_simple_condition(condition: object, expected: bool) -> None:
    assert check(condition) is expected


@pytest.mark.parametrize(
    ("condition", "expected"),
    [
        ({"all": [{"flag": "examined_lock"}, {"visited": "study"}]}, True),
        ({"all": [{"flag": "examined_lock"}, {"visited": "boathouse"}]}, False),
        ({"any": [{"flag": "missing_vial"}, {"visited": "study"}]}, True),
        ({"any": [{"flag": "missing_vial"}, {"visited": "boathouse"}]}, False),
        ({"not": {"flag": "missing_vial"}}, True),
        ({"not": "always"}, False),
        (
            {
                "any": [
                    {"evidence": "memorial_card"},
                    {"all": [{"trust": {"npc": "agnes", "gte": 60}}, {"flag": "examined_lock"}]},
                ]
            },
            True,
        ),
    ],
)
def test_combined_condition(condition: object, expected: bool) -> None:
    assert check(condition) is expected


def test_time_runs_into_the_second_day() -> None:
    next_morning = STATE.model_copy(update={"clock": 24 * 60 + 8 * 60})

    assert check({"time": {"after": "day 2, 08:00"}}, next_morning)
    assert not check({"time": {"after": "day 2, 08:00"}})
    assert clock_from_minutes(next_morning.clock) == "day 2, 08:00"


@pytest.mark.parametrize(
    ("condition", "message"),
    [
        ({"flg": "x"}, "a condition is `always` or a mapping with one key"),
        ({"flag": "x", "visited": "y"}, "a mapping with one key"),
        ("sometimes", "a mapping with one key"),
        ({"flag": "Examined-Lock"}, "should match pattern"),
        ({"trust": {"npc": "agnes"}}, "give gte, lte or both"),
        ({"trust": {"npc": "agnes", "gte": 101}}, "less than or equal to 100"),
        ({"time": {"after": "25:00"}}, "is not a time"),
        ({"time": {"after": 1290}}, "quoted"),  # what PyYAML makes of an unquoted 21:30
        ({"time": {"after": "12:00", "before": "11:00"}}, "after must be earlier than before"),
        ({"all": []}, "at least 1 item"),
    ],
)
def test_bad_condition_is_rejected(condition: object, message: str) -> None:
    with pytest.raises(ValidationError, match=message):
        CONDITION.validate_python(condition)


def test_effects_set_flags_and_shift_within_bounds() -> None:
    effects = EFFECTS.validate_python(
        [
            {"set_flag": "missing_vial"},
            {"trust": {"npc": "agnes", "add": 55}},
            {"pressure": {"npc": "croft", "add": -80}},
        ]
    )

    after = apply(effects, STATE)

    assert "missing_vial" in after.flags
    assert after.trust["agnes"] == 100
    assert after.pressure["croft"] == 0
    assert after.trust["croft"] == STATE.trust["croft"]


def test_apply_leaves_the_old_state_unchanged() -> None:
    before = STATE.model_dump_json()

    apply(
        EFFECTS.validate_python([{"set_flag": "x"}, {"trust": {"npc": "agnes", "add": 5}}]), STATE
    )

    assert STATE.model_dump_json() == before


@pytest.mark.parametrize(
    ("effect", "message"),
    [
        ({"unlock": "x"}, "an effect is a mapping with one key"),
        ({"trust": {"npc": "agnes", "add": 0}}, "add 0 changes nothing"),
        ({"trust": {"npc": "agnes"}}, "Field required"),
    ],
)
def test_bad_effect_is_rejected(effect: object, message: str) -> None:
    with pytest.raises(ValidationError, match=message):
        EFFECTS.validate_python([effect])


def test_state_survives_a_save_as_json() -> None:
    assert CaseState.model_validate_json(STATE.model_dump_json()) == STATE
