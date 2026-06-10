from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from app.api.routes.auth import require_role
from app.models.user import User, UserRole

router = APIRouter()

AGENT_REGISTRY = [
    {
        "id": "A1", "name": "Consent Agent", "aim": "AIM1", "gap": "GAP1",
        "description": "DPDP Act 2023 compliant item-by-item consent collection",
        "status": "active",
    },
    {
        "id": "A2", "name": "Onboarding Agent", "aim": "AIM1", "gap": "GAP1",
        "description": "School and student onboarding flow orchestration",
        "status": "active",
    },
    {
        "id": "A3", "name": "Intake Agent", "aim": "AIM1", "gap": "GAP2",
        "description": "Multilingual (EN/HI) conversational intake via LangGraph StateGraph",
        "status": "active",
    },
    {
        "id": "A4", "name": "Psychometric Agent", "aim": "AIM1", "gap": "GAP2",
        "description": "Adaptive RIASEC + Big5 psychometric assessment",
        "status": "stub",
    },
    {
        "id": "A5", "name": "Academic Agent", "aim": "AIM1", "gap": "GAP2",
        "description": "Multi-board (CBSE/ICSE/State) academic score normalization",
        "status": "stub",
    },
    {
        "id": "A6", "name": "SES Agent", "aim": "AIM1", "gap": "GAP3",
        "description": "Socioeconomic status and location context enrichment",
        "status": "stub",
    },
    {
        "id": "A7", "name": "Profile Builder", "aim": "AIM1", "gap": "GAP2",
        "description": "Builds unified student profile vector from all data sources",
        "status": "active",
    },
    {
        "id": "A8", "name": "Career Ranker", "aim": "AIM1", "gap": "GAP4",
        "description": "PathScore formula: 0.4×aptitude + 0.35×psych + 0.25×context",
        "status": "active",
    },
    {
        "id": "A9", "name": "RAG Retriever", "aim": "AIM2", "gap": "GAP5",
        "description": "Semantic search over career cluster knowledge base (Qdrant)",
        "status": "active",
    },
    {
        "id": "A10", "name": "Ontology Agent", "aim": "AIM2", "gap": "GAP5",
        "description": "OWL/RDF rule engine for career constraint validation",
        "status": "active",
    },
    {
        "id": "A11", "name": "Explanation Agent", "aim": "AIM2", "gap": "GAP5",
        "description": "XAI synthesis: rule trace + feature attribution + contextual narrative",
        "status": "active",
    },
    {
        "id": "A11b", "name": "Explainability Verifier", "aim": "AIM2", "gap": "GAP5",
        "description": "LLM-based self-verification of generated explanations",
        "status": "active",
    },
    {
        "id": "A12", "name": "Report Agent", "aim": "AIM1", "gap": "GAP6",
        "description": "HTML/PDF career report generation via Jinja2 + WeasyPrint",
        "status": "active",
    },
    {
        "id": "A13", "name": "Counselor Review Agent", "aim": "AIM3", "gap": "GAP7",
        "description": "Counselor review queue and recommendation override workflow",
        "status": "active",
    },
    {
        "id": "A14", "name": "Fairness Monitor", "aim": "AIM3", "gap": "GAP8",
        "description": "4-axis fairness evaluation (SES, gender, location, board) with nightly snapshots and 8pt gap alert",
        "status": "active",
    },
    {
        "id": "A15", "name": "CDMSE Evaluator", "aim": "AIM3", "gap": "GAP8",
        "description": "25-item CDMSE pre/post survey with score computation and storage",
        "status": "active",
    },
    {
        "id": "A17", "name": "Fairness Snapshot Scheduler", "aim": "AIM3", "gap": "GAP8",
        "description": "Nightly fairness snapshot via POST /api/v1/admin/fairness-snapshot",
        "status": "active",
    },
    {
        "id": "A18", "name": "Post-Result Chat Agent", "aim": "AIM2", "gap": "GAP6",
        "description": "Bilingual (EN/HI) conversational follow-up after recommendations — Groq/HuggingFace LLM",
        "status": "active",
    },
]


@router.get("")
async def list_agents(
    _: User = Depends(require_role(UserRole.PLATFORM_ADMIN, UserRole.SCHOOL_ADMIN)),
):
    return {"agents": AGENT_REGISTRY, "total": len(AGENT_REGISTRY)}


@router.get("/{agent_id}")
async def get_agent(
    agent_id: str,
    _: User = Depends(require_role(UserRole.PLATFORM_ADMIN, UserRole.SCHOOL_ADMIN)),
):
    agent = next((a for a in AGENT_REGISTRY if a["id"] == agent_id), None)
    if not agent:
        raise HTTPException(status_code=404, detail=f"Agent {agent_id} not found")
    return agent
