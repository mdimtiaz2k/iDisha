from __future__ import annotations

import importlib
import pkgutil
from pathlib import Path
from typing import AsyncGenerator

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import declarative_base

from .config import settings


async_engine = create_async_engine(
    settings.DATABASE_URL,
    echo=settings.DEBUG,
    pool_pre_ping=True,
)
AsyncSessionLocal = async_sessionmaker(async_engine, expire_on_commit=False)
Base = declarative_base()


def _import_model_modules() -> None:
    models_dir = Path(__file__).resolve().parent.parent / "models"
    if not models_dir.exists():
        return

    package_root = (__package__ or "app.core").rsplit(".", 1)[0]
    for module in pkgutil.iter_modules([str(models_dir)]):
        if not module.ispkg:
            importlib.import_module(f"{package_root}.models.{module.name}")


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async with AsyncSessionLocal() as session:
        yield session


async def init_db() -> None:
    _import_model_modules()
    async with async_engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
