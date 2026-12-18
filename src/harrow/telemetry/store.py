"""The telemetry file: sessions, events and spans in one SQLite file in the player's data folder.

Spans arrive from OpenTelemetry's background thread and events from the game's loop, so the one
connection is shared behind a lock. Telemetry never stops the game: a failed write is logged once
and dropped. `llm_calls` is a view over the spans of model requests, not a second record of
them; the span of a whole agent run (`invoke_agent`, retries included) is not in it, so no token
is counted twice.
"""

import json
import logging
import sqlite3
import threading
from collections.abc import Callable, Iterable, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from opentelemetry.sdk.trace import ReadableSpan
from opentelemetry.sdk.trace.export import SpanExporter, SpanExportResult
from opentelemetry.trace import SpanContext
from platformdirs import user_data_path
from pydantic import BaseModel, ConfigDict, JsonValue

from harrow import __version__
from harrow.engine.values import Id

TELEMETRY_FILE = user_data_path("HarrowAndSons", appauthor=False) / "telemetry.sqlite"

THREAD_ATTRIBUTE = "harrow.thread_id"
"""The playthrough a span belongs to, on every span of a turn."""
NODE_ATTRIBUTE = "harrow.node"
"""The graph node a span ran in, on every span started inside a node."""
TURN_ATTRIBUTE = "harrow.turn"
"""The turn number, on the span of each run of the graph."""

TABLES = """
CREATE TABLE IF NOT EXISTS sessions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    thread_id TEXT NOT NULL,
    case_id TEXT NOT NULL,
    version TEXT NOT NULL,
    language TEXT NOT NULL,
    profile TEXT,
    chat_model TEXT,
    embedding_model TEXT,
    loaded_from TEXT,
    started_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id INTEGER NOT NULL REFERENCES sessions (id),
    thread_id TEXT NOT NULL,
    turn INTEGER NOT NULL,
    kind TEXT NOT NULL,
    at TEXT NOT NULL,
    data TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS events_by_thread ON events (thread_id, turn);
CREATE TABLE IF NOT EXISTS spans (
    span_id TEXT PRIMARY KEY,
    trace_id TEXT NOT NULL,
    parent_id TEXT,
    thread_id TEXT,
    name TEXT NOT NULL,
    start_ns INTEGER NOT NULL,
    end_ns INTEGER NOT NULL,
    status TEXT NOT NULL,
    attributes TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS spans_by_trace ON spans (trace_id);
CREATE INDEX IF NOT EXISTS spans_by_thread ON spans (thread_id);
CREATE VIEW IF NOT EXISTS llm_calls AS
SELECT
    span_id,
    trace_id,
    thread_id,
    json_extract(attributes, '$."harrow.node"') AS node,
    json_extract(attributes, '$."gen_ai.operation.name"') AS operation,
    json_extract(attributes, '$."gen_ai.request.model"') AS model,
    json_extract(attributes, '$."gen_ai.usage.input_tokens"') AS tokens_in,
    json_extract(attributes, '$."gen_ai.usage.output_tokens"') AS tokens_out,
    (end_ns - start_ns) / 1e6 AS total_ms,
    status
FROM spans
WHERE json_extract(attributes, '$."gen_ai.operation.name"') IN ('chat', 'embeddings');
"""

type EventKind = Literal[
    "session_start",
    "scene_enter",
    "examine",
    "evidence_found",
    "evidence_returned",
    "lie_broken",
    "dialogue_turn",
    "intent",
    "guard_trigger",
    "validator_retry",
    "deal_decision",
    "accusation",
    "ending",
    "refused",
    "gm_tool",
]

log = logging.getLogger(__name__)


class Event(BaseModel):
    """Something that happened in a turn, for the Case Report and the AI telemetry."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    kind: EventKind
    data: dict[str, JsonValue] = {}


class Session(BaseModel):
    """One run of the game on one playthrough: a thread can be continued in many sessions."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    thread_id: str
    case_id: Id
    language: str
    profile: str | None = None
    chat_model: str | None = None
    embedding_model: str | None = None
    loaded_from: str | None = None
    """The thread of the save this playthrough was loaded from."""


