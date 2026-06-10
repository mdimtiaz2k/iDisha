from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, field_serializer


class ProfileBuildRequest(BaseModel):
    student_id: str
    force_rebuild: bool = False


class AcademicScoresSchema(BaseModel):
    math: float = 0.0
    physics: float = 0.0
    chemistry: float = 0.0
    biology: float = 0.0
    english: float = 0.0
    commerce: float = 0.0


class StudentProfileResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    student_id: UUID
    profile_vector: dict
    riasec_scores: dict
    big5_scores: dict
    academic_scores: dict
    confidence_score: float
    gaps_flagged: list[str]
    built_by_agent: str
    version: int
    created_at: datetime
    updated_at: datetime

    @field_serializer("id", "student_id")
    def serialize_uuid(self, v: UUID) -> str:
        return str(v)


class RecommendationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    student_id: UUID
    career_cluster: str
    path_score: float
    score_a: float
    score_b: float
    score_c: float
    confidence_band: str
    rank: int
    sample_roles: list[str]
    entry_paths: list[str]
    explanation_rule_trace: dict | None = None
    explanation_features: dict | None = None
    explanation_contextual: str | None = None
    counselor_approved: bool
    counselor_notes: str | None = None
    created_at: datetime

    @field_serializer("id", "student_id")
    def serialize_uuid(self, v: UUID) -> str:
        return str(v)


class ProfileBuildResponse(BaseModel):
    student_id: str
    profile: StudentProfileResponse
    recommendations: list[RecommendationResponse]
    top_cluster: str
    summary_narrative: str
    confidence_score: float
    gaps_flagged: list[str]
