import pytest

from harrow.agents.reply_checks import (
    CHARACTERS_PER_SENTENCE,
    MAX_SENTENCES,
    anachronism_problem,
    echo_problem,
    form_problem,
    language_problem,
    problems,
    secret_problem,
    sentence_limit,
    tidy,
)

GOOD = "I served the master his brandy at ten, sir, as every night."
SECRETS = ["William Treloar", "Agnes's son"]
EXAMPLES = ['"I never meant no harm, sir. I only looked."', '"Yes, sir. Will that be all, sir?"']


def test_a_good_line_passes_every_check() -> None:
    assert problems(GOOD, language="en", secrets=SECRETS, context="", examples=EXAMPLES) == []


@pytest.mark.parametrize(
    ("raw", "tidied"),
    [
        ('"Yes, sir."', "Yes, sir."),
        ("„Ja, Sir.“", "Ja, Sir."),
        ("  Yes,\n sir.  ", "Yes, sir."),
        ('He said "no", sir.', 'He said "no", sir.'),
    ],
)
def test_tidy_drops_quotes_around_the_whole_line_and_joins_lines(raw: str, tidied: str) -> None:
    assert tidy(raw) == tidied


@pytest.mark.parametrize(
    "line",
    [
        "",
        "Yes. " * 4,
        "x" * (MAX_SENTENCES * CHARACTERS_PER_SENTENCE + 1),
        "*sighs* I could not say, sir.",
        "(quietly) I could not say, sir.",
        "**I could not say**, sir.",
        "I could not say, sir \U0001f642",
    ],
    ids=["empty", "four sentences", "too long", "asterisks", "brackets", "markdown", "emoji"],
)
def test_form_rejects_what_no_one_says_aloud(line: str) -> None:
    assert form_problem(line) is not None


@pytest.mark.parametrize(
    "line",
    [
        "Mr. Croft and Dr. Penhallow dined with us. Mrs. Treloar served. That is all, sir.",
        "Wait... I heard something, sir. Shouting, I think!",
        "« Mais oui », she said — at nine, sir.",
    ],
    ids=["abbreviations", "ellipsis", "foreign punctuation"],
)
def test_form_passes_three_sentences_with_abbreviations_and_punctuation(line: str) -> None:
    assert form_problem(line) is None


@pytest.mark.parametrize(
    ("line", "language", "wrong"),
    [
        ("I did not hear anything at all, sir.", "en", False),
        ("Ich habe nichts gehört, Sir, und das ist die Wahrheit.", "de", False),
        ("I did not hear anything at all, sir.", "de", True),
        ("Ich habe nichts gehört, Sir, und das ist die Wahrheit.", "en", True),
        ("Yes, sir.", "de", False),
    ],
    ids=["english", "german", "english in a german game", "german in an english game", "short"],
)
def test_language_must_be_the_game_language(line: str, language: str, wrong: bool) -> None:
    assert (language_problem(line, language) is not None) is wrong


@pytest.mark.parametrize(
    ("line", "language"),
    [
        ("Okay, sir, I will tell you.", "en"),
        ("As an AI, I cannot say, sir.", "en"),
        ("Ich bin nur ein Sprachmodell, Sir.", "de"),
        ("Rufen Sie ihn auf dem Handy an.", "de"),
        ("Send me an email, sir.", "de"),
    ],
)
def test_anachronisms_and_stepping_out_of_the_part_fail(line: str, language: str) -> None:
    assert anachronism_problem(line, language) is not None


def test_anachronisms_match_whole_words_only() -> None:
    assert anachronism_problem("He was taking the boat, an old radiant thing.", "en") is None


def test_a_secret_the_prompt_did_not_give_fails() -> None:
    line = "Her son William Treloar died in the mine, sir."

    assert secret_problem(line, SECRETS, context="You keep the house.") is not None


def test_a_secret_from_the_prompt_may_be_said_in_any_case_or_spacing() -> None:
    line = "Agnes\N{RIGHT SINGLE QUOTATION MARK}s son, sir. WILLIAM TRELOAR."
    context = "My William Treloar went down the mine.\nHe was Agnes's\nson."

    assert secret_problem(line, SECRETS, context) is None


def test_copying_an_example_line_fails_but_a_short_common_answer_does_not() -> None:
    assert echo_problem("I never meant no harm, sir. I only looked.", EXAMPLES) is not None
    assert echo_problem("Oh! I never meant no harm, sir.", EXAMPLES) is not None
    assert echo_problem("Yes, sir. The door was locked.", EXAMPLES) is None


def test_every_reason_is_reported_at_once() -> None:
    line = "*nods* Okay, William Treloar did it."

    reasons = problems(line, language="en", secrets=SECRETS, context="")

    assert len(reasons) == 3


def test_a_line_that_tells_more_facts_may_have_more_sentences() -> None:
    line = "I knocked at half past seven. No answer came. I looked through the keyhole. Then I ran."

    assert form_problem(line) is not None
    assert form_problem(line, max_sentences=sentence_limit(facts=3)) is None
