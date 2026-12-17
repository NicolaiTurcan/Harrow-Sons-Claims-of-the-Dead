from pathlib import Path

import pytest
from pydantic import TypeAdapter, ValidationError

from harrow.engine.actions import Action, Examine, RefusedError, act
from harrow.engine.cases.loader import load_case
from harrow.engine.cases.schema import Case
from harrow.engine.state import CaseState
from harrow.engine.values import clock_from_minutes, minutes_from_clock

MANOR = Path(__file__).parent / "cases" / "manor"
ACTIONS = TypeAdapter(list[Action])
FIND_RECEIPT: list[object] = [
    {"move": "pantry"},
    {"examine": "key_hook"},
    {"move": "library"},
    {"examine": "drawer"},
    {"take": "receipt"},
]
SHOW_RECEIPT: list[object] = [
    {"move": "pantry"},
    {"present": {"evidence": "receipt", "npc": "widow"}},
]
FULL_CASE = {"motive": "poisoned_decanter", "means": "receipt", "opportunity": "butler_testimony"}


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

    assert clock_from_minutes(state.clock) == "08:25"  # 5 + 15 + 5 minutes from 08:00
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
        ([{"talk": {"npc": "widow", "topic": "the_night"}}], "'widow' is not here"),
        ([{"talk": {"npc": "hobbs", "topic": "the_weather"}}], "not a topic of this case"),
        ([{"present": {"evidence": "receipt", "npc": "hobbs"}}], "not in the notebook"),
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


def test_asking_reveals_only_the_unlocked_facts_on_its_topic(manor: Case) -> None:
    state = play(
        manor,
        [
            {"talk": {"npc": "hobbs", "topic": "the_night"}},
            {"talk": {"npc": "hobbs", "topic": "widow"}},  # trust 40; this fact needs 60
        ],
    )

    assert state.revealed == {"served_brandy"}
    assert clock_from_minutes(state.clock) == "08:15"  # one conversation, however many lines


def test_a_conversation_costs_its_minutes_once(manor: Case) -> None:
    ask = {"talk": {"npc": "hobbs", "topic": "the_night"}}

    talked = play(manor, [ask, ask, ask])
    again = play(manor, [{"move": "pantry"}, {"move": "library"}, ask], talked)

    assert clock_from_minutes(talked.clock) == "08:15"
    assert clock_from_minutes(again.clock) == "09:00"  # moving away ended it: 15 + 15 + 15


def test_each_persuasion_in_a_conversation_gains_half_as_much(manor: Case) -> None:
    persuade = {"talk": {"npc": "hobbs", "topic": "the_night", "tactic": "persuade"}}

    state = play(manor, [persuade, persuade, persuade])
    assert state.trust["hobbs"] == 40 + 15 + 7 + 3

    state = play(manor, [{"move": "pantry"}, {"move": "library"}, persuade], state)
    assert state.trust["hobbs"] == 65 + 15  # leaving the room ended the conversation


def test_an_unlocked_fact_gives_its_testimony_once(manor: Case) -> None:
    persuade = {"talk": {"npc": "hobbs", "topic": "widow", "tactic": "persuade"}}

    state = play(manor, [persuade, persuade])  # trust 55, then 62: the fact needs 60
    assert state.revealed == {"saw_widow"}
    assert state.notebook == {"butler_testimony"}

    asked_again = play(manor, [{"talk": {"npc": "hobbs", "topic": "widow"}}], state)
    assert asked_again.notebook == state.notebook


def test_pressing_too_hard_makes_the_npc_refuse_for_a_while(manor: Case) -> None:
    press = {"talk": {"npc": "hobbs", "topic": "widow", "tactic": "press"}}

    state = play(manor, [press, press])  # trust 40 -> 25 -> 10, below 20

    assert state.trust["hobbs"] == 10
    assert state.pressure["hobbs"] == 20
    with pytest.raises(RefusedError, match="refuses to talk until 10:15"):
        play(manor, [{"talk": {"npc": "hobbs", "topic": "the_night"}}], state)
    later = state.model_copy(update={"clock": minutes_from_clock("10:15")})
    assert play(manor, [{"talk": {"npc": "hobbs", "topic": "the_night"}}], later).revealed == {
        "served_brandy"
    }


