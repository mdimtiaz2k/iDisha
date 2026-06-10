from __future__ import annotations

import json
import uuid
from pathlib import Path
from typing import Any

from qdrant_client import AsyncQdrantClient
from qdrant_client.http.models import (
    Distance,
    PointStruct,
    VectorParams,
)
from sentence_transformers import SentenceTransformer

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)

COLLECTION_NAME = settings.QDRANT_COLLECTION
VECTOR_DIM = 384  # all-MiniLM-L6-v2
SEEDS_DIR = Path(__file__).parents[1] / "ontology" / "seeds"

_encoder: SentenceTransformer | None = None


def get_encoder() -> SentenceTransformer:
    global _encoder
    if _encoder is None:
        _encoder = SentenceTransformer("sentence-transformers/all-MiniLM-L6-v2")
    return _encoder


def _get_client() -> AsyncQdrantClient:
    return AsyncQdrantClient(url=settings.QDRANT_URL)


async def ensure_collection() -> None:
    client = _get_client()
    try:
        existing = await client.get_collections()
        names = [c.name for c in existing.collections]
        if COLLECTION_NAME not in names:
            await client.create_collection(
                collection_name=COLLECTION_NAME,
                vectors_config=VectorParams(size=VECTOR_DIM, distance=Distance.COSINE),
            )
            logger.info("qdrant_collection_created", collection=COLLECTION_NAME)
        else:
            logger.info("qdrant_collection_exists", collection=COLLECTION_NAME)
    finally:
        await client.close()


async def index_career_seeds() -> int:
    seeds_file = SEEDS_DIR / "career_clusters.json"
    if not seeds_file.exists():
        logger.warning("career_seeds_not_found", path=str(seeds_file))
        return 0

    docs: list[dict] = json.loads(seeds_file.read_text(encoding="utf-8"))
    encoder = get_encoder()
    client = _get_client()

    try:
        points: list[PointStruct] = []
        for doc in docs:
            text = _doc_to_text(doc)
            vector = encoder.encode(text).tolist()
            points.append(PointStruct(
                id=str(uuid.uuid5(uuid.NAMESPACE_DNS, doc["cluster"])),
                vector=vector,
                payload=doc,
            ))

        await client.upsert(collection_name=COLLECTION_NAME, points=points)
        logger.info("career_seeds_indexed", count=len(points))
        return len(points)
    finally:
        await client.close()


def _doc_to_text(doc: dict) -> str:
    parts = [
        f"Career cluster: {doc.get('cluster', '')}",
        f"Description: {doc.get('description', '')}",
        f"Roles: {', '.join(doc.get('sample_roles', []))}",
        f"Entry paths: {', '.join(doc.get('entry_paths', []))}",
        f"Skills: {', '.join(doc.get('key_skills', []))}",
        f"Subjects: {', '.join(doc.get('related_subjects', []))}",
    ]
    return " | ".join(p for p in parts if p.split(": ", 1)[1])


async def semantic_search(
    query: str,
    top_k: int = 5,
    filter_cluster: str | None = None,
) -> list[dict[str, Any]]:
    encoder = get_encoder()
    client = _get_client()

    try:
        query_vector = encoder.encode(query).tolist()
        query_filter = None
        if filter_cluster:
            from qdrant_client.http.models import Filter, FieldCondition, MatchValue
            query_filter = Filter(
                must=[FieldCondition(key="cluster", match=MatchValue(value=filter_cluster))]
            )

        results = await client.search(
            collection_name=COLLECTION_NAME,
            query_vector=query_vector,
            limit=top_k,
            query_filter=query_filter,
            with_payload=True,
        )
        return [
            {"score": hit.score, "payload": hit.payload}
            for hit in results
        ]
    finally:
        await client.close()


async def initialize_qdrant() -> None:
    await ensure_collection()
    count = await index_career_seeds()
    logger.info("qdrant_initialized", documents_indexed=count)
