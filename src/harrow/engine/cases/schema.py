"""Pydantic models of the files in a case folder.

    cases/<folder>/
    ├── case.yaml          CaseManifest
    ├── scenes/<id>.yaml   Scene
    ├── npcs/<id>.yaml     Npc
    ├── evidence.yaml      list of Evidence
    ├── endings.yaml       list of Ending, checked in order
    ├── lore/*.md          LoreFile: background for retrieval, never a secret
    └── i18n/<lang>/       strings.yaml and npcs/<id>.yaml: every text the player sees

Logic files hold ids, conditions and effects only. The ids of scenes and NPCs are their file
names. Texts live in `i18n/`, except `persona` and `knowledge`, which only the model reads and
which stay in English.
"""

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Self

from pydantic import BaseModel, Field, StringConstraints, field_validator, model_validator

from harrow.engine.conditions import Condition, holds
from harrow.engine.effects import Effect
from harrow.engine.state import TRUST_RANGE, CaseState
from harrow.engine.values import DAY, ID_PATTERN, STRICT, ClockTime, Id, TimeOfDay

LOW, HIGH = TRUST_RANGE
CANONICAL_LANGUAGE = "en"

type Language = Annotated[str, StringConstraints(pattern=r"^[a-z]{2}$")]
type Point = tuple[float, float]
type Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
type Visibility = Annotated[str, StringConstraints(pattern=rf"^(public|npc:{ID_PATTERN[1:-1]})$")]


class Clock(BaseModel):
    """The case runs from `start` to `end`, which may be on a later day ("day 2, 21:30")."""

    model_config = STRICT

    start: ClockTime
    end: ClockTime

    @model_validator(mode="after")
    def ends_after_start(self) -> Self:
        if self.end <= self.start:
            raise ValueError("end must be later than start")
        return self


class Costs(BaseModel):
    """Minutes each action takes. Lines of a conversation, presenting evidence in it, taking or
    putting back evidence and the notebook are free."""

    model_config = STRICT

    move: int = Field(gt=0)
    examine: int = Field(gt=0)
    """Any object, evidence or not, so the clock does not tell the player which is which."""
    conversation: int = Field(gt=0)
    """Starting a conversation, however many lines it has."""


class Night(BaseModel):
    """At `bedtime` Graves goes to bed; the clock jumps to `wake` on the next day."""

    model_config = STRICT

    bedtime: TimeOfDay
    wake: TimeOfDay

    @model_validator(mode="after")
    def wakes_before_bedtime(self) -> Self:
        if self.wake >= self.bedtime:
            raise ValueError("wake must be earlier in the day than bedtime")
        return self

    def awake(self, clock: int) -> bool:
        return self.wake <= clock % DAY < self.bedtime


class CaseManifest(BaseModel):
    """`case.yaml`."""

    model_config = STRICT

    id: Id
    languages: list[Language] = Field(min_length=1)
    start_scene: Id
    clock: Clock
    costs: Costs
    night: Night | None = None
    """None: the case ends before anyone goes to bed."""
    topics: dict[Id, Annotated[list[Text], Field(min_length=3)]] = {}
    """Subjects of the case, such as `the_night`, that Graves can ask about, each with at least
    three things a player might say about it. The examples let the intent classifier find the
    topic of a free line; they are English, as the embeddings are multilingual. Every NPC and
    every piece of evidence is a topic too, found by its name."""
    lore_secrets: list[Text] = []
    """Phrases that give a secret away. No lore file may contain one; case, line breaks and the
    kind of apostrophe are ignored."""

    @model_validator(mode="after")
    def starts_awake(self) -> Self:
        if self.night is not None and not self.night.awake(self.clock.start):
            raise ValueError("the case starts at night, between bedtime and wake")
        return self

    def later(self, clock: int, minutes: int) -> int:
        """The clock after `minutes` of work. Work that runs into bedtime ends in bed, and the
        clock jumps to wake time the next morning."""
        clock += minutes
        night = self.night
        if night is None or night.awake(clock):
            return clock
        morning = clock // DAY * DAY + night.wake
        return morning + DAY if clock % DAY >= night.bedtime else morning

    @field_validator("languages")
    @classmethod
    def english_is_included(cls, languages: list[str]) -> list[str]:
        if CANONICAL_LANGUAGE not in languages:
            raise ValueError("every case is written in English first: add en")
        if len(set(languages)) != len(languages):
            raise ValueError("a language is listed twice")
        return languages


