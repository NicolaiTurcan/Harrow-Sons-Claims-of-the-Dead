import shutil
from pathlib import Path

import pytest
from pydantic import TypeAdapter

from harrow.cli import main
from harrow.engine.cases.loader import load_case
from harrow.engine.cases.problems import CaseError
from harrow.engine.cases.schema import Case
from harrow.engine.cases.texts import missing_translations
from harrow.engine.conditions import holds
from harrow.engine.effects import apply
from harrow.engine.state import CaseState, Presentation

MANOR = Path(__file__).parent / "cases" / "manor"
GREYHALLOW = Path(__file__).parents[1] / "cases" / "01_greyhallow"


@pytest.fixture(scope="module")
def manor() -> Case:
    return load_case(MANOR)


def copy_of_manor(tmp_path: Path) -> Path:
    return Path(shutil.copytree(MANOR, tmp_path / "manor"))


def change(folder: Path, file: str, old: str, new: str) -> None:
    path = folder / file
    text = path.read_text(encoding="utf-8")
    assert text.count(old) == 1, f"{old!r} is not unique in {file}"
    path.write_text(text.replace(old, new), encoding="utf-8")


def problems_after(tmp_path: Path, file: str, old: str, new: str) -> list[str]:
    folder = copy_of_manor(tmp_path)
    change(folder, file, old, new)
    with pytest.raises(CaseError) as error:
        load_case(folder)
    return [str(problem) for problem in error.value.problems]


def test_case_loads_with_every_part(manor: Case) -> None:
    assert manor.manifest.start_scene == "library"
    assert set(manor.scenes) == {"bedroom", "library", "pantry"}
    assert set(manor.npcs) == {"hobbs", "widow"}
    assert [ending.id for ending in manor.endings] == [
        "justice",
        "bought_off",
        "wrong_verdict",
        "unsolved",
    ]
    assert manor.scenes["library"].image == (MANOR / "pictures" / "library.png").resolve()
    assert manor.texts["en"]["npcs.hobbs.facts.saw_widow.notebook"].startswith("Hobbs saw")
    assert [(lore.name, lore.visibility) for lore in manor.lore] == [
        ("hobbs.md", "npc:hobbs"),
        ("house.md", "public"),
    ]


def test_lore_is_split_into_its_sections(manor: Case) -> None:
    house = next(lore for lore in manor.lore if lore.name == "house.md")

    sections = house.sections()

    assert [heading for heading, _ in sections] == ["", "The library", "The pantry"]
    assert sections[2][1].startswith("## The pantry\n\nThe pantry is off the kitchen.")
    assert (house.title, house.intro_text) == ("The Manor", "")


def test_first_state_comes_from_the_case(manor: Case) -> None:
    state = manor.first_state()

    assert state.clock == 8 * 60
    assert state.scene == "library"
    assert state.trust == {"hobbs": 40, "widow": 50}
    assert state.pressure == {"hobbs": 0, "widow": 10}
    assert state.visited == {"library"}


FULL_CASE = {"motive": "poisoned_decanter", "means": "receipt", "opportunity": "butler_testimony"}


@pytest.mark.parametrize(
    ("suspect", "cited", "ending"),
    [
        ("widow", FULL_CASE, "justice"),
        ("widow", {**FULL_CASE, "opportunity": "poisoned_decanter"}, "unsolved"),  # weak case
        ("widow", {**FULL_CASE, "means": "butler_testimony", "opportunity": "receipt"}, "unsolved"),
        ("hobbs", FULL_CASE, "wrong_verdict"),
        ("suicide", {}, "wrong_verdict"),
    ],
)
def test_first_matching_ending_wins(
    manor: Case, suspect: str, cited: dict[str, str], ending: str
) -> None:
    state = manor.first_state().model_copy(update={"accused": suspect, "cited": cited})

    assert manor.ending(state).id == ending


def test_accepted_deal_leads_to_its_ending(manor: Case) -> None:
    deal = manor.npcs["widow"].deals[0]
    state = apply(deal.on_accept, manor.first_state())

    assert manor.ending(state).id == "bought_off"


def test_effects_open_hidden_objects_and_facts(manor: Case) -> None:
    library, pantry = manor.scenes["library"], manor.scenes["pantry"]
    drawer = library.hotspot("drawer")
    hook = pantry.hotspot("key_hook")
    confession = next(f for f in manor.npcs["widow"].facts if f.id == "bought_poison")
    receipt = manor.evidence["receipt"]
    assert drawer is not None
    assert hook is not None
    state = manor.first_state()
    assert not holds(drawer.available_when, state)

    state = apply(hook.on_examine, state)
    assert holds(drawer.available_when, state)

    shown = state.model_copy(update={"presented": {Presentation(evidence="receipt", npc="widow")}})
    assert not holds(confession.unlock, shown)  # pressure 10 is not enough yet
    shown = apply(receipt.on_present[0].effects, shown)
    assert holds(confession.unlock, shown)


