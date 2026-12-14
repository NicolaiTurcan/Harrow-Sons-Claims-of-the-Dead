"""Checks on an NPC's line before the player sees it.

Each check returns the reason a line fails it, worded for the model, or None. A failed line goes
back to the model with every reason (`ModelRetry`); see `harrow.agents.npc_voice`.
"""

import re
import unicodedata
from collections.abc import Iterable

from harrow.engine.cases.checks import plain

MAX_SENTENCES = 3
"""For a line that tells one fact or none; each more fact on the turn allows one more."""
CHARACTERS_PER_SENTENCE = 130

LANGUAGE_NAMES = {"en": "English", "de": "German"}

MIN_WORDS_FOR_LANGUAGE = 4
"""Shorter lines, such as "Yes, sir." or "Nein.", are not checked for their language."""

# fmt: off
STOP_WORDS = {
    # Common words of one language that the other never uses. Words both share ("was", "in",
    # "so", "an") are left out, and so is "die", an English verb as well.
    "en": frozenset({
        "the", "and", "is", "it", "you", "of", "to", "not", "he", "she", "that", "my", "have",
        "no", "yes", "what", "but", "with", "for", "be", "are", "his", "her", "at", "on", "me",
        "we", "they", "there", "this", "would", "could", "did", "do", "i",
    }),
    "de": frozenset({
        "der", "das", "und", "ist", "nicht", "ich", "sie", "er", "es", "ein", "eine", "zu", "mit",
        "den", "dem", "von", "auf", "ja", "nein", "mein", "haben", "wir", "aber", "auch", "wie",
        "noch", "nur", "wenn", "doch", "kein", "sein",
    }),
}
# fmt: on

ANACHRONISMS = {
    # Words no one in 1891 would say, and words of a model stepping out of its part. Matched
    # as whole words, ignoring case.
    "en": (
        "okay",
        "ok",
        "internet",
        "email",
        "e-mail",
        "television",
        "tv",
        "radio",
        "aeroplane",
        "airplane",
        "helicopter",
        "computer",
        "smartphone",
        "mobile phone",
        "cell phone",
        "website",
        "dna",
        "ai",
        "artificial intelligence",
        "language model",
        "chatbot",
    ),
    "de": (
        "okay",
        "ok",
        "internet",
        "e-mail",
        "fernseher",
        "fernsehen",
        "radio",
        "flugzeug",
        "hubschrauber",
        "computer",
        "handy",
        "smartphone",
        "webseite",
        "dna",
        "ki",
        "künstliche intelligenz",
        "sprachmodell",
        "chatbot",
    ),
}

MARKUP = frozenset("*_#`[]()<>{}|~")
"""Markdown, stage directions such as *sighs* or (sighs), and other things no one says aloud."""

ABBREVIATIONS = re.compile(r"\b(?:Mr|Mrs|Dr|St|Messrs)\.")
SENTENCE_END = re.compile(r"[.!?…]+(?=\s|$)")
WORD = re.compile(r"[^\W\d_]+(?:['\u2019-][^\W\d_]+)*")
QUOTES = {
    # An opening quote and the one that closes it: straight, English, German and French.
    '"': '"',
    "\u201c": "\u201d",
    "\u201e": "\u201c",
    "'": "'",
    "\u2018": "\u2019",
    "\u00ab": "\u00bb",
    "\u00bb": "\u00ab",
}


def tidy(text: str) -> str:
    """The line as the player should see it: on one line, without quotes around all of it."""
    text = " ".join(text.split())
    if len(text) > 2 and QUOTES.get(text[0]) == text[-1]:
        text = text[1:-1].strip()
    return text


def sentence_limit(facts: int) -> int:
    """How many sentences a line may have when it tells `facts` facts."""
    return max(MAX_SENTENCES, facts + 1)


def form_problem(text: str, max_sentences: int = MAX_SENTENCES) -> str | None:
    if not text:
        return "The reply is empty: say something in character."
    if len(text) > max_sentences * CHARACTERS_PER_SENTENCE:
        return f"Too long: at most {max_sentences} short sentences."
    if sentence_count(text) > max_sentences:
        return f"Too many sentences: at most {max_sentences}."
    if any(char in MARKUP for char in text):
        return "Speak only your words: no markdown, no stage directions, no brackets or asterisks."
    if any(is_symbol(char) for char in text):
        return "Use words only: no emoji or symbols."
    return None


def sentence_count(text: str) -> int:
    pieces = SENTENCE_END.split(ABBREVIATIONS.sub("Mr", text))
    return sum(1 for piece in pieces if piece.strip())


def is_symbol(char: str) -> bool:
    """Emoji and pictographs; letters, digits and punctuation of any language are fine."""
    return unicodedata.category(char) in {"So", "Sk", "Cs", "Co"} or "︀" <= char <= "️"


def language_problem(text: str, language: str) -> str | None:
    """A line written mostly in another game language."""
    words = [word.casefold() for word in WORD.findall(text)]
    if len(words) < MIN_WORDS_FOR_LANGUAGE:
        return None
    hits = {lang: sum(word in stop for word in words) for lang, stop in STOP_WORDS.items()}
    other = max((lang for lang in hits if lang != language), key=hits.__getitem__)
    if hits[other] > hits.get(language, 0):
        return f"Wrong language: answer in {LANGUAGE_NAMES[language]} only."
    return None


def anachronism_problem(text: str, language: str) -> str | None:
    words = ANACHRONISMS.get(language, ()) + ANACHRONISMS["en"]
    found = [word for word in dict.fromkeys(words) if has_phrase(text, word)]
    if found:
        return (
            f"It is 1891: {', '.join(found)} do not exist or do not belong in your mouth. "
            "Stay in your part."
        )
    return None


def secret_problem(text: str, secrets: Iterable[str], context: str) -> str | None:
    """A secret phrase the engine did not put in the prompt: the model guessed it."""
    allowed = plain(context)
    leaked = [secret for secret in secrets if plain(secret) in plain(text)]
    leaked = [secret for secret in leaked if plain(secret) not in allowed]
    if leaked:
        return "You said something you do not know. Keep to what you were told you know."
    return None


MIN_WORDS_FOR_ECHO = 4
"""A shorter sentence, such as "Yes, sir.", is fine even when an example line has it too."""


def echo_problem(text: str, examples: Iterable[str]) -> str | None:
    """A sentence of the line copied from the example lines of the NPC sheet."""
    said = [plain(sentence) for sentence in SENTENCE_END.split(text)]
    said = [sentence for sentence in said if len(WORD.findall(sentence)) >= MIN_WORDS_FOR_ECHO]
    copied = [plain(tidy(example)) for example in examples]
    if any(sentence in example for sentence in said for example in copied):
        return "Do not repeat the example lines: answer what he asked, in your own words."
    return None


def has_phrase(text: str, phrase: str) -> bool:
    return re.search(rf"(?<!\w){re.escape(phrase)}(?!\w)", text, re.IGNORECASE) is not None


def problems(
    text: str,
    *,
    language: str,
    secrets: Iterable[str],
    context: str,
    examples: Iterable[str] = (),
    max_sentences: int = MAX_SENTENCES,
) -> list[str]:
    """Every reason the line fails, in a stable order; none for a good line."""
    reasons = (
        form_problem(text, max_sentences),
        language_problem(text, language),
        anachronism_problem(text, language),
        secret_problem(text, secrets, context),
        echo_problem(text, examples),
    )
    return [reason for reason in reasons if reason is not None]
