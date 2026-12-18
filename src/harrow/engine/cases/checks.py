"""Checks across the files of a case: references, flags, times, endings and evidence sources.

Each file is valid on its own once Pydantic has read it; these checks find what only the
whole case can tell, such as a condition on evidence that no file defines.
"""

from collections import Counter
from collections.abc import Container, Iterator, Sequence
from dataclasses import dataclass, field

from harrow.engine.cases.problems import Problem
from harrow.engine.cases.schema import Case
from harrow.engine.conditions import (
    SUICIDE,
    AllOf,
    AnyOf,
    Citation,
    Condition,
    FlagSet,
    InNotebook,
    IsAccused,
    IsCited,
    NoneOf,
    PressureIn,
    TimeIn,
    TrustIn,
    WasPresented,
    WasVisited,
)
from harrow.engine.effects import Effect, SetFlag, ShiftPressure, ShiftTrust
from harrow.engine.values import clock_from_minutes


@dataclass(frozen=True)
class Place:
    file: str
    where: str

    def at(self, more: str) -> Place:
        return Place(self.file, f"{self.where}{more}" if more.startswith("[") else self.join(more))

    def join(self, name: str) -> str:
        return f"{self.where}.{name}" if self.where else name


@dataclass
class Checker:
    case: Case
    problems: list[Problem] = field(default_factory=list[Problem])
    flags_read: list[tuple[str, Place]] = field(default_factory=list[tuple[str, Place]])
    flags_set: set[str] = field(default_factory=set[str])

    def report(self, place: Place, message: str) -> None:
        self.problems.append(Problem(place.file, place.where, message))

    def need(self, kind: str, item_id: str, known: Container[str], place: Place) -> None:
        if item_id not in known:
            self.report(place, f"unknown {kind} '{item_id}'")

    def condition(self, condition: Condition, place: Place) -> None:
        for where, leaf in leaves(condition, place):
            self.leaf(leaf, where)

    def leaf(self, leaf: Condition, place: Place) -> None:
        case = self.case
        match leaf:
            case FlagSet(flag=flag):
                self.flags_read.append((flag, place))
            case InNotebook(evidence=evidence) | IsCited(cited=Citation(evidence=evidence)):
                self.need("evidence", evidence, case.evidence, place)
            case WasPresented(presented=presentation):
                self.need("evidence", presentation.evidence, case.evidence, place)
                self.need("NPC", presentation.npc, case.npcs, place)
            case TrustIn(trust=threshold) | PressureIn(pressure=threshold):
                self.need("NPC", threshold.npc, case.npcs, place)
            case TimeIn(time=window):
                self.time_within_clock([window.after, window.before], place)
            case WasVisited(visited=scene):
                self.need("scene", scene, case.scenes, place)
            case IsAccused(accused=suspect):
                if suspect != SUICIDE:
                    self.need("NPC (or suicide)", suspect, case.npcs, place)
            case _:
                pass

    def time_within_clock(self, times: Sequence[int | None], place: Place) -> None:
        clock = self.case.manifest.clock
        for minutes in times:
            if minutes is not None and not clock.start <= minutes <= clock.end:
                self.report(
                    place,
                    f"{clock_from_minutes(minutes)} is outside the case clock "
                    f"({clock_from_minutes(clock.start)}-{clock_from_minutes(clock.end)})",
                )

    def effects(self, effects: Sequence[Effect], place: Place) -> None:
        for index, effect in enumerate(effects):
            match effect:
                case SetFlag(set_flag=flag):
                    self.flags_set.add(flag)
                case ShiftTrust(trust=shift) | ShiftPressure(pressure=shift):
                    self.need("NPC", shift.npc, self.case.npcs, place.at(f"[{index}]"))

    def unique(self, ids: Sequence[str], kind: str, place: Place) -> None:
        for item_id, count in Counter(ids).items():
            if count > 1:
                self.report(place, f"{kind} '{item_id}' is defined {count} times")


def leaves(condition: Condition, place: Place) -> Iterator[tuple[Place, Condition]]:
    """The simple conditions inside `all`, `any` and `not`, each with its place."""
    match condition:
        case AllOf(all_=parts):
            for index, part in enumerate(parts):
                yield from leaves(part, place.at(f"all[{index}]"))
        case AnyOf(any_=parts):
            for index, part in enumerate(parts):
                yield from leaves(part, place.at(f"any[{index}]"))
        case NoneOf(not_=inner):
            yield from leaves(inner, place.at("not"))
        case _:
            yield place, condition


def check_case(case: Case) -> list[Problem]:
    checker = checked(case)
    for flag, place in checker.flags_read:
        if flag not in checker.flags_set:
            checker.report(place, f"flag '{flag}' is never set by any effect")
    return checker.problems


def flags_set(case: Case) -> frozenset[str]:
    """Every flag that some effect of the case sets."""
    return frozenset(checked(case).flags_set)


def checked(case: Case) -> Checker:
    checker = Checker(case)
    check_manifest(checker)
    check_scenes(checker)
    check_npcs(checker)
    check_evidence(checker)
    check_endings(checker)
    check_lore(checker)
    return checker


def check_manifest(checker: Checker) -> None:
    start = checker.case.manifest.start_scene
    checker.need("scene", start, checker.case.scenes, Place("case.yaml", "start_scene"))


