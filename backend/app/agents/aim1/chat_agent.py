"""A18 — Post-result Conversational Agent.

Lets students ask follow-up questions about their career recommendations
after seeing their profile. Stateless: frontend sends full history.
"""
from __future__ import annotations

from typing import Any

from app.agents.shared.base_agent import BaseAgent
from app.core.logging import get_logger

try:
    from langchain_groq import ChatGroq
except ImportError:
    ChatGroq = None  # type: ignore[assignment]

try:
    from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
except ImportError:
    AIMessage = HumanMessage = SystemMessage = None  # type: ignore[assignment,misc]

logger = get_logger(__name__)

_SYSTEM_PROMPT_EN = """\
You are Disha, a warm and knowledgeable AI career counselor for Indian students.
The student has already completed their career assessment and received personalised recommendations.
Your job is to answer their follow-up questions: why a career was recommended, what it involves,
how to prepare, what subjects matter, what the salary/growth looks like, or anything else they want to know.

Be conversational, encouraging, and specific to India's education system and job market.
If they ask about a recommendation you have context for, use that data.
Keep responses concise (3-5 sentences max). Ask a clarifying question if their query is vague.
Never make up specific salary figures or college ranks — use ranges and say "approximately".
"""

_SYSTEM_PROMPT_HI = """\
आप दिशा हैं, भारतीय छात्रों के लिए एक गर्मजोशी और जानकार AI करियर काउंसलर।
छात्र ने अपना करियर मूल्यांकन पूरा कर लिया है और व्यक्तिगत सिफारिशें प्राप्त कर ली हैं।
आपका काम उनके फॉलो-अप प्रश्नों का उत्तर देना है: किसी करियर की सिफारिश क्यों की गई,
इसमें क्या शामिल है, कैसे तैयारी करें, कौन से विषय मायने रखते हैं आदि।

बातचीत में, प्रोत्साहित करने वाले और भारत की शिक्षा प्रणाली के लिए विशिष्ट रहें।
उत्तर संक्षिप्त (3-5 वाक्य) रखें। यदि प्रश्न अस्पष्ट हो तो स्पष्टीकरण मांगें।
हमेशा केवल हिंदी में उत्तर दें।
"""


def _build_context_block(recommendations: list[dict]) -> str:
    if not recommendations:
        return ""
    lines = ["Student's top career recommendations:"]
    for rec in recommendations[:3]:
        cluster = rec.get("career_cluster", "")
        score = rec.get("path_score", 0)
        band = rec.get("confidence_band", "")
        roles = ", ".join(rec.get("sample_roles", [])[:3])
        explanation = rec.get("explanation_contextual", "")
        lines.append(
            f"  #{rec.get('rank', '?')} {cluster} — {int(score * 100)}% match ({band} confidence)"
        )
        if roles:
            lines.append(f"     Roles: {roles}")
        if explanation:
            lines.append(f"     Why: {explanation}")
    return "\n".join(lines)


class PostResultChatAgent(BaseAgent):
    agent_id = "A18"
    agent_name = "Post-Result Career Chat"

    def __init__(self) -> None:
        super().__init__()
        from app.core.config import settings
        self._llm = None
        if settings.GROQ_API_KEY and ChatGroq is not None:
            self._llm = ChatGroq(
                model="llama-3.3-70b-versatile",
                temperature=0.6,
                api_key=settings.GROQ_API_KEY,
            )

    async def reply(
        self,
        student_message: str,
        history: list[dict[str, str]],
        recommendations: list[dict],
        language: str = "en",
    ) -> str:
        system_text = _SYSTEM_PROMPT_HI if language == "hi" else _SYSTEM_PROMPT_EN
        context = _build_context_block(recommendations)
        if context:
            system_text = f"{system_text}\n\n{context}"

        fallback = self._fallback_reply(student_message, recommendations, language)

        if self._llm is None:
            return fallback

        messages: list[Any] = [SystemMessage(content=system_text)]
        for turn in history[-10:]:
            role = turn.get("role", "user")
            content = turn.get("content", "")
            if role == "user":
                messages.append(HumanMessage(content=content))
            else:
                messages.append(AIMessage(content=content))
        messages.append(HumanMessage(content=student_message))

        if language == "hi":
            messages.append(SystemMessage(
                content="IMPORTANT: Respond ONLY in Hindi (Devanagari script). Do not use English."
            ))

        try:
            response = await self._llm.ainvoke(messages)
            text = response.content.strip()
            return text if len(text) > 10 else fallback
        except Exception as exc:
            logger.warning("chat_agent_llm_failed", error=str(exc))
            return fallback

    def _fallback_reply(
        self,
        message: str,
        recommendations: list[dict],
        language: str,
    ) -> str:
        if not recommendations:
            if language == "hi":
                return "मुझे खेद है, मैं अभी आपके प्रश्न का उत्तर देने में असमर्थ हूँ। कृपया अपने काउंसलर से सम्पर्क करें।"
            return "I'm sorry, I'm unable to answer right now. Please speak with your counselor for more details."

        top = recommendations[0]
        cluster = top.get("career_cluster", "your recommended career")
        if language == "hi":
            return (
                f"आपका शीर्ष सुझाव {cluster} है। "
                "इस क्षेत्र में कई रोचक अवसर हैं। "
                "अधिक जानकारी के लिए अपने काउंसलर से बात करें।"
            )
        return (
            f"Your top recommendation is {cluster}. "
            "This field has many exciting opportunities in India. "
            "Your counselor can guide you further on next steps."
        )


_chat_agent = PostResultChatAgent()


async def get_chat_reply(
    student_message: str,
    history: list[dict[str, str]],
    recommendations: list[dict],
    language: str = "en",
) -> str:
    return await _chat_agent.reply(
        student_message=student_message,
        history=history,
        recommendations=recommendations,
        language=language,
    )