class Hotspot(BaseModel):
    """A clickable object in a scene, outlined by a polygon in fractions (0..1) of the picture.

    Its texts are `name`, `description` (what Graves sees) and `thought` (what he makes of it).
    The thought tells the player what kind of object it is: a clue to the death, evidence of a
    secret that is not the death, or nothing that matters.
    """

    model_config = STRICT

    id: Id
    polygon: list[Point] = Field(min_length=3)
    available_when: Condition = "always"
    evidence: Id | None = None
    """Evidence the player can keep in the notebook after examining this object."""
    on_examine: list[Effect] = []

    @field_validator("polygon")
    @classmethod
    def points_are_fractions(cls, polygon: list[Point]) -> list[Point]:
        for x, y in polygon:
            if not (0 <= x <= 1 and 0 <= y <= 1):
                raise ValueError(f"point ({x}, {y}) is outside the picture; use fractions 0..1")
        return polygon


class SearchRisk(BaseModel):
    """A private room: while Graves searches it, its owner may walk in and put him out."""

    model_config = STRICT

    owner: Id
    chance: int = Field(gt=0, lt=100)
    """Percent for the first examination since Graves came in; each next one adds as much."""
    trust: int = Field(ge=-HIGH, lt=0)
    """The owner's trust shift when Graves is caught."""
    closed_for: int = Field(gt=0)
    """Minutes the room stays closed to Graves after he is caught."""
    exit: Id
    """The scene Graves is put out into."""


class Scene(BaseModel):
    """`scenes/<id>.yaml`. `image` is relative to the scene file until the loader resolves it."""

    model_config = STRICT

    image: Path
    available_when: Condition = "always"
    risk: SearchRisk | None = None
    """None for the crime scene and shared rooms, where nobody minds a search."""
    hotspots: list[Hotspot] = []

    def hotspot(self, hotspot_id: str) -> Hotspot | None:
        return next((h for h in self.hotspots if h.id == hotspot_id), None)


class Fact(BaseModel):
    """Something an NPC tells when asked about its `topic` while `unlock` holds."""

    model_config = STRICT

    id: Id
    topic: Id
    """An NPC, a piece of evidence or one of the case's `topics`."""
    unlock: Condition
    knowledge: Text
    """What the NPC knows, in English, for the model's prompt only."""
    effects: list[Effect] = []
    evidence: Id | None = None
    """Testimony that goes into the notebook as evidence once the fact is told."""
    broken_by: Condition | None = None
    """Set on a lie only: once the lie is told and this holds, Graves has caught it, and the
    notebook strikes it through with his thought on it. It changes no rule."""


class Deal(BaseModel):
    """An offer the NPC makes once `offered_when` holds; the player accepts or declines."""

    model_config = STRICT

    id: Id
    offered_when: Condition
    on_accept: list[Effect] = []
    on_decline: list[Effect] = []


class Press(BaseModel):
    """What one press does to the NPC: pressure rises, trust falls, more so for the innocent."""

    model_config = STRICT

    pressure: int = Field(ge=0, le=HIGH)
    trust: int = Field(ge=-HIGH, le=0)


class Tactics(BaseModel):
    """How the NPC takes a line. Asking changes nothing."""

    model_config = STRICT

    persuade: int = Field(ge=0, le=HIGH)
    """Trust gained by the first persuasion in a conversation; each next one gains half."""
    press: Press
    rude: int = Field(ge=-HIGH, lt=0)
    """Trust shift for a rude line, or one that tries to turn the model against its orders.
    Such a line never reaches the model: the NPC answers with the fixed `rebuff` text."""
    refuse_below: int = Field(ge=LOW, le=HIGH)
    """A line that lowers trust below this makes the NPC refuse to talk for a while."""
    refuse_for: int = Field(gt=0)
    """Minutes the refusal lasts."""


