import json
import logging
import sqlite3
from collections.abc import Iterator
from pathlib import Path

import pytest
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor

from harrow.telemetry.store import (
    NODE_ATTRIBUTE,
    THREAD_ATTRIBUTE,
    TTFT_ATTRIBUTE,
    Event,
    Session,
    SqliteSpanExporter,
    TelemetryStore,
    open_telemetry,
)

SESSION = Session(
    thread_id="01_greyhallow-1",
    case_id="greyhallow",
    language="en",
    profile="high",
    chat_model="qwen3.5:9b",
    embedding_model="qwen3-embedding:0.6b",
)


@pytest.fixture
def store() -> Iterator[TelemetryStore]:
    store = open_telemetry(":memory:")
    yield store
    store.close()


def rows(store: TelemetryStore, sql: str) -> list[tuple[object, ...]]:
    return store.connection.execute(sql).fetchall()


def record_a_model_call(store: TelemetryStore) -> None:
    """A node span with a model call inside, as the graph and Pydantic AI will write them."""
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(SqliteSpanExporter(store)))
    tracer = provider.get_tracer("test")
    with tracer.start_as_current_span(
        "generate_reply", attributes={THREAD_ATTRIBUTE: SESSION.thread_id}
    ):
        attributes = {
            THREAD_ATTRIBUTE: SESSION.thread_id,
            NODE_ATTRIBUTE: "generate_reply",
            "gen_ai.operation.name": "chat",
            "gen_ai.request.model": "qwen3.5:9b",
            "gen_ai.usage.input_tokens": 1800,
            "gen_ai.usage.output_tokens": 60,
            TTFT_ATTRIBUTE: 420.0,
        }
        with tracer.start_as_current_span("chat qwen3.5:9b", attributes=attributes):
            pass
    provider.shutdown()


def test_spans_keep_their_parent_and_playthrough(store: TelemetryStore) -> None:
    record_a_model_call(store)
    found = rows(store, "SELECT name, span_id, parent_id, thread_id, trace_id FROM spans")
    by_name = {name: (span, parent, thread, trace) for name, span, parent, thread, trace in found}
    node, call = by_name["generate_reply"], by_name["chat qwen3.5:9b"]
    assert node[1] is None
    assert call[1] == node[0]
    assert call[3] == node[3]
    assert {node[2], call[2]} == {SESSION.thread_id}


def test_llm_calls_lists_each_model_call_with_its_node_tokens_and_times(
    store: TelemetryStore,
) -> None:
    record_a_model_call(store)
    [call] = rows(
        store,
        "SELECT node, operation, model, tokens_in, tokens_out, ttft_ms, total_ms, thread_id "
        "FROM llm_calls",
    )
    assert call[:6] == ("generate_reply", "chat", "qwen3.5:9b", 1800, 60, 420.0)
    assert isinstance(call[6], float)
    assert call[6] >= 0
    assert call[7] == SESSION.thread_id


def test_events_are_written_with_their_session_turn_and_data(store: TelemetryStore) -> None:
    session_id = store.start_session(SESSION)
    assert session_id is not None
    events = [
        Event(kind="scene_enter", data={"scene": "study"}),
        Event(kind="intent", data={"intent": "press", "source": "fast", "confidence": 0.98}),
    ]
    store.add_events(session_id, SESSION.thread_id, 3, events)
    found = rows(store, "SELECT session_id, thread_id, turn, kind, data FROM events ORDER BY id")
    assert [(row[0], row[1], row[2], row[3]) for row in found] == [
        (session_id, SESSION.thread_id, 3, "scene_enter"),
        (session_id, SESSION.thread_id, 3, "intent"),
    ]
    assert [json.loads(str(row[4])) for row in found] == [event.data for event in events]
    [session] = rows(store, "SELECT thread_id, case_id, chat_model, loaded_from FROM sessions")
    assert session == (SESSION.thread_id, "greyhallow", "qwen3.5:9b", None)


def test_erase_deletes_everything(store: TelemetryStore) -> None:
    record_a_model_call(store)
    session_id = store.start_session(SESSION)
    assert session_id is not None
    store.add_events(session_id, SESSION.thread_id, 1, [Event(kind="session_start")])
    store.erase()
    for table in ("sessions", "events", "spans", "llm_calls"):
        assert rows(store, f"SELECT COUNT(*) FROM {table}") == [(0,)]  # noqa: S608  # fixed names


def test_a_failing_write_warns_once_and_never_raises(
    store: TelemetryStore, caplog: pytest.LogCaptureFixture
) -> None:
    store.connection.close()
    with caplog.at_level(logging.WARNING):
        assert store.start_session(SESSION) is None
        store.add_events(1, SESSION.thread_id, 1, [Event(kind="session_start")])
        record_a_model_call(store)
    assert [record.message for record in caplog.records].count(
        "Telemetry is not recorded: Cannot operate on a closed database."
    ) == 1


def test_the_file_is_created_and_reopened_with_its_data(tmp_path: Path) -> None:
    path = tmp_path / "data" / "telemetry.sqlite"
    store = open_telemetry(path)
    store.start_session(SESSION)
    store.close()
    store = open_telemetry(path)
    assert rows(store, "SELECT COUNT(*) FROM sessions") == [(1,)]
    store.close()


def test_a_file_that_is_not_a_database_does_not_open(tmp_path: Path) -> None:
    path = tmp_path / "telemetry.sqlite"
    path.write_text("not a database", encoding="utf-8")
    with pytest.raises(sqlite3.DatabaseError):
        open_telemetry(path)
