from __future__ import annotations

import importlib
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .core.config import settings
from .core.database import init_db
from .core.logging import get_logger
from .core.redis_client import close_redis


logger = get_logger(__name__)

ROUTER_SPECS = [
    ("auth", "/api/v1/auth", ["auth"]),
    ("schools", "/api/v1/schools", ["schools"]),
    ("students", "/api/v1/students", ["students"]),
    ("intake", "/api/v1/intake", ["intake"]),
    ("psych", "/api/v1/psych", ["psych"]),
    ("quiz", "/api/v1/quiz", ["quiz"]),
    ("profile", "/api/v1/profile", ["profile"]),
    ("recommend", "/api/v1/recommend", ["recommend"]),
    ("report", "/api/v1/report", ["report"]),
    ("agents", "/api/v1/agents", ["agents"]),
    ("admin", "/api/v1/admin", ["admin"]),
    ("chat", "/api/v1/chat", ["chat"]),
    ("survey", "/api/v1/survey", ["survey"]),
]


def _include_optional_routers(app: FastAPI) -> None:
    package_root = __package__ or "app"

    for module_name, prefix, tags in ROUTER_SPECS:
        module_path = f"{package_root}.api.routes.{module_name}"
        try:
            module = importlib.import_module(module_path)
        except ModuleNotFoundError:
            logger.warning("router_module_missing", module=module_path, prefix=prefix)
            continue

        router = getattr(module, "router", None)
        if router is None:
            logger.warning("router_object_missing", module=module_path, prefix=prefix)
            continue

        app.include_router(router, prefix=prefix, tags=tags)


@asynccontextmanager
async def lifespan(_: FastAPI):
    logger.info("application_starting")
    await init_db()
    try:
        from .rag.qdrant_setup import initialize_qdrant
        await initialize_qdrant()
    except Exception as exc:  # noqa: BLE001
        logger.warning("qdrant_init_failed", error=str(exc))
    try:
        yield
    finally:
        await close_redis()
        logger.info("application_stopped")


async def _run_nightly_tasks() -> None:
    """Called once daily (via external cron hitting POST /api/v1/admin/fairness-snapshot)."""
    logger.info("nightly_tasks_hint", message="Schedule: POST /api/v1/admin/fairness-snapshot daily via cron")


app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description=f"{settings.APP_NAME} backend services",
    lifespan=lifespan,
    redirect_slashes=False,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

_include_optional_routers(app)


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok", "version": settings.APP_VERSION}


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    logger.exception(
        "unhandled_exception",
        method=request.method,
        path=str(request.url.path),
    )
    detail = str(exc) if settings.DEBUG else "Internal server error"
    return JSONResponse(status_code=500, content={"detail": detail})