def test_presenting_evidence_reacts_once_and_asks_about_it(manor: Case) -> None:
    shown = play(manor, FIND_RECEIPT + SHOW_RECEIPT)
    shown_again = play(manor, SHOW_RECEIPT[1:], shown)

    assert shown.pressure["widow"] == 50  # 10 + 40 for the receipt
    assert shown.revealed == {"bought_poison"}  # the receipt is the fact's topic
    assert "widow_confessed" in shown.flags
    assert shown_again.pressure["widow"] == 50
    assert shown_again.clock == shown.clock  # presenting in the same conversation is free


def test_a_rude_line_reveals_nothing_and_costs_trust(manor: Case) -> None:
    rude = {"talk": {"npc": "hobbs", "topic": "the_night", "tactic": "rude"}}

    state = play(manor, [rude, rude])

    assert state.trust["hobbs"] == 20  # 40, -10 twice: not below 20 yet
    assert state.revealed == set()
    assert clock_from_minutes(state.clock) == "08:15"
    assert "hobbs" in play(manor, [rude], state).refusing


def test_small_talk_reveals_nothing(manor: Case) -> None:
    state = play(manor, [{"talk": {"npc": "hobbs", "tactic": "persuade"}}])

    assert state.trust["hobbs"] == 55
    assert state.revealed == set()


def test_a_deal_on_offer_is_answered_once(manor: Case) -> None:
    offered = play(manor, FIND_RECEIPT + SHOW_RECEIPT)

    accepted = play(manor, [{"accept": "quiet_settlement"}], offered)
    declined = play(manor, [{"decline": "quiet_settlement"}], offered)

    assert "settlement_accepted" in accepted.flags
    assert declined.pressure["widow"] == offered.pressure["widow"] + 20
    with pytest.raises(RefusedError, match="not offering 'quiet_settlement'"):
        play(manor, [{"decline": "quiet_settlement"}], accepted)


@pytest.mark.parametrize(
    ("steps", "reason"),
    [
        ([{"move": "pantry"}, {"accept": "quiet_settlement"}], "not offering"),
        ([{"accept": "quiet_settlement"}], "'widow' is not here"),
        ([{"accept": "hush_money"}], "no deal 'hush_money'"),
        ([{"accuse": {"suspect": "gardener", **FULL_CASE}}], "neither an NPC nor suicide"),
        ([{"accuse": {"suspect": "widow", **FULL_CASE}}], "the motive, 'poisoned_decanter'"),
    ],
)
def test_impossible_deal_or_accusation_is_refused(
    manor: Case, steps: list[object], reason: str
) -> None:
    with pytest.raises(RefusedError, match=reason):
        play(manor, steps)


@pytest.mark.parametrize(
    ("accusation", "reason"),
    [
        ({"suspect": "suicide", "motive": "receipt"}, "suicide takes no evidence"),
        ({"suspect": "widow", "motive": "receipt", "means": "receipt"}, "give evidence for"),
    ],
)
def test_accusation_slots_must_fit_the_verdict(accusation: dict[str, str], reason: str) -> None:
    with pytest.raises(ValidationError, match=reason):
        ACTIONS.validate_python([{"accuse": accusation}])


def test_the_full_case_against_the_widow_ends_in_justice(manor: Case) -> None:
    persuade = {"talk": {"npc": "hobbs", "topic": "widow", "tactic": "persuade"}}
    steps = [persuade, persuade, {"examine": "decanter"}, {"take": "poisoned_decanter"}]

    state = play(manor, steps + FIND_RECEIPT + [{"accuse": {"suspect": "widow", **FULL_CASE}}])

    assert manor.is_over(state)
    assert manor.ending(state).id == "justice"
    with pytest.raises(RefusedError, match="the case is over"):
        play(manor, [{"examine": "rug"}], state)


def test_suicide_needs_no_evidence(manor: Case) -> None:
    state = play(manor, [{"accuse": {"suspect": "suicide"}}])

    assert manor.ending(state).id == "wrong_verdict"


