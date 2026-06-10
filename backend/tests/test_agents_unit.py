"""Unit tests for CareerRanker (A10) and ProfileBuilderAgent (A7).

No database, no HTTP, no LLM calls — pure deterministic logic.
GROQ_API_KEY is intentionally left empty so _estimate_riasec_from_intake
falls back to keyword scoring without hitting the network.
"""
from __future__ import annotations

import os

import pytest

os.environ.setdefault("SECRET_KEY", "test-secret-key")
os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite://")
os.environ.setdefault("GROQ_API_KEY", "")

from app.ml.career_ranker import CareerRanker, StudentProfileInput


# ─── CareerRanker ─────────────────────────────────────────────────────────────

def _pcm_profile(**overrides) -> StudentProfileInput:
    base = StudentProfileInput(
        riasec_scores={"R": 0.5, "I": 0.8, "A": 0.2, "S": 0.3, "E": 0.4, "C": 0.5},
        big5_scores={"O": 0.7, "C": 0.6, "E": 0.5, "A": 0.5, "N": 0.4},
        academic_scores={"math": 85.0, "physics": 78.0, "chemistry": 72.0,
                         "biology": 0.0, "english": 80.0, "commerce": 0.0},
        stream="science_pcm",
        ses_level="medium",
        location_type="urban",
        interests=["programming", "software", "coding"],
        aspirations="software developer",
    )
    for k, v in overrides.items():
        object.__setattr__(base, k, v)
    return base


def _pcb_profile() -> StudentProfileInput:
    return StudentProfileInput(
        riasec_scores={"R": 0.3, "I": 0.7, "A": 0.2, "S": 0.7, "E": 0.3, "C": 0.4},
        big5_scores={"O": 0.6, "C": 0.6, "E": 0.5, "A": 0.7, "N": 0.4},
        academic_scores={"math": 65.0, "physics": 70.0, "chemistry": 68.0,
                         "biology": 85.0, "english": 75.0, "commerce": 0.0},
        stream="science_pcb",
        ses_level="medium",
        location_type="urban",
        interests=["biology", "medicine", "hospital"],
        aspirations="doctor",
    )


def _commerce_profile() -> StudentProfileInput:
    return StudentProfileInput(
        riasec_scores={"R": 0.2, "I": 0.3, "A": 0.3, "S": 0.4, "E": 0.8, "C": 0.7},
        big5_scores={"O": 0.5, "C": 0.7, "E": 0.7, "A": 0.5, "N": 0.3},
        academic_scores={"math": 70.0, "physics": 0.0, "chemistry": 0.0,
                         "biology": 0.0, "english": 78.0, "commerce": 82.0},
        stream="commerce",
        ses_level="medium",
        location_type="semi_urban",
        interests=["finance", "business", "accounting"],
        aspirations="ca",
    )


def test_pcm_student_ranks_cs_in_top2() -> None:
    ranker = CareerRanker()
    results = ranker.rank(_pcm_profile(), top_k=5)
    top2_clusters = {r.cluster for r in results[:2]}
    assert "Computer Science · Systems" in top2_clusters


def test_pcb_student_ranks_medical_in_top2() -> None:
    ranker = CareerRanker()
    results = ranker.rank(_pcb_profile(), top_k=5)
    top2_clusters = {r.cluster for r in results[:2]}
    assert "Medical · NEET pathway" in top2_clusters or "Biomedical & Life Sciences" in top2_clusters


def test_commerce_student_ranks_commerce_finance_first() -> None:
    ranker = CareerRanker()
    results = ranker.rank(_commerce_profile(), top_k=5)
    assert results[0].cluster == "Commerce & Finance"


def test_aspiration_match_gives_cs_top_score() -> None:
    ranker = CareerRanker()
    # student explicitly says "software developer" — aspiration bonus of +0.20
    profile = _pcm_profile(aspirations="software developer")
    results = ranker.rank(profile, top_k=12)
    cs_rec = next(r for r in results if r.cluster == "Computer Science · Systems")
    assert cs_rec.score_b > 0.5, "Aspiration match should push score_b above 0.5"


