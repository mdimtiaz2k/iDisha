"""add pre_survey fields to students

Revision ID: a1b2c3d4e5f6
Revises: 9e040aae90f6
Create Date: 2026-06-02 12:00:00.000000

"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'a1b2c3d4e5f6'
down_revision: Union[str, None] = '9e040aae90f6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('students', sa.Column('interests', sa.JSON(), nullable=True))
    op.add_column('students', sa.Column('hobbies', sa.String(length=500), nullable=True))
    op.add_column('students', sa.Column('pre_survey_complete', sa.Boolean(), nullable=False, server_default=sa.false()))


def downgrade() -> None:
    op.drop_column('students', 'pre_survey_complete')
    op.drop_column('students', 'hobbies')
    op.drop_column('students', 'interests')
