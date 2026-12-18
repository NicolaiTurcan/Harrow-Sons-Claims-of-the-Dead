from collections.abc import Callable
from pathlib import Path

import pytest
from pydantic import TypeAdapter

from harrow.engine.actions import Action, RefusedError, act
from harrow.engine.cases.loader import load_case
from harrow.engine.cases.schema import Case
from harrow.engine.gm import give_evidence, set_flag
from harrow.engine.state import CaseState
from harrow.saves import open_saves

MANOR = Path(__file__).parent / "cases" / "manor"
ACTIONS = TypeAdapter(list[Action])
TELL_THE_LIE: list[object] = [{"move": "pantry"}, {"talk": {"npc": "widow", "topic": "the_night"}}]
type Grant = Callable[[Case, CaseState, str], CaseState]


@pytest.fixture(scope="module")
def manor() -> Case:
    return load_case(MANOR)


def play(case: Case, steps: list[object], state: CaseState | None = None) -> CaseState:
    state = state or case.first_state()
    for action in ACTIONS.validate_python(steps):
        state = act(case, state, action)
    return state


def test_given_evidence_is_collected_with_its_effects_once(manor: Case) -> None:
    start = manor.first_state()

    given = give_evidence(manor, start, "poisoned_decanter")
    put_back = given.model_copy(update={"notebook": frozenset[str]()})
    given_again = give_evidence(manor, put_back, "poisoned_decanter")

    assert given.notebook == {"poisoned_decanter"}
    assert given.trust["hobbs"] == start.trust["hobbs"] - 10  # its on_collect effect
    assert given.clock == start.clock
    assert given.scene == start.scene  # wherever Graves is
    assert given_again.trust["hobbs"] == given.trust["hobbs"]  # the effect applies once


def test_given_evidence_catches_the_lie_it_breaks(manor: Case) -> None:
    told = play(manor, TELL_THE_LIE)

    assert give_evidence(manor, told, "butler_testimony").broken == {"slept_lie"}


def test_a_set_flag_is_one_some_effect_sets(manor: Case) -> None:
    start = manor.first_state()

    assert set_flag(manor, start, "found_key").flags == {"found_key"}
    with pytest.raises(RefusedError, match="no effect of the case sets the flag 'secret'"):
        set_flag(manor, start, "secret")


@pytest.mark.parametrize(
    ("grant", "target", "reason"),
    [
        (give_evidence, "letter", "unknown evidence 'letter'"),
        (give_evidence, "receipt", "'receipt' is already in the notebook"),
        (set_flag, "found_key", "the flag 'found_key' is already set"),
    ],
)
def test_a_grant_the_state_cannot_take_is_refused(
    manor: Case, grant: Grant, target: str, reason: str
) -> None:
    state = manor.first_state().model_copy(
        update={"notebook": frozenset({"receipt"}), "flags": frozenset({"found_key"})}
    )

    with pytest.raises(RefusedError, match=reason):
        grant(manor, state, target)


def test_nothing_is_granted_once_the_case_is_over(manor: Case) -> None:
    over = manor.first_state().model_copy(update={"accused": "widow"})
    assert manor.is_over(over)

    with pytest.raises(RefusedError, match="the case is over"):
        give_evidence(manor, over, "receipt")
    with pytest.raises(RefusedError, match="the case is over"):
        set_flag(manor, over, "found_key")


@pytest.mark.anyio
async def test_the_ledger_keeps_the_first_result_of_a_call() -> None:
    async with open_saves(":memory:") as saves:
        assert await saves.ledger_result("manor-1:cp1:give_evidence:receipt") is None

        first = await saves.put_ledger("manor-1:cp1:give_evidence:receipt", "manor-1", "t", "one")
        second = await saves.put_ledger("manor-1:cp1:give_evidence:receipt", "manor-1", "t", "two")

        assert first == second == "one"
        assert await saves.ledger_result("manor-1:cp1:give_evidence:receipt") == "one"


@pytest.mark.anyio
async def test_the_ledger_is_kept_in_the_saves_file(tmp_path: Path) -> None:
    path = tmp_path / "saves.sqlite"
    async with open_saves(path) as saves:
        await saves.put_ledger("key", "manor-1", "set_flag", "done")

    async with open_saves(path) as saves:
        assert await saves.ledger_result("key") == "done"
