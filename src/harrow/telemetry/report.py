"""What `hs telemetry` reads from the telemetry file: a summary of the latency, the model calls and
what the AI did, and the export of everything in it to JSON lines.

The time to the NPC's line on screen is the turn span of a turn whose trace holds the reply node:
the reply is checked whole before it is shown, so the line appears when the turn ends. Every query
takes `:thread`, one playthrough, or None for all of them.
"""

import json
import sqlite3
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path

from pydantic import JsonValue

SESSIONS = """
SELECT thread_id, profile, chat_model, embedding_model FROM sessions
WHERE (:thread IS NULL OR thread_id = :thread) ORDER BY id
"""
TURNS = """
SELECT trace_id, (end_ns - start_ns) / 1e6 FROM spans
WHERE name = 'turn' AND parent_id IS NULL AND (:thread IS NULL OR thread_id = :thread)
ORDER BY start_ns
"""
REPLIED = """
SELECT DISTINCT trace_id FROM spans
WHERE name = 'generate_reply' AND (:thread IS NULL OR thread_id = :thread)
"""
NODES = """
SELECT name, (end_ns - start_ns) / 1e6 FROM spans
WHERE name = json_extract(attributes, '$."harrow.node"')
AND (:thread IS NULL OR thread_id = :thread)
ORDER BY start_ns
"""
REQUESTS = """
SELECT operation, coalesce(model, '?'), coalesce(tokens_in, 0), coalesce(tokens_out, 0), total_ms,
status = 'ERROR'
FROM llm_calls WHERE (:thread IS NULL OR thread_id = :thread) ORDER BY operation, model
"""
INTENTS = """
SELECT json_extract(data, '$.intent'), json_extract(data, '$.source') FROM events
WHERE kind = 'intent' AND (:thread IS NULL OR thread_id = :thread)
"""
ROUTES = """
SELECT json_extract(data, '$.route') FROM events
WHERE kind = 'dialogue_turn' AND json_extract(data, '$.route') IS NOT NULL
AND (:thread IS NULL OR thread_id = :thread)
"""
GUARDS = """
SELECT json_extract(data, '$.guard') FROM events
WHERE kind = 'guard_trigger' AND (:thread IS NULL OR thread_id = :thread)
"""
CHECKS = """
SELECT
    coalesce(sum(json_extract(data, '$.retries')) FILTER (WHERE kind = 'validator_retry'), 0),
    count(*) FILTER (WHERE kind = 'dialogue_turn' AND json_extract(data, '$.fixed_line'))
FROM events WHERE (:thread IS NULL OR thread_id = :thread)
"""
EXPORTS = {
    "sessions": ("SELECT * FROM sessions ORDER BY id", None),
    "events": ("SELECT * FROM events ORDER BY id", "data"),
    "spans": ("SELECT * FROM spans ORDER BY start_ns", "attributes"),
}
"""Each exported table: its query, and its column of JSON text, written out as JSON itself."""


@dataclass(frozen=True)
class Latency:
    """Milliseconds."""

    runs: int
    p50: float
    p95: float


@dataclass(frozen=True)
class ModelUse:
    """The requests of one kind to one model."""

    operation: str
    model: str
    latency: Latency
    tokens_in: int
    tokens_out: int
    errors: int
    tokens_per_second: float | None
    """The median over the requests of output tokens per second, the reading of the prompt
    included; None for embeddings, which give no output tokens."""


@dataclass(frozen=True)
class Summary:
    sessions: int
    playthroughs: int
    models: list[str]
    turns: Latency | None
    to_line: Latency | None
    nodes: dict[str, Latency]
    """In the order the graph first ran them."""
    requests: list[ModelUse]
    intents: Counter[str]
    sources: Counter[str]
    """What read each free line: the fast path, the chat model or the fallback."""
    routes: Counter[str]
    guards: Counter[str]
    retries: int
    fixed_lines: int


def open_for_reading(path: Path) -> sqlite3.Connection:
    """The telemetry in `path`, read-only, so a game recording into it now goes on undisturbed.
    `FileNotFoundError` if there is none; `sqlite3.Error` if it is no telemetry file."""
    if not path.is_file():
        raise FileNotFoundError(path)
    connection = sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True)
    try:
        connection.execute("SELECT 1 FROM sessions, events, spans LIMIT 1")
    except sqlite3.Error:
        connection.close()
        raise
    return connection


def summarize(connection: sqlite3.Connection, thread: str | None = None) -> Summary:
    """Everything recorded, or only the playthrough `thread`."""
    only = {"thread": thread}
    sessions: list[tuple[str, str | None, str | None, str | None]]
    sessions = connection.execute(SESSIONS, only).fetchall()
    turns: list[tuple[str, float]] = connection.execute(TURNS, only).fetchall()
    replied = {trace for (trace,) in connection.execute(REPLIED, only)}
    intents: list[tuple[str, str]] = connection.execute(INTENTS, only).fetchall()
    retries, fixed_lines = connection.execute(CHECKS, only).fetchone()
    return Summary(
        sessions=len(sessions),
        playthroughs=len({row[0] for row in sessions}),
        models=model_names(sessions),
        turns=latency([ms for _, ms in turns]),
        to_line=latency([ms for trace, ms in turns if trace in replied]),
        nodes={name: measured(ms) for name, ms in grouped(connection.execute(NODES, only))},
        requests=model_uses(connection.execute(REQUESTS, only)),
        intents=Counter(intent for intent, _ in intents),
        sources=Counter(source for _, source in intents),
        routes=Counter(route for (route,) in connection.execute(ROUTES, only)),
        guards=Counter(guard for (guard,) in connection.execute(GUARDS, only)),
        retries=retries,
        fixed_lines=fixed_lines,
    )


