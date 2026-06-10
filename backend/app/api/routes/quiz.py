from __future__ import annotations

import json
import re

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.routes.auth import get_current_user
from app.core.config import settings
from app.core.database import get_db
from app.core.logging import get_logger
from app.models.student import Student
from app.models.user import User, UserRole

router = APIRouter()
logger = get_logger(__name__)

QUIZ_SYSTEM_PROMPT = (
    "You are an educational psychologist designing a career aptitude quiz for Indian students. "
    "Generate personalized quiz questions in valid JSON only. No markdown. No explanation."
)


def _grade_num(class_grade: str) -> int:
    m = re.search(r"\d+", str(class_grade))
    return int(m.group()) if m else 11


def _language_guidance(grade: int) -> str:
    if grade <= 9:
        return (
            "Use very simple, everyday English words. Short sentences. "
            "Examples from school life, home, games, and hobbies. No career jargon."
        )
    if grade <= 11:
        return "Clear, moderate vocabulary. Relatable examples for Indian students. Avoid complex jargon."
    return "Standard vocabulary. Can include some career-related terms appropriate for Class 12."


def _build_quiz_prompt(class_grade: str, stream: str | None, interests: list[str], hobbies: str) -> str:
    grade = _grade_num(class_grade)
    interests_str = ", ".join(interests) if interests else "not specified"
    lang = _language_guidance(grade)

    riasec_count = 8
    big5_count = 4

    return f"""Generate a career aptitude quiz for a Class {class_grade} Indian student.

Student Profile:
- Grade: Class {class_grade}
- Stream: {stream or "Not yet selected"}
- Declared Interests: {interests_str}
- Hobbies: {hobbies or "Not specified"}

Language Level: {lang}

Requirements:
1. Generate exactly {riasec_count + big5_count} questions total:
   - {riasec_count} RIASEC questions covering dimensions R, I, A, S, E, C (at least 1 per dimension; weight extra toward the student's declared interests)
   - {big5_count} Big5 personality questions: one each for O (Openness), Cs (Conscientiousness), Ex (Extraversion), Ag (Agreeableness)
2. Each question is a STATEMENT the student agrees/disagrees with (NOT a direct question like "Do you like...?")
3. Where possible, frame statements around the student's declared interests/hobbies
4. Questions should feel natural and culturally appropriate for Indian school students
5. Language: {lang}
6. Do NOT expose dimension codes in question text

Return ONLY this exact JSON structure (no markdown, no extra text):
{{"questions":[{{"id":"q1","text":"...","dimension":"R","section":"riasec"}},{{"id":"q2","text":"...","dimension":"I","section":"riasec"}},...more questions...]}}"""


async def _call_llm(prompt: str) -> list[dict]:
    import asyncio

    # Try Groq first (fast), fall back to HuggingFace
    raw = ""
    if settings.GROQ_API_KEY:
        try:
            from langchain_groq import ChatGroq
            from langchain_core.messages import HumanMessage, SystemMessage
            llm = ChatGroq(
                model="llama-3.3-70b-versatile",
                temperature=0.8,
                api_key=settings.GROQ_API_KEY,
            )
            resp = await llm.ainvoke([
                SystemMessage(content=QUIZ_SYSTEM_PROMPT),
                HumanMessage(content=prompt),
            ])
            raw = str(resp.content).strip()
        except Exception as groq_exc:
            logger.warning("quiz_groq_failed_trying_hf", error=str(groq_exc)[:120])

    if not raw and settings.HUGGINGFACE_API_KEY:
        def _hf_sync() -> str:
            from huggingface_hub import InferenceClient
            client = InferenceClient(api_key=settings.HUGGINGFACE_API_KEY)
            out = client.chat_completion(
                model="mistralai/Mistral-7B-Instruct-v0.3",
                messages=[
                    {"role": "system", "content": QUIZ_SYSTEM_PROMPT},
                    {"role": "user", "content": prompt},
                ],
                max_tokens=2048,
                temperature=0.8,
            )
            return str(out.choices[0].message.content).strip()
        loop = asyncio.get_event_loop()
        raw = await loop.run_in_executor(None, _hf_sync)

    if not raw:
        raise RuntimeError("No LLM available for quiz generation")

    if raw.startswith("```"):
        raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw, flags=re.DOTALL).strip()

    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError(f"LLM returned invalid JSON: {exc}") from exc

    questions = data.get("questions", [])
    if not isinstance(questions, list) or len(questions) < 8:
        raise ValueError(f"Expected at least 8 questions, got {len(questions)}")
    return _normalize_questions(questions)


