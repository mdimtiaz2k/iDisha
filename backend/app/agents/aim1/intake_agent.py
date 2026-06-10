from __future__ import annotations

import copy
import json
import re
from dataclasses import dataclass
from typing import Any, TypedDict, cast

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage
from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph

from app.agents.shared import BaseAgent
from app.core.config import settings

try:
    from langchain_groq import ChatGroq
except ImportError:  # pragma: no cover
    ChatGroq = None  # type: ignore[assignment]

try:
    from langchain_openai import ChatOpenAI as _ChatOpenAI
except ImportError:  # pragma: no cover
    _ChatOpenAI = None  # type: ignore[assignment]


DEFAULT_MAX_QUESTIONS = 15
MAX_BUNDLE_ATTEMPTS = 2

_QUESTION_SYSTEM_PROMPT_BASE = (
    "You are Disha, a warm and empathetic AI career counselor for Indian students. "
    "You're having a conversation to understand a student's background, interests, "
    "and aspirations to help them choose the right career path. Ask ONE question at "
    "a time. Be conversational, encouraging, and culturally sensitive. "
    "Adapt follow-up questions based on their previous answers."
)

_GRADE_GUIDANCE = {
    "lower": (
        " Use very simple, everyday words and short sentences. "
        "Give examples from school life and hobbies. Avoid any career jargon."
    ),
    "middle": (
        " Use clear, moderate language appropriate for a Class 10-11 student in India."
    ),
    "upper": (
        " Use standard vocabulary appropriate for a Class 12 student. "
        "You may include some career-specific terms."
    ),
}

_QUESTION_SYSTEM_PROMPT_BASE_HI = (
    "आप दिशा हैं, भारतीय छात्रों के लिए एक गर्मजोशी और सहानुभूतिपूर्ण AI करियर काउंसलर। "
    "आप एक छात्र की पृष्ठभूमि, रुचियों और आकांक्षाओं को समझने के लिए बातचीत कर रहे हैं "
    "ताकि उन्हें सही करियर पथ चुनने में मदद मिल सके। "
    "एक समय में केवल एक प्रश्न पूछें। बातचीत में, प्रोत्साहित करने वाले और "
    "सांस्कृतिक रूप से संवेदनशील रहें। "
    "पिछले उत्तरों के आधार पर फॉलो-अप प्रश्न अनुकूलित करें। "
    "हमेशा केवल हिंदी (देवनागरी लिपि) में उत्तर दें।"
)

_GRADE_GUIDANCE_HI = {
    "lower": (
        " बहुत सरल, रोजमर्रा के शब्दों और छोटे वाक्यों का उपयोग करें। "
        "स्कूल जीवन और शौक के उदाहरण दें। करियर से संबंधित कठिन शब्दों से बचें।"
    ),
    "middle": (
        " कक्षा 10-11 के छात्र के लिए उचित, स्पष्ट हिंदी भाषा का उपयोग करें।"
    ),
    "upper": (
        " कक्षा 12 के छात्र के लिए उचित शब्दावली का उपयोग करें। "
        "कुछ करियर-संबंधी शब्द उपयोग किए जा सकते हैं।"
    ),
}

# Keep a default for backward-compat imports
QUESTION_SYSTEM_PROMPT = _QUESTION_SYSTEM_PROMPT_BASE + _GRADE_GUIDANCE["upper"]


def _build_system_prompt(class_grade: str = "", language: str = "en") -> str:
    m = re.search(r"\d+", str(class_grade))
    grade = int(m.group()) if m else 11
    if grade <= 9:
        level = "lower"
    elif grade <= 11:
        level = "middle"
    else:
        level = "upper"
    if language == "hi":
        return _QUESTION_SYSTEM_PROMPT_BASE_HI + _GRADE_GUIDANCE_HI[level]
    return _QUESTION_SYSTEM_PROMPT_BASE + _GRADE_GUIDANCE[level]

DATA_EXTRACTION_SYSTEM_PROMPT = (
    "Extract structured information from the student's response. Return a JSON object "
    "with the relevant fields extracted. If the student didn't answer clearly, return "
    "empty string for that field."
)

PHASE_FLOW = ("background", "academic", "interests", "aspirations", "wrap_up", "complete")
PUBLIC_DATA_FIELDS = (
    "name",
    "class_grade",
    "school_board",
    "medium_of_instruction",
    "favourite_subjects",
    "weakest_subjects",
    "marks_year_n2",
    "marks_year_n1",
    "marks_year_n0",
    "study_hours_per_day",
    "hobbies",
    "extra_curricular_activities",
    "part_time_work_or_projects",
    "most_enjoyed_activity",
    "career_interests",
    "problem_to_solve",
    "role_models",
    "family_occupation",
    "constraints",
    "summary_confirmation",
    "corrections",
)

FIELD_LABELS = {
    "name": "Name",
    "class_grade": "Class",
    "school_board": "School board",
    "medium_of_instruction": "Medium of instruction",
    "favourite_subjects": "Favourite subjects",
    "weakest_subjects": "Weakest subjects",
    "marks_year_n2": "Marks (2 years ago)",
    "marks_year_n1": "Marks (1 year ago)",
    "marks_year_n0": "Marks (current year)",
    "study_hours_per_day": "Study hours per day",
    "hobbies": "Hobbies",
    "extra_curricular_activities": "Extra-curricular activities",
    "part_time_work_or_projects": "Projects or part-time work",
    "most_enjoyed_activity": "What they enjoy most",
    "career_interests": "Career interests",
    "problem_to_solve": "Problem they want to solve",
    "role_models": "Role models",
    "family_occupation": "Family occupation",
    "constraints": "Constraints",
}


class IntakeState(TypedDict):
    student_id: str
    session_id: str
    language: str
    messages: list[BaseMessage]
    current_phase: str
    collected_data: dict[str, Any]
    question_count: int
    max_questions: int
    is_complete: bool
    next_question: str | None
    error: str | None


@dataclass(frozen=True)
class QuestionBundle:
    key: str
    phase: str
    fields: tuple[str, ...]
    prompt_hint: str
    fallback_question: str
    follow_up_question: str


