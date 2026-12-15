import shutil
from collections.abc import AsyncIterator, Sequence
from pathlib import Path

import langsmith.utils
import pytest

from harrow.agents.memory import Summarize
from harrow.agents.npc_prompt import Exchange, NpcTurn, Spoken, npc_prompt
from harrow.agents.reply_checks import problems
from harrow.agents.turn import Speak, TurnContext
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
    RefusedError,
    Take,
    Talk,
    act,
)
from harrow.engine.cases.loader import load_case
from harrow.engine.cases.schema import Case
from harrow.engine.playthroughs import PLAYTHROUGHS_DIR, read_playthrough, replay
from harrow.engine.state import Presentation
from harrow.game import Game, Games, SaveError, save_problems
from harrow.knowledge.chunks import Chunk
from harrow.paths import CASES_DIR
from harrow.saves import Saves, open_saves

pytestmark = pytest.mark.anyio

MANOR = Path(__file__).parent / "cases" / "manor"
FOLDERS = [*sorted(path for path in CASES_DIR.iterdir() if (path / "case.yaml").is_file()), MANOR]
GOLDEN_PATHS = [
    path for folder in FOLDERS for path in sorted((folder / PLAYTHROUGHS_DIR).glob("*.yaml"))
]

WIDOW_CONFESSES: list[Action] = [
    Move(move="pantry"),
    Examine(examine="key_hook"),
    Move(move="library"),
    Examine(examine="drawer"),
    Take(take="receipt"),
    Move(move="pantry"),
    Present(present=Presentation(evidence="receipt", npc="widow")),
]
HOBBS = Talk(talk=Line(npc="hobbs", topic="the_night"))
WIDOW = Talk(talk=Line(npc="widow", topic="the_night"))


@pytest.fixture(scope="module")
def manor() -> Case:
    return load_case(MANOR)


@pytest.fixture
async def saves() -> AsyncIterator[Saves]:
    async with open_saves(":memory:") as opened:
        yield opened


def games_of(
    case: Case, saves: Saves, speak: Speak | None = None, summarize: Summarize | None = None
) -> Games:
    return Games(TurnContext(case, speak=speak, summarize=summarize), saves)


async def play(game: Game, actions: Sequence[Action]) -> None:
    for action in actions:
        outcome = await game.play(action, "Tell me.")
        assert outcome.refused is None, outcome.refused


# ---------------------------------------------------------------- golden paths


@pytest.mark.parametrize(
    "path", GOLDEN_PATHS, ids=lambda path: f"{path.parent.parent.name}/{path.stem}"
)
async def test_every_golden_path_ends_the_same_through_the_graph(path: Path, saves: Saves) -> None:
    case = load_case(path.parent.parent)
    playthrough = read_playthrough(path, path.name, [])
    assert playthrough is not None
    game = await games_of(case, saves).new(playthrough.seed)

    for action in playthrough.actions:
        if (await game.question()) is not None:
            await game.answer("accept" if isinstance(action, Accept) else "decline")
            continue
        outcome = await game.play(action)
        assert outcome.refused is None, outcome.refused
        if isinstance(action, Accuse):
            await game.answer("confirm")

    state = await game.state()
    assert state == replay(case, playthrough)
    assert case.ending(state).id == playthrough.ending


# ---------------------------------------------------------------- the deal


async def test_the_game_asks_about_a_deal_on_the_turn_it_appears(manor: Case, saves: Saves) -> None:
    game = await games_of(manor, saves).new(0)
    await play(game, WIDOW_CONFESSES[:-1])

    assert await game.question() is None
    outcome = await game.play(WIDOW_CONFESSES[-1])

    assert outcome.question == {"kind": "deal", "npc": "widow", "deal": "quiet_settlement"}


@pytest.mark.parametrize(
    ("choice", "action"),
    [
        ("accept", Accept(accept="quiet_settlement")),
        ("decline", Decline(decline="quiet_settlement")),
    ],
)
async def test_an_answer_applies_its_effects_once(
    manor: Case, saves: Saves, choice: str, action: Action
) -> None:
    game = await games_of(manor, saves).new(0)
    await play(game, WIDOW_CONFESSES)
    offered = await game.state()

    outcome = await game.answer("accept" if choice == "accept" else "decline")

    assert outcome.after == act(manor, offered, action)  # the paused node ran twice
    assert outcome.action == action
    assert outcome.question is None


async def test_nothing_else_happens_until_the_deal_is_answered(manor: Case, saves: Saves) -> None:
    game = await games_of(manor, saves).new(0)
    await play(game, WIDOW_CONFESSES)
    offered = await game.state()

    with pytest.raises(RefusedError, match="answer first: accept, decline"):
        await game.play(Move(move="library"))
    with pytest.raises(RefusedError, match="answer accept or decline"):
        await game.answer("confirm")

    assert await game.state() == offered