def test_undecided_stream_gets_care_loop_discount() -> None:
    ranker = CareerRanker()
    decided = _pcm_profile()
    undecided = _pcm_profile(stream="undecided")

    decided_results = {r.cluster: r.path_score for r in ranker.rank(decided, top_k=12)}
    undecided_results = {r.cluster: r.path_score for r in ranker.rank(undecided, top_k=12)}

    for cluster in decided_results:
        # _care_loop multiplies by 0.9 for undecided stream
        assert undecided_results[cluster] <= decided_results[cluster] + 0.001


def test_confidence_band_thresholds() -> None:
    ranker = CareerRanker()
    assert ranker._determine_confidence_band(0.80) == "high"
    assert ranker._determine_confidence_band(0.75) == "high"
    assert ranker._determine_confidence_band(0.74) == "medium"
    assert ranker._determine_confidence_band(0.60) == "medium"
    assert ranker._determine_confidence_band(0.59) == "watch"
    assert ranker._determine_confidence_band(0.45) == "watch"
    assert ranker._determine_confidence_band(0.44) == "low"


def test_rank_returns_correct_count_and_ordering() -> None:
    ranker = CareerRanker()
    results = ranker.rank(_pcm_profile(), top_k=5)
    assert len(results) == 5
    scores = [r.path_score for r in results]
    assert scores == sorted(scores, reverse=True), "Results must be sorted by descending path_score"
    for i, rec in enumerate(results, start=1):
        assert rec.rank == i


def test_all_results_have_required_fields() -> None:
    ranker = CareerRanker()
    results = ranker.rank(_pcm_profile(), top_k=3)
    for rec in results:
        assert rec.cluster
        assert 0.0 <= rec.path_score <= 1.0
        assert rec.confidence_band in ("high", "medium", "watch", "low")
        assert len(rec.sample_roles) > 0
        assert len(rec.entry_paths) > 0


# ─── ProfileBuilderAgent ──────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_normalise_extracts_interests_from_multiple_fields() -> None:
    from app.agents.aim1.profile_builder import ProfileBuilderAgent

    agent = ProfileBuilderAgent()
    intake = {
        "career_interests": "software engineering",
        "most_enjoyed_activity": "building apps",
        "hobbies": ["reading", "chess"],
        "extra_curricular_activities": ["coding club", "robotics"],
    }
    result = agent._normalise_intake_data(intake)
    combined = " ".join(result["interests"]).lower()
    assert "software engineering" in combined
    assert "building apps" in combined
    assert "coding club" in combined


@pytest.mark.asyncio
async def test_stream_inferred_pcm_from_favourite_subjects() -> None:
    from app.agents.aim1.profile_builder import ProfileBuilderAgent

    agent = ProfileBuilderAgent()
    result = agent._normalise_intake_data({"favourite_subjects": "Physics Maths Chemistry"})
    assert result["stream"] == "science_pcm"


@pytest.mark.asyncio
async def test_stream_inferred_pcb_from_favourite_subjects() -> None:
    from app.agents.aim1.profile_builder import ProfileBuilderAgent

    agent = ProfileBuilderAgent()
    result = agent._normalise_intake_data({"favourite_subjects": "Biology Physics Chemistry"})
    assert result["stream"] == "science_pcb"


@pytest.mark.asyncio
async def test_stream_inferred_commerce_from_favourite_subjects() -> None:
    from app.agents.aim1.profile_builder import ProfileBuilderAgent

    agent = ProfileBuilderAgent()
    result = agent._normalise_intake_data({"favourite_subjects": "Commerce Accounts Economics"})
    assert result["stream"] == "commerce"


@pytest.mark.asyncio
async def test_ses_high_from_professional_occupation() -> None:
    from app.agents.aim1.profile_builder import ProfileBuilderAgent

    agent = ProfileBuilderAgent()
    result = agent._normalise_intake_data({"family_occupation": "My father is an engineer"})
    assert result["ses_level"] == "high"


