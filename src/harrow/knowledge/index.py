"""Lore vectors in an in-memory Chroma collection, searched with the NPC's visibility filter.

The embedding model turns each chunk into a vector once; the vectors are cached on disk under a
hash of the chunk's text and the model, so a case loads fast after the first time and an edited
section is the only one embedded again.
"""

import hashlib
import json
import logging
import uuid
from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from platformdirs import user_cache_path

from harrow.engine.cases.schema import CANONICAL_LANGUAGE, Case
from harrow.engine.values import Id
from harrow.knowledge.chunks import Chunk, lore_chunks, visible_to

if TYPE_CHECKING:
    from chromadb.api import ClientAPI
    from chromadb.api.types import Where

type Embed = Callable[[Sequence[str]], Awaitable[list[list[float]]]]
"""Vectors for texts, one per text: the embedding model, or a fake in tests."""

CACHE_DIR = user_cache_path("HarrowAndSons", appauthor=False) / "lore"
EMBED_BATCH = 16
QUERY_TASK = (
    "Given a question put to {asked}, a character in a Victorian detective story, retrieve the "
    "background passage that answers it"
)

log = logging.getLogger(__name__)


def query_text(query: str, asked: str) -> str:
    """Qwen3-Embedding wants an instruction in front of a query and none in front of a passage.

    The instruction names the NPC asked, so "When do you go to bed?" finds their own lore.
    """
    return f"Instruct: {QUERY_TASK.format(asked=asked)}\nQuery:{query}"


@dataclass(frozen=True)
class Hit:
    chunk: Chunk
    score: float
    """Cosine similarity to the query: 1 means the same meaning."""


def chroma_client() -> ClientAPI:
    # Imported here: Chroma takes over a second to load, and only the model's voice needs it.
    import chromadb
    from chromadb.config import Settings

    # The game never calls home.
    return chromadb.EphemeralClient(settings=Settings(anonymized_telemetry=False))


class LoreIndex:
    """The chunks of one case and their vectors."""

    def __init__(
        self,
        chunks: Sequence[Chunk],
        vectors: Sequence[Sequence[float]],
        embed: Embed,
        names: Mapping[Id, str],
    ) -> None:
        """`names`: the NPCs' names, for the query instruction."""
        # Every in-memory client of a process shares one store, so each index has its own
        # collection.
        self._collection = chroma_client().create_collection(
            f"lore-{uuid.uuid4().hex}",
            configuration={"hnsw": {"space": "cosine"}},
            embedding_function=None,
        )
        if chunks:
            self._collection.add(
                ids=[chunk.id for chunk in chunks],
                embeddings=[list(vector) for vector in vectors],
                metadatas=[chunk.metadata() for chunk in chunks],
            )
        self._chunks = {chunk.id: chunk for chunk in chunks}
        self._embed = embed
        self._names = names

    def chunk(self, chunk_id: str) -> Chunk:
        return self._chunks[chunk_id]

    async def search(self, query: str, npc_id: Id, limit: int) -> list[Hit]:
        """The best `limit` chunks that `npc_id` may know, best first."""
        [vector] = await self._embed([query_text(query, self._names[npc_id])])
        where: Where = {"visibility": {"$in": [*visible_to(npc_id)]}}
        found = self._collection.query(
            query_embeddings=[vector],
            n_results=limit,
            where=where,
            include=["distances"],
        )
        ids = found["ids"][0]
        distances = (found["distances"] or [[]])[0]
        return [
            Hit(self._chunks[chunk_id], 1.0 - distance)
            for chunk_id, distance in zip(ids, distances, strict=True)
        ]


async def build_index(
    case: Case, embed: Embed, model: str, cache_dir: Path | None = CACHE_DIR
) -> LoreIndex:
    """The case's lore, embedded by `model`; `cache_dir=None` keeps no vectors on disk."""
    chunks = lore_chunks(case)
    cache = None if cache_dir is None else cache_dir / cache_name(case.manifest.id, model)
    vectors = await text_vectors([chunk.text for chunk in chunks], embed, cache)
    texts = case.texts[CANONICAL_LANGUAGE]
    names = {npc_id: texts[f"npcs.{npc_id}.name"] for npc_id in case.npcs}
    return LoreIndex(chunks, vectors, embed, names)


def cache_name(case_id: Id, model: str) -> str:
    return f"{case_id}-{digest(model)[:12]}.json"


def digest(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


async def text_vectors(texts: Sequence[str], embed: Embed, cache: Path | None) -> list[list[float]]:
    """A vector for each text: from the cache when it has one, else from the model."""
    known = read_cache(cache)
    keys = [digest(text) for text in texts]
    missing = list(
        dict.fromkeys(text for text, key in zip(texts, keys, strict=True) if key not in known)
    )
    for start in range(0, len(missing), EMBED_BATCH):
        batch = missing[start : start + EMBED_BATCH]
        vectors = await embed(batch)
        known.update(zip((digest(text) for text in batch), vectors, strict=True))
    if cache is not None and (missing or set(known) != set(keys)):
        write_cache(cache, {key: known[key] for key in keys})
    return [known[key] for key in keys]


def read_cache(cache: Path | None) -> dict[str, list[float]]:
    if cache is None or not cache.is_file():
        return {}
    try:
        vectors = json.loads(cache.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        log.warning("Ignoring the lore cache %s: %s", cache, exc)
        return {}
    return vectors if isinstance(vectors, dict) else {}


def write_cache(cache: Path, vectors: dict[str, list[float]]) -> None:
    try:
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_text(json.dumps(vectors), encoding="utf-8")
    except OSError as exc:  # a read-only or full disk only costs the next start some time
        log.warning("Cannot write the lore cache %s: %s", cache, exc)