def check_scenes(checker: Checker) -> None:
    """Hotspot ids are unique in the whole case, so an action or a flag can name one alone."""
    scene_of: dict[str, str] = {}
    for scene_id, scene in checker.case.scenes.items():
        top = Place(f"scenes/{scene_id}.yaml", "")
        checker.condition(scene.available_when, top.at("available_when"))
        if scene.risk is not None:
            checker.need("NPC", scene.risk.owner, checker.case.npcs, top.at("risk.owner"))
            checker.need("scene", scene.risk.exit, checker.case.scenes, top.at("risk.exit"))
            if scene.risk.exit == scene_id:
                checker.report(top.at("risk.exit"), "Graves must be put out into another scene")
        for index, hotspot in enumerate(scene.hotspots):
            place = top.at(f"hotspots[{index}]")
            if hotspot.id in scene_of:
                checker.report(
                    place, f"hotspot '{hotspot.id}' is already in scene '{scene_of[hotspot.id]}'"
                )
            scene_of[hotspot.id] = scene_id
            checker.condition(hotspot.available_when, place.at("available_when"))
            checker.effects(hotspot.on_examine, place.at("on_examine"))
            if hotspot.evidence is not None:
                checker.need("evidence", hotspot.evidence, checker.case.evidence, place)


def check_npcs(checker: Checker) -> None:
    """Fact and deal ids are unique in the whole case, like hotspot ids."""
    case = checker.case
    owner_of: dict[str, str] = {}
    dealer_of: dict[str, str] = {}
    for npc_id, npc in case.npcs.items():
        top = Place(f"npcs/{npc_id}.yaml", "")
        checker.need("scene", npc.scene, case.scenes, top.at("scene"))
        for index, fact in enumerate(npc.facts):
            place = top.at(f"facts[{index}]")
            if fact.id in owner_of:
                checker.report(place, f"fact '{fact.id}' is already told by '{owner_of[fact.id]}'")
            owner_of[fact.id] = npc_id
            if not case.is_topic(fact.topic):
                message = f"unknown topic '{fact.topic}'; add it to `topics` in case.yaml"
                checker.report(place.at("topic"), message)
            checker.condition(fact.unlock, place.at("unlock"))
            if fact.broken_by is not None:
                checker.condition(fact.broken_by, place.at("broken_by"))
            checker.effects(fact.effects, place.at("effects"))
            if fact.evidence is not None:
                checker.need("evidence", fact.evidence, case.evidence, place.at("evidence"))
        for index, deal in enumerate(npc.deals):
            place = top.at(f"deals[{index}]")
            if deal.id in dealer_of:
                message = f"deal '{deal.id}' is already offered by '{dealer_of[deal.id]}'"
                checker.report(place, message)
            dealer_of[deal.id] = npc_id
            checker.condition(deal.offered_when, place.at("offered_when"))
            checker.effects(deal.on_accept, place.at("on_accept"))
            checker.effects(deal.on_decline, place.at("on_decline"))


def check_evidence(checker: Checker) -> None:
    case = checker.case
    sources = {h.evidence for scene in case.scenes.values() for h in scene.hotspots}
    sources |= {fact.evidence for npc in case.npcs.values() for fact in npc.facts}
    for evidence_id, evidence in case.evidence.items():
        place = Place("evidence.yaml", evidence_id)
        if evidence_id not in sources:
            checker.report(place, "no hotspot or fact gives this evidence, so nobody can find it")
        checker.effects(evidence.on_collect, place.at("on_collect"))
        for index, presented in enumerate(evidence.on_present):
            at = place.at(f"on_present[{index}]")
            checker.need("NPC", presented.npc, case.npcs, at.at("npc"))
            checker.effects(presented.effects, at.at("effects"))


def check_endings(checker: Checker) -> None:
    endings = checker.case.endings
    checker.unique([e.id for e in endings], "ending", Place("endings.yaml", ""))
    for index, ending in enumerate(endings):
        place = Place("endings.yaml", ending.id)
        checker.condition(ending.when, place.at("when"))
        last = index == len(endings) - 1
        if ending.when == "always" and not last:
            checker.report(place, "`when: always` here hides every ending after it")
        if last and ending.when != "always":
            checker.report(place, "the last ending needs `when: always`, so every game ends")


def check_lore(checker: Checker) -> None:
    """Lore is background for retrieval, which reads it one `##` section at a time. A secret in it
    would reach the model unlocked; lore for an NPC the case does not have, or outside a
    section, would never be read."""
    secrets = checker.case.manifest.lore_secrets
    for lore in checker.case.lore:
        npc_id = lore.visibility.removeprefix("npc:")
        if npc_id != lore.visibility and npc_id not in checker.case.npcs:
            checker.report(Place(f"lore/{lore.name}", "visibility"), f"unknown NPC '{npc_id}'")
        if lore.intro_text:
            checker.report(
                Place(f"lore/{lore.name}", "top"),
                "text before the first `## ` section is never retrieved; give it a section",
            )
        for heading, text in lore.sections():
            for secret in secrets:
                if plain(secret) in plain(text):
                    place = Place(f"lore/{lore.name}", heading)
                    checker.report(place, f"gives away the secret '{secret}'; keep it in a fact")


def plain(text: str) -> str:
    """Lower case, one space for any run of white space, and straight apostrophes."""
    return " ".join(text.replace("\u2019", "'").split()).casefold()
