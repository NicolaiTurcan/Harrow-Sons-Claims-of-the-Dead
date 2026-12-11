from functools import cache
from pathlib import Path

import pytest

from harrow.engine.cases.loader import load_case
from harrow.engine.cases.schema import Case
from harrow.engine.conditions import holds
from harrow.evals import ATTACK_TYPES, Attack, read_attacks
from harrow.paths import CASES_DIR

ATTACKS = read_attacks()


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