def search_bedroom(case: Case, seed: int, examinations: int) -> CaseState:
    """Examine the jewel box until the widow walks in or `examinations` are done."""
    state = play(case, [{"move": "bedroom"}], case.first_state(seed))
    for _ in range(examinations):
        if state.scene != "bedroom":
            break
        state = act(case, state, Examine(examine="jewel_box"))
    return state


def test_one_seed_gives_one_outcome(manor: Case) -> None:
    searches = [search_bedroom(manor, seed, 3) for seed in range(10)]

    assert searches == [search_bedroom(manor, seed, 3) for seed in range(10)]
    assert len({state.rolls for state in searches}) > 1  # caught sooner or later by seed


def test_the_risk_grows_with_each_examination(manor: Case) -> None:
    for seed in range(20):  # 40%, 80%, then 100%: the widow walks in by the third
        assert search_bedroom(manor, seed, 3).scene == "library"


def test_caught_searching_graves_is_put_out_and_the_room_closed(manor: Case) -> None:
    seed = next(seed for seed in range(100) if search_bedroom(manor, seed, 1).scene == "library")

    state = search_bedroom(manor, seed, 1)

    assert state.scene == "library"
    assert state.trust["widow"] == 30  # 50 - 20
    assert "saw_jewels" not in state.flags  # the examination was cut short
    assert clock_from_minutes(state.clock) == "08:20"
    with pytest.raises(RefusedError, match="'bedroom' is closed to Graves until 10:20"):
        play(manor, [{"move": "bedroom"}], state)
    later = state.model_copy(update={"clock": minutes_from_clock("10:20")})
    assert play(manor, [{"move": "bedroom"}], later).scene == "bedroom"
    assert CaseState.model_validate_json(state.model_dump_json()) == state


def test_rooms_without_risk_never_catch_graves(manor: Case) -> None:
    for seed in range(20):
        state = play(manor, [{"examine": "rug"}] * 30, manor.first_state(seed))
        assert state.scene == "library"
        assert state.rolls == 0


def test_case_state_survives_a_json_round_trip(manor: Case) -> None:
    ask = {"talk": {"npc": "hobbs", "topic": "the_night"}}
    press = {"talk": {"npc": "hobbs", "topic": "the_night", "tactic": "press"}}
    state = play(manor, [{"examine": "decanter"}, {"take": "poisoned_decanter"}, ask, press])
    assert state.refusing
    assert state.revealed

    assert CaseState.model_validate_json(state.model_dump_json()) == state


ASK_WIDOW_NIGHT: list[object] = [{"talk": {"npc": "widow", "topic": "the_night"}}]
PERSUADE_HOBBS = {"talk": {"npc": "hobbs", "topic": "widow", "tactic": "persuade"}}
BUTLER_TESTIMONY: list[object] = [PERSUADE_HOBBS, PERSUADE_HOBBS]  # trust 40 -> 55 -> 62


def test_a_lie_told_first_is_caught_when_the_evidence_comes(manor: Case) -> None:
    told = play(manor, [{"move": "pantry"}, *ASK_WIDOW_NIGHT])
    assert "slept_lie" in told.revealed
    assert told.broken == set()

    caught = play(manor, [{"move": "library"}, *BUTLER_TESTIMONY], told)

    assert caught.notebook == {"butler_testimony"}
    assert caught.broken == {"slept_lie"}


def test_a_lie_told_against_evidence_in_hand_is_caught_at_once(manor: Case) -> None:
    found = play(manor, BUTLER_TESTIMONY)
    assert found.broken == set()  # the evidence alone catches nothing: no lie told yet

    caught = play(manor, [{"move": "pantry"}, *ASK_WIDOW_NIGHT], found)

    assert caught.broken == {"slept_lie"}


def test_a_caught_lie_stays_caught_without_its_evidence(manor: Case) -> None:
    caught = play(manor, [*BUTLER_TESTIMONY, {"move": "pantry"}, *ASK_WIDOW_NIGHT])
    without = caught.model_copy(update={"notebook": frozenset[str]()})

    assert play(manor, [{"move": "library"}], without).broken == {"slept_lie"}


def test_a_state_saved_before_lies_were_caught_loads(manor: Case) -> None:
    saved = manor.first_state().model_dump(mode="json", exclude={"broken"})

    assert CaseState.model_validate(saved).broken == set()
