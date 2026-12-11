from io import StringIO
from pathlib import Path

import pytest
import yaml

from harrow.engine.actions import Accusation, Accuse, Action, Examine, Line, Move, Talk, act
from harrow.engine.cases.loader import load_case
from harrow.engine.cases.schema import Case
from harrow.engine.choices import choices
from harrow.engine.playthroughs import Playthrough, replay
from harrow.engine.state import CaseState
from harrow.play_text import play_text

MANOR = Path(__file__).parent / "cases" / "manor"
JUSTICE = [
    "talk: {npc: hobbs, topic: widow, tactic: persuade}",
    "talk: {npc: hobbs, topic: widow, tactic: persuade}",
    "examine: decanter",
    "take: poisoned_decanter",
    "move: pantry",
    "examine: key_hook",
    "move: library",
    "examine: drawer",
    "take: receipt",
    "accuse: {suspect: widow, motive: poisoned_decanter, means: receipt,"
    " opportunity: butler_testimony}",
]


@pytest.fixture(scope="module")
def manor() -> Case:
    return load_case(MANOR)


def console(case: Case, lines: list[str], seed: int = 0) -> tuple[CaseState, str]:
    out = StringIO()
    state = play_text(case, seed, StringIO("\n".join(lines) + "\n"), out)
    return state, out.getvalue()


def number_of(case: Case, state: CaseState, action: Action) -> str:
    return str(choices(case, state).index(action) + 1)


def test_the_console_plays_a_case_to_its_ending(manor: Case) -> None:
    state, out = console(manor, JUSTICE)

    assert manor.ending(state).id == "justice"
    assert "hobbs tells saw_widow" in out
    assert "Brandy should not smell bitter." in out  # Graves's thought on the decanter
    assert "ENDING justice: Justice" in out


def test_a_number_picks_from_the_menu_and_a_line_takes_a_tactic(manor: Case) -> None:
    first = manor.first_state()
    ask = number_of(manor, first, Talk(talk=Line(npc="hobbs", topic="the_night")))
    rug = number_of(manor, first, Examine(examine="rug"))

    state, _ = console(manor, [f"{ask} press", rug])

    assert state.pressure["hobbs"] == 10
    assert "served_brandy" in state.revealed
    assert "rug" in state.examined


@pytest.mark.parametrize(
    ("command", "message"),
    [
        ("99", "choose a number from 1 to"),
        ("1 press", "only a line of dialogue takes a tactic"),
        ("move: cellar", "scene 'cellar' is not open to Graves"),
        ("talk: {npc: hobbs, topik: widow}", "talk.topik: Extra inputs are not permitted"),
        ("accuse: {suspect: widow}", "accuse: give evidence for motive, means and opportunity"),
        ("move: [", "not YAML"),
    ],
)
def test_wrong_input_is_explained_and_changes_nothing(
    manor: Case, command: str, message: str
) -> None:
    state, out = console(manor, [command])

    assert state == manor.first_state()
    assert f"! {message}" in out


def test_a_saved_game_replays_to_the_same_state(manor: Case, tmp_path: Path) -> None:
    saved = tmp_path / "justice.yaml"

    state, _ = console(manor, [*JUSTICE, f"save {saved}"], seed=7)
    playthrough = Playthrough.model_validate(yaml.safe_load(saved.read_text(encoding="utf-8")))

    assert playthrough.seed == 7
    assert playthrough.ending == "justice"
    assert replay(manor, playthrough) == state


def test_the_menu_leaves_out_what_the_engine_refuses(manor: Case) -> None:
    first = manor.first_state()
    press = Talk(talk=Line(npc="hobbs", topic="widow", tactic="press"))
    refusing = act(manor, act(manor, first, press), press)  # trust 40 -> 25 -> 10, below 20

    assert Move(move="pantry") in choices(manor, first)
    assert Move(move="library") not in choices(manor, first)  # Graves is there already
    assert Examine(examine="drawer") not in choices(manor, first)  # hidden until the key
    assert not any(isinstance(action, Talk) for action in choices(manor, refusing))
    assert choices(manor, refusing)[-1] == Accuse(accuse=Accusation(suspect="suicide"))


def test_nothing_can_be_done_once_the_case_is_over(manor: Case) -> None:
    state, out = console(manor, ["accuse: {suspect: suicide}", "1"])

    assert choices(manor, state) == []
    assert "! nothing can be done now" in out
