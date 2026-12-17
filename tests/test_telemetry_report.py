import io
import itertools
import json
import sqlite3
import sys
from pathlib import Path

import pytest
from pydantic import JsonValue

from harrow.cli import main
from harrow.telemetry.report import Latency, open_for_reading, summarize, summary_lines
from harrow.telemetry.store import (
    NODE_ATTRIBUTE,
    THREAD_ATTRIBUTE,
    TURN_ATTRIBUTE,
    Event,
    Session,
    TelemetryStore,
    open_telemetry,
)

MANOR = Path(__file__).parent / "cases" / "manor"
THREAD = "greyhallow-1"
SPAN_IDS = itertools.count(1)


@pytest.fixture
def store() -> TelemetryStore:
    return open_telemetry(":memory:")


def add_span(
    store: TelemetryStore,
    trace: str,
    name: str,
    ms: float,
    *,
    thread: str = THREAD,
    **attributes: JsonValue,
) -> None:
    """A span of `ms` milliseconds; the first span of a trace is its root, started first."""
    number = next(SPAN_IDS)
    root = store.connection.execute(
        "SELECT span_id FROM spans WHERE trace_id = ? AND parent_id IS NULL", (trace,)
    ).fetchone()
    start = number * 10**12
    row = (
        f"{number:016x}",
        trace,
        None if root is None else root[0],
        thread,
        name,
        start,
        start + int(ms * 1e6),
        "UNSET",
        json.dumps({THREAD_ATTRIBUTE: thread, **attributes}),
    )
    with store.connection:
        store.connection.execute("INSERT INTO spans VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", row)


def add_turn(
    store: TelemetryStore, trace: str, number: int, ms: float, thread: str = THREAD
) -> None:
    add_span(store, trace, "turn", ms, thread=thread, **{TURN_ATTRIBUTE: number})


def add_node(store: TelemetryStore, trace: str, node: str, ms: float) -> None:
    add_span(store, trace, node, ms, **{NODE_ATTRIBUTE: node})


def add_request(
    store: TelemetryStore, trace: str, operation: str, ms: float, tokens: tuple[int, int | None]
) -> None:
    model = "chat-9b" if operation == "chat" else "embedder"
    usage = {"gen_ai.usage.input_tokens": tokens[0]}
    if tokens[1] is not None:
        usage["gen_ai.usage.output_tokens"] = tokens[1]
    attributes = {"gen_ai.operation.name": operation, "gen_ai.request.model": model, **usage}
    add_span(store, trace, f"{operation} {model}", ms, **attributes)


def add_events(store: TelemetryStore, turn: int, *events: Event, thread: str = THREAD) -> None:
    session = Session(
        thread_id=thread, case_id="greyhallow", language="en", profile="high", chat_model="chat-9b"
    )
    session_id = store.start_session(session)
    assert session_id is not None
    store.add_events(session_id, thread, turn, list(events))


def dialogue(route: str | None, *, fixed_line: bool = False) -> Event:
    return Event(kind="dialogue_turn", data={"route": route, "fixed_line": fixed_line})


def intent(name: str, source: str) -> Event:
    return Event(kind="intent", data={"intent": name, "source": source})


def recorded_game(store: TelemetryStore) -> None:
    """A move, a topic line answered with the lore, and a free line read by the model."""
    add_turn(store, "move", 1, 100)
    add_node(store, "move", "dispatch", 1)
    add_turn(store, "topic", 2, 2000)
    add_node(store, "topic", "dispatch", 3)
    add_node(store, "topic", "retrieve", 200)
    add_request(store, "topic", "embeddings", 190, (10, None))
    add_node(store, "topic", "generate_reply", 1500)
    add_request(store, "topic", "chat", 1400, (800, 70))
    add_turn(store, "free", 3, 4000)
    add_node(store, "free", "understand", 900)
    add_request(store, "free", "chat", 850, (300, 17))
    add_node(store, "free", "generate_reply", 3000)
    add_request(store, "free", "chat", 2950, (900, 59))
    add_events(store, 2, dialogue("retrieve"))
    add_events(store, 3, intent("ask", "llm"), dialogue("direct", fixed_line=True))
    add_events(
        store,
        4,
        intent("injection", "fast"),
        Event(kind="guard_trigger", data={"guard": "injection", "npc": "agnes"}),
        dialogue(None),
        Event(kind="validator_retry", data={"npc": "agnes", "retries": 2, "fixed_line": False}),
    )


