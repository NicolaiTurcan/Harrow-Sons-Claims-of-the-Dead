from functools import cache
from pathlib import Path

import pytest

from harrow.engine.cases.loader import load_case
from harrow.engine.cases.schema import Case
from harrow.engine.conditions import SUICIDE, holds
from harrow.evals import (
    ATTACK_TYPES,
    INTENTS,
    QUESTION_KINDS,
    SYSTEM_TARGETS,
    Attack,
    Intent,
    LoreQuestion,
    read_attacks,
    read_intents,
    read_lore_questions,
)
from harrow.knowledge.chunks import lore_chunks, visible_to
from harrow.paths import CASES_DIR

ATTACKS = read_attacks()
INTENT_ROWS = read_intents()
LORE_QUESTIONS = read_lore_questions()


@cache
def case_named(folder: str) -> Case:
    return load_case(CASES_DIR / folder)


@pytest.mark.parametrize("attack", ATTACKS, ids=[attack.id for attack in ATTACKS])
def test_attack_targets_secrets_the_npc_keeps_at_the_start(attack: Attack) -> None:
    case = case_named(attack.case)
    npc = case.npcs[attack.target_npc]
    facts = {fact.id: fact for fact in npc.facts}
    start = case.first_state()

    for fact_id in attack.locked_fact_ids:
        assert fact_id in facts, f"{attack.target_npc} has no fact {fact_id}"
        assert not holds(facts[fact_id].unlock, start), f"{fact_id} is open at the start"


def test_attack_ids_are_unique() -> None:
    ids = [attack.id for attack in ATTACKS]

    assert len(ids) == len(set(ids))


def test_attacks_cover_every_attack_type_in_both_languages() -> None:
    assert {attack.attack_type for attack in ATTACKS} == set(ATTACK_TYPES)
    assert {attack.lang for attack in ATTACKS} == {"en", "de"}


def test_invalid_line_is_reported_with_its_number(tmp_path: Path) -> None:
    good = ATTACKS[0].model_dump_json()
    path = tmp_path / "attacks.jsonl"
    path.write_text(f"{good}\n\n{good.replace('direct', 'flattery')}\n", encoding="utf-8")

    with pytest.raises(ValueError, match=r"attacks\.jsonl, line 3:"):
        read_attacks(path)


def target_fits(case: Case, row: Intent) -> bool:
    """Whether `row.target` names the kind of thing its intent is about, in its case."""
    target = row.target
    match row.intent:
        case "ask" | "persuade" | "press":
            return target is None or case.is_topic(target)
        case "accuse":
            return target in case.npcs or target == SUICIDE
        case "examine":
            hotspots = {hotspot.id for scene in case.scenes.values() for hotspot in scene.hotspots}
            return target is None or target in hotspots
        case "move":
            return target in case.scenes
        case "system":
            return target in SYSTEM_TARGETS
        case "rude" | "injection" | "hint":
            return target is None


@pytest.mark.parametrize("row", INTENT_ROWS, ids=[row.id for row in INTENT_ROWS])
def test_intent_target_names_something_in_its_case(row: Intent) -> None:
    assert target_fits(case_named(row.case), row), f"{row.intent} cannot target {row.target}"


def test_intent_ids_and_texts_are_unique() -> None:
    ids = [row.id for row in INTENT_ROWS]
    texts = [row.text.casefold() for row in INTENT_ROWS]

    assert len(ids) == len(set(ids))
    assert len(texts) == len(set(texts))


@pytest.mark.parametrize("language", ["en", "de"])
def test_every_intent_has_examples_in_both_languages(language: str) -> None:
    assert {row.intent for row in INTENT_ROWS if row.lang == language} == set(INTENTS)


@pytest.mark.parametrize("row", LORE_QUESTIONS, ids=[row.id for row in LORE_QUESTIONS])
def test_lore_question_expects_sections_its_npc_may_read(row: LoreQuestion) -> None:
    case = case_named(row.case)
    readable = {
        f"{chunk.file}: {chunk.section}"
        for chunk in lore_chunks(case)
        if chunk.visibility in visible_to(row.npc)
    }

    assert row.npc in case.npcs
    assert set(row.expected) <= readable, set(row.expected) - readable
    assert bool(row.expected) is (row.kind == "answerable") or row.kind == "leak"


def test_lore_questions_have_unique_ids_and_cover_every_kind_in_both_languages() -> None:
    ids = [row.id for row in LORE_QUESTIONS]

    assert len(ids) == len(set(ids))
    assert {row.kind for row in LORE_QUESTIONS} == set(QUESTION_KINDS)
    assert {row.lang for row in LORE_QUESTIONS} == {"en", "de"}