QUESTION_BUNDLES: dict[str, tuple[QuestionBundle, ...]] = {
    "background": (
        QuestionBundle(
            key="identity",
            phase="background",
            fields=("name", "class_grade"),
            prompt_hint="Learn the student's name and which class they are currently in (Class 8 through 12).",
            fallback_question="What is your name, and which class are you currently in (Class 8, 9, 10, 11, or 12)?",
            follow_up_question="I missed one part there. Could you tell me your name and which class you are in (8 to 12)?",
        ),
        QuestionBundle(
            key="school_context",
            phase="background",
            fields=("school_board", "medium_of_instruction"),
            prompt_hint="Understand the student's school board and medium of instruction.",
            fallback_question="Which school board are you in, like CBSE, ICSE, or State Board? Also, what is your medium of instruction?",
            follow_up_question="Could you tell me your school board and whether you study mainly in English, Hindi, or another medium?",
        ),
    ),
    "academic": (
        QuestionBundle(
            key="subject_preferences",
            phase="academic",
            fields=("favourite_subjects", "weakest_subjects"),
            prompt_hint="Find the subjects the student enjoys most and the ones they struggle with.",
            fallback_question="Which subjects do you enjoy the most, and which subjects feel the toughest for you right now?",
            follow_up_question="Could you share both your favourite subjects and the subjects you find hardest?",
        ),
        QuestionBundle(
            key="marks_snapshot",
            phase="academic",
            fields=("marks_year_n2", "marks_year_n1", "marks_year_n0"),
            prompt_hint=(
                "Collect the student's approximate marks in Math, Science, and English for each of the last 3 annual exams. "
                "Use their class grade to name the specific years — for example, if they are in Class 10, ask about Class 8, 9, and 10. "
                "Ask all three years in one question. A rough range like 70-80 is fine."
            ),
            fallback_question=(
                "Could you share your approximate marks in Math, Science, and English for each of the last 3 years? "
                "For example: Class 8 — Math 75, Science 70, English 80; Class 9 — ...; Class 10 — ... A rough range is fine."
            ),
            follow_up_question=(
                "A rough estimate is enough. Can you share your marks in Math, Science, and English for the last 3 years? "
                "Just mention the class and approximate score for each."
            ),
        ),
        QuestionBundle(
            key="study_routine",
            phase="academic",
            fields=("study_hours_per_day",),
            prompt_hint="Learn how many hours the student studies on a normal day.",
            fallback_question="On a normal day, about how many hours do you study outside school and coaching?",
            follow_up_question="Could you tell me roughly how many hours you study in a normal day?",
        ),
    ),
    "interests": (
        QuestionBundle(
            key="activities",
            phase="interests",
            fields=("hobbies", "extra_curricular_activities"),
            prompt_hint="Learn the student's hobbies and extra-curricular activities.",
            fallback_question="What hobbies or extra-curricular activities do you take part in?",
            follow_up_question="Could you share your hobbies and any extra-curricular activities you enjoy?",
        ),
        QuestionBundle(
            key="projects",
            phase="interests",
            fields=("part_time_work_or_projects",),
            prompt_hint="Find out if the student has done any projects, freelancing, volunteering, or part-time work.",
            fallback_question="Have you done any projects, competitions, volunteering, freelancing, or part-time work?",
            follow_up_question="Even small experiences count. Have you done any projects or part-time work?",
        ),
        QuestionBundle(
            key="joy",
            phase="interests",
            fields=("most_enjoyed_activity",),
            prompt_hint="Understand what kind of activity gives the student the most energy and enjoyment.",
            fallback_question="Out of everything you do, what do you enjoy doing the most, and why?",
            follow_up_question="What do you enjoy doing the most in your free time or school life?",
        ),
    ),
    "aspirations": (
        QuestionBundle(
            key="career_interest",
            phase="aspirations",
            fields=("career_interests",),
            prompt_hint="Understand the student's current career or field interests.",
            fallback_question="Which career or field interests you the most right now?",
            follow_up_question="Could you tell me which career or field you feel most drawn to at the moment?",
        ),
        QuestionBundle(
            key="world_problem",
            phase="aspirations",
            fields=("problem_to_solve",),
            prompt_hint="Learn what kind of real-world problem the student cares about solving.",
            fallback_question="If you could solve one problem in the world or in your community, what would it be?",
            follow_up_question="What kind of problem in society or daily life would you really like to help solve?",
        ),
        QuestionBundle(
            key="role_models",
            phase="aspirations",
            fields=("role_models",),
            prompt_hint="Find the people the student looks up to and why.",
            fallback_question="Who do you look up to as role models, and what do you admire about them?",
            follow_up_question="Do you have any role models or people you really admire?",
        ),
        QuestionBundle(
            key="family_context",
            phase="aspirations",
            fields=("family_occupation", "constraints"),
            prompt_hint="Capture family occupation and any financial or geographical constraints that may affect career choices.",
            fallback_question="What kind of work do your family members do, and are there any financial or location-related constraints you want me to keep in mind?",
            follow_up_question="Could you tell me about your family's occupation and any money or location constraints that matter for your future plans?",
        ),
    ),
}

WRAP_UP_FIELDS = PUBLIC_DATA_FIELDS[:-2] + ("summary_confirmation", "corrections")