@pytest.mark.parametrize(
    ("file", "old", "new", "expected"),
    [
        (
            "case.yaml",
            "id: manor",
            "id: manor\nauthor: me",
            "case.yaml: author: Extra inputs are not permitted",
        ),
        (
            "case.yaml",
            'bedtime: "22:00"',
            'bedtime: "day 2, 22:00"',
            'case.yaml: night.bedtime: Value error, "day 2, 22:00" names a day',
        ),
        (
            "case.yaml",
            'start: "08:00"',
            'start: "06:30"',
            "case.yaml: Value error, the case starts at night",
        ),
        (
            "case.yaml",
            "examine: 5",
            "examine: 0",
            "case.yaml: costs.examine: Input should be greater than 0",
        ),
        (
            "npcs/hobbs.yaml",
            "topic: widow",
            "topic: widdow",
            "npcs/hobbs.yaml: facts[1].topic: unknown topic 'widdow'",
        ),
        (
            "npcs/widow.yaml",
            "id: bought_poison",
            "id: saw_widow",
            "npcs/widow.yaml: facts[1]: fact 'saw_widow' is already told by 'hobbs'",
        ),
        (
            "npcs/widow.yaml",
            "refuse_for: 120",
            "refuse_for: 0",
            "npcs/widow.yaml: tactics.refuse_for: Input should be greater than 0",
        ),
        (
            "scenes/bedroom.yaml",
            "exit: library",
            "exit: cellar",
            "scenes/bedroom.yaml: risk.exit: unknown scene 'cellar'",
        ),
        (
            "scenes/bedroom.yaml",
            "chance: 40",
            "chance: 100",
            "scenes/bedroom.yaml: risk.chance: Input should be less than 100",
        ),
        (
            "scenes/pantry.yaml",
            "id: key_hook",
            "id: rug",
            "scenes/pantry.yaml: hotspots[0]: hotspot 'rug' is already in scene 'library'",
        ),
        (
            "endings.yaml",
            "when: {flag: settlement_accepted}",
            "when: {flg: settlement_accepted}",
            "endings.yaml: bought_off.when: a condition is `always` or a mapping with one key",
        ),
        (
            "endings.yaml",
            "{evidence: receipt, as: means}",
            "{evidence: reciept, as: means}",
            "endings.yaml: justice.when.all[1]: unknown evidence 'reciept'",
        ),
        (
            "endings.yaml",
            "accused: hobbs",
            "accused: hobbes",
            "endings.yaml: wrong_verdict.when.any[0]: unknown NPC (or suicide) 'hobbes'",
        ),
        (
            "npcs/hobbs.yaml",
            "{trust: {npc: hobbs, gte: 60}}",
            "{trust: {npc: hobs, gte: 60}}",
            "npcs/hobbs.yaml: facts[1].unlock: unknown NPC 'hobs'",
        ),
        (
            "npcs/widow.yaml",
            "scene: pantry",
            "scene: cellar",
            "npcs/widow.yaml: scene: unknown scene 'cellar'",
        ),
        (
            "scenes/library.yaml",
            "available_when: {flag: found_key}",
            "available_when: {flag: found_keys}",
            "scenes/library.yaml: hotspots[2].available_when: flag 'found_keys' is never set",
        ),
        (
            "scenes/library.yaml",
            '{before: "day 2, 06:00"}',
            '{before: "day 3, 06:00"}',
            "scenes/library.yaml: hotspots[3].available_when: day 3, 06:00 is outside the "
            "case clock "
            "(08:00-day 2, 12:00)",
        ),
        (
            "scenes/library.yaml",
            "[[0.5, 0.5], [0.6, 0.5], [0.6, 0.6]]",
            "[[0.5, 0.5], [60, 50], [0.6, 0.6]]",
            "scenes/library.yaml: hotspots[1].polygon: Value error, point (60.0, 50.0) is outside",
        ),
        (
            "scenes/library.yaml",
            "image: ../pictures/library.png",
            "image: ../pictures/hall.png",
            "scenes/library.yaml: image: the picture is missing",
        ),
        (
            "case.yaml",
            'start: "08:00"',
            "start: 8:00",
            'case.yaml: clock.start: Value error, write the time as a quoted "HH:MM" string',
        ),
        (
            "evidence.yaml",
            "- id: butler_testimony",
            "- id: receipt",
            "evidence.yaml: receipt: evidence 'receipt' is defined 2 times",
        ),
        (
            "npcs/hobbs.yaml",
            "    evidence: butler_testimony\n",
            "",
            "evidence.yaml: butler_testimony: no hotspot or fact gives this evidence",
        ),
        (
            "endings.yaml",
            "- id: unsolved\n  when: always",
            "- id: unsolved\n  when: {flag: widow_confessed}",
            "endings.yaml: unsolved: the last ending needs `when: always`",
        ),
        (
            "i18n/en/strings.yaml",
            "        thought: A desk key, by the look of it.\n",
            "",
            "i18n/en/strings.yaml: scenes.pantry.hotspots.key_hook.thought: missing English text",
        ),
        (
            "i18n/en/strings.yaml",
            "intro: The old lord is dead, and the house is shut until morning.\n",
            "",
            "i18n/en/strings.yaml: intro: missing English text",
        ),
        (
            "lore/hobbs.md",
            "visibility: npc:hobbs",
            "visibility: hobbs",
            "lore/hobbs.md: visibility: String should match pattern",
        ),
        (
            "lore/hobbs.md",
            "visibility: npc:hobbs",
            "visibility: npc:hobbes",
            "lore/hobbs.md: visibility: unknown NPC 'hobbes'",
        ),
        (
            "lore/house.md",
            "---\nvisibility: public\n---\n",
            "",
            "lore/house.md: start the file with front matter",
        ),
        (
            "lore/house.md",
            "keeps the house keys on a hook",
            "keeps the house keys and the\nWidow\u2019s   visit to himself",
            "lore/house.md: The pantry: gives away the secret 'the widow's visit'",
        ),
        (
            "lore/house.md",
            "# The Manor\n",
            "# The Manor\n\nThe Manor stands above the village.\n",
            "lore/house.md: top: text before the first `## ` section is never retrieved",
        ),
        (
            "i18n/en/npcs/widow.yaml",
            "role: the widow",
            "role: the widow\nage: forty",
            "i18n/en/npcs/widow.yaml: age: no such text in this case",
        ),
        (
            "i18n/de/strings.yaml",
            "title: Die Bibliothek",
            "titel: Die Bibliothek",
            "i18n/de/strings.yaml: scenes.library.titel: no such text in this case",
        ),
        (
            "i18n/de/strings.yaml",
            "title: Das Herrenhaus",
            "title: Das Herrenhaus von {owner}",
            "i18n/de/strings.yaml: title: placeholders differ from English (none)",
        ),
        (
            "i18n/en/strings.yaml",
            'description: "Arsenic, one ounce, bought on Monday."',
            "description: Arsenic, one ounce, bought on Monday.",
            "i18n/en/strings.yaml: evidence.receipt.one ounce: empty text; inside {...} a comma",
        ),
        (
            "npcs/widow.yaml",
            "broken_by: {evidence: butler_testimony}",
            "broken_by: {evidence: butler_testimny}",
            "npcs/widow.yaml: facts[0].broken_by: unknown evidence 'butler_testimny'",
        ),
        (
            "npcs/widow.yaml",
            "broken_by: {evidence: butler_testimony}",
            "broken_by: {flag: widow_seen}",
            "npcs/widow.yaml: facts[0].broken_by: flag 'widow_seen' is never set by any effect",
        ),
        (
            "i18n/en/npcs/widow.yaml",
            "    broken: Yet",
            "    brokn: Yet",
            "i18n/en/npcs/widow.yaml: facts.slept_lie.broken: missing English text",
        ),
        (
            "npcs/widow.yaml",
            "pressure: 10",
            "pressure: [10",
            "npcs/widow.yaml: line 4: not valid YAML",
        ),
    ],
)
def test_mistake_is_reported_with_its_place(
    tmp_path: Path, file: str, old: str, new: str, expected: str
) -> None:
    problems = problems_after(tmp_path, file, old, new)

    assert any(problem.startswith(expected) for problem in problems), problems


