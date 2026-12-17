"""The texts of a case in `i18n/<lang>/`: the keys the case needs and how complete each language is.

`strings.yaml` mirrors the case (`scenes.study.hotspots.brandy_glass.name`); each
`npcs/<id>.yaml` holds one NPC's texts and is read under `npcs.<id>.`. English must be complete;
another language may miss texts, which then show in English.
"""

from collections.abc import Mapping
from string import Formatter
from typing import cast

from harrow.engine.cases.problems import Problem
from harrow.engine.cases.schema import CANONICAL_LANGUAGE, Case

I18N_DIR = "i18n"
STRINGS_FILE = "strings.yaml"
NPCS_DIR = "npcs"


def flatten(data: object, file: str, problems: list[Problem], prefix: str = "") -> dict[str, str]:
    """Turn nested mappings of strings into dotted keys; report anything that is not a string."""
    if isinstance(data, str):
        return {prefix: data}
    if data is None:
        message = "empty text; inside {...} a comma ends the text, so put such a text in quotes"
        problems.append(Problem(file, prefix, message))
        return {}
    if not isinstance(data, Mapping):
        message = "a text must be a string: quote numbers, join lists into one text"
        problems.append(Problem(file, prefix, message))
        return {}
    texts: dict[str, str] = {}
    for key, value in cast(Mapping[object, object], data).items():
        texts |= flatten(value, file, problems, f"{prefix}.{key}" if prefix else str(key))
    return texts


def required_keys(case: Case) -> set[str]:
    """Every text the player can see in this case."""
    keys = {"title", "intro"}
    for scene_id, scene in case.scenes.items():
        keys.add(f"scenes.{scene_id}.title")
        for hotspot in scene.hotspots:
            keys |= {
                f"scenes.{scene_id}.hotspots.{hotspot.id}.{part}"
                for part in ("name", "description", "thought")
            }
    for evidence_id in case.evidence:
        keys |= {f"evidence.{evidence_id}.{part}" for part in ("name", "description")}
    for ending in case.endings:
        keys |= {f"endings.{ending.id}.{part}" for part in ("title", "text")}
    for npc_id, npc in case.npcs.items():
        keys |= {f"npcs.{npc_id}.{part}" for part in ("name", "role", "examples", "rebuff")}
        keys |= {f"npcs.{npc_id}.facts.{fact.id}.notebook" for fact in npc.facts}
        keys |= {f"npcs.{npc_id}.facts.{fact.id}.broken" for fact in npc.facts if fact.broken_by}
        keys |= {f"npcs.{npc_id}.deals.{deal.id}.offer" for deal in npc.deals}
    return keys


def text_place(key: str, language: str) -> tuple[str, str]:
    """The file that holds `key` in `language`, and the key inside that file."""
    if key.startswith(f"{NPCS_DIR}."):
        _, npc_id, rest = key.split(".", 2)
        return f"{I18N_DIR}/{language}/{NPCS_DIR}/{npc_id}.yaml", rest
    return f"{I18N_DIR}/{language}/{STRINGS_FILE}", key


def problem_at(key: str, language: str, message: str) -> Problem:
    file, where = text_place(key, language)
    return Problem(file, where, message)


def placeholders(text: str) -> set[str]:
    """Names in `{name}` placeholders. Raises `ValueError` on an unpaired brace."""
    return {name for _, name, _, _ in Formatter().parse(text) if name}


def check_texts(case: Case) -> list[Problem]:
    required = required_keys(case)
    english = case.texts.get(CANONICAL_LANGUAGE, {})
    problems = [
        problem_at(key, CANONICAL_LANGUAGE, "missing English text")
        for key in sorted(required - english.keys())
    ]
    for language, texts in case.texts.items():
        for key in sorted(texts.keys() - required):
            problems.append(
                problem_at(key, language, "no such text in this case: misspelt or left over?")
            )
        for key in sorted(texts.keys() & required):
            problems += check_placeholders(key, language, texts[key], english.get(key))
    return problems


def check_placeholders(key: str, language: str, text: str, english: str | None) -> list[Problem]:
    try:
        names = placeholders(text)
        english_names = placeholders(english) if english is not None else names
    except ValueError:
        return [problem_at(key, language, "unpaired { or }; write {{ or }} for a brace")]
    if names != english_names:
        expected = ", ".join(sorted(english_names)) or "none"
        return [problem_at(key, language, f"placeholders differ from English ({expected})")]
    return []


def missing_translations(case: Case) -> dict[str, list[str]]:
    """For each language other than English, the texts that fall back to English."""
    required = required_keys(case)
    return {
        language: sorted(required - case.texts.get(language, {}).keys())
        for language in case.manifest.languages
        if language != CANONICAL_LANGUAGE
    }
