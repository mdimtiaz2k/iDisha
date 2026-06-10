"""
AIM-1 Pipeline Supervisor — orchestrates the profile-build pipeline via LangGraph.

Pipeline: load_intake → build_profile → rank_careers → explain → done
Each node receives the full PipelineState and returns a partial update.
"""
from __future__ import annotations

from typing import Any, TypedDict

from langgraph.graph import END, StateGraph

from app.core.logging import get_logger

logger = get_logger(__name__)


class PipelineState(TypedDict, total=False):
    # Inputs
    student_id: str
    intake_data: dict
    psychometric_data: dict | None

    # Intermediate
    profile_result: Any          # StudentProfileResult
    ranked_careers: list[Any]    # list[RankedCareer]
    explanation_result: Any      # ExplanationResult

    # Outputs
    error: str | None
    completed_steps: list[str]


# ─── Node implementations ────────────────────────────────────────────────────

async def node_build_profile(state: PipelineState) -> dict:
    from app.agents.aim1.profile_builder import ProfileBuilderAgent
    try:
        agent = ProfileBuilderAgent()
        result = await agent.build_profile(
            student_id=state["student_id"],
            intake_data=state.get("intake_data", {}),
            psychometric_data=state.get("psychometric_data"),
        )
        steps = list(state.get("completed_steps") or [])
        steps.append("build_profile")
        return {"profile_result": result, "completed_steps": steps, "error": None}
    except Exception as exc:
        logger.exception("pipeline_node_error", node="build_profile", error=str(exc))
        return {"error": f"build_profile failed: {exc}"}


async def node_rank_careers(state: PipelineState) -> dict:
    from app.ml.career_ranker import CareerRanker, StudentProfileInput
    try:
        if state.get("error"):
            return {}
        profile = state["profile_result"]
        pv = profile.profile_vector
        ranker_input = StudentProfileInput(
            riasec_scores=profile.riasec_scores,
            big5_scores=profile.big5_scores,
            academic_scores=profile.academic_scores,
            stream=pv.get("stream"),
            ses_level=pv.get("ses_level"),
            location_type=pv.get("location_type"),
            interests=pv.get("interests", []),
            aspirations=pv.get("aspirations", ""),
        )
        ranked = CareerRanker().rank(ranker_input, top_k=5)
        steps = list(state.get("completed_steps") or [])
        steps.append("rank_careers")
        return {"ranked_careers": ranked, "completed_steps": steps}
    except Exception as exc:
        logger.exception("pipeline_node_error", node="rank_careers", error=str(exc))
        return {"error": f"rank_careers failed: {exc}"}


async def node_explain(state: PipelineState) -> dict:
    from app.agents.aim2.explanation_agent import ExplanationAgent
    try:
        if state.get("error"):
            return {}
        result = await ExplanationAgent().explain(
            student_id=state["student_id"],
            student_profile=state["profile_result"].profile_vector,
            ranked_careers=state["ranked_careers"],
            top_k=3,
        )
        steps = list(state.get("completed_steps") or [])
        steps.append("explain")
        return {"explanation_result": result, "completed_steps": steps}
    except Exception as exc:
        logger.exception("pipeline_node_error", node="explain", error=str(exc))
        # Explanation failure is non-fatal — continue without explanations
        steps = list(state.get("completed_steps") or [])
        steps.append("explain_skipped")
        return {"explanation_result": None, "completed_steps": steps}


def _should_continue(state: PipelineState) -> str:
    """Route to END immediately if a fatal error occurred."""
    return "end" if state.get("error") else "continue"


# ─── Graph construction ───────────────────────────────────────────────────────

def build_pipeline_graph() -> StateGraph:
    graph = StateGraph(PipelineState)

    graph.add_node("build_profile", node_build_profile)
    graph.add_node("rank_careers", node_rank_careers)
    graph.add_node("explain", node_explain)

    graph.set_entry_point("build_profile")

    graph.add_conditional_edges(
        "build_profile",
        _should_continue,
        {"continue": "rank_careers", "end": END},
    )
    graph.add_conditional_edges(
        "rank_careers",
        _should_continue,
        {"continue": "explain", "end": END},
    )
    graph.add_edge("explain", END)

    return graph.compile()


# Singleton compiled graph — created once on first import
_pipeline = build_pipeline_graph()


async def run_pipeline(
    student_id: str,
    intake_data: dict,
    psychometric_data: dict | None = None,
) -> PipelineState:
    """Run the full AIM-1 profile pipeline and return the final state."""
    initial: PipelineState = {
        "student_id": student_id,
        "intake_data": intake_data,
        "psychometric_data": psychometric_data,
        "completed_steps": [],
        "error": None,
    }
    logger.info("pipeline_start", student_id=student_id)
    final_state: PipelineState = await _pipeline.ainvoke(initial)
    logger.info(
        "pipeline_complete",
        student_id=student_id,
        steps=final_state.get("completed_steps"),
        error=final_state.get("error"),
    )
    return final_state