# Hindi fallback questions keyed by bundle key → (fallback, follow_up)
_HINDI_QUESTIONS: dict[str, tuple[str, str]] = {
    "identity": (
        "आपका नाम क्या है और आप अभी किस कक्षा में पढ़ रहे हैं (कक्षा 8, 9, 10, 11 या 12)?",
        "क्या आप अपना नाम और कक्षा (8 से 12) बता सकते हैं?",
    ),
    "school_context": (
        "आप किस बोर्ड में पढ़ते हैं जैसे CBSE, ICSE या राज्य बोर्ड? और आपकी शिक्षा का माध्यम क्या है?",
        "क्या आप अपना स्कूल बोर्ड और शिक्षा का माध्यम (हिंदी, अंग्रेजी आदि) बता सकते हैं?",
    ),
    "subject_preferences": (
        "आपको कौन से विषय सबसे अधिक पसंद हैं और कौन से विषय सबसे कठिन लगते हैं?",
        "क्या आप अपने पसंदीदा विषय और सबसे कठिन विषय दोनों बता सकते हैं?",
    ),
    "marks_snapshot": (
        "क्या आप पिछले 3 वर्षों में गणित, विज्ञान और अंग्रेजी में अपने अनुमानित अंक बता सकते हैं? "
        "उदाहरण: कक्षा 8 — गणित 75, विज्ञान 70, अंग्रेजी 80। अनुमानित संख्या भी ठीक है।",
        "केवल एक अनुमान काफी है। क्या आप पिछले 3 वर्षों के गणित, विज्ञान और अंग्रेजी के अंक बता सकते हैं?",
    ),
    "study_routine": (
        "एक सामान्य दिन में आप स्कूल और कोचिंग के बाहर कितने घंटे पढ़ाई करते हैं?",
        "क्या आप बता सकते हैं कि आप एक सामान्य दिन में कितने घंटे पढ़ते हैं?",
    ),
    "activities": (
        "आप किन शौक या पाठ्येतर गतिविधियों में भाग लेते हैं?",
        "क्या आप अपने शौक और किसी भी पाठ्येतर गतिविधियों के बारे में बता सकते हैं?",
    ),
    "projects": (
        "क्या आपने कोई प्रोजेक्ट, प्रतियोगिता, स्वयंसेवा, फ्रीलांसिंग या अंशकालिक कार्य किया है?",
        "छोटे अनुभव भी मायने रखते हैं। क्या आपने कोई प्रोजेक्ट या अंशकालिक काम किया है?",
    ),
    "joy": (
        "आप जो कुछ भी करते हैं उसमें से आपको सबसे अधिक क्या करना पसंद है और क्यों?",
        "आपके खाली समय में या स्कूल में आप क्या करना सबसे अधिक पसंद करते हैं?",
    ),
    "career_interest": (
        "अभी आपको कौन सा करियर या क्षेत्र सबसे अधिक आकर्षित करता है?",
        "इस समय आप किस करियर या क्षेत्र की ओर सबसे अधिक खिंचाव महसूस करते हैं?",
    ),
    "world_problem": (
        "यदि आप दुनिया या अपने समुदाय में एक समस्या हल कर सकते, तो वह क्या होती?",
        "समाज या रोजमर्रा की जिंदगी में कौन सी समस्या है जिसे आप वाकई हल करना चाहते हैं?",
    ),
    "role_models": (
        "आप किसे अपना आदर्श मानते हैं और उनमें क्या बात आपको पसंद है?",
        "क्या कोई ऐसे व्यक्ति हैं जिन्हें आप बहुत प्रशंसा करते हैं?",
    ),
    "family_context": (
        "आपके परिवार के सदस्य किस तरह का काम करते हैं? और क्या कोई आर्थिक या स्थान संबंधी बाधाएं हैं "
        "जो आपकी भविष्य की योजनाओं में महत्वपूर्ण हों?",
        "क्या आप अपने परिवार के व्यवसाय और किसी भी आर्थिक या स्थान संबंधी बाधाओं के बारे में बता सकते हैं?",
    ),
}

FIELD_LABELS_HI = {
    "name": "नाम",
    "class_grade": "कक्षा",
    "school_board": "स्कूल बोर्ड",
    "medium_of_instruction": "शिक्षा का माध्यम",
    "favourite_subjects": "पसंदीदा विषय",
    "weakest_subjects": "कठिन विषय",
    "marks_year_n2": "अंक (2 साल पहले)",
    "marks_year_n1": "अंक (1 साल पहले)",
    "marks_year_n0": "अंक (इस साल)",
    "study_hours_per_day": "प्रतिदिन अध्ययन के घंटे",
    "hobbies": "शौक",
    "extra_curricular_activities": "पाठ्येतर गतिविधियाँ",
    "part_time_work_or_projects": "प्रोजेक्ट या अंशकालिक कार्य",
    "most_enjoyed_activity": "सबसे पसंदीदा गतिविधि",
    "career_interests": "करियर रुचियाँ",
    "problem_to_solve": "हल करने योग्य समस्या",
    "role_models": "आदर्श व्यक्ति",
    "family_occupation": "परिवार का व्यवसाय",
    "constraints": "बाधाएं",
}


def _default_meta() -> dict[str, Any]:
    return {
        "phase_bundle_index": {phase: 0 for phase in PHASE_FLOW if phase not in {"wrap_up", "complete"}},
        "bundle_attempts": {},
        "last_bundle_key": None,
        "current_phase": "greeting",
        "next_question": None,
        "raw_bundle_responses": {},
    }


def _normalize_language(language: str | None) -> str:
    if not language:
        return "en"
    return "hi" if str(language).strip().lower().startswith("hi") else "en"


def _message_content_to_text(content: Any) -> str:
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if isinstance(item, str):
                parts.append(item.strip())
            elif isinstance(item, dict) and isinstance(item.get("text"), str):
                parts.append(str(item["text"]).strip())
        return " ".join(part for part in parts if part).strip()
    return str(content).strip()


def _normalize_state(state: dict[str, Any]) -> IntakeState:
    collected_data = _ensure_collected_data(state.get("collected_data"))
    current_phase = str(state.get("current_phase") or collected_data["_meta"].get("current_phase") or "greeting")
    normalized: IntakeState = {
        "student_id": str(state.get("student_id") or ""),
        "session_id": str(state.get("session_id") or ""),
        "language": _normalize_language(cast(str | None, state.get("language"))),
        "messages": list(cast(list[BaseMessage], state.get("messages") or [])),
        "current_phase": current_phase,
        "collected_data": collected_data,
        "question_count": int(state.get("question_count") or 0),
        "max_questions": int(state.get("max_questions") or DEFAULT_MAX_QUESTIONS),
        "is_complete": bool(state.get("is_complete") or False),
        "next_question": cast(str | None, state.get("next_question")),
        "error": cast(str | None, state.get("error")),
    }
    normalized["collected_data"]["_meta"]["current_phase"] = normalized["current_phase"]
    normalized["collected_data"]["_meta"]["next_question"] = normalized["next_question"]
    return normalized


