"""Where games are saved: LangGraph's checkpoints and the save slots, in one SQLite file in the
player's data folder.

Each playthrough is a thread, and its checkpoint after each turn is the autosave. A manual slot
(three per case) points at a thread and one of its checkpoints. Loading a slot continues in a new
thread, so playing on never changes what the slot holds.

The ledger keeps what the game master's console (`hs gm`, development only) has written, so a
call repeated against the same checkpoint gets the first result and changes nothing.
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import aiosqlite
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from platformdirs import user_data_path

from harrow import __version__
from harrow.engine.values import Id

SAVES_FILE = user_data_path("HarrowAndSons", appauthor=False) / "saves.sqlite"
SLOTS = 3

TABLES = """
CREATE TABLE IF NOT EXISTS playthroughs (
    number INTEGER PRIMARY KEY AUTOINCREMENT,
    thread_id TEXT NOT NULL UNIQUE,
    case_id TEXT NOT NULL,
    version TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS slots (
    case_id TEXT NOT NULL,
    slot INTEGER NOT NULL,
    thread_id TEXT NOT NULL,
    checkpoint_id TEXT NOT NULL,
    version TEXT NOT NULL,
    saved_at TEXT NOT NULL,
    PRIMARY KEY (case_id, slot)
);
CREATE TABLE IF NOT EXISTS ledger (
    key TEXT PRIMARY KEY,
    thread_id TEXT NOT NULL,
    tool TEXT NOT NULL,
    result TEXT NOT NULL,
    created_at TEXT NOT NULL
);
"""


@dataclass(frozen=True)
class Slot:
    slot: int
    thread_id: str
    checkpoint_id: str
    version: str
    """The game version that saved it."""
    saved_at: datetime


class Saves:
    """The checkpointer for the turn graph and the tables that find a game in it."""

    def __init__(self, connection: aiosqlite.Connection) -> None:
        self.connection = connection
        self.checkpointer = AsyncSqliteSaver(connection)

    async def setup(self) -> None:
        await self.checkpointer.setup()
        await self.connection.executescript(TABLES)
        await self.connection.commit()

    async def new_thread(self, case_id: Id) -> str:
        """A new playthrough of the case; its thread id."""
        async with self.connection.execute(
            "SELECT COALESCE(MAX(number), 0) + 1 FROM playthroughs"
        ) as cursor:
            row = await cursor.fetchone()
        thread_id = f"{case_id}-{row[0] if row else 1}"
        await self.connection.execute(
            "INSERT INTO playthroughs (thread_id, case_id, version) VALUES (?, ?, ?)",
            (thread_id, case_id, __version__),
        )
        await self.connection.commit()
        return thread_id

    async def latest_thread(self, case_id: Id) -> str | None:
        """The playthrough of the case started last: loading a slot starts one, so it is also
        the one played last."""
        async with self.connection.execute(
            "SELECT thread_id FROM playthroughs WHERE case_id = ? ORDER BY number DESC LIMIT 1",
            (case_id,),
        ) as cursor:
            row = await cursor.fetchone()
        return str(row[0]) if row else None

    async def playthroughs(self) -> list[tuple[str, Id]]:
        """Every playthrough, as its thread id and case id, in the order they were started."""
        async with self.connection.execute(
            "SELECT thread_id, case_id FROM playthroughs ORDER BY number"
        ) as cursor:
            rows = await cursor.fetchall()
        return [(str(thread_id), str(case_id)) for thread_id, case_id in rows]

    async def put_slot(self, case_id: Id, slot: int, thread_id: str, checkpoint_id: str) -> None:
        if not 1 <= slot <= SLOTS:
            raise ValueError(f"a slot is a number from 1 to {SLOTS}")
        await self.connection.execute(
            "INSERT OR REPLACE INTO slots VALUES (?, ?, ?, ?, ?, ?)",
            (case_id, slot, thread_id, checkpoint_id, __version__, datetime.now(UTC).isoformat()),
        )
        await self.connection.commit()

    async def slots(self, case_id: Id) -> list[Slot]:
        """The filled slots of the case, by number."""
        async with self.connection.execute(
            "SELECT slot, thread_id, checkpoint_id, version, saved_at FROM slots "
            "WHERE case_id = ? ORDER BY slot",
            (case_id,),
        ) as cursor:
            rows = await cursor.fetchall()
        return [
            Slot(int(slot), str(thread), str(checkpoint), str(version), datetime.fromisoformat(at))
            for slot, thread, checkpoint, version, at in rows
        ]

    async def slot(self, case_id: Id, slot: int) -> Slot | None:
        return next((each for each in await self.slots(case_id) if each.slot == slot), None)

    async def ledger_result(self, key: str) -> str | None:
        """The result written under `key`, if a call with that key has been done."""
        async with self.connection.execute(
            "SELECT result FROM ledger WHERE key = ?", (key,)
        ) as cursor:
            row = await cursor.fetchone()
        return str(row[0]) if row else None

    async def put_ledger(self, key: str, thread_id: str, tool: str, result: str) -> str:
        """Write the result of a call under `key` unless one is there; the result kept."""
        await self.connection.execute(
            "INSERT OR IGNORE INTO ledger VALUES (?, ?, ?, ?, ?)",
            (key, thread_id, tool, result, datetime.now(UTC).isoformat()),
        )
        await self.connection.commit()
        return await self.ledger_result(key) or result


@asynccontextmanager
async def open_saves(path: Path | str = SAVES_FILE) -> AsyncIterator[Saves]:
    """The saves in `path`, created if missing; ":memory:" keeps them in memory, for tests."""
    if isinstance(path, Path):
        path.parent.mkdir(parents=True, exist_ok=True)
    async with aiosqlite.connect(path) as connection:
        saves = Saves(connection)
        await saves.setup()
        yield saves