_BIG5_DIMS = {"O", "Cs", "Ex", "Ag", "N", "C_big5"}
_RIASEC_DIMS = {"R", "I", "A", "S", "E", "C"}
# Sections the model might use for big5
_BIG5_SECTION_ALIASES = {"big5", "personality", "big 5", "personality (big5)", "big_5", "big-5"}
# Remap single-letter dim 'C' to 'Cs' when it's in a big5 section
_BIG5_DIM_REMAP = {"C": "Cs", "E": "Ex", "A": "Ag"}


def _normalize_questions(questions: list[dict]) -> list[dict]:
    normalized = []
    for i, q in enumerate(questions):
        text = str(q.get("text", "")).strip()
        if not text:
            continue
        dim = str(q.get("dimension", "")).strip()
        section = str(q.get("section", "")).strip().lower()

        # Normalize section
        if section in _BIG5_SECTION_ALIASES:
            section = "big5"
            # Remap ambiguous dims inside big5 context
            dim = _BIG5_DIM_REMAP.get(dim, dim)
        else:
            section = "riasec"

        normalized.append({
            "id": q.get("id") or f"q{i + 1}",
            "text": text,
            "dimension": dim,
            "section": section,
        })
    return normalized


def _fallback_questions(class_grade: str, interests: list[str]) -> list[dict]:
    """Static fallback questions when LLM is unavailable."""
    grade = _grade_num(class_grade)
    tech = any(i.lower() in ("technology", "tech", "coding", "computers") for i in interests)

    riasec = [
        ("R", "I enjoy building or fixing things with my hands"),
        ("I", "I like solving puzzles or figuring out how things work"),
        ("A", "Creative activities like drawing, music, or writing excite me"),
        ("S", "Helping or teaching others is something I genuinely enjoy"),
        ("E", "Leading a group or organizing events gives me energy"),
        ("C", "I prefer tasks with clear steps and defined rules"),
        ("R", "Working with tools, machines, or technology interests me" if tech else "Outdoor or hands-on work appeals to me"),
        ("I", "I enjoy reading about science or exploring 'why' questions"),
    ]
    big5 = [
        ("O", "I love exploring new ideas and learning about different subjects"),
        ("Cs", "I complete tasks on time and stay organized"),
        ("Ex", "I feel energized when socializing or working in groups"),
        ("Ag", "I go out of my way to help people around me"),
    ]
    questions = []
    for idx, (dim, text) in enumerate(riasec, 1):
        questions.append({"id": f"q{idx}", "text": text, "dimension": dim, "section": "riasec"})
    for idx, (dim, text) in enumerate(big5, len(riasec) + 1):
        questions.append({"id": f"q{idx}", "text": text, "dimension": dim, "section": "big5"})

    if grade <= 9:
        for q in questions:
            q["text"] = q["text"].replace("technology", "computers").replace("machines", "gadgets")

    return _normalize_questions(questions)


@router.get("/generate")
async def generate_quiz(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    if current_user.role != UserRole.STUDENT:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Students only")

    student = await db.scalar(select(Student).where(Student.user_id == current_user.id))
    if not student:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student record not found")

    class_grade = student.class_grade or "11"
    stream = student.stream.value if student.stream else None
    interests: list[str] = student.interests or []
    hobbies = student.hobbies or ""

    prompt = _build_quiz_prompt(class_grade, stream, interests, hobbies)

    try:
        questions = await _call_llm(prompt)
    except Exception as exc:
        logger.warning("quiz_generation_failed_using_fallback", error=str(exc)[:200])
        questions = _fallback_questions(class_grade, interests)

    return {
        "questions": questions,
        "class_grade": class_grade,
        "total": len(questions),
    }


__all__ = ["router"]