async def test_a_save_in_the_pause_asks_the_same_question_after_loading(
    manor: Case, saves: Saves
) -> None:
    games = games_of(manor, saves)
    game = await games.new(0)
    await play(game, WIDOW_CONFESSES)
    await games.save(game, 1)
    await game.answer("decline")

    loaded = await games.load(1)

    assert await loaded.question() == {"kind": "deal", "npc": "widow", "deal": "quiet_settlement"}
    outcome = await loaded.answer("accept")
    assert "settlement_accepted" in outcome.after.flags


# ---------------------------------------------------------------- the accusation

SUICIDE = Accuse(accuse=Accusation(suspect="suicide"))


async def test_going_back_from_the_accusation_changes_nothing(manor: Case, saves: Saves) -> None:
    game = await games_of(manor, saves).new(0)
    await play(game, [Move(move="pantry")])
    before = await game.state()

    asked = await game.play(SUICIDE)
    outcome = await game.answer("back")

    assert asked.question == {"kind": "accusation", "accusation": {"suspect": "suicide"}}
    assert await game.state() == before
    assert outcome.after.clock == before.clock
    assert not manor.is_over(outcome.after)


async def test_a_confirmed_accusation_ends_the_case_as_the_engine_does(
    manor: Case, saves: Saves
) -> None:
    game = await games_of(manor, saves).new(0)

    await game.play(SUICIDE)
    outcome = await game.answer("confirm")

    assert outcome.after == act(manor, manor.first_state(), SUICIDE)
    assert manor.is_over(outcome.after)


async def test_an_accusation_the_engine_refuses_asks_nothing(manor: Case, saves: Saves) -> None:
    game = await games_of(manor, saves).new(0)
    wrong = Accusation(suspect="widow", motive="receipt", means="receipt", opportunity="receipt")

    outcome = await game.play(Accuse(accuse=wrong))

    assert outcome.refused == "the motive, 'receipt', is not in the notebook"
    assert outcome.question is None


async def test_no_slot_is_saved_during_the_accusation(manor: Case, saves: Saves) -> None:
    games = games_of(manor, saves)
    game = await games.new(0)
    await game.play(SUICIDE)

    with pytest.raises(RefusedError, match="confirm or go back"):
        await games.save(game, 1)


# ---------------------------------------------------------------- slots and continuing


class Echo:
    """Stands in for the model: repeats Graves's words back."""

    async def __call__(self, turn: NpcTurn, lore: Sequence[Chunk]) -> Spoken:
        return Spoken(text=f"You say: {turn.words}", emotion="neutral")


async def test_a_slot_keeps_the_game_as_it_was_when_saved(manor: Case, saves: Saves) -> None:
    games = games_of(manor, saves, speak=Echo())
    game = await games.new(4)
    await play(game, [HOBBS])
    await games.save(game, 3)
    saved_state, saved_memory = await game.state(), await game.memory("hobbs")
    await play(game, [HOBBS, Move(move="pantry")])

    for _ in range(2):  # playing on from a loaded slot does not change the slot
        loaded = await games.load(3)
        assert await loaded.state() == saved_state
        assert await loaded.memory("hobbs") == saved_memory
        await play(loaded, [Move(move="pantry")])

    assert len(saved_memory["lines"]) == 2


async def test_continuing_goes_on_from_the_last_turn(manor: Case, saves: Saves) -> None:
    games = games_of(manor, saves)
    game = await games.new(0)
    await play(game, [Move(move="pantry"), Examine(examine="key_hook")])

    again = await games_of(manor, saves).last()

    assert again is not None
    assert await again.state() == await game.state()


async def test_an_empty_slot_is_refused(manor: Case, saves: Saves) -> None:
    with pytest.raises(SaveError, match="slot 2 is empty"):
        await games_of(manor, saves).load(2)


# ---------------------------------------------------------------- old saves


def edited_manor(tmp_path: Path, old: str, new: str) -> Case:
    """A copy of the manor with `old` replaced by `new` in every file."""
    folder = tmp_path / "manor"
    shutil.copytree(MANOR, folder)
    for path in folder.rglob("*.*"):
        if path.suffix in {".yaml", ".md"}:
            path.write_text(path.read_text(encoding="utf-8").replace(old, new), encoding="utf-8")
    return load_case(folder)


async def test_a_save_the_case_no_longer_fits_is_refused_with_a_message(
    manor: Case, saves: Saves, tmp_path: Path
) -> None:
    games = games_of(manor, saves)
    game = await games.new(0)
    await play(game, WIDOW_CONFESSES[:5])  # the receipt is in the notebook
    await games.save(game, 1)
    changed = edited_manor(tmp_path, "receipt", "invoice")

    with pytest.raises(SaveError, match="no evidence 'receipt'"):
        await games_of(changed, saves).load(1)
    with pytest.raises(SaveError, match="no longer fits the case 'manor'"):
        await games_of(changed, saves).last()


async def test_a_text_edit_does_not_break_a_save(manor: Case, saves: Saves, tmp_path: Path) -> None:
    games = games_of(manor, saves)
    game = await games.new(0)
    await play(game, WIDOW_CONFESSES[:5])
    await games.save(game, 1)
    changed = edited_manor(tmp_path, "The old lord is dead", "The old lord has died")

    loaded = await games_of(changed, saves).load(1)

    assert await loaded.state() == await game.state()