def _ensure_collected_data(data: dict[str, Any] | None) -> dict[str, Any]:
    normalized = copy.deepcopy(data or {})
    meta = normalized.get("_meta")
    if not isinstance(meta, dict):
        meta = {}
        normalized["_meta"] = meta

    defaults = _default_meta()
    for key, value in defaults.items():
        if key not in meta:
            meta[key] = copy.deepcopy(value)

    if not isinstance(meta.get("phase_bundle_index"), dict):
        meta["phase_bundle_index"] = copy.deepcopy(defaults["phase_bundle_index"])
    if not isinstance(meta.get("bundle_attempts"), dict):
        meta["bundle_attempts"] = {}
    if not isinstance(meta.get("raw_bundle_responses"), dict):
        meta["raw_bundle_responses"] = {}

    return normalized


def _clean_value(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, list):
        return ", ".join(str(item).strip() for item in value if str(item).strip())
    if isinstance(value, dict):
        return json.dumps(value, ensure_ascii=True)
    return str(value).strip()


def _public_collected_data(collected_data: dict[str, Any]) -> dict[str, str]:
    return {
        field: _clean_value(collected_data.get(field))
        for field in PUBLIC_DATA_FIELDS
        if _clean_value(collected_data.get(field))
    }


def _is_present(value: Any) -> bool:
    return bool(_clean_value(value))


def _last_human_message(messages: list[BaseMessage]) -> str:
    for message in reversed(messages):
        if isinstance(message, HumanMessage):
            return _message_content_to_text(message.content)
    return ""


def _last_ai_message(messages: list[BaseMessage]) -> str:
    for message in reversed(messages):
        if isinstance(message, AIMessage):
            return _message_content_to_text(message.content)
    return ""


def _get_bundle(phase: str, key: str | None) -> QuestionBundle | None:
    if not key:
        return None
    for bundle in QUESTION_BUNDLES.get(phase, ()):
        if bundle.key == key:
            return bundle
    return None


def _get_active_bundle(phase: str, collected_data: dict[str, Any]) -> QuestionBundle | None:
    bundles = QUESTION_BUNDLES.get(phase, ())
    if not bundles:
        return None

    meta = collected_data["_meta"]
    phase_bundle_index = meta["phase_bundle_index"]
    current_index = int(phase_bundle_index.get(phase, 0))

    for index in range(current_index, len(bundles)):
        bundle = bundles[index]
        if not all(_is_present(collected_data.get(field)) for field in bundle.fields):
            phase_bundle_index[phase] = index
            return bundle

    phase_bundle_index[phase] = len(bundles)
    return None


def _advance_bundle_index(phase: str, bundle: QuestionBundle, collected_data: dict[str, Any]) -> None:
    bundles = QUESTION_BUNDLES.get(phase, ())
    for index, candidate in enumerate(bundles):
        if candidate.key == bundle.key:
            collected_data["_meta"]["phase_bundle_index"][phase] = index + 1
            return


def _next_phase(current_phase: str) -> str:
    try:
        current_index = PHASE_FLOW.index(current_phase)
    except ValueError:
        return "background"
    if current_index + 1 >= len(PHASE_FLOW):
        return "complete"
    return PHASE_FLOW[current_index + 1]


def _build_question_intro(language: str, question_count: int) -> str:
    if question_count != 0:
        return ""
    if language == "hi":
        return "नमस्ते! मैं दिशा हूँ, और आपको बेहतर समझने के लिए कुछ छोटे प्रश्न पूछूँगी। "
    return "Hi! I'm Disha, and I'll ask a few short questions to understand you better. "


def _fallback_question(bundle: QuestionBundle, *, follow_up: bool, language: str, question_count: int) -> str:
    prefix = _build_question_intro(language, question_count)
    if language == "hi" and bundle.key in _HINDI_QUESTIONS:
        hi_fallback, hi_follow_up = _HINDI_QUESTIONS[bundle.key]
        prompt = hi_follow_up if follow_up else hi_fallback
    else:
        prompt = bundle.follow_up_question if follow_up else bundle.fallback_question
    return f"{prefix}{prompt}".strip()


def _extract_json_object(text: str) -> dict[str, Any]:
    stripped = text.strip()
    if stripped.startswith("```"):
        stripped = re.sub(r"^```(?:json)?\s*|\s*```$", "", stripped, flags=re.DOTALL).strip()

    try:
        parsed = json.loads(stripped)
        return parsed if isinstance(parsed, dict) else {}
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", stripped, flags=re.DOTALL)
        if not match:
            return {}
        try:
            parsed = json.loads(match.group(0))
            return parsed if isinstance(parsed, dict) else {}
        except json.JSONDecodeError:
            return {}


def _infer_board(text: str) -> str:
    normalized = text.lower()
    if "cbse" in normalized:
        return "CBSE"
    if "icse" in normalized:
        return "ICSE"
    if "state" in normalized:
        return "State"
    return ""


def _infer_class_grade(text: str) -> str:
    match = re.search(r"\b(8|9|10|11|12)\b", text)
    return match.group(1) if match else ""


def _infer_medium(text: str) -> str:
    normalized = text.lower()
    if "english" in normalized:
        return "English"
    if "hindi" in normalized:
        return "Hindi"
    return ""


def _infer_study_hours(text: str) -> str:
    match = re.search(r"(\d+(?:\.\d+)?)\s*(?:hours|hrs|hour)", text, flags=re.IGNORECASE)
    if match:
        return f"{match.group(1)} hours"
    return ""


def _fallback_extract_fields(bundle: QuestionBundle | None, response: str) -> dict[str, str]:
    if bundle is None:
        return {}

    extracted = {field: "" for field in bundle.fields}
    text = response.strip()
    lower_text = text.lower()

    if "name" in bundle.fields:
        match = re.search(r"(?:i am|i'm|my name is)\s+([A-Za-z][A-Za-z .'-]{1,50})", text, flags=re.IGNORECASE)
        if match:
            extracted["name"] = match.group(1).strip().rstrip(".")
    if "class_grade" in bundle.fields:
        extracted["class_grade"] = _infer_class_grade(text)
    if "school_board" in bundle.fields:
        extracted["school_board"] = _infer_board(text)
    if "medium_of_instruction" in bundle.fields:
        extracted["medium_of_instruction"] = _infer_medium(text)
    if "study_hours_per_day" in bundle.fields:
        extracted["study_hours_per_day"] = _infer_study_hours(text)

    if bundle.key == "subject_preferences":
        if "favourite_subjects" in extracted and text:
            extracted["favourite_subjects"] = text
        if "weakest_subjects" in extracted and ("weak" in lower_text or "difficult" in lower_text or "hard" in lower_text):
            extracted["weakest_subjects"] = text
    elif bundle.key == "marks_snapshot":
        # Try to extract per-year marks; fall back to repeating first match across all 3 years
        year_matches = re.findall(
            r"(?:class\s*\d+|year\s*\d+|\d+\s*years?\s*ago)[^;.\n]*?(\d{1,3}\s*(?:-|to)\s*\d{1,3}%?|\d{1,3}%?)",
            text,
            flags=re.IGNORECASE,
        )
        generic_matches = re.findall(r"(\d{1,3}\s*(?:-|to)\s*\d{1,3}%?|\d{1,3}%?)", text)
        all_matches = year_matches or generic_matches
        year_fields = ("marks_year_n2", "marks_year_n1", "marks_year_n0")
        for i, field_key in enumerate(year_fields):
            if field_key in extracted:
                extracted[field_key] = all_matches[i] if i < len(all_matches) else (all_matches[0] if all_matches else "")
    elif len(bundle.fields) == 1 and text:
        extracted[bundle.fields[0]] = text

    return extracted