@pytest.mark.asyncio
async def test_ses_low_from_financial_constraint() -> None:
    from app.agents.aim1.profile_builder import ProfileBuilderAgent

    agent = ProfileBuilderAgent()
    result = agent._normalise_intake_data({"constraints": "We cannot afford expensive college fees"})
    assert result["ses_level"] == "low"


@pytest.mark.asyncio
async def test_academic_scores_extracted_from_marks_year_n0() -> None:
    from app.agents.aim1.profile_builder import ProfileBuilderAgent

    agent = ProfileBuilderAgent()
    result = agent._normalise_intake_data({
        "marks_year_n0": "Math 90 Physics 82 Chemistry 75 English 85",
    })
    scores = result["academic_scores"]
    assert scores["math"] == 90.0
    assert scores["physics"] == 82.0
    assert scores["chemistry"] == 75.0
    assert scores["english"] == 85.0


@pytest.mark.asyncio
async def test_build_profile_grade11_no_stream_recommendation() -> None:
    from app.agents.aim1.profile_builder import ProfileBuilderAgent

    agent = ProfileBuilderAgent()
    result = await agent.build_profile(
        student_id="00000000-0000-0000-0000-000000000001",
        intake_data={
            "class_grade": "11",
            "career_interests": "programming",
            "stream": "science_pcm",
        },
    )
    assert result.profile_vector["stream_recommendation"] is None


@pytest.mark.asyncio
async def test_build_profile_grade9_returns_stream_recommendations() -> None:
    from app.agents.aim1.profile_builder import ProfileBuilderAgent

    agent = ProfileBuilderAgent()
    result = await agent.build_profile(
        student_id="00000000-0000-0000-0000-000000000002",
        intake_data={
            "class_grade": "9",
            "career_interests": "robotics engineering",
            "favourite_subjects": "Maths Physics",
            "marks_year_n0": "Math 85 Physics 80",
        },
    )
    recs = result.profile_vector["stream_recommendation"]
    assert recs is not None
    assert len(recs) == 4
    # PCM should rank first for a maths/physics student
    assert recs[0]["value"] == "science_pcm"


@pytest.mark.asyncio
async def test_build_profile_flags_gaps_for_minimal_data() -> None:
    from app.agents.aim1.profile_builder import ProfileBuilderAgent

    agent = ProfileBuilderAgent()
    result = await agent.build_profile(
        student_id="00000000-0000-0000-0000-000000000003",
        intake_data={"class_grade": "11"},  # intentionally minimal
    )
    assert "riasec_estimated_from_intake" in result.gaps_flagged
    assert "big5_default" in result.gaps_flagged
    assert "no_academic_data" in result.gaps_flagged


@pytest.mark.asyncio
async def test_build_profile_confidence_is_bounded() -> None:
    from app.agents.aim1.profile_builder import ProfileBuilderAgent

    agent = ProfileBuilderAgent()
    # Minimal data → many gaps → low confidence
    sparse = await agent.build_profile(
        student_id="00000000-0000-0000-0000-000000000004",
        intake_data={"class_grade": "11"},
    )
    assert 0.3 <= sparse.confidence_score <= 0.95

    # Rich data → fewer gaps → higher confidence
    rich = await agent.build_profile(
        student_id="00000000-0000-0000-0000-000000000005",
        intake_data={
            "class_grade": "12",
            "stream": "science_pcm",
            "career_interests": "software development",
            "family_occupation": "engineer",
            "location_type": "urban",
            "marks_year_n0": "Math 88 Physics 82 English 79",
        },
        psychometric_data={
            "riasec_scores": {"R": 0.5, "I": 0.8, "A": 0.3, "S": 0.3, "E": 0.4, "C": 0.5},
            "big5_scores": {"O": 0.7, "C": 0.6, "E": 0.5, "A": 0.5, "N": 0.4},
        },
    )
    assert rich.confidence_score > sparse.confidence_score