def test_every_id_of_a_save_is_checked(manor: Case) -> None:
    state = manor.first_state().model_copy(
        update={"scene": "cellar", "revealed": frozenset({"lost_fact"}), "talking_to": "ghost"}
    )
    saved: dict[str, object] = {
        "state": state.model_dump(mode="json"),
        "memory": {"ghost": {}},
        "offer": {"kind": "deal", "npc": "widow", "deal": "old_deal"},
    }

    assert save_problems(manor, saved) == [
        "no scene 'cellar'",
        "no NPC 'ghost'",
        "no fact 'lost_fact'",
        "no deal 'old_deal'",
        "no NPC 'ghost'",
    ]
    assert save_problems(manor, {"state": {"scene": 1}})[0].startswith(
        "the saved state does not load"
    )


# ---------------------------------------------------------------- memory


class Remembering:
    """Stands in for the model's summary: keeps what it was asked to sum up."""

    def __init__(self, summary: str | None = "He asked about the night.") -> None:
        self.summary = summary
        self.calls: list[tuple[str, str, list[str]]] = []

    async def __call__(self, name: str, summary: str, lines: Sequence[Exchange]) -> str | None:
        self.calls.append((name, summary, [line.text for line in lines]))
        return self.summary


class Listener:
    def __init__(self) -> None:
        self.turns: list[NpcTurn] = []

    async def __call__(self, turn: NpcTurn, lore: Sequence[Chunk]) -> Spoken:
        self.turns.append(turn)
        return Spoken(text="Yes, sir.", emotion="neutral")


async def test_leaving_an_npc_writes_their_summary_for_the_next_talk(
    manor: Case, saves: Saves
) -> None:
    listener, remembering = Listener(), Remembering()
    game = await games_of(manor, saves, listener, remembering).new(0)

    await play(game, [HOBBS, Move(move="pantry"), WIDOW, Move(move="library"), HOBBS])

    hobbs = await game.memory("hobbs")
    assert remembering.calls[0] == ("Hobbs", "", ["Tell me.", "Yes, sir."])
    assert (hobbs["summary"], hobbs["summarized"], len(hobbs["lines"])) == (
        "He asked about the night.",
        2,
        4,
    )
    to_widow, back_to_hobbs = listener.turns[1], listener.turns[2]
    assert (to_widow.summary, to_widow.history) == ("", ())  # she never heard what Hobbs said
    assert back_to_hobbs.summary == "He asked about the night."
    assert [line.text for line in back_to_hobbs.history] == ["Tell me.", "Yes, sir."]


@pytest.mark.parametrize("summary", [None, "unused"], ids=["the call fails", "no model"])
async def test_without_a_summary_the_npc_keeps_the_lines(
    manor: Case, saves: Saves, summary: str | None
) -> None:
    remembering = Remembering(summary) if summary is None else None
    game = await games_of(manor, saves, Listener(), remembering).new(0)

    await play(game, [HOBBS, Move(move="pantry")])

    hobbs = await game.memory("hobbs")
    assert (hobbs["summary"], len(hobbs["lines"])) == ("", 2)


async def test_without_the_model_the_game_goes_on_and_nobody_talks(
    manor: Case, saves: Saves
) -> None:
    game = await games_of(manor, saves).new(0)

    outcome = await game.play(HOBBS, "Where were you?")

    assert outcome.reply is None
    assert "served_brandy" in outcome.after.revealed
    assert (await game.memory("hobbs"))["lines"] == []


def test_the_prompt_has_the_summary_and_the_last_six_lines(manor: Case) -> None:
    lines = tuple(Exchange("Mr Graves", f"line {number}") for number in range(8))
    state = manor.first_state()
    turn = NpcTurn(manor, "hobbs", state, state, "And?", "en", history=lines, summary="He came.")

    prompt = npc_prompt(turn)

    assert "What you remember of your earlier talks with him:\nHe came." in prompt.instructions
    assert "line 2" in prompt.instructions
    assert "line 1" not in prompt.instructions
    assert "He came." not in prompt.known


def test_a_secret_in_the_summary_does_not_license_the_npc_to_say_it(manor: Case) -> None:
    state = manor.first_state()
    summary = "He said the widow bought arsenic."
    turn = NpcTurn(manor, "hobbs", state, state, "Well?", "en", summary=summary)
    prompt = npc_prompt(turn)

    found = problems(
        "Arsenic, sir? I know nothing of it.",
        language="en",
        secrets=manor.manifest.lore_secrets,
        context=prompt.known,
        examples=prompt.examples,
        max_sentences=prompt.max_sentences,
    )

    assert found


# ---------------------------------------------------------------- offline


async def test_langsmith_never_traces_even_when_asked(
    manor: Case, saves: Saves, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("LANGSMITH_TRACING", "true")
    monkeypatch.setenv("LANGCHAIN_TRACING_V2", "true")
    game = await games_of(manor, saves).new(0)

    await game.play(Move(move="pantry"))

    assert langsmith.utils.tracing_is_enabled() is False
