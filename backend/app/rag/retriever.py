from __future__ import annotations

from dataclasses import dataclass, field

from app.agents.shared.base_agent import BaseAgent
from app.core.logging import get_logger
from app.rag.qdrant_setup import semantic_search

logger = get_logger(__name__)


@dataclass
class RetrievedContext:
    cluster: str
    description: str
    sample_roles: list[str]
    entry_paths: list[str]
    key_skills: list[str]
    related_subjects: list[str]
    score: float
    raw_payload: dict = field(default_factory=dict)


@dataclass
class ExplanationContext:
    retrieved_docs: list[RetrievedContext]
    contextual_narrative: str
    subject_alignment: list[str]
    skill_gaps: list[str]
    next_steps: list[str]


class CareerRAGRetriever(BaseAgent):
    agent_id = "A9"
    agent_name = "RAG Retriever"

    async def retrieve_for_cluster(
        self,
        cluster: str,
        student_interests: list[str],
        aspirations: str,
        top_k: int = 3,
    ) -> list[RetrievedContext]:
        query = f"{cluster} career {' '.join(student_interests)} {aspirations}"
        raw = await semantic_search(query, top_k=top_k, filter_cluster=cluster)

        if not raw:
            raw = await semantic_search(query, top_k=top_k)

        results: list[RetrievedContext] = []
        for hit in raw:
            p = hit["payload"]
            results.append(RetrievedContext(
                cluster=p.get("cluster", cluster),
                description=p.get("description", ""),
                sample_roles=p.get("sample_roles", []),
                entry_paths=p.get("entry_paths", []),
                key_skills=p.get("key_skills", []),
                related_subjects=p.get("related_subjects", []),
                score=hit["score"],
                raw_payload=p,
            ))
        return results

    async def generate_contextual_explanation(
        self,
        cluster: str,
        student_profile: dict,
        retrieved_docs: list[RetrievedContext],
        rule_trace: dict,
    ) -> ExplanationContext:
        await self.log_execution("generate_explanation.start", {"cluster": cluster})

        interests = student_profile.get("interests", [])
        aspirations = student_profile.get("aspirations", "")
        academic_scores = student_profile.get("academic_scores", {})
        stream = student_profile.get("stream", "")

        doc = retrieved_docs[0] if retrieved_docs else None

        subject_alignment: list[str] = []
        if doc:
            for subj in doc.related_subjects:
                score_key = subj.lower().replace(" ", "_")
                score = academic_scores.get(score_key, 0)
                if score >= 60:
                    subject_alignment.append(f"{subj} ({score:.0f}%)")

        skill_gaps: list[str] = []
        if doc:
            for skill in doc.key_skills[:3]:
                skill_gaps.append(f"Build {skill} through projects or online courses")

        next_steps: list[str] = []
        if doc:
            for path in doc.entry_paths[:2]:
                next_steps.append(path)

        narrative = await self._generate_narrative_llm(
            cluster=cluster,
            interests=interests,
            aspirations=aspirations,
            stream=stream,
            doc=doc,
            rule_trace=rule_trace,
        )

        await self.log_execution("generate_explanation.complete", {"cluster": cluster})
        return ExplanationContext(
            retrieved_docs=retrieved_docs,
            contextual_narrative=narrative,
            subject_alignment=subject_alignment,
            skill_gaps=skill_gaps,
            next_steps=next_steps,
        )

    async def _generate_narrative_llm(
        self,
        cluster: str,
        interests: list[str],
        aspirations: str,
        stream: str,
        doc: RetrievedContext | None,
        rule_trace: dict,
    ) -> str:
        fallback = (
            f"Based on your interests in {', '.join(interests[:3]) or 'various areas'} "
            f"and your aspiration to {aspirations or 'explore career options'}, "
            f"{cluster} appears to be a strong fit for you. "
        )
        if doc:
            fallback += (
                f"This field offers roles like {', '.join(doc.sample_roles[:2])}. "
                f"Your {stream or 'current'} stream aligns well with the entry requirements."
            )

        try:
            llm = self.get_llm()
            roles_str = ", ".join(doc.sample_roles[:3]) if doc else cluster
            paths_str = "; ".join(doc.entry_paths[:2]) if doc else "standard graduation path"
            prompt = (
                "You are a supportive Indian career counselor. Write a 2-3 sentence contextual "
                "explanation (in English) for why this career cluster fits this student. "
                "Be encouraging, specific, and mention concrete next steps.\n\n"
                f"Career cluster: {cluster}\n"
                f"Student interests: {', '.join(interests)}\n"
                f"Aspirations: {aspirations}\n"
                f"Stream: {stream}\n"
                f"Sample roles: {roles_str}\n"
                f"Entry paths: {paths_str}\n"
                f"Score factors: {rule_trace}\n\n"
                "Write only the narrative, no headers or bullets."
            )
            response = await llm.ainvoke(prompt)
            text = response.content.strip()
            if len(text) > 50:
                return text
        except Exception as exc:
            logger.warning("narrative_llm_failed", error=str(exc))

        return fallback
