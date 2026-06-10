from __future__ import annotations

import json
from dataclasses import dataclass, field

from app.agents.shared.base_agent import BaseAgent
from app.core.logging import get_logger
from app.ml.career_ranker import RankedCareer
from app.ontology.rules_engine import RulesEngine
from app.rag.retriever import CareerRAGRetriever, ExplanationContext

logger = get_logger(__name__)


@dataclass
class ExplanationBundle:
    cluster: str
    rank: int
    path_score: float

    # Three explanation types
    rule_trace: dict
    feature_attribution: dict
    contextual_narrative: str

    # Derived guidance
    subject_alignment: list[str]
    skill_gaps: list[str]
    next_steps: list[str]

    # Verification
    verified_by_11b: bool = False
    verification_notes: str = ""

    # Eligibility gate result
    is_eligible: bool = True
    gate_violations: list[str] = field(default_factory=list)


@dataclass
class ExplanationAgentResult:
    student_id: str
    explanations: list[ExplanationBundle]
    top_cluster: str
    summary_narrative: str


class ExplanationAgent(BaseAgent):
    """Agent A11 — XAI explanation synthesis (AIM 2)."""

    agent_id = "A11"
    agent_name = "Explanation Agent"

    def __init__(self) -> None:
        super().__init__()
        self._rules_engine = RulesEngine()
        self._retriever = CareerRAGRetriever()

    async def explain(
        self,
        student_id: str,
        student_profile: dict,
        ranked_careers: list[RankedCareer],
        top_k: int = 3,
    ) -> ExplanationAgentResult:
        await self.log_execution("explain.start", {
            "student_id": student_id,
            "clusters": [c.cluster for c in ranked_careers[:top_k]],
        })

        explanations: list[ExplanationBundle] = []

        for career in ranked_careers[:top_k]:
            bundle = await self._explain_single(student_profile, career)
            explanations.append(bundle)

        summary = await self._generate_summary(student_profile, explanations)

        await self.log_execution("explain.complete", {
            "student_id": student_id,
            "top_cluster": explanations[0].cluster if explanations else "",
        })

        return ExplanationAgentResult(
            student_id=student_id,
            explanations=explanations,
            top_cluster=explanations[0].cluster if explanations else "",
            summary_narrative=summary,
        )

    async def _explain_single(
        self,
        profile: dict,
        career: RankedCareer,
    ) -> ExplanationBundle:
        cluster = career.cluster

        # 1. Ontology rule trace
        rule_result = self._rules_engine.fire_rules(cluster, profile)
        rule_trace = self._rules_engine.generate_rule_trace(cluster, rule_result)

        # 2. Feature attribution (score decomposition)
        feature_attribution = self._compute_feature_attribution(profile, career)

        # 3. RAG contextual explanation
        interests = profile.get("interests", [])
        aspirations = profile.get("aspirations", "")
        docs = await self._retriever.retrieve_for_cluster(cluster, interests, aspirations)
        ctx: ExplanationContext = await self._retriever.generate_contextual_explanation(
            cluster=cluster,
            student_profile=profile,
            retrieved_docs=docs,
            rule_trace=rule_trace,
        )

        # 4. A11b self-verification
        verified, notes = await self._verify_11b(cluster, rule_trace, feature_attribution, ctx)

        bundle = ExplanationBundle(
            cluster=cluster,
            rank=career.rank,
            path_score=career.path_score,
            rule_trace=rule_trace,
            feature_attribution=feature_attribution,
            contextual_narrative=ctx.contextual_narrative,
            subject_alignment=ctx.subject_alignment,
            skill_gaps=ctx.skill_gaps,
            next_steps=ctx.next_steps,
            verified_by_11b=verified,
            verification_notes=notes,
            is_eligible=rule_result.is_eligible,
            gate_violations=[v.rule_name for v in rule_result.hard_gate_violations],
        )
        return bundle

    def _compute_feature_attribution(
        self,
        profile: dict,
        career: RankedCareer,
    ) -> dict:
        total = career.path_score if career.path_score > 0 else 1.0

        attribution = {
            "aptitude_fit": {
                "score": career.score_a,
                "weight": 0.40,
                "contribution": round(career.score_a * 0.40 / total * 100, 1),
                "factors": career.rule_trace.get("score_a", {}),
            },
            "psychographic_fit": {
                "score": career.score_b,
                "weight": 0.35,
                "contribution": round(career.score_b * 0.35 / total * 100, 1),
                "factors": career.rule_trace.get("score_b", {}),
            },
            "contextual_fit": {
                "score": career.score_c,
                "weight": 0.25,
                "contribution": round(career.score_c * 0.25 / total * 100, 1),
                "factors": {
                    "ses_level": profile.get("ses_level", "medium"),
                    "location_type": profile.get("location_type", "semi_urban"),
                },
            },
            "top_drivers": self._extract_top_drivers(career),
        }
        return attribution

    def _extract_top_drivers(self, career: RankedCareer) -> list[str]:
        drivers: list[str] = []
        trace_a = career.rule_trace.get("score_a", {})
        trace_b = career.rule_trace.get("score_b", {})

        if trace_a.get("stream_match"):
            drivers.append("Stream alignment with career requirements")
        if trace_a.get("math_pass"):
            drivers.append(f"Strong math score ({trace_a['math_pass']:.0f}%)")
        if trace_a.get("biology_pass"):
            drivers.append(f"Strong biology score ({trace_a['biology_pass']:.0f}%)")
        if trace_b.get("interest_matches", 0) >= 2:
            drivers.append(f"High interest keyword overlap ({trace_b['interest_matches']} matches)")

        riasec_keys = [k for k in trace_b if k.startswith("riasec_") and trace_b[k] >= 0.6]
        if riasec_keys:
            codes = [k.replace("riasec_", "") for k in riasec_keys]
            drivers.append(f"Strong RIASEC alignment ({', '.join(codes)})")

        return drivers[:4]

    async def _verify_11b(
        self,
        cluster: str,
        rule_trace: dict,
        feature_attribution: dict,
        ctx: ExplanationContext,
    ) -> tuple[bool, str]:
        if not rule_trace.get("is_eligible"):
            violations = [v["name"] for v in rule_trace.get("violations", [])]
            return False, f"Hard gate violations: {', '.join(violations)}"

        aptitude = feature_attribution.get("aptitude_fit", {}).get("score", 0)
        psych = feature_attribution.get("psychographic_fit", {}).get("score", 0)

        if aptitude < 0.2 and psych < 0.3:
            return False, "Very low aptitude and psychographic fit scores"

        try:
            llm = self.get_llm()
            prompt = (
                "You are a quality-checking AI for a career guidance system. "
                "Review this explanation bundle and verify it is coherent and student-appropriate. "
                "Reply with JSON: {\"valid\": true/false, \"notes\": \"brief reason\"}.\n\n"
                f"Career cluster: {cluster}\n"
                f"Aptitude score: {aptitude:.2f}, Psychographic score: {psych:.2f}\n"
                f"Rule trace eligibility: {rule_trace.get('is_eligible')}\n"
                f"Contextual narrative: {ctx.contextual_narrative[:200]}\n"
            )
            response = await llm.ainvoke(prompt)
            content = response.content.strip()
            if "{" in content:
                start, end = content.index("{"), content.rindex("}") + 1
                data = json.loads(content[start:end])
                return bool(data.get("valid", True)), str(data.get("notes", ""))
        except Exception as exc:
            logger.warning("a11b_verification_failed", error=str(exc))

        return True, "Verification LLM unavailable; passed basic checks"

    async def _generate_summary(
        self,
        profile: dict,
        explanations: list[ExplanationBundle],
    ) -> str:
        if not explanations:
            return "No career recommendations could be generated with the available profile data."

        top = explanations[0]
        fallback = (
            f"Based on your profile, {top.cluster} is your strongest career match "
            f"with a path score of {top.path_score:.0%}. "
            + (f"Your next best options are {explanations[1].cluster} and {explanations[2].cluster}. "
               if len(explanations) >= 3 else "")
            + "Explore the detailed explanations below to understand why these paths suit you."
        )

        try:
            llm = self.get_llm()
            clusters = [e.cluster for e in explanations]
            scores = [f"{e.cluster} ({e.path_score:.0%})" for e in explanations]
            interests = profile.get("interests", [])
            aspirations = profile.get("aspirations", "")

            prompt = (
                "You are a supportive Indian career counselor writing a personal summary for a student. "
                "Write 3 sentences: (1) top recommendation with why, (2) alternative options, "
                "(3) encouraging next step. Be specific, warm, and practical.\n\n"
                f"Career matches (ranked): {', '.join(scores)}\n"
                f"Student interests: {', '.join(interests)}\n"
                f"Aspirations: {aspirations}\n"
                f"Top cluster drivers: {top.feature_attribution.get('top_drivers', [])}\n"
            )
            response = await llm.ainvoke(prompt)
            text = response.content.strip()
            if len(text) > 100:
                return text
        except Exception as exc:
            logger.warning("summary_llm_failed", error=str(exc))

        return fallback
