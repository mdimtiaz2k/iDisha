from __future__ import annotations

import inspect
from typing import Any

try:
    import aioredis
    from aioredis import Redis
except ImportError:  # pragma: no cover
    try:
        from redis import asyncio as aioredis
        from redis.asyncio import Redis
    except ImportError:  # pragma: no cover
        aioredis = None
        Redis = Any

from .config import settings


redis_client: Redis | None = None


async def get_redis() -> Redis:
    global redis_client

    if aioredis is None:
        raise RuntimeError("Redis client dependency is not installed")

    if redis_client is None:
        redis_client = aioredis.from_url(
            settings.REDIS_URL,
            encoding="utf-8",
            decode_responses=True,
        )
        await redis_client.ping()

    return redis_client


async def close_redis() -> None:
    global redis_client

    if redis_client is None:
        return

    close_method = getattr(redis_client, "aclose", None) or getattr(redis_client, "close", None)
    if close_method is not None:
        result = close_method()
        if inspect.isawaitable(result):
            await result

    wait_closed = getattr(redis_client, "wait_closed", None)
    if wait_closed is not None:
        result = wait_closed()
        if inspect.isawaitable(result):
            await result

    redis_client = None


async def get_redis_dep() -> Redis:
    return await get_redis()