def test_every_mistake_is_reported_in_one_run(tmp_path: Path) -> None:
    folder = copy_of_manor(tmp_path)
    change(folder, "endings.yaml", "evidence: receipt,", "evidence: reciept,")
    change(folder, "npcs/widow.yaml", "scene: pantry", "scene: cellar")

    with pytest.raises(CaseError) as error:
        load_case(folder)

    assert len(error.value.problems) == 2
    assert "2 problems" in str(error.value)


def test_missing_translations_fall_back_and_are_listed(manor: Case) -> None:
    missing = missing_translations(manor)["de"]

    assert "scenes.library.title" not in missing
    assert "scenes.pantry.title" in missing
    assert "npcs.widow.deals.quiet_settlement.offer" in missing


def test_validate_case_reports_translation_progress(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["validate-case", str(MANOR)]) == 0

    output = capsys.readouterr().out
    assert "no problems; 54 English texts" in output
    assert "de: 2 of 54 texts translated" in output


def test_validate_case_lists_problems_and_fails(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = copy_of_manor(tmp_path)
    change(folder, "npcs/widow.yaml", "scene: pantry", "scene: cellar")

    assert main(["validate-case", str(folder)]) == 1
    assert "npcs/widow.yaml: scene: unknown scene 'cellar'" in capsys.readouterr().err


def test_greyhallow_study_loads_without_texts_in_the_scene() -> None:
    case = load_case(GREYHALLOW)
    study = case.scenes["study"]

    assert {"brandy_glass", "laudanum_vial", "body"} <= {h.id for h in study.hotspots}
    assert len(case.lore) == 13
    assert "Croft's reports" in case.manifest.lore_secrets
    assert case.texts["en"]["scenes.study.hotspots.brandy_glass.name"] == "Brandy glass"


def test_case_state_type_is_strict() -> None:
    with pytest.raises(ValueError, match="Extra inputs"):
        TypeAdapter(CaseState).validate_python({"clock": 0, "trust": {}, "pressure": {}, "x": 1})
