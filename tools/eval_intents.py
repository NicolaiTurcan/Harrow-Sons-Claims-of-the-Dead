"""Measure how free lines are understood, on `evals/datasets/intents.jsonl`, with the real models.

    uv run python tools/eval_intents.py
    uv run python tools/eval_intents.py --no-chat
    uv run python tools/eval_intents.py --chat-model qwen3.5:4b

First the classifier alone on every test line: its time (the embedding request and softmax),
its accuracy and the fast path. Then every line through `LineReader`, as the game reads it:
the intent, the topic for the lines whose intent needs one (an accusation: the suspect), where
the answer came from and the time. Every miss of a topic is printed.
"""

import argparse
import asyncio
import statistics
import sys
import time
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass

import pydantic_ai

from harrow.agents.intent import NEEDS_TOPIC, LineReader, open_line_reader
from harrow.agents.turn import Understood
from harrow.engine.cases.loader import load_case
from harrow.evals import Intent, IntentLabel, read_intents
from harrow.llm import OLLAMA_URL, PROFILES, LLMClient, LLMConfig
from harrow.paths import CASES_DIR

pydantic_ai.BANNER_ENABLED = False  # the tool, like the game, never calls home


@dataclass(frozen=True)
class Classified:
    row: Intent
    intent: IntentLabel
    confidence: float
    seconds: float


@dataclass(frozen=True)
class Read:
    row: Intent
    understood: Understood

    @property
    def played(self) -> str | None:
        """What the line is played about: the suspect of an accusation, else the topic."""
        if self.row.intent == "accuse":
            return self.understood["suspect"]
        return self.understood["topic"]

    @property
    def group(self) -> str:
        if self.row.intent == "accuse":
            return "accusations"
        return "with a topic" if self.row.target else "no topic"


def milliseconds(seconds: Sequence[float]) -> str:
    ordered = sorted(seconds)
    p95 = ordered[min(len(ordered) - 1, round(0.95 * len(ordered)))]
    return f"median {statistics.median(ordered) * 1000:.0f} ms, p95 {p95 * 1000:.0f} ms"


def share(part: int, whole: int) -> str:
    return f"{part}/{whole} = {part / whole:.1%}" if whole else "0/0"


def classifier_report(results: Sequence[Classified], threshold: float) -> list[str]:
    right = [result for result in results if result.intent == result.row.intent]
    sure = [result for result in results if result.confidence >= threshold]
    fast = [result for result in sure if result.intent not in NEEDS_TOPIC]
    return [
        f"classifier time: {milliseconds([result.seconds for result in results])}",
        f"classifier accuracy: {share(len(right), len(results))}",
        f"sure (>= {threshold:.3f}): {share(len(sure), len(results))} of lines, "
        f"right {share(sum(r.intent == r.row.intent for r in sure), len(sure))}",
        f"fast path (sure, no topic needed, no chat call): {share(len(fast), len(results))} "
        f"of lines, right {share(sum(r.intent == r.row.intent for r in fast), len(fast))}",
    ]


def reader_report(results: Sequence[Read]) -> list[str]:
    lines: list[str] = []
    topical = [result for result in results if result.row.intent in NEEDS_TOPIC]
    for result in topical:
        if result.played != result.row.target:
            lines.append(
                f"miss {result.row.id} [{result.row.lang}] {result.row.intent}->"
                f"{result.understood['intent']} want {result.row.target} "
                f"got {result.played}: {result.row.text!r}"
            )
    right = sum(result.understood["intent"] == result.row.intent for result in results)
    lines.append(f"intent as the game reads it: {share(right, len(results))}")
    for group in ("with a topic", "no topic", "accusations"):
        members = [result for result in topical if result.group == group]
        hits = sum(result.played == result.row.target for result in members)
        lines.append(f"topic, {group}: {share(hits, len(members))}")
    sources = Counter(result.understood["source"] for result in results)
    for source in ("fast", "llm", "fallback"):
        timed = [r.understood["seconds"] for r in results if r.understood["source"] == source]
        when = f", {milliseconds(timed)}" if timed else ""
        lines.append(f"{source}: {share(sources[source], len(results))} of lines{when}")
    return lines


async def classify_all(readers: dict[str, LineReader], rows: Sequence[Intent]) -> list[Classified]:
    results: list[Classified] = []
    for row in rows:
        start = time.perf_counter()
        intent, confidence = await readers[row.case].classify(row.text)
        results.append(Classified(row, intent, confidence, time.perf_counter() - start))
    return results


async def read_all(readers: dict[str, LineReader], rows: Sequence[Intent]) -> list[Read]:
    return [Read(row, await readers[row.case](row.text)) for row in rows]


async def main(base_url: str, embedding_model: str, chat_model: str | None) -> int:
    rows = read_intents()
    embedder = LLMClient(LLMConfig(base_url=base_url, model=embedding_model))
    chat = None
    if chat_model is not None:
        chat = LLMClient(LLMConfig(base_url=base_url, model=chat_model)).chat_model()
    readers: dict[str, LineReader] = {}
    for name in sorted({row.case for row in rows}):
        readers[name] = await open_line_reader(load_case(CASES_DIR / name), embedder, chat)
    threshold = next(iter(readers.values())).model.threshold
    print(f"{len(rows)} test lines; embedding {embedding_model}, chat {chat_model or 'none'}")
    for line in classifier_report(await classify_all(readers, rows), threshold):
        print(line)
    if chat is not None:
        await read_all(readers, rows[:1])  # loads the chat model before the clock starts
        for line in reader_report(await read_all(readers, rows)):
            print(line)
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Measure the intent reader with real models.")
    parser.add_argument("--base-url", default=OLLAMA_URL)
    parser.add_argument("--embedding-model", default=PROFILES["high"].ollama_embedding_model)
    parser.add_argument("--chat-model", default=PROFILES["high"].ollama_model)
    parser.add_argument("--no-chat", action="store_true", help="measure the classifier only")
    args = parser.parse_args()
    chat_model = None if args.no_chat else args.chat_model
    sys.exit(asyncio.run(main(args.base_url, args.embedding_model, chat_model)))