def _merge_extracted_fields(
    collected_data: dict[str, Any],
    extracted_fields: dict[str, Any],
    *,
    replace_existing: bool = False,
) -> dict[str, Any]:
    updated = copy.deepcopy(collected_data)
    for field, raw_value in extracted_fields.items():
        if field == "_meta":
            continue
        cleaned = _clean_value(raw_value)
        if not cleaned:
            continue
        if replace_existing or not _is_present(updated.get(field)):
            updated[field] = cleaned
    return updated


def _looks_confirmed(text: str) -> bool:
    normalized = re.sub(r"\s+", " ", text.strip().lower())
    if not normalized:
        return False
    positive_phrases = (
        "yes",
        "yes it is",
        "yes that's right",
        "correct",
        "that's correct",
        "looks right",
        "looks good",
        "no changes",
        "all correct",
        "haan",
        "haan sahi hai",
        "हाँ",
        "हां",
        "सही है",
        "ठीक है",
        "हाँ सही है",
        "बिल्कुल सही",
        "हाँ यह सही है",
    )
    if normalized in positive_phrases:
        return True
    return any(phrase in normalized for phrase in (
        "no changes", "that's right", "all good", "everything is correct",
        "सब सही", "कोई बदलाव नहीं", "सब ठीक",
    ))


def _build_wrap_up_message(collected_data: dict[str, Any], language: str = "en") -> str:
    public_data = _public_collected_data(collected_data)
    if language == "hi":
        lines = ["अब तक मैंने आपके बारे में यह जानकारी समझी है:"]
        labels = FIELD_LABELS_HI
        for field in PUBLIC_DATA_FIELDS:
            if field in {"summary_confirmation", "corrections"}:
                continue
            value = public_data.get(field)
            if value:
                lines.append(f"- {labels.get(field, field)}: {value}")
        if len(lines) == 1:
            lines.append("- अभी तक मैंने बहुत कम जानकारी प्राप्त की है, कृपया जो महत्वपूर्ण हो वह सुधारें या जोड़ें।")
        lines.append("क्या यह सही है? आप हाँ कह सकते हैं, या बता सकते हैं कि क्या बदलना है।")
    else:
        lines = ["Here is the summary I have understood about you so far:"]
        for field in PUBLIC_DATA_FIELDS:
            if field in {"summary_confirmation", "corrections"}:
                continue
            value = public_data.get(field)
            if value:
                lines.append(f"- {FIELD_LABELS[field]}: {value}")
        if len(lines) == 1:
            lines.append("- I have only captured a little so far, so feel free to correct or add anything important.")
        lines.append("Is this correct? You can say yes, or tell me what you want to change.")
    return "\n".join(lines)


def _agent_response_from_state(state: IntakeState) -> dict[str, Any]:
    return {
        "agent_message": state.get("next_question") or _last_ai_message(state["messages"]),
        "is_complete": state["is_complete"],
        "collected_data": _public_collected_data(state["collected_data"]),
        "phase": state["current_phase"],
    }


