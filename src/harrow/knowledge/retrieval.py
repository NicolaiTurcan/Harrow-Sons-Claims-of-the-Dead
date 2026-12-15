"""Whether a line needs the lore, which hits are good enough, and one more try with a better query.

- `direct`: small talk (greetings, thanks, yes and no) needs no lore;
- `retrieve`: search with the player's words and what they are about;
- `iterative`: the best hit was weak, so the model rewrites the query with the last lines of
  the conversation and the search runs once more.

A hit is good enough when its score reaches the threshold, which is calibrated on the eval set
`evals/datasets/retrieval.jsonl`. When neither search finds one, the NPC gets no lore and says,
in character, that they cannot help.
"""

import logging
import re
from collections.abc import Awaitable, Callable, Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from harrow.engine.cases.schema import Case
from harrow.engine.values import Id
from harrow.knowledge.index import CACHE_DIR, Hit, LoreIndex, build_index, query_text
from harrow.llm import LLMClient, LLMUnavailableError

type Route = Literal["direct", "retrieve", "iterative"]
type Rewrite = Callable[[str, Sequence[str]], Awaitable[str | None]]
"""A standalone search query for the player's words and the last lines, or None if it failed."""

# Calibrated on retrieval.jsonl with Qwen3-Embedding 0.6B (tools/eval_retrieval.py, 15 Dec): it
# keeps 97 % of the answerable questions and refuses 88 % of those the lore cannot answer.
THRESHOLD = 0.50
MAX_CHUNKS = 3
LORE_TOKENS = 800
CHARS_PER_TOKEN = 4

# Words of greetings, thanks, farewells and assent, in English and German. A line made only of
# them asks the NPC nothing the lore could answer.
SMALL_TALK = frozenset(
    {
        "hello", "hi", "good", "morning", "afternoon", "evening", "day", "night", "bye",
        "goodbye", "farewell", "thank", "thanks", "you", "very", "much", "kindly", "yes", "no",
        "aye", "nay", "ok", "okay", "sir", "madam", "ma'am", "miss", "please", "indeed", "well",
        "quite", "right", "i", "see", "oh", "ah", "sorry", "pardon", "excuse", "me", "and", "so",
        "then",
        "hallo", "guten", "tag", "morgen", "abend", "nacht", "danke", "schön", "vielen", "dank",
        "ja", "nein", "bitte", "gut", "wiedersehen", "auf", "herr", "frau", "fräulein",
        "gnädige", "verzeihung", "entschuldigung", "also", "na",
    }
)  # fmt: skip

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Lore:
    """What the search found for one line."""

    route: Route
    hits: tuple[Hit, ...] = ()
    """Good enough for the prompt, best first; empty when nothing was."""
    queries: tuple[str, ...] = ()
    best: float | None = None
    """Score of the best hit of the last search, good enough or not."""


def is_small_talk(words: str) -> bool:
    tokens = re.findall(r"[\w']+", words.casefold())
    return all(token in SMALL_TALK for token in tokens)


class LoreSearch:
    """Finds the lore an NPC draws on for one line of the player."""

    def __init__(
        self, index: LoreIndex, rewrite: Rewrite | None = None, threshold: float = THRESHOLD
    ) -> None:
        self.index = index
        self.rewrite = rewrite
        self.threshold = threshold

    async def find(
        self, npc_id: Id, words: str, about: str = "", recent: Sequence[str] = ()
    ) -> Lore:
        """Lore for the player's `words`, `about` a topic or a piece of evidence, after the
        `recent` lines of the conversation. Without the embedding model: no lore, a warning."""
        if is_small_talk(words):
            return Lore("direct")
        query = f"{words} ({about})" if about else words
        try:
            hits = await self.index.search(query, npc_id, MAX_CHUNKS)
            if self.good(hits) or self.rewrite is None:
                return self.lore("retrieve", hits, (query,))
            better = await self.rewrite(query, recent)
            if better is None:
                return self.lore("retrieve", hits, (query,))
            return self.lore(
                "iterative", await self.index.search(better, npc_id, MAX_CHUNKS), (query, better)
            )
        except LLMUnavailableError as exc:
            log.warning("No lore for %s: %s", npc_id, exc)
            return Lore("retrieve", queries=(query,))

    def good(self, hits: Sequence[Hit]) -> bool:
        return bool(hits) and hits[0].score >= self.threshold

    def lore(self, route: Route, hits: Sequence[Hit], queries: tuple[str, ...]) -> Lore:
        best = hits[0].score if hits else None
        return Lore(
            route, within_budget(hit for hit in hits if hit.score >= self.threshold), queries, best
        )


def within_budget(hits: Iterable[Hit]) -> tuple[Hit, ...]:
    """The hits in order while they fit in `LORE_TOKENS`; the first one always."""
    chosen: list[Hit] = []
    tokens = 0
    for hit in hits:
        cost = len(hit.chunk.text) // CHARS_PER_TOKEN
        if chosen and tokens + cost > LORE_TOKENS:
            break
        chosen.append(hit)
        tokens += cost
    return tuple(chosen)


async def open_lore_search(
    case: Case, embedder: LLMClient, rewrite: Rewrite | None, cache_dir: Path | None = CACHE_DIR
) -> LoreSearch | None:
    """The case's lore, ready to search; None, with a warning, without the embedding model.

    The model is loaded here, so the player's first line does not wait for it.
    """
    try:
        index = await build_index(case, embedder.embed, embedder.config.model, cache_dir)
        await embedder.embed([query_text("", "anyone")])
    except LLMUnavailableError as exc:
        log.warning("The NPCs talk without lore: %s", exc)
        return None
    return LoreSearch(index, rewrite)