def model_names(sessions: Iterable[tuple[str, str | None, str | None, str | None]]) -> list[str]:
    """Each set of models the sessions played with, such as "qwen3.5:9b (high), embeddings
    qwen3-embedding:0.6b"; a session without a model is left out."""
    names: list[str] = []
    for _, profile, chat, embedding in sessions:
        if chat is None:
            continue
        name = chat if profile is None else f"{chat} ({profile})"
        if embedding is not None:
            name += f", embeddings {embedding}"
        if name not in names:
            names.append(name)
    return names


def model_uses(rows: Iterable[tuple[str, str, int, int, float, int]]) -> list[ModelUse]:
    """The requests grouped by kind and model."""
    groups: dict[tuple[str, str], list[tuple[int, int, float, int]]] = {}
    for operation, model, tokens_in, tokens_out, ms, failed in rows:
        groups.setdefault((operation, model), []).append((tokens_in, tokens_out, ms, failed))
    uses: list[ModelUse] = []
    for (operation, model), requests in groups.items():
        speeds = [out / (ms / 1000) for _, out, ms, _ in requests if out > 0 and ms > 0]
        uses.append(
            ModelUse(
                operation=operation,
                model=model,
                latency=measured([ms for _, _, ms, _ in requests]),
                tokens_in=sum(request[0] for request in requests),
                tokens_out=sum(request[1] for request in requests),
                errors=sum(request[3] for request in requests),
                tokens_per_second=percentile(speeds, 0.5) if speeds else None,
            )
        )
    return uses


def grouped(rows: Iterable[tuple[str, float]]) -> Iterable[tuple[str, list[float]]]:
    groups: dict[str, list[float]] = {}
    for name, ms in rows:
        groups.setdefault(name, []).append(ms)
    return groups.items()


def latency(ms: Sequence[float]) -> Latency | None:
    return measured(ms) if ms else None


def measured(ms: Sequence[float]) -> Latency:
    """The percentiles of at least one time."""
    return Latency(runs=len(ms), p50=percentile(ms, 0.5), p95=percentile(ms, 0.95))


def percentile(values: Sequence[float], share: float) -> float:
    """Linear between the two nearest values, like numpy's default."""
    ordered = sorted(values)
    position = (len(ordered) - 1) * share
    below = int(position)
    above = min(below + 1, len(ordered) - 1)
    return ordered[below] + (ordered[above] - ordered[below]) * (position - below)


def summary_lines(summary: Summary) -> list[str]:
    """The summary as `hs telemetry` prints it."""
    played = f"{plural(summary.sessions, 'session')}, {plural(summary.playthroughs, 'playthrough')}"
    lines = [played]
    lines += [f"  models: {name}" for name in summary.models]
    if summary.turns is None:
        return [*lines, "No turns recorded yet."]
    lines += ["", header("Latency"), latency_line("turn", summary.turns)]
    if summary.to_line is not None:
        lines.append(latency_line("to the NPC's line on screen", summary.to_line))
    lines += [latency_line(f"node {name}", timing) for name, timing in summary.nodes.items()]
    if summary.requests:
        lines += ["", header("Model requests") + "  tokens"]
        lines += [request_line(use) for use in summary.requests]
    lines += [
        "",
        f"Intents: {counts(summary.intents)}",
        f"  read by: {counts(summary.sources)}{fast_share(summary.sources)}",
        f"Lore routes: {counts(summary.routes)}",
        f"Guard triggers: {counts(summary.guards)}",
        f"Reply checks: {summary.retries} retries, {summary.fixed_lines} fixed lines",
    ]
    return lines


def plural(count: int, noun: str) -> str:
    return f"{count} {noun}" if count == 1 else f"{count} {noun}s"


def header(title: str) -> str:
    return f"{title:<34}{'runs':>6}{'p50':>10}{'p95':>10}"


def latency_line(name: str, timing: Latency) -> str:
    p50, p95 = duration(timing.p50), duration(timing.p95)
    return f"  {name:<32}{timing.runs:>6}{p50:>10}{p95:>10}"


def request_line(use: ModelUse) -> str:
    line = latency_line(f"{use.operation} {use.model}", use.latency)
    line += f"  {use.tokens_in} in, {use.tokens_out} out"
    if use.tokens_per_second is not None:
        line += f", {use.tokens_per_second:.1f} out/s"
    if use.errors:
        line += f", {use.errors} failed"
    return line


def counts(counter: Counter[str]) -> str:
    return ", ".join(f"{name} {count}" for name, count in counter.most_common()) or "none"


def fast_share(sources: Counter[str]) -> str:
    total = sum(sources.values())
    return f"; fast path {sources['fast'] / total:.0%}" if total else ""


def duration(ms: float) -> str:
    return f"{ms:.0f} ms" if ms < 1000 else f"{ms / 1000:.1f} s"


def export_jsonl(connection: sqlite3.Connection, folder: Path) -> dict[str, int]:
    """Write `sessions.jsonl`, `events.jsonl` and `spans.jsonl` into `folder`, one line per row,
    the JSON columns as objects; the number of lines in each file."""
    folder.mkdir(parents=True, exist_ok=True)
    written: dict[str, int] = {}
    for table, (query, json_column) in EXPORTS.items():
        cursor = connection.execute(query)
        columns = [column[0] for column in cursor.description]
        written[table] = 0
        with (folder / f"{table}.jsonl").open("w", encoding="utf-8", newline="\n") as file:
            for row in cursor:
                record: dict[str, JsonValue] = dict(zip(columns, row, strict=True))
                if json_column is not None:
                    record[json_column] = json.loads(str(record[json_column]))
                file.write(json.dumps(record, ensure_ascii=False) + "\n")
                written[table] += 1
    return written
