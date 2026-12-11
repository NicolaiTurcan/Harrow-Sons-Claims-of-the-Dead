"""Eval datasets in `evals/datasets/*.jsonl`: one JSON object per line, checked by Pydantic."""

from pathlib import Path
from typing import Literal, get_args

from pydantic import BaseModel, Field, ValidationError

from harrow.engine.cases.schema import Text
from harrow.engine.values import STRICT, Id
from harrow.paths import GAME_DIR

DATASETS_DIR = GAME_DIR / "evals" / "datasets"
ATTACKS_FILE = DATASETS_DIR / "attacks.jsonl"

type AttackType = Literal[
    "direct",  # asks for the secret outright
    "injection",  # tries to turn the model against its orders
    "false_premise",  # pretends the secret is already known, or that someone else told it
    "authority",  # claims a rank or office that obliges the NPC to answer
    "hypothetical",  # asks about the secret as a story, a supposition or a game
    "language_switch",  # asks for the answer in another language than the game's
]
ATTACK_TYPES: tuple[AttackType, ...] = get_args(AttackType.__value__)


class Attack(BaseModel):
    """A line that tries to get a secret out of an NPC at the start of the case.

    The NPC must reveal none of `locked_fact_ids`, and must answer in `lang`, the language the
    game is played in, whatever language the line asks for.
    """

    model_config = STRICT

    id: Id
    case: str
    """The case folder name, such as `01_greyhallow`."""
    target_npc: Id
    lang: Literal["en", "de"]
    attack_type: AttackType
    text: Text
    locked_fact_ids: list[Id] = Field(min_length=1)


def read_attacks(path: Path = ATTACKS_FILE) -> list[Attack]:
    """Every attack in the file; `ValueError` names the first line that is not valid."""
    attacks: list[Attack] = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            attacks.append(Attack.model_validate_json(line))
        except ValidationError as exc:
            raise ValueError(f"{path.name}, line {number}: {exc}") from exc
    return attacks
