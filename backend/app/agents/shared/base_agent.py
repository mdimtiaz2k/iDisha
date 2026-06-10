from __future__ import annotations

import json
from typing import Any

from langchain_core.language_models.chat_models import BaseChatModel

try:
    from langchain_groq import ChatGroq
except ImportError:  # pragma: no cover - optional dependency in some test environments
    ChatGroq = None  # type: ignore[assignment]

from app.core.config import settings
from app.core.logging import get_logger


class BaseAgent:
    agent_id: str = "base"
    agent_name: str = "Base Agent"
    llm_provider: str = settings.DEFAULT_LLM_PROVIDER

    def __init__(self) -> None:
        self.logger = get_logger(f"{__name__}.{self.agent_id}")

    def _log(self, level: str, event: str, **kwargs: Any) -> None:
        logger_method = getattr(self.logger, level)
        try:
            logger_method(event, **kwargs)
        except TypeError:
            if kwargs:
                logger_method(f"{event} {json.dumps(kwargs, default=str, ensure_ascii=True)}")
            else:
                logger_method(event)

    def get_llm(self) -> BaseChatModel:
        if self.llm_provider != "groq":
            raise ValueError(f"Unsupported llm_provider: {self.llm_provider}")
        if not settings.GROQ_API_KEY:
            raise ValueError("GROQ_API_KEY is not configured")
        if ChatGroq is None:
            raise ValueError("langchain_groq is not installed")

        return ChatGroq(
            model=settings.DEFAULT_LLM_MODEL,
            temperature=0.7,
            api_key=settings.GROQ_API_KEY,
        )

    async def log_execution(self, action: str, metadata: dict[str, Any]) -> None:
        self._log(
            "info",
            "agent_execution",
            agent_id=self.agent_id,
            agent_name=self.agent_name,
            action=action,
            metadata=metadata,
        )

    async def handle_error(self, error: Exception, context: dict[str, Any]) -> str:
        self._log(
            "exception",
            "agent_error",
            agent_id=self.agent_id,
            agent_name=self.agent_name,
            error_type=type(error).__name__,
            context=context,
        )
        if settings.DEBUG:
            return f"I hit a temporary issue while processing that: {error}"
        return "I hit a temporary issue while processing that. Please try again."


__all__ = ["BaseAgent"]