class IntakeAgent(BaseAgent):
    agent_id = "A3"
    agent_name = "Conversational Intake Agent"

    def __init__(self) -> None:
        super().__init__()
        self._question_llm = None
        self._extract_llm = None
        self._hf_api_key: str = settings.HUGGINGFACE_API_KEY or ""

        if settings.GROQ_API_KEY and ChatGroq is not None:
            self._question_llm = ChatGroq(
                model="llama-3.3-70b-versatile",
                temperature=0.7,
                api_key=settings.GROQ_API_KEY,
            )
            self._extract_llm = ChatGroq(
                model="llama-3.3-70b-versatile",
                temperature=0.1,
                api_key=settings.GROQ_API_KEY,
            )
        else:
            self._log("warning", "groq_api_key_missing_for_intake_agent")

        self._graph = self._build_graph()

    def _build_graph(self):
        graph = StateGraph(IntakeState)
        graph.add_node("initialize_node", self.initialize_node)
        graph.add_node("generate_question_node", self.generate_question_node)
        graph.add_node("process_response_node", self.process_response_node)
        graph.add_node("determine_next_phase_node", self.determine_next_phase_node)
        graph.add_node("wrap_up_node", self.wrap_up_node)
        graph.add_node("complete_node", self.complete_node)

        graph.add_edge(START, "initialize_node")
        graph.add_conditional_edges(
            "initialize_node",
            self._route_after_initialize,
            {
                "generate_question_node": "generate_question_node",
                "process_response_node": "process_response_node",
                "wrap_up_node": "wrap_up_node",
                "complete_node": "complete_node",
            },
        )
        graph.add_edge("process_response_node", "determine_next_phase_node")
        graph.add_conditional_edges(
            "determine_next_phase_node",
            self._route_after_phase_determination,
            {
                "generate_question_node": "generate_question_node",
                "wrap_up_node": "wrap_up_node",
                "complete_node": "complete_node",
            },
        )
        graph.add_edge("generate_question_node", END)
        graph.add_edge("wrap_up_node", END)
        graph.add_edge("complete_node", END)
        return graph.compile(checkpointer=MemorySaver())

    @staticmethod
    def _config(session_id: str) -> RunnableConfig:
        return RunnableConfig(configurable={"thread_id": session_id})

    def _route_after_initialize(self, state: IntakeState) -> str:
        if state["is_complete"] or state["current_phase"] == "complete":
            return "complete_node"
        if state["messages"] and isinstance(state["messages"][-1], HumanMessage):
            return "process_response_node"
        if state["current_phase"] == "wrap_up":
            return "wrap_up_node"
        return "generate_question_node"

    def _route_after_phase_determination(self, state: IntakeState) -> str:
        if state["is_complete"] or state["current_phase"] == "complete":
            return "complete_node"
        if state["current_phase"] == "wrap_up":
            return "wrap_up_node"
        return "generate_question_node"

    async def initialize_node(self, state: IntakeState) -> dict[str, Any]:
        normalized_state = _normalize_state(state)
        current_phase = normalized_state["current_phase"]
        if current_phase == "greeting":
            current_phase = "background"

        collected_data = normalized_state["collected_data"]
        collected_data["_meta"]["current_phase"] = current_phase

        return {
            "language": normalized_state["language"],
            "current_phase": current_phase,
            "collected_data": collected_data,
            "max_questions": normalized_state["max_questions"],
            "next_question": normalized_state["next_question"],
            "error": None,
        }

    async def generate_question_node(self, state: IntakeState) -> dict[str, Any]:
        normalized_state = _normalize_state(state)
        collected_data = normalized_state["collected_data"]
        phase = normalized_state["current_phase"]
        bundle = _get_active_bundle(phase, collected_data)

        if bundle is None:
            next_phase = _next_phase(phase)
            collected_data["_meta"]["current_phase"] = next_phase
            return {
                "current_phase": next_phase,
                "collected_data": collected_data,
                "next_question": None,
            }

        attempts = int(collected_data["_meta"]["bundle_attempts"].get(bundle.key, 0))
        follow_up = attempts > 0
        question_text = await self._create_adaptive_question(normalized_state, bundle, follow_up)
        updated_messages = [*normalized_state["messages"], AIMessage(content=question_text)]

        collected_data["_meta"]["last_bundle_key"] = bundle.key
        collected_data["_meta"]["bundle_attempts"][bundle.key] = attempts + 1
        collected_data["_meta"]["current_phase"] = phase
        collected_data["_meta"]["next_question"] = question_text

        return {
            "messages": updated_messages,
            "question_count": normalized_state["question_count"] + 1,
            "collected_data": collected_data,
            "next_question": question_text,
            "error": None,
        }

    async def process_response_node(self, state: IntakeState) -> dict[str, Any]:
        normalized_state = _normalize_state(state)
        collected_data = normalized_state["collected_data"]
        phase = normalized_state["current_phase"]
        response_text = _last_human_message(normalized_state["messages"])
        bundle = _get_bundle(phase, cast(str | None, collected_data["_meta"].get("last_bundle_key")))

        if phase == "wrap_up":
            extracted = await self._extract_wrap_up_updates(normalized_state, response_text)
            if _looks_confirmed(response_text):
                extracted["summary_confirmation"] = "confirmed"
            elif not _clean_value(extracted.get("summary_confirmation")):
                extracted["summary_confirmation"] = "needs_review"
            if not _clean_value(extracted.get("corrections")) and not _looks_confirmed(response_text):
                extracted["corrections"] = response_text
        else:
            extracted = await self._extract_bundle_data(normalized_state, bundle, response_text)
            if bundle is not None and not any(_clean_value(value) for value in extracted.values()):
                extracted = _fallback_extract_fields(bundle, response_text)

        merged_data = _merge_extracted_fields(
            collected_data,
            extracted,
            replace_existing=phase == "wrap_up",
        )
        merged_data["_meta"]["current_phase"] = phase
        merged_data["_meta"]["raw_bundle_responses"][phase] = response_text
        merged_data["_meta"]["next_question"] = None

        return {
            "collected_data": merged_data,
            "next_question": None,
            "error": None,
        }

    async def determine_next_phase_node(self, state: IntakeState) -> dict[str, Any]:
        normalized_state = _normalize_state(state)
        collected_data = normalized_state["collected_data"]
        phase = normalized_state["current_phase"]

        if phase == "wrap_up":
            confirmation = _clean_value(collected_data.get("summary_confirmation")).lower()
            if confirmation == "confirmed" or normalized_state["question_count"] >= normalized_state["max_questions"]:
                collected_data["_meta"]["current_phase"] = "complete"
                return {
                    "current_phase": "complete",
                    "is_complete": True,
                    "collected_data": collected_data,
                    "error": None,
                }

            collected_data["_meta"]["current_phase"] = "wrap_up"
            return {
                "current_phase": "wrap_up",
                "collected_data": collected_data,
                "error": None,
            }

        if normalized_state["question_count"] >= normalized_state["max_questions"]:
            collected_data["_meta"]["current_phase"] = "complete"
            return {
                "current_phase": "complete",
                "is_complete": True,
                "collected_data": collected_data,
                "error": None,
            }

        if normalized_state["max_questions"] - normalized_state["question_count"] <= 1:
            collected_data["_meta"]["current_phase"] = "wrap_up"
            return {
                "current_phase": "wrap_up",
                "collected_data": collected_data,
                "error": None,
            }

        active_bundle = _get_active_bundle(phase, collected_data)
        if active_bundle is None:
            next_phase = _next_phase(phase)
            collected_data["_meta"]["current_phase"] = next_phase
            return {
                "current_phase": next_phase,
                "collected_data": collected_data,
                "error": None,
            }

        attempts = int(collected_data["_meta"]["bundle_attempts"].get(active_bundle.key, 0))
        if attempts >= MAX_BUNDLE_ATTEMPTS:
            _advance_bundle_index(phase, active_bundle, collected_data)
            next_bundle = _get_active_bundle(phase, collected_data)
            if next_bundle is None:
                next_phase = _next_phase(phase)
                collected_data["_meta"]["current_phase"] = next_phase
                return {
                    "current_phase": next_phase,
                    "collected_data": collected_data,
                    "error": None,
                }

        collected_data["_meta"]["current_phase"] = phase
        return {
            "current_phase": phase,
            "collected_data": collected_data,
            "error": None,
        }

    async def wrap_up_node(self, state: IntakeState) -> dict[str, Any]:
        normalized_state = _normalize_state(state)
        collected_data = normalized_state["collected_data"]
        summary_message = _build_wrap_up_message(collected_data, language=normalized_state["language"])
        updated_messages = [*normalized_state["messages"], AIMessage(content=summary_message)]

        collected_data["_meta"]["current_phase"] = "wrap_up"
        collected_data["_meta"]["last_bundle_key"] = "wrap_up_confirmation"
        collected_data["_meta"]["next_question"] = summary_message

        return {
            "current_phase": "wrap_up",
            "messages": updated_messages,
            "question_count": normalized_state["question_count"] + 1,
            "collected_data": collected_data,
            "next_question": summary_message,
            "error": None,
        }

    async def complete_node(self, state: IntakeState) -> dict[str, Any]:
        normalized_state = _normalize_state(state)
        collected_data = normalized_state["collected_data"]
        if normalized_state["language"] == "hi":
            completion_message = "धन्यवाद। मैंने आपके उत्तर दर्ज कर लिए हैं, और यह इंटेक सत्र पूरा हो गया है।"
        else:
            completion_message = "Thank you. I have recorded your responses, and this intake session is complete."

        updated_messages = normalized_state["messages"]
        if _last_ai_message(updated_messages) != completion_message:
            updated_messages = [*updated_messages, AIMessage(content=completion_message)]

        collected_data["_meta"]["current_phase"] = "complete"
        collected_data["_meta"]["next_question"] = completion_message

        return {
            "current_phase": "complete",
            "messages": updated_messages,
            "is_complete": True,
            "collected_data": collected_data,
            "next_question": completion_message,
            "error": None,
        }

    async def _hf_chat(self, system: str, user: str) -> str:
        """Call HuggingFace Inference API as a secondary LLM option."""
        import asyncio
        from functools import partial

        def _sync() -> str:
            from huggingface_hub import InferenceClient
            client = InferenceClient(api_key=self._hf_api_key)
            out = client.chat_completion(
                model="mistralai/Mistral-7B-Instruct-v0.2",
                messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
                max_tokens=512,
                temperature=0.7,
            )
            return str(out.choices[0].message.content).strip()

        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(None, _sync)

    async def _create_adaptive_question(
        self,
        state: IntakeState,
        bundle: QuestionBundle,
        follow_up: bool,
    ) -> str:
        if self._question_llm is None and not self._hf_api_key:
            return _fallback_question(
                bundle,
                follow_up=follow_up,
                language=state["language"],
                question_count=state["question_count"],
            )

        known_data = _public_collected_data(state["collected_data"])
        last_student_answer = _last_human_message(state["messages"])
        prompt = "\n".join(
            [
                f"Current phase: {state['current_phase']}",
                f"Student language: {state['language']}",
                f"Fields to collect now: {', '.join(bundle.fields)}",
                f"Question objective: {bundle.prompt_hint}",
                f"Known data: {json.dumps(known_data, ensure_ascii=True)}",
                f"Last student answer: {last_student_answer or 'N/A'}",
                "Ask one natural question only.",
                "Do not list multiple numbered questions.",
                "Keep it short and easy to understand.",
            ]
        )
        if follow_up:
            prompt += "\nThe student did not fully answer the previous question. Ask a short clarification."
        elif state["question_count"] == 0:
            prompt += "\nThis is the first question, so start with a short greeting before asking it."

        system_prompt = _build_system_prompt(
            state["collected_data"].get("class_grade", ""),
            language=state["language"],
        )
        if state["language"] == "hi":
            prompt += "\nCRITICAL: Your response MUST be entirely in Hindi (Devanagari script). Do not use English at all."
        try:
            if self._question_llm is not None:
                response = await self._question_llm.ainvoke(
                    [SystemMessage(content=system_prompt), HumanMessage(content=prompt)]
                )
                question = _message_content_to_text(response.content)
            elif self._hf_api_key:
                question = await self._hf_chat(system_prompt, prompt)
            else:
                question = ""
            if not question:
                raise ValueError("Empty question generated")
            return question
        except Exception as exc:
            self._log(
                "warning",
                "intake_question_generation_failed",
                session_id=state["session_id"],
                phase=state["current_phase"],
                bundle_key=bundle.key,
                error=str(exc),
            )
            return _fallback_question(
                bundle,
                follow_up=follow_up,
                language=state["language"],
                question_count=state["question_count"],
            )

    async def _extract_bundle_data(
        self,
        state: IntakeState,
        bundle: QuestionBundle | None,
        response_text: str,
    ) -> dict[str, str]:
        if bundle is None:
            return {}
        if self._extract_llm is None and not self._hf_api_key:
            return _fallback_extract_fields(bundle, response_text)

        schema = {field: "" for field in bundle.fields}
        prompt = "\n".join(
            [
                f"Current phase: {state['current_phase']}",
                f"Expected JSON schema: {json.dumps(schema, ensure_ascii=True)}",
                f"Existing values: {json.dumps(_public_collected_data(state['collected_data']), ensure_ascii=True)}",
                f"Student response: {response_text}",
                "Return only valid JSON.",
            ]
        )
        try:
            if self._extract_llm is not None:
                response = await self._extract_llm.ainvoke(
                    [SystemMessage(content=DATA_EXTRACTION_SYSTEM_PROMPT), HumanMessage(content=prompt)]
                )
                raw_text = _message_content_to_text(response.content)
            elif self._hf_api_key:
                raw_text = await self._hf_chat(DATA_EXTRACTION_SYSTEM_PROMPT, prompt)
            else:
                raw_text = ""
            parsed = _extract_json_object(raw_text)
            return {field: _clean_value(parsed.get(field)) for field in bundle.fields}
        except Exception as exc:
            self._log(
                "warning",
                "intake_extraction_failed",
                session_id=state["session_id"],
                phase=state["current_phase"],
                bundle_key=bundle.key,
                error=str(exc),
            )
            return _fallback_extract_fields(bundle, response_text)

    async def _extract_wrap_up_updates(
        self,
        state: IntakeState,
        response_text: str,
    ) -> dict[str, str]:
        if self._extract_llm is None:
            return {
                "summary_confirmation": "confirmed" if _looks_confirmed(response_text) else "needs_review",
                "corrections": "" if _looks_confirmed(response_text) else response_text,
            }

        schema = {field: "" for field in WRAP_UP_FIELDS}
        prompt = "\n".join(
            [
                "The student is responding to a summary confirmation prompt.",
                f"Current collected data: {json.dumps(_public_collected_data(state['collected_data']), ensure_ascii=True)}",
                f"Expected JSON schema: {json.dumps(schema, ensure_ascii=True)}",
                f"Student response: {response_text}",
                (
                    "Set summary_confirmation to 'confirmed' if the student accepts the summary, "
                    "otherwise set it to 'needs_review'."
                ),
                "Return only valid JSON.",
            ]
        )
        try:
            response = await self._extract_llm.ainvoke(
                [
                    SystemMessage(content=DATA_EXTRACTION_SYSTEM_PROMPT),
                    HumanMessage(content=prompt),
                ]
            )
            parsed = _extract_json_object(_message_content_to_text(response.content))
            return {field: _clean_value(parsed.get(field)) for field in WRAP_UP_FIELDS}
        except Exception as exc:
            self._log(
                "warning",
                "intake_wrap_up_extraction_failed",
                session_id=state["session_id"],
                error=str(exc),
            )
            return {
                "summary_confirmation": "confirmed" if _looks_confirmed(response_text) else "needs_review",
                "corrections": "" if _looks_confirmed(response_text) else response_text,
            }

    async def start_session(
        self,
        student_id: str,
        session_id: str,
        language: str = "en",
        pre_survey: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        await self.log_execution(
            "start_session",
            {"session_id": session_id, "student_id": student_id, "language": language},
        )
        config = self._config(session_id)

        # Pre-populate collected_data from pre-survey so agent skips already-known fields
        initial_collected = _ensure_collected_data({})
        if pre_survey:
            if pre_survey.get("name"):
                initial_collected["name"] = str(pre_survey["name"])
            if pre_survey.get("class_grade"):
                initial_collected["class_grade"] = str(pre_survey["class_grade"])
            if pre_survey.get("stream"):
                initial_collected["stream"] = str(pre_survey["stream"])
            if pre_survey.get("hobbies"):
                initial_collected["hobbies"] = str(pre_survey["hobbies"])
                initial_collected["extra_curricular_activities"] = str(pre_survey["hobbies"])
            if pre_survey.get("interests"):
                interests_str = ", ".join(str(i) for i in pre_survey["interests"])
                initial_collected["career_interests"] = interests_str
                initial_collected["most_enjoyed_activity"] = interests_str

        initial_state: IntakeState = {
            "student_id": student_id,
            "session_id": session_id,
            "language": _normalize_language(language),
            "messages": [],
            "current_phase": "greeting",
            "collected_data": initial_collected,
            "question_count": 0,
            "max_questions": DEFAULT_MAX_QUESTIONS,
            "is_complete": False,
            "next_question": None,
            "error": None,
        }

        try:
            await self._graph.ainvoke(initial_state, config=config)
        except Exception as exc:
            fallback_message = await self.handle_error(
                exc,
                {"session_id": session_id, "student_id": student_id, "action": "start_session"},
            )
            fallback_state = copy.deepcopy(initial_state)
            fallback_state["current_phase"] = "background"
            fallback_state["messages"] = [AIMessage(content=fallback_message)]
            fallback_state["next_question"] = fallback_message
            fallback_state["collected_data"]["_meta"]["current_phase"] = "background"
            fallback_state["collected_data"]["_meta"]["next_question"] = fallback_message
            fallback_state["error"] = str(exc)
            await self._graph.aupdate_state(config, fallback_state)

        state = await self.get_state(session_id)
        if state is None:
            raise RuntimeError("Unable to initialize intake session state")
        return _agent_response_from_state(state)

    async def process_message(self, session_id: str, message: str) -> dict[str, Any]:
        await self.log_execution(
            "process_message",
            {"session_id": session_id, "message_length": len(message or "")},
        )

        state = await self.get_state(session_id)
        if state is None:
            raise ValueError("Session state not found")
        if state["is_complete"]:
            return _agent_response_from_state(state)

        updated_state = copy.deepcopy(state)
        updated_state["messages"] = [*updated_state["messages"], HumanMessage(content=message.strip())]
        updated_state["next_question"] = None
        updated_state["error"] = None

        config = self._config(session_id)
        try:
            await self._graph.ainvoke(updated_state, config=config)
        except Exception as exc:
            fallback_message = await self.handle_error(
                exc,
                {"session_id": session_id, "action": "process_message"},
            )
            failed_state = copy.deepcopy(updated_state)
            failed_state["messages"] = [*failed_state["messages"], AIMessage(content=fallback_message)]
            failed_state["next_question"] = fallback_message
            failed_state["error"] = str(exc)
            failed_state["collected_data"]["_meta"]["next_question"] = fallback_message
            await self._graph.aupdate_state(config, failed_state)

        final_state = await self.get_state(session_id)
        if final_state is None:
            raise RuntimeError("Unable to load updated intake session state")
        return _agent_response_from_state(final_state)

    async def get_state(self, session_id: str) -> IntakeState | None:
        snapshot = await self._graph.aget_state(self._config(session_id))
        if not snapshot.values:
            return None
        return _normalize_state(cast(dict[str, Any], snapshot.values))

    async def restore_state(self, state: IntakeState) -> None:
        normalized_state = _normalize_state(state)
        await self._graph.aupdate_state(self._config(normalized_state["session_id"]), normalized_state)


_intake_agent = IntakeAgent()


async def start_intake_session(
    student_id: str,
    session_id: str,
    language: str = "en",
    pre_survey: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return await _intake_agent.start_session(
        student_id=student_id,
        session_id=session_id,
        language=language,
        pre_survey=pre_survey,
    )


async def process_student_message(session_id: str, message: str) -> dict[str, Any]:
    return await _intake_agent.process_message(session_id=session_id, message=message)


async def get_session_state(session_id: str) -> IntakeState | None:
    return await _intake_agent.get_state(session_id=session_id)


async def restore_session_state(state: IntakeState) -> None:
    await _intake_agent.restore_state(state=state)


__all__ = [
    "DEFAULT_MAX_QUESTIONS",
    "IntakeState",
    "get_session_state",
    "process_student_message",
    "restore_session_state",
    "start_intake_session",
]