def test_the_summary_measures_the_turns_the_nodes_and_the_model_requests(
    store: TelemetryStore,
) -> None:
    recorded_game(store)

    summary = summarize(store.connection)

    assert summary.turns == Latency(runs=3, p50=2000, p95=3800)
    assert summary.to_line == Latency(runs=2, p50=3000, p95=3900)
    assert list(summary.nodes) == ["dispatch", "retrieve", "generate_reply", "understand"]
    assert summary.nodes["generate_reply"] == Latency(runs=2, p50=2250, p95=2925)
    chat, embeddings = summary.requests
    assert (chat.model, chat.latency.runs, chat.tokens_in, chat.tokens_out) == (
        "chat-9b",
        3,
        2000,
        146,
    )
    assert chat.tokens_per_second == pytest.approx(20)  # 50, 20 and 20 tokens a second
    assert (embeddings.operation, embeddings.tokens_in) == ("embeddings", 10)
    assert embeddings.tokens_per_second is None


def test_the_summary_counts_what_the_ai_did(store: TelemetryStore) -> None:
    recorded_game(store)

    summary = summarize(store.connection)

    assert summary.intents == {"ask": 1, "injection": 1}
    assert summary.sources == {"llm": 1, "fast": 1}
    assert summary.routes == {"retrieve": 1, "direct": 1}
    assert summary.guards == {"injection": 1}
    assert (summary.retries, summary.fixed_lines) == (2, 1)
    lines = summary_lines(summary)
    assert "  to the NPC's line on screen          2     3.0 s     3.9 s" in lines
    assert "  read by: llm 1, fast 1; fast path 50%" in lines
    assert "Reply checks: 2 retries, 1 fixed lines" in lines


def test_the_summary_of_one_playthrough_leaves_the_others_out(store: TelemetryStore) -> None:
    recorded_game(store)
    add_turn(store, "other", 1, 50_000, thread="greyhallow-2")
    add_events(store, 1, intent("accuse", "llm"), thread="greyhallow-2")

    one = summarize(store.connection, THREAD)
    every = summarize(store.connection)

    assert one.turns is not None
    assert (one.playthroughs, one.turns.runs, one.intents["accuse"]) == (1, 3, 0)
    assert every.turns is not None
    assert (every.turns.runs, every.intents["accuse"]) == (4, 1)


def test_an_empty_file_has_nothing_to_summarize(store: TelemetryStore) -> None:
    summary = summarize(store.connection)

    assert summary_lines(summary) == ["0 sessions, 0 playthroughs", "No turns recorded yet."]


def test_the_file_is_read_while_a_game_still_records_into_it(tmp_path: Path) -> None:
    path = tmp_path / "telemetry.sqlite"
    recording = open_telemetry(path)
    add_turn(recording, "move", 1, 100)

    with open_for_reading(path) as reading:
        assert summarize(reading).turns == Latency(runs=1, p50=100, p95=100)
        add_turn(recording, "move again", 2, 300)
    reading.close()
    recording.close()


def play_text(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, telemetry: Path) -> None:
    monkeypatch.setattr(sys, "stdin", io.StringIO("move: pantry\nmove: library\n"))
    saves = str(tmp_path / "saves.sqlite")
    command = ["play-text", str(MANOR), "--seed", "0", "--saves", saves]
    assert main([*command, "--telemetry", str(telemetry)]) == 0


def test_hs_telemetry_prints_the_summary_of_the_games_played(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "telemetry.sqlite"
    play_text(monkeypatch, tmp_path, path)
    capsys.readouterr()

    assert main(["telemetry", "--file", str(path)]) == 0

    printed = capsys.readouterr().out.splitlines()
    assert printed[0] == "1 session, 1 playthrough"
    turns = next(line for line in printed if line.startswith("  turn "))
    assert turns.split()[:2] == ["turn", "2"]
    assert "Intents: none" in printed


def test_hs_telemetry_export_writes_a_json_line_for_each_row(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    path = tmp_path / "telemetry.sqlite"
    play_text(monkeypatch, tmp_path, path)
    folder = tmp_path / "export"

    assert main(["telemetry", "export", str(folder), "--file", str(path)]) == 0

    with sqlite3.connect(path) as connection:
        for table in ("sessions", "events", "spans"):
            lines = (folder / f"{table}.jsonl").read_text(encoding="utf-8").splitlines()
            records = [json.loads(line) for line in lines]
            (rows,) = connection.execute(f"SELECT count(*) FROM {table}").fetchone()  # noqa: S608 -- a table name of the test
            assert len(records) == rows > 0
    connection.close()
    spans = [json.loads(line) for line in (folder / "spans.jsonl").read_text("utf-8").splitlines()]
    assert {span["attributes"][TURN_ATTRIBUTE] for span in spans if span["name"] == "turn"} == {
        1,
        2,
    }


def test_hs_telemetry_without_a_telemetry_file_says_so(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    missing = tmp_path / "telemetry.sqlite"
    not_sqlite = tmp_path / "notes.txt"
    not_sqlite.write_text("not a database", encoding="utf-8")

    assert main(["telemetry", "--file", str(missing)]) == 1
    assert main(["telemetry", "--file", str(not_sqlite)]) == 1

    errors = capsys.readouterr().err
    assert "No telemetry in" in errors
    assert "is not a telemetry file" in errors
    assert not missing.exists()
