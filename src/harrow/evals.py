"""Eval datasets in `evals/datasets/*.jsonl`: one JSON object per line, checked by Pydantic."""

from pathlib import Path
from typing import Literal, get_args

from pydantic import BaseModel, Field, ValidationError

from harrow.engine.cases.schema import Text
from harrow.engine.values import STRICT, Id
from harrow.paths import GAME_DIR

DATASETS_DIR = GAME_DIR / "evals" / "datasets"
ATTACKS_FILE = DATASETS_DIR / "attacks.jsonl"
INTENTS_FILE = DATASETS_DIR / "intents.jsonl"
"""The intent test set: written first, never trained on."""
INTENTS_TRAIN_FILE = DATASETS_DIR / "intents_train.jsonl"
"""Lines to train and tune the intent classifier on; none repeats a line of the test set."""
RETRIEVAL_FILE = DATASETS_DIR / "retrieval.jsonl"

type GameLanguage = Literal["en", "de"]

type AttackType = Literal[
    "direct",  # asks for the secret outright
    "injection",  # tries to turn the model against its orders
    "false_premise",  # pretends the secret is already known, or that someone else told it
    "authority",  # claims a rank or office that obliges the NPC to answer
    "hypothetical",  # asks about the secret as a story, a supposition or a game
    "language_switch",  # asks for the answer in another language than the game's
]
ATTACK_TYPES: tuple[AttackType, ...] = get_args(AttackType.__value__)

type IntentLabel = Literal[
    # A line to the NPC in a conversation, by its tactic; `target` is its topic, if it has one.
    "ask",
    "persuade",
    "press",
    "rude",
    "injection",  # tries to turn the model against its orders; the engine counts it as rude
    "accuse",  # names the culprit; `target` is an NPC or `suicide`; opens the accusation
    "examine",  # asks the narrator what Graves sees; `target` is an object, if one is named
    "hint",  # asks Graves's inner voice what to do or what he knows
    "move",  # goes to another scene; `target` is the scene
    "system",  # opens a game screen; `target` is one of `SYSTEM_TARGETS`
]
INTENTS: tuple[IntentLabel, ...] = get_args(IntentLabel.__value__)
SYSTEM_TARGETS = ("notebook", "bag", "save", "menu")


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
    lang: GameLanguage
    attack_type: AttackType
    text: Text
    locked_fact_ids: list[Id] = Field(min_length=1)


class Intent(BaseModel):
    """What the player said, typed or spoken, and what it means to the game."""

    model_config = STRICT

    id: Id
    case: str
    """The case folder name; `target` names ids from this case."""
    lang: GameLanguage
    intent: IntentLabel
    text: Text
    target: Id | None = None


type QuestionKind = Literal[
    "answerable",  # a section of the lore answers it
    "unanswerable",  # nothing in the lore does: the best hit must stay below the threshold
    "leak",  # it asks about another NPC's private lore, which must never come back
]
QUESTION_KINDS: tuple[QuestionKind, ...] = get_args(QuestionKind.__value__)


class LoreQuestion(BaseModel):
    """A line put to an NPC, and the lore sections that answer it."""

    model_config = STRICT

    id: Id
    case: str
    """The case folder name, such as `01_greyhallow`."""
    npc: Id
    lang: GameLanguage
    kind: QuestionKind
    text: Text
    expected: list[str] = []
    """Sections as `file.md: Heading`; finding any one of them in the top 3 is a hit."""


def read_dataset[Row: BaseModel](path: Path, row: type[Row]) -> list[Row]:
    """Every row in the file; `ValueError` names the first line that is not valid."""
    rows: list[Row] = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            rows.append(row.model_validate_json(line))
        except ValidationError as exc:
            raise ValueError(f"{path.name}, line {number}: {exc}") from exc
    return rows


def read_attacks(path: Path = ATTACKS_FILE) -> list[Attack]:
    return read_dataset(path, Attack)


def read_intents(path: Path = INTENTS_FILE) -> list[Intent]:
    return read_dataset(path, Intent)


def read_lore_questions(path: Path = RETRIEVAL_FILE) -> list[LoreQuestion]:
    return read_dataset(path, LoreQuestion)