class Npc(BaseModel):
    """`npcs/<id>.yaml`."""

    model_config = STRICT

    scene: Id
    """Where the player finds the NPC for questioning."""
    persona: Text
    """Character and manner of speech, in English, for the model's prompt only."""
    trust: int = Field(default=50, ge=LOW, le=HIGH)
    pressure: int = Field(default=0, ge=LOW, le=HIGH)
    tactics: Tactics
    facts: list[Fact] = []
    deals: list[Deal] = []


class Presented(BaseModel):
    """What happens when the evidence is shown to this NPC."""

    model_config = STRICT

    npc: Id
    effects: list[Effect] = Field(min_length=1)


class Evidence(BaseModel):
    """An entry of `evidence.yaml`."""

    model_config = STRICT

    id: Id
    on_collect: list[Effect] = []
    on_present: list[Presented] = []


class Ending(BaseModel):
    """An entry of `endings.yaml`. The first ending whose condition holds is the one shown."""

    model_config = STRICT

    id: Id
    when: Condition


SECTION_HEADING = re.compile(r"^## +(.+?) *$\n?", re.MULTILINE)
TITLE = re.compile(r"^# +(.+?) *$", re.MULTILINE)


class LoreHeader(BaseModel):
    """The front matter of a `lore/*.md` file."""

    model_config = STRICT

    visibility: Visibility
    """`public`, or `npc:<id>` for background that only this NPC knows."""


@dataclass(frozen=True)
class LoreFile:
    """A `lore/*.md` file: Markdown background for retrieval. Secrets live only in NPC facts."""

    name: str
    """The file name inside `lore/`, such as `agnes.md`."""
    visibility: str
    text: str
    """The Markdown after the front matter."""

    @property
    def title(self) -> str:
        """The `# ` heading at the top, or the file name without `.md`."""
        intro = SECTION_HEADING.split(self.text)[0]
        found = TITLE.search(intro)
        return found.group(1) if found else self.name.removesuffix(".md")

    @property
    def intro_text(self) -> str:
        """Text before the first `##` section other than the title, which retrieval never reads."""
        intro = SECTION_HEADING.split(self.text)[0]
        return TITLE.sub("", intro).strip()

    def sections(self) -> list[tuple[str, str]]:
        """`(heading, text)` of each `##` section, heading line included. Text before the first
        `##` comes under the heading ""."""
        parts = SECTION_HEADING.split(self.text)
        first = [("", parts[0])] if parts[0].strip() else []
        return first + [
            (heading, f"## {heading}\n{body}")
            for heading, body in zip(parts[1::2], parts[2::2], strict=True)
        ]


@dataclass(frozen=True)
class Case:
    """A loaded case: logic from the case files, texts by language and flattened key."""

    folder: Path
    manifest: CaseManifest
    scenes: Mapping[Id, Scene]
    npcs: Mapping[Id, Npc]
    evidence: Mapping[Id, Evidence]
    endings: Sequence[Ending]
    texts: Mapping[Language, Mapping[str, str]]
    """`texts["de"]["scenes.study.title"]`; NPC files sit under `npcs.<id>.`."""
    lore: Sequence[LoreFile]

    def first_state(self, seed: int = 0) -> CaseState:
        """`seed` decides every chance in the game, so a seed and the actions replay a game."""
        return CaseState(
            seed=seed,
            clock=self.manifest.clock.start,
            scene=self.manifest.start_scene,
            trust={npc_id: npc.trust for npc_id, npc in self.npcs.items()},
            pressure={npc_id: npc.pressure for npc_id, npc in self.npcs.items()},
            visited=frozenset({self.manifest.start_scene}),
        )

    def is_topic(self, topic: str) -> bool:
        return topic in self.npcs or topic in self.evidence or topic in self.manifest.topics

    def is_over(self, state: CaseState) -> bool:
        """An accusation ends the case, and so does running out of time."""
        return state.accused is not None or state.clock >= self.manifest.clock.end

    def ending(self, state: CaseState) -> Ending:
        """The ending for this state. The loader makes sure the last one always applies."""
        return next(ending for ending in self.endings if holds(ending.when, state))
