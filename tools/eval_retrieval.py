"""Measure the lore search on `evals/datasets/retrieval.jsonl` with the real embedding model.

    uv run python tools/eval_retrieval.py
    uv run python tools/eval_retrieval.py --base-url http://127.0.0.1:8081/v1 --model <alias>

Prints every miss and leak, recall@3 and MRR (all, English, German), the threshold that best
separates answerable from unanswerable questions, and how the current `THRESHOLD` does.
"""

import argparse
import asyncio
import sys
from collections.abc import Sequence

from harrow.evals import read_lore_questions
from harrow.knowledge.retrieval import THRESHOLD
from harrow.knowledge.scoring import (
    Searched,
    below,
    best_threshold,
    mean_reciprocal_rank,
    recall,
    search_all,
)
from harrow.llm import OLLAMA_URL, PROFILES, LLMClient, LLMConfig


def report(results: Sequence[Searched]) -> list[str]:
    lines: list[str] = []
    for result in results:
        question = result.question
        missed = question.expected and result.rank is None
        if missed or result.leaked or question.kind == "unanswerable":
            what = "LEAK" if result.leaked else "miss" if missed else "none"
            lines.append(
                f"{what} {question.id} {question.npc} [{question.lang}] {question.text!r} "
                f"best {result.best:.2f}: {' | '.join(result.found)}"
            )
    for name, group in [
        ("all", results),
        ("en", [result for result in results if result.question.lang == "en"]),
        ("de", [result for result in results if result.question.lang == "de"]),
    ]:
        lines.append(f"{name}: recall@3 {recall(group):.2f}, MRR {mean_reciprocal_rank(group):.2f}")
    threshold = best_threshold(results)
    answerable = [result for result in results if result.question.kind == "answerable"]
    for name, value in [("best", threshold), ("current", THRESHOLD)]:
        kept = sum(result.best >= value for result in answerable) / len(answerable)
        lines.append(
            f"{name} threshold {value:.3f}: answerable kept {kept:.0%}, "
            f"unanswerable below {below(results, value):.0%}"
        )
    lines.append(f"leaks: {sum(result.leaked for result in results)}")
    return lines


async def main(base_url: str, model: str) -> int:
    client = LLMClient(LLMConfig(base_url=base_url, model=model))
    results = await search_all(read_lore_questions(), client.embed, model)
    for line in report(results):
        print(line)
    return 1 if any(result.leaked for result in results) else 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Measure the lore search with the real model.")
    parser.add_argument("--base-url", default=OLLAMA_URL)
    parser.add_argument("--model", default=PROFILES["high"].ollama_embedding_model)
    args = parser.parse_args()
    sys.exit(asyncio.run(main(args.base_url, args.model)))
