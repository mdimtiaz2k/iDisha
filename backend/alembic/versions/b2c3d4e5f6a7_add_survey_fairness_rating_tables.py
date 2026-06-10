"""add survey_responses, fairness_snapshots, recommendation_ratings tables

Revision ID: b2c3d4e5f6a7
Revises: a1b2c3d4e5f6
Create Date: 2026-06-05 17:00:00.000000

"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "b2c3d4e5f6a7"
down_revision: Union[str, None] = "a1b2c3d4e5f6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # survey_responses — CDMSE pre/post survey storage
    op.create_table(
        "survey_responses",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("student_id", sa.UUID(), nullable=False),
        sa.Column("survey_type", sa.String(50), nullable=False),
        sa.Column("responses", sa.JSON(), nullable=False),
        sa.Column("total_score", sa.Integer(), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["student_id"], ["students.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_survey_responses_student_id", "survey_responses", ["student_id"])
    op.create_index("ix_survey_responses_survey_type", "survey_responses", ["survey_type"])

    # fairness_snapshots — nightly fairness aggregation
    op.create_table(
        "fairness_snapshots",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("snapshot_date", sa.Date(), nullable=False),
        sa.Column("total_recommendations", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("ses_scores", sa.JSON(), nullable=True),
        sa.Column("gender_scores", sa.JSON(), nullable=True),
        sa.Column("location_scores", sa.JSON(), nullable=True),
        sa.Column("ses_gap", sa.Float(), nullable=True),
        sa.Column("gender_gap", sa.Float(), nullable=True),
        sa.Column("location_gap", sa.Float(), nullable=True),
        sa.Column("alerts", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("snapshot_date"),
    )
    op.create_index("ix_fairness_snapshots_snapshot_date", "fairness_snapshots", ["snapshot_date"])

    # recommendation_ratings — student 1-5 star rating per recommendation
    op.create_table(
        "recommendation_ratings",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("recommendation_id", sa.UUID(), nullable=False),
        sa.Column("student_id", sa.UUID(), nullable=False),
        sa.Column("rating", sa.Integer(), nullable=False),
        sa.Column("feedback", sa.String(500), nullable=True),
        sa.Column("rated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["recommendation_id"], ["recommendations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["student_id"], ["students.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("recommendation_id"),
    )
    op.create_index("ix_recommendation_ratings_recommendation_id", "recommendation_ratings", ["recommendation_id"])
    op.create_index("ix_recommendation_ratings_student_id", "recommendation_ratings", ["student_id"])


def downgrade() -> None:
    op.drop_table("recommendation_ratings")
    op.drop_table("fairness_snapshots")
    op.drop_table("survey_responses")
