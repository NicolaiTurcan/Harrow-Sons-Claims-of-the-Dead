import asyncio
from collections.abc import Sequence
from io import StringIO
from pathlib import Path

import pytest
import yaml

from harrow.agents.npc_prompt import NpcTurn, Spoken
from harrow.agents.turn import Speak, TurnContext
from harrow.engine.actions import Accusation, Accuse, Action, Examine, Line, Move, Talk, act
from harrow.engine.cases.loader import load_case
from harrow.engine.cases.schema import Case
from harrow.engine.choices import choices
from harrow.engine.playthroughs import Playthrough, replay
from harrow.engine.state import CaseState
from harrow.game import Games
from harrow.knowledge.chunks import Chunk
from harrow.play_text import play_text
from harrow.saves import Saves, open_saves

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
    "confirm",
]


@pytest.fixture(scope="module")
def manor() -> Case:
    return load_case(MANOR)


def console(
    case: Case,
    lines: list[str],
    seed: int = 0,
    speak: Speak | None = None,
    language: str = "en",
) -> tuple[CaseState, str]:
    """Play `lines` in the console with the saves in memory; the last state and the output."""

    async def play() -> tuple[CaseState, str]:
        async with open_saves(":memory:") as saves:
            return await sessions(case, saves, [lines], seed, speak, language)

    return asyncio.run(play())


async def sessions(
    case: Case,
    saves: Saves,
    runs: list[list[str]],
    seed: int = 0,
    speak: Speak | None = None,
    language: str = "en",
) -> tuple[CaseState, str]:
    """Several runs of the console on the same saves, each after the first with --continue."""
    games = Games(TurnContext(case, language, speak=speak), saves)
    out = StringIO()
    state = case.first_state(seed)
    for number, lines in enumerate(runs):
        given = StringIO("\n".join(lines) + "\n")
        state = await play_text(games, given, out, seed, resume=number > 0)
    return state, out.getvalue()


def number_of(case: Case, state: CaseState, action: Action) -> str:
    return str(choices(case, state).index(action) + 1)


def test_the_console_plays_a_case_to_its_ending(manor: Case) -> None:
    state, out = console(manor, JUSTICE)

    assert manor.ending(state).id == "justice"
    assert "hobbs tells saw_widow" in out
    assert "Brandy should not smell bitter." in out  # Graves's thought on the decanter
    assert "ENDING justice: Justice" in out


def test_a_caught_lie_shows_graves_thought_on_it(manor: Case) -> None:
    lines = [*JUSTICE[:5], "talk: {npc: widow, topic: the_night}", *JUSTICE[5:]]

    state, out = console(manor, lines)

    assert manor.ending(state).id == "justice"
    assert "widow tells slept_lie" in out
    assert "Graves: Yet the butler saw her leave the library at midnight" in out
    assert "broken + slept_lie" in out
    assert "broken:   slept_lie" in out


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
    state, out = console(manor, ["accuse: {suspect: suicide}", "confirm", "1"])

    assert choices(manor, state) == []
    assert "! nothing can be done now" in out


class Listener:
    """Stands in for the model: answers every turn with the same line and keeps the turns."""

    def __init__(self) -> None:
        self.turns: list[NpcTurn] = []

    async def __call__(self, turn: NpcTurn, lore: Sequence[Chunk]) -> Spoken:
        self.turns.append(turn)
        return Spoken(text=f"An answer to: {turn.words}", emotion="nervous")


def test_with_the_model_a_line_asks_for_graves_words_and_prints_the_reply(manor: Case) -> None:
    listener = Listener()
    lines = [
        "talk: {npc: hobbs, topic: the_night}",
        "Where were you at ten?",
        "talk: {npc: hobbs, topic: the_night}",
        "And then?",
    ]

    _, out = console(manor, lines, speak=listener, language="de")

    assert 'Hobbs (nervous): "An answer to: Where were you at ten?"' in out
    first, second = listener.turns
    assert (first.npc_id, first.language) == ("hobbs", "de")
    assert "served_brandy" in first.after.revealed - first.before.revealed
    assert [line.text for line in second.history] == [
        "Where were you at ten?",
        "An answer to: Where were you at ten?",
    ]


def test_a_rude_line_or_no_words_never_reach_the_model(manor: Case) -> None:
    listener = Listener()
    lines = ["talk: {npc: hobbs, tactic: rude}", "talk: {npc: hobbs}", ""]

    _, out = console(manor, lines, speak=listener)

    assert listener.turns == []
    assert "I'm sure I don't follow you, sir." in out  # Hobbs's rebuff


def test_the_fixed_line_shows_graves_notes_and_why(manor: Case) -> None:
    async def failing(turn: NpcTurn, lore: Sequence[Chunk]) -> Spoken:
        return Spoken(text="Forgive me.", emotion="neutral", notes=("Hobbs: ten.",), failure="x")

    lines = ["talk: {npc: hobbs, topic: the_night}", "Where were you?"]
    _, out = console(manor, lines, speak=failing)

    assert "Mr Graves notes: Hobbs: ten." in out
    assert "[fixed line: x]" in out


# ---------------------------------------------------------------- questions and saves

WIDOW_CONFESSES = [
    "move: pantry",
    "examine: key_hook",
    "move: library",
    "examine: drawer",
    "take: receipt",
    "move: pantry",
    "present: {evidence: receipt, npc: widow}",
]


def test_a_deal_waits_for_its_answer_before_anything_else(manor: Case) -> None:
    state, out = console(manor, [*WIDOW_CONFESSES, "move: library", "accept"])

    assert "widow waits for an answer to quiet_settlement" in out
    assert "! answer accept or decline" in out
    assert "settlement_accepted" in state.flags
    assert state.scene == "pantry"


def test_an_accusation_can_be_taken_back_or_confirmed(manor: Case) -> None:
    state, out = console(manor, ["accuse: {suspect: suicide}", "back"])

    assert "Accuse suicide? This closes the case." in out
    assert "The accusation is held back" in out
    assert state == manor.first_state()

    state, out = console(manor, ["accuse: {suspect: suicide}", "confirm"])

    suicide = Accuse(accuse=Accusation(suspect="suicide"))
    assert state == act(manor, manor.first_state(), suicide)
    assert f"ENDING {manor.ending(state).id}" in out


def test_a_slot_brings_back_the_game_and_its_question(manor: Case) -> None:
    lines = [*WIDOW_CONFESSES, "slot save 2", "decline", "slot load 2", "slots"]

    state, out = console(manor, lines)

    assert "saved to slot 2" in out
    assert out.count("widow waits for an answer to quiet_settlement") == 2
    assert "slot 2: saved" in out
    assert "quiet_settlement" not in state.answered


def test_continue_goes_on_with_the_last_game(manor: Case) -> None:
    async def play() -> tuple[CaseState, str]:
        async with open_saves(":memory:") as saves:
            return await sessions(manor, saves, [["move: pantry"], ["examine: key_hook"]])

    state, out = asyncio.run(play())

    assert state.scene == "pantry"
    assert "key_hook" in state.examined
    assert "No game to continue" not in out


def test_a_golden_path_cannot_be_saved_after_a_load(manor: Case, tmp_path: Path) -> None:
    lines = ["move: pantry", "slot save 1", "slot load 1", f"save {tmp_path / 'path.yaml'}"]

    _, out = console(manor, lines)

    assert "! a golden path starts at the beginning" in out
