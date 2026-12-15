"""How well the lore search does on `evals/datasets/retrieval.jsonl`.

Each question is searched once, with the player's words as they are (no rewrite), so the numbers
measure the embedding model and the chunks. recall@3 and MRR count the answerable questions and
the leak probes that a public section answers; the threshold is the score that best separates the
questions the lore answers from those it cannot.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from itertools import pairwise
from pathlib import Path

from harrow.engine.cases.loader import load_case
from harrow.evals import LoreQuestion
from harrow.knowledge.chunks import visible_to
from harrow.knowledge.index import CACHE_DIR, Embed, LoreIndex, build_index
from harrow.paths import CASES_DIR

TOP = 3


@dataclass(frozen=True)
class Searched:
    question: LoreQuestion
    found: tuple[str, ...]
    """The top sections as `file.md: Heading`, best first."""
    best: float
    leaked: bool
    """A section came back that the NPC may not read."""

    @property
    def rank(self) -> int | None:
        """1 for an expected section found first; None if none is in the top."""
        return next(
            (
                rank
                for rank, section in enumerate(self.found, 1)
                if section in self.question.expected
            ),
            None,
        )


async def search_all(
    questions: Sequence[LoreQuestion], embed: Embed, model: str, cache_dir: Path | None = CACHE_DIR
) -> list[Searched]:
    indexes: dict[str, LoreIndex] = {}
    results: list[Searched] = []
    for question in questions:
        if question.case not in indexes:
            case = load_case(CASES_DIR / question.case)
            indexes[question.case] = await build_index(case, embed, model, cache_dir)
        hits = await indexes[question.case].search(question.text, question.npc, TOP)
        results.append(
            Searched(
                question=question,
                found=tuple(f"{hit.chunk.file}: {hit.chunk.section}" for hit in hits),
                best=hits[0].score if hits else 0.0,
                leaked=any(hit.chunk.visibility not in visible_to(question.npc) for hit in hits),
            )
        )
    return results


def with_answers(results: Sequence[Searched]) -> list[Searched]:
    return [result for result in results if result.question.expected]


def recall(results: Sequence[Searched]) -> float:
    """Share of the questions with an answer that find one in the top 3."""
    answered = with_answers(results)
    return sum(result.rank is not None for result in answered) / len(answered)


def mean_reciprocal_rank(results: Sequence[Searched]) -> float:
    answered = with_answers(results)
    return sum(1 / result.rank for result in answered if result.rank) / len(answered)


def best_threshold(results: Sequence[Searched]) -> float:
    """The score that best separates answerable questions (at or above it) from unanswerable
    ones (below it), each group weighted equally; halfway between two neighbouring scores."""
    answerable = [result.best for result in results if result.question.kind == "answerable"]
    unanswerable = [result.best for result in results if result.question.kind == "unanswerable"]
    scores = sorted({*answerable, *unanswerable})
    candidates = [(low + high) / 2 for low, high in pairwise(scores)]

    def balanced_accuracy(threshold: float) -> float:
        kept = sum(score >= threshold for score in answerable) / len(answerable)
        refused = sum(score < threshold for score in unanswerable) / len(unanswerable)
        return (kept + refused) / 2

    return max(candidates, key=lambda threshold: (balanced_accuracy(threshold), threshold))


def below(results: Sequence[Searched], threshold: float) -> float:
    """Share of the unanswerable questions whose best hit stays below `threshold`."""
    unanswerable = [result for result in results if result.question.kind == "unanswerable"]
    return sum(result.best < threshold for result in unanswerable) / len(unanswerable)
