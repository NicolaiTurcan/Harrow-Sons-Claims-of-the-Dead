"""Player-visible texts in the current language, with English as the fallback.

One catalog holds every text under a prefix: `ui.` for the interface (`locales/<lang>.yaml`)
and `case.` for the open case (its `i18n/` folder). The game has one current language:

    set_language("de")
    t("ui.prototype.look_around")
    t("case.scenes.study.hotspots.brandy_glass.name")
    t("ui.prototype.talking_to", name="Molly")

A text missing in the current language shows in English. A key missing everywhere shows as the
key itself and is logged: the player sees a gap, not a crash. Tests catch such keys earlier.
"""

import logging
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from harrow.engine.cases.problems import Problem
from harrow.engine.cases.schema import CANONICAL_LANGUAGE, Case
from harrow.engine.cases.texts import flatten
from harrow.paths import LOCALES_DIR

UI_PREFIX = "ui"
CASE_PREFIX = "case"

log = logging.getLogger(__name__)


@dataclass
class Catalog:
    """Texts by language and dotted key."""

    texts: dict[str, dict[str, str]] = field(default_factory=dict[str, dict[str, str]])
    reported: set[str] = field(default_factory=set[str])

    def add(self, language: str, texts: Mapping[str, str], prefix: str) -> None:
        self.texts.setdefault(language, {}).update(
            {f"{prefix}.{key}": text for key, text in texts.items()}
        )

    def drop(self, prefix: str) -> None:
        """Forget every text under `prefix`, such as the case that was open before."""
        for texts in self.texts.values():
            for key in [key for key in texts if key.startswith(f"{prefix}.")]:
                del texts[key]

    def keys(self, language: str) -> set[str]:
        return set(self.texts.get(language, {}))

    def text(self, key: str, language: str, /, **params: object) -> str:
        """`key` and `language` are positional, so any placeholder name is free to use."""
        template = self.texts.get(language, {}).get(key)
        if template is None:
            template = self.texts.get(CANONICAL_LANGUAGE, {}).get(key)
        if template is None:
            self.report_once(key, "no text for this key in any language")
            return key
        try:
            return template.format(**params)
        except (KeyError, IndexError, ValueError) as exc:
            self.report_once(key, f"cannot fill in the text: {exc!r}")
            return template

    def report_once(self, key: str, message: str) -> None:
        if key not in self.reported:
            self.reported.add(key)
            log.error("%s: %s", key, message)


def read_locales(folder: Path) -> Catalog:
    """The interface texts of every `<lang>.yaml` in `folder`, under `ui.`."""
    catalog = Catalog()
    for path in sorted(folder.glob("*.yaml")):
        problems: list[Problem] = []
        texts = flatten(yaml.safe_load(path.read_text(encoding="utf-8")), path.name, problems)
        if problems:
            raise ValueError("\n".join(str(problem) for problem in problems))
        catalog.add(path.stem, texts, UI_PREFIX)
    return catalog


@dataclass
class Current:
    language: str = CANONICAL_LANGUAGE
    catalog: Catalog | None = None


current = Current()


def catalog() -> Catalog:
    """The game's catalog; the interface texts are read on first use."""
    if current.catalog is None:
        current.catalog = read_locales(LOCALES_DIR)
    return current.catalog


def set_language(language: str) -> None:
    current.language = language


def language() -> str:
    return current.language


def use_case(case: Case) -> None:
    """Make the texts of `case` available under `case.`, replacing the previous case."""
    texts = catalog()
    texts.drop(CASE_PREFIX)
    for case_language, case_texts in case.texts.items():
        texts.add(case_language, case_texts, CASE_PREFIX)


def t(key: str, /, **params: object) -> str:
    """The text for `key` in the current language, with `{name}` placeholders filled in."""
    return catalog().text(key, current.language, **params)
