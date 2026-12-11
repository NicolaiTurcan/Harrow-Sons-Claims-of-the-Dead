import re
from collections.abc import Iterator
from pathlib import Path

import pytest

from harrow import i18n
from harrow.engine.cases.loader import load_case
from harrow.engine.cases.texts import placeholders
from harrow.i18n import Catalog, read_locales, set_language, t, use_case

ROOT = Path(__file__).parents[1]
MANOR = Path(__file__).parent / "cases" / "manor"


@pytest.fixture
def catalog() -> Catalog:
    texts = Catalog()
    texts.add("en", {"menu.new_game": "New game", "menu.hello": "Hello, {name}"}, "ui")
    texts.add("de", {"menu.new_game": "Neues Spiel"}, "ui")
    return texts


@pytest.fixture
def game_texts() -> Iterator[None]:
    """Run `t()` with the real interface texts; restore the language afterwards."""
    saved = i18n.current.language, i18n.current.catalog
    i18n.current.catalog = read_locales(ROOT / "locales")
    yield
    i18n.current.language, i18n.current.catalog = saved


def test_text_in_the_chosen_language(catalog: Catalog) -> None:
    assert catalog.text("ui.menu.new_game", "de") == "Neues Spiel"


def test_missing_translation_falls_back_to_english(catalog: Catalog) -> None:
    assert catalog.text("ui.menu.hello", "de", name="Graves") == "Hello, Graves"


def test_unknown_key_shows_itself_and_is_logged_once(
    catalog: Catalog, caplog: pytest.LogCaptureFixture
) -> None:
    assert catalog.text("ui.menu.quit", "de") == "ui.menu.quit"
    assert catalog.text("ui.menu.quit", "de") == "ui.menu.quit"

    assert [record.levelname for record in caplog.records] == ["ERROR"]
    assert "ui.menu.quit" in caplog.text


def test_missing_placeholder_value_keeps_the_text(
    catalog: Catalog, caplog: pytest.LogCaptureFixture
) -> None:
    assert catalog.text("ui.menu.hello", "en") == "Hello, {name}"
    assert "ui.menu.hello" in caplog.text


@pytest.mark.usefixtures("game_texts")
def test_placeholders_may_share_names_with_parameters() -> None:
    timing = t("ui.prototype.timing", first="0.5", total="2.0", model="4b", language="English")

    assert timing.endswith("(4b, English)")
    assert t("ui.prototype.talking_to", key="x", name="Molly") == "Talking to Molly"


@pytest.mark.usefixtures("game_texts")
def test_t_follows_the_current_language() -> None:
    set_language("de")
    assert t("ui.prototype.ready") == "Bereit."

    set_language("en")
    assert t("ui.prototype.ready") == "Ready."


@pytest.mark.usefixtures("game_texts")
def test_case_texts_replace_the_previous_case() -> None:
    use_case(load_case(MANOR))
    set_language("de")
    assert t("case.scenes.library.title") == "Die Bibliothek"
    assert t("case.scenes.pantry.title") == "The pantry"

    use_case(load_case(ROOT / "cases" / "01_greyhallow"))
    assert "case.scenes.pantry.title" not in i18n.catalog().keys("en")
    assert "case.scenes.library.title" not in i18n.catalog().keys("de")
    assert t("ui.prototype.ready") == "Bereit."


def keys_used_in_code() -> set[str]:
    """Every plain `t("ui....")` call in the source. Case texts are checked by the loader."""
    pattern = re.compile(r"""\bt\(\s*"(ui\.[^"]+)\"""")
    return {
        key
        for path in (ROOT / "src").rglob("*.py")
        for key in pattern.findall(path.read_text(encoding="utf-8"))
    }


def test_every_interface_key_in_the_code_has_english_text() -> None:
    english = read_locales(ROOT / "locales").keys("en")
    used = keys_used_in_code()

    assert used, "the pattern found no t() calls at all"
    assert used <= english, sorted(used - english)


def test_translations_only_have_english_keys_and_the_same_placeholders() -> None:
    locales = read_locales(ROOT / "locales")
    english = locales.texts["en"]
    for language, texts in locales.texts.items():
        assert texts.keys() <= english.keys(), (language, sorted(texts.keys() - english.keys()))
        for key, text in texts.items():
            assert placeholders(text) == placeholders(english[key]), (language, key)
