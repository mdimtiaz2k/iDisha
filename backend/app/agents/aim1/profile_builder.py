from __future__ import annotations

import json
import re
from dataclasses import dataclass

from app.agents.shared.base_agent import BaseAgent
from app.core.logging import get_logger

logger = get_logger(__name__)


@dataclass
class StudentProfileResult:
    profile_vector: dict
    riasec_scores: dict[str, float]
    big5_scores: dict[str, float]
    academic_scores: dict[str, float]
    confidence_score: float
    gaps_flagged: list[str]


class ProfileBuilderAgent(BaseAgent):
    agent_id = "A7"
    agent_name = "Profile Builder"

    async def build_profile(
        self,
        student_id: str,
        intake_data: dict,
        psychometric_data: dict | None = None,
        academic_data: dict | None = None,
    ) -> StudentProfileResult:
        await self.log_execution("build_profile.start", {"student_id": student_id})

        # Normalise intake data from the intake agent's field schema
        normalised = self._normalise_intake_data(intake_data)

        gaps: list[str] = []

        riasec = psychometric_data.get("riasec_scores", {}) if psychometric_data else {}
        if not riasec:
            riasec = normalised.get("riasec_scores", {})
        if not riasec:
            riasec = await self._estimate_riasec_from_intake(normalised)
            gaps.append("riasec_estimated_from_intake")

        big5 = psychometric_data.get("big5_scores", {}) if psychometric_data else {}
        if not big5:
            big5 = {"O": 0.5, "C": 0.5, "E": 0.5, "A": 0.5, "N": 0.5}
            gaps.append("big5_default")

        academic = self._extract_academic_scores(normalised, academic_data)
        if not any(v > 0 for v in academic.values()):
            gaps.append("no_academic_data")

        ses_level = normalised.get("ses_level")
        if not ses_level:
            gaps.append("ses_unknown")

        stream = normalised.get("stream")
        if not stream:
            gaps.append("stream_unknown")

        completeness = 1.0 - (len(gaps) * 0.12)
        confidence = max(0.3, min(0.95, completeness))

        grade_str = str(normalised.get("class_grade") or intake_data.get("class_grade") or "")
        grade_num = int(re.search(r"\d+", grade_str).group()) if re.search(r"\d+", grade_str) else 0
        stream_recommendation = None
        if 8 <= grade_num <= 10:
            stream_recommendation = self._recommend_stream_for_lower_grade(riasec, academic, normalised)

        profile_vector = {
            "student_id": student_id,
            "riasec_scores": riasec,
            "big5_scores": big5,
            "academic_scores": academic,
            "stream": stream,
            "ses_level": ses_level,
            "interests": normalised.get("interests", []),
            "aspirations": normalised.get("aspirations", ""),
            "location_type": normalised.get("location_type") or intake_data.get("location_type"),
            "class_grade": grade_str,
            "stream_recommendation": stream_recommendation,
        }

        await self.log_execution("build_profile.complete", {
            "student_id": student_id,
            "confidence": confidence,
            "gaps": gaps,
        })

        return StudentProfileResult(
            profile_vector=profile_vector,
            riasec_scores=riasec,
            big5_scores=big5,
            academic_scores=academic,
            confidence_score=confidence,
            gaps_flagged=gaps,
        )

    async def _estimate_riasec_from_intake(self, intake_data: dict) -> dict[str, float]:
        interests = " ".join(intake_data.get("interests", [])).lower()
        aspirations = intake_data.get("aspirations", "").lower()
        combined = interests + " " + aspirations

        # Keyword-based RIASEC estimation (LLM call optional)
        r_kw = ["build", "repair", "machine", "technical", "hardware", "electrical", "mechanical", "hands-on"]
        i_kw = ["research", "analyze", "investigate", "science", "math", "data", "problem", "logic", "programming"]
        a_kw = ["creative", "art", "design", "music", "write", "drama", "literature", "express"]
        s_kw = ["help", "teach", "community", "people", "counsel", "social", "care", "support"]
        e_kw = ["lead", "business", "manage", "sell", "entrepreneur", "start", "organize", "strategy"]
        c_kw = ["organize", "plan", "detail", "accounts", "finance", "systematic", "precise", "data entry"]

        def score_for(keywords: list[str]) -> float:
            hits = sum(1 for kw in keywords if kw in combined)
            return min(1.0, 0.3 + hits * 0.1)

        riasec = {
            "R": score_for(r_kw),
            "I": score_for(i_kw),
            "A": score_for(a_kw),
            "S": score_for(s_kw),
            "E": score_for(e_kw),
            "C": score_for(c_kw),
        }

        try:
            llm = self.get_llm()
            prompt = (
                "You are an expert psychologist. Analyze this student's interests and aspirations and "
                "estimate their RIASEC scores (Realistic, Investigative, Artistic, Social, Enterprising, "
                "Conventional) as floats between 0 and 1. "
                "Return ONLY a JSON object with keys R, I, A, S, E, C.\n\n"
                f"Student profile:\nInterests: {intake_data.get('interests', [])}\n"
                f"Aspirations: {intake_data.get('aspirations', '')}\n"
                f"Favourite subjects: {intake_data.get('favourite_subjects', [])}"
            )
            response = await llm.ainvoke(prompt)
            content = response.content.strip()
            if "{" in content:
                start = content.index("{")
                end = content.rindex("}") + 1
                llm_riasec = json.loads(content[start:end])
                if all(k in llm_riasec for k in ["R", "I", "A", "S", "E", "C"]):
                    riasec = {k: float(v) for k, v in llm_riasec.items()}
        except Exception as exc:
            logger.warning("riasec_llm_estimation_failed", error=str(exc))

        return riasec

    def _normalise_intake_data(self, intake_data: dict) -> dict:
        """Map intake agent's field schema to the keys expected by this agent."""
        out = dict(intake_data)

        # ── interests list ────────────────────────────────────────────────
        interests: list[str] = []
        if intake_data.get("career_interests"):
            interests.append(str(intake_data["career_interests"]))
        if intake_data.get("most_enjoyed_activity"):
            interests.append(str(intake_data["most_enjoyed_activity"]))
        if intake_data.get("hobbies"):
            raw = intake_data["hobbies"]
            interests.extend(raw if isinstance(raw, list) else [str(raw)])
        if intake_data.get("extra_curricular_activities"):
            raw = intake_data["extra_curricular_activities"]
            interests.extend(raw if isinstance(raw, list) else [str(raw)])
        if intake_data.get("interests"):
            raw = intake_data["interests"]
            interests.extend(raw if isinstance(raw, list) else [str(raw)])
        out["interests"] = interests

        # ── aspirations string ────────────────────────────────────────────
        if not out.get("aspirations"):
            out["aspirations"] = str(intake_data.get("career_interests") or intake_data.get("most_enjoyed_activity") or "")

        # ── favourite_subjects as list ────────────────────────────────────
        fav_raw = intake_data.get("favourite_subjects", "")
        if isinstance(fav_raw, str) and fav_raw:
            out["favourite_subjects"] = [s.strip() for s in fav_raw.replace(",", " ").split() if len(s.strip()) > 2]
        elif isinstance(fav_raw, list):
            out["favourite_subjects"] = fav_raw

        # ── academic_scores from marks ranges ────────────────────────────
        def _range_to_float(val) -> float:
            if val is None:
                return 0.0
            try:
                return min(100.0, max(0.0, float(str(val).split("-")[0].strip())))
            except (ValueError, TypeError):
                return 0.0

        def _extract_subject_from_year_marks(year_str: str, subject_keywords: list[str]) -> float:
            """Parse a free-text year marks string like 'Math 75 Science 70 English 80' and find subject score."""
            if not year_str:
                return 0.0
            lower = year_str.lower()
            for keyword in subject_keywords:
                idx = lower.find(keyword)
                if idx != -1:
                    numbers = re.findall(r"\d{1,3}", year_str[idx:idx + 30])
                    if numbers:
                        return min(100.0, max(0.0, float(numbers[0])))
            return 0.0

        if not intake_data.get("academic_scores"):
            # Try new multi-year fields first (marks_year_n0 = most recent year)
            yr0 = intake_data.get("marks_year_n0", "")
            yr1 = intake_data.get("marks_year_n1", "")
            yr2 = intake_data.get("marks_year_n2", "")

            def _avg_subject(keywords: list[str]) -> float:
                vals = [
                    _extract_subject_from_year_marks(yr, keywords)
                    for yr in (yr0, yr1, yr2)
                    if yr
                ]
                vals = [v for v in vals if v > 0]
                return round(sum(vals) / len(vals), 1) if vals else 0.0

            if yr0 or yr1 or yr2:
                out["academic_scores"] = {
                    "math": _avg_subject(["math", "maths", "mathematics"]),
                    "physics": _avg_subject(["physics", "science"]),
                    "chemistry": _avg_subject(["chemistry", "chem"]),
                    "biology": _avg_subject(["biology", "bio"]),
                    "english": _avg_subject(["english"]),
                    "commerce": _avg_subject(["commerce", "accounts", "economics"]),
                }
            else:
                # Fallback: legacy single-year marks fields
                out["academic_scores"] = {
                    "math": _range_to_float(intake_data.get("math_marks_range")),
                    "physics": _range_to_float(intake_data.get("science_marks_range")),
                    "chemistry": _range_to_float(intake_data.get("science_marks_range")),
                    "biology": _range_to_float(intake_data.get("biology_marks_range")),
                    "english": _range_to_float(intake_data.get("english_marks_range")),
                    "commerce": _range_to_float(intake_data.get("commerce_marks_range")),
                }

        # ── stream inference from favourite_subjects ──────────────────────
        if not out.get("stream"):
            fav_lower = (fav_raw if isinstance(fav_raw, str) else " ".join(fav_raw or [])).lower()
            has_physics = "physics" in fav_lower
            has_maths = "math" in fav_lower or "maths" in fav_lower
            has_biology = "biology" in fav_lower or "bio" in fav_lower
            has_commerce = "commerce" in fav_lower or "account" in fav_lower or "economics" in fav_lower
            if has_physics and has_maths and not has_biology:
                out["stream"] = "science_pcm"
            elif has_physics and has_biology:
                out["stream"] = "science_pcb"
            elif has_commerce:
                out["stream"] = "commerce"
            elif any(w in fav_lower for w in ["history", "geography", "political", "literature", "hindi", "english"]):
                out["stream"] = "arts"

        # ── SES level from family context ─────────────────────────────────
        if not out.get("ses_level"):
            occ = str(intake_data.get("family_occupation") or "").lower()
            constraints = str(intake_data.get("constraints") or intake_data.get("concerns") or "").lower()
            if any(w in occ for w in ["doctor", "engineer", "lawyer", "professor", "manager", "business"]):
                out["ses_level"] = "high"
            elif any(w in constraints for w in ["afford", "fee", "cost", "financial", "money", "scholarship"]):
                out["ses_level"] = "low"
            elif any(w in occ for w in ["teacher", "clerk", "officer", "nurse", "shopkeeper"]):
                out["ses_level"] = "medium"
            else:
                out["ses_level"] = "medium"

        return out

    def _recommend_stream_for_lower_grade(
        self,
        riasec: dict[str, float],
        academic: dict[str, float],
        intake_data: dict,
    ) -> list[dict]:
        """For students in grades 8–10, return ranked stream recommendations for Class 11."""
        math = academic.get("math", 0.0)
        physics = academic.get("physics", 0.0)
        biology = academic.get("biology", 0.0)
        english = academic.get("english", 0.0)
        commerce = academic.get("commerce", 0.0)

        r = riasec.get("R", 0.3)
        i_score = riasec.get("I", 0.3)
        a = riasec.get("A", 0.3)
        s = riasec.get("S", 0.3)
        e = riasec.get("E", 0.3)
        c = riasec.get("C", 0.3)

        interests_str = " ".join(intake_data.get("interests", [])).lower()
        aspirations_str = intake_data.get("aspirations", "").lower()
        combined = interests_str + " " + aspirations_str

        # Science PCM score
        pcm_score = (
            (math / 100) * 0.4
            + (physics / 100) * 0.3
            + (r + i_score) * 0.15
            + (0.15 if any(w in combined for w in ["engineer", "physics", "math", "tech", "coding", "robot"]) else 0)
        )

        # Science PCB score
        pcb_score = (
            (biology / 100) * 0.4
            + (physics / 100) * 0.2
            + (i_score + s) * 0.15
            + (0.15 if any(w in combined for w in ["doctor", "medicine", "biology", "health", "research"]) else 0)
        )

        # Commerce score
        commerce_score = (
            (math / 100) * 0.2
            + (commerce / 100) * 0.2
            + (e + c) * 0.3
            + (0.15 if any(w in combined for w in ["business", "finance", "account", "entrepreneur", "money"]) else 0)
        )

        # Arts score
        arts_score = (
            (english / 100) * 0.2
            + (a + s) * 0.35
            + (0.15 if any(w in combined for w in ["art", "design", "write", "creative", "law", "social", "media"]) else 0)
        )

        streams = [
            {
                "stream": "Science (PCM)",
                "value": "science_pcm",
                "score": round(min(1.0, pcm_score), 3),
                "rationale": "Strong in Math & Physics with technical/engineering interests.",
                "sample_paths": ["Engineering (JEE)", "Architecture (NATA)", "B.Sc Physics/Maths"],
            },
            {
                "stream": "Science (PCB)",
                "value": "science_pcb",
                "score": round(min(1.0, pcb_score), 3),
                "rationale": "Strong in Biology with interest in health and life sciences.",
                "sample_paths": ["Medicine (NEET)", "Pharmacy", "B.Sc Biology/Biotech"],
            },
            {
                "stream": "Commerce",
                "value": "commerce",
                "score": round(min(1.0, commerce_score), 3),
                "rationale": "Business, finance, and entrepreneurial orientation.",
                "sample_paths": ["CA / CMA", "BBA", "B.Com + MBA"],
            },
            {
                "stream": "Arts & Humanities",
                "value": "arts",
                "score": round(min(1.0, arts_score), 3),
                "rationale": "Creative, social, or language-oriented strengths.",
                "sample_paths": ["BA (English / History / Pol. Sci.)", "Law (CLAT)", "Mass Communication"],
            },
        ]
        streams.sort(key=lambda x: x["score"], reverse=True)
        return streams

    def _extract_academic_scores(self, intake_data: dict, academic_data: dict | None) -> dict[str, float]:
        scores: dict[str, float] = {
            "math": 0.0, "physics": 0.0, "chemistry": 0.0,
            "biology": 0.0, "english": 0.0, "commerce": 0.0,
        }

        if academic_data:
            for subject, value in academic_data.items():
                if subject in scores:
                    scores[subject] = float(value)

        raw = intake_data.get("academic_scores", {})
        for subject, value in raw.items():
            key = subject.lower().strip()
            if key in scores:
                try:
                    scores[key] = float(value)
                except (ValueError, TypeError):
                    pass

        return scores
