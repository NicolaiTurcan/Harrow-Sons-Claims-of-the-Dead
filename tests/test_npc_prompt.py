from collections.abc import Iterator
from functools import cache
from pathlib import Path

import pytest
import yaml

from harrow.agents.npc_prompt import (
    HISTORY_LINES,
    Exchange,
    NpcTurn,
    lore_subject,
    npc_prompt,
    time_of_day,
)
from harrow.engine.actions import Line, Present, Talk, act
from harrow.engine.cases.loader import load_case
from harrow.engine.cases.schema import Case
from harrow.engine.playthroughs import PLAYTHROUGHS_DIR, Playthrough
from harrow.engine.state import CaseState, Presentation
from harrow.knowledge.chunks import lore_chunks
from harrow.paths import CASES_DIR

MANOR = Path(__file__).parent / "cases" / "manor"
GOLDEN_PATHS = sorted(CASES_DIR.glob(f"*/{PLAYTHROUGHS_DIR}/*.yaml"))


@cache
def case_at(folder: Path) -> Case:
    return load_case(folder)


def steps(case: Case, path: Path) -> Iterator[tuple[CaseState, CaseState]]:
    playthrough = Playthrough.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))
    state = case.first_state(playthrough.seed)
    for action in playthrough.actions:
        after = act(case, state, action)
        yield state, after
        state = after


def flat(text: str) -> str:
    return " ".join(text.split())


@pytest.mark.parametrize(
    "path", GOLDEN_PATHS, ids=lambda path: f"{path.parent.parent.name}-{path.stem}"
)
def test_only_revealed_facts_reach_the_prompt_on_every_step_of_a_golden_path(path: Path) -> None:
    case = case_at(path.parent.parent)
    for before, after in steps(case, path):
        for npc_id, npc in case.npcs.items():
            turn = NpcTurn(case, npc_id, before, after, words="Well?", language="en")
            prompt = flat(npc_prompt(turn).instructions)
            for fact in npc.facts:
                told = fact.id in after.revealed
                assert (flat(fact.knowledge) in prompt) is told, (npc_id, fact.id)


def test_other_npcs_facts_never_reach_the_prompt() -> None:
    case = case_at(MANOR)
    state = case.first_state()
    after = act(case, state, Talk(talk=Line(npc="hobbs", topic="the_night")))

    prompt = npc_prompt(NpcTurn(case, "widow", state, after, "Well?", "en")).instructions

    assert "served the master his brandy" not in prompt


def test_the_facts_of_this_turn_are_marked_to_tell_now() -> None:
    case = case_at(MANOR)
    state = case.first_state()
    after = act(case, state, Talk(talk=Line(npc="hobbs", topic="the_night")))

    prompt = npc_prompt(NpcTurn(case, "hobbs", state, after, "Where were you?", "en"))

    assert [fact.id for fact in prompt.told_now] == ["served_brandy"]
    assert "Tell him all of this now" in prompt.instructions
    assert "already told him" not in prompt.instructions


def test_an_npc_who_starts_refusing_is_told_to_say_so() -> None:
    case = case_at(MANOR)
    state = case.first_state()
    after = act(case, state, Talk(talk=Line(npc="hobbs", topic="the_night", tactic="press")))
    after = act(case, after, Talk(talk=Line(npc="hobbs", topic="the_night", tactic="press")))
    assert after.refusing["hobbs"] > after.clock

    prompt = npc_prompt(NpcTurn(case, "hobbs", state, after, "Answer me!", "en")).instructions

    assert "will not talk to him any more" in prompt


def test_evidence_shown_is_described_and_counts_as_known() -> None:
    case = case_at(MANOR)
    state = case.first_state().model_copy(update={"notebook": frozenset({"receipt"})})
    after = act(case, state, Present(present=Presentation(evidence="receipt", npc="hobbs")))

    turn = NpcTurn(case, "hobbs", state, after, "Look at this.", "en", shown="receipt")
    prompt = npc_prompt(turn)

    name = case.texts["en"]["evidence.receipt.name"]
    assert f"He shows you this: {name}." in prompt.known


def test_the_conversation_keeps_its_last_lines_outside_what_is_known() -> None:
    case = case_at(MANOR)
    state = case.first_state()
    history = [Exchange("Mr Graves", f"line {number}") for number in range(10)]

    prompt = npc_prompt(NpcTurn(case, "hobbs", state, state, "Well?", "en", history=history))

    kept = [f"line {number}" for number in range(10 - HISTORY_LINES, 10)]
    assert all(f"Mr Graves: {line}" in prompt.instructions for line in kept)
    assert "line 3" not in prompt.instructions
    assert "line 9" not in prompt.known


def test_the_reply_language_is_the_game_language_and_examples_fall_back_to_english() -> None:
    case = case_at(MANOR)
    state = case.first_state()

    prompt = npc_prompt(NpcTurn(case, "hobbs", state, state, "Nun?", "de"))

    assert "In German only" in prompt.instructions
    assert prompt.examples == ('"Very good, sir."', '"I could not say, sir."')


def test_lore_found_for_the_line_is_background_and_widens_what_the_npc_may_answer() -> None:
    case = case_at(MANOR)
    state = case.first_state()
    pantry = next(chunk for chunk in lore_chunks(case) if chunk.section == "The pantry")
    turn = NpcTurn(case, "hobbs", state, state, "Where are the keys kept?", "en")

    with_lore = npc_prompt(turn, [pantry])
    without = npc_prompt(turn)

    assert pantry.text in with_lore.known
    assert "background from before last night" in with_lore.known
    assert "If he asks about the background above, answer from it." in with_lore.known
    assert "Never add a detail of your own" in with_lore.known
    assert "background" not in without.known
    assert "You have nothing new to tell him. If he asks" in without.known


@pytest.mark.parametrize(
    ("shown", "topic", "subject"),
    [
        ("receipt", None, "receipt_name"),
        (None, "hobbs", "hobbs_name"),
        (None, "the_night", "the night"),
        (None, None, ""),
    ],
)
def test_the_lore_search_is_told_what_the_line_is_about(
    shown: str | None, topic: str | None, subject: str
) -> None:
    case = case_at(MANOR)
    state = case.first_state()
    names = {
        "receipt_name": case.texts["en"]["evidence.receipt.name"],
        "hobbs_name": case.texts["en"]["npcs.hobbs.name"],
    }

    turn = NpcTurn(case, "hobbs", state, state, "Well?", "en", shown=shown, topic=topic)

    assert lore_subject(turn) == names.get(subject, subject)


@pytest.mark.parametrize(
    ("clock", "said"),
    [
        (9 * 60 + 45, "9:45 in the morning"),
        (12 * 60, "12:00 in the afternoon"),
        (24 * 60 + 21 * 60 + 5, "9:05 in the evening"),
    ],
)
def test_time_of_day_says_morning_afternoon_or_evening(clock: int, said: str) -> None:
    assert time_of_day(clock) == said