class TelemetryStore:
    """Writes the telemetry; every write that fails is dropped after one warning."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        self.connection = connection
        self.lock = threading.Lock()
        self.failed = False

    def start_session(self, session: Session) -> int | None:
        """The id of the new session, or None if it was not written."""
        row = (
            session.thread_id,
            session.case_id,
            __version__,
            session.language,
            session.profile,
            session.chat_model,
            session.embedding_model,
            session.loaded_from,
            now(),
        )
        sql = (
            "INSERT INTO sessions (thread_id, case_id, version, language, profile, chat_model, "
            "embedding_model, loaded_from, started_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)"
        )
        return self.write(lambda connection: connection.execute(sql, row).lastrowid)

    def add_events(
        self, session_id: int, thread_id: str, turn: int, events: Sequence[Event]
    ) -> None:
        at = now()
        rows = [
            (session_id, thread_id, turn, event.kind, at, json.dumps(event.data))
            for event in events
        ]
        sql = (
            "INSERT INTO events (session_id, thread_id, turn, kind, at, data) "
            "VALUES (?, ?, ?, ?, ?, ?)"
        )
        self.write(lambda connection: connection.executemany(sql, rows))

    def add_spans(self, spans: Iterable[ReadableSpan]) -> bool:
        """Whether the spans were written."""
        rows = [span_row(span, context) for span in spans if (context := span.context)]
        sql = "INSERT OR REPLACE INTO spans VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)"
        return self.write(lambda connection: connection.executemany(sql, rows)) is not None

    def erase(self) -> None:
        """Delete every session, event and span: the player's "delete my game data"."""
        script = "DELETE FROM events; DELETE FROM spans; DELETE FROM sessions;"
        self.write(lambda connection: connection.executescript(script))
        self.write(lambda connection: connection.execute("VACUUM"))

    def write[T](self, run: Callable[[sqlite3.Connection], T]) -> T | None:
        """What `run` returns, committed; None, with one warning per store, if SQLite refuses."""
        with self.lock:
            try:
                with self.connection:
                    return run(self.connection)
            except sqlite3.Error as exc:
                if not self.failed:
                    log.warning("Telemetry is not recorded: %s", exc)
                    self.failed = True
                return None

    def close(self) -> None:
        with self.lock:
            self.connection.close()


class SqliteSpanExporter(SpanExporter):
    """Hands the finished spans to the store; OpenTelemetry calls it from its own thread."""

    def __init__(self, store: TelemetryStore) -> None:
        self.store = store

    def export(self, spans: Sequence[ReadableSpan]) -> SpanExportResult:
        written = self.store.add_spans(spans)
        return SpanExportResult.SUCCESS if written else SpanExportResult.FAILURE

    def shutdown(self) -> None:
        """The store is closed by whoever opened it."""


def span_row(span: ReadableSpan, context: SpanContext) -> tuple[object, ...]:
    attributes = dict(span.attributes or {})
    thread_id = attributes.get(THREAD_ATTRIBUTE)
    return (
        f"{context.span_id:016x}",
        f"{context.trace_id:032x}",
        f"{span.parent.span_id:016x}" if span.parent is not None else None,
        str(thread_id) if thread_id is not None else None,
        span.name,
        span.start_time or 0,
        span.end_time or span.start_time or 0,
        span.status.status_code.name,
        json.dumps(attributes),
    )


def now() -> str:
    return datetime.now(UTC).isoformat()


def open_telemetry(path: Path | str = TELEMETRY_FILE) -> TelemetryStore:
    """The telemetry in `path`, created if missing; ":memory:" keeps it in memory, for tests.
    `sqlite3.Error` or `OSError` if the file cannot be opened."""
    if isinstance(path, Path):
        path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path, check_same_thread=False)
    try:
        if isinstance(path, Path):
            connection.execute("PRAGMA journal_mode=WAL")
        connection.executescript(TABLES)
        connection.commit()
    except sqlite3.Error:
        connection.close()
        raise
    return TelemetryStore(connection)
