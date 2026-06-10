"""initial

Revision ID: 9e040aae90f6
Revises:
Create Date: 2026-05-25 22:36:15.215547

"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '9e040aae90f6'
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table('audit_logs',
    sa.Column('actor_id', sa.Uuid(), nullable=True),
    sa.Column('actor_role', sa.String(length=64), nullable=False),
    sa.Column('action', sa.String(length=100), nullable=False),
    sa.Column('resource_type', sa.String(length=100), nullable=False),
    sa.Column('resource_id', sa.String(length=255), nullable=False),
    sa.Column('metadata', sa.JSON(), nullable=False),
    sa.Column('ip_address', sa.String(length=45), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_audit_logs_action'), 'audit_logs', ['action'], unique=False)
    op.create_index(op.f('ix_audit_logs_actor_id'), 'audit_logs', ['actor_id'], unique=False)
    op.create_index(op.f('ix_audit_logs_actor_role'), 'audit_logs', ['actor_role'], unique=False)
    op.create_index(op.f('ix_audit_logs_resource_id'), 'audit_logs', ['resource_id'], unique=False)
    op.create_index(op.f('ix_audit_logs_resource_type'), 'audit_logs', ['resource_type'], unique=False)

    # Create users WITHOUT the schools FK first (circular dependency workaround)
    op.create_table('users',
    sa.Column('email', sa.String(length=255), nullable=True),
    sa.Column('phone', sa.String(length=20), nullable=True),
    sa.Column('name', sa.String(length=255), nullable=False),
    sa.Column('role', sa.Enum('PLATFORM_ADMIN', 'SCHOOL_ADMIN', 'COUNSELOR', 'STUDENT', 'PARENT', name='user_role_enum', native_enum=False), nullable=False),
    sa.Column('school_id', sa.Uuid(), nullable=True),
    sa.Column('is_active', sa.Boolean(), server_default=sa.text('true'), nullable=False),
    sa.Column('is_verified', sa.Boolean(), server_default=sa.text('false'), nullable=False),
    sa.Column('hashed_password', sa.String(length=255), nullable=True),
    sa.Column('preferred_language', sa.Enum('EN', 'HI', name='language_enum', native_enum=False), server_default='en', nullable=False),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_users_email'), 'users', ['email'], unique=True)
    op.create_index(op.f('ix_users_phone'), 'users', ['phone'], unique=True)
    op.create_index(op.f('ix_users_role'), 'users', ['role'], unique=False)
    op.create_index(op.f('ix_users_school_id'), 'users', ['school_id'], unique=False)

    # Create schools (can now reference users.id)
    op.create_table('schools',
    sa.Column('name', sa.String(length=255), nullable=False),
    sa.Column('district', sa.String(length=100), nullable=False),
    sa.Column('state', sa.String(length=100), nullable=False),
    sa.Column('board', sa.Enum('CBSE', 'ICSE', 'RBSE', 'MSBSHSE', 'TN_STATE', 'UP_STATE', 'OTHER', name='board_enum', native_enum=False), nullable=False),
    sa.Column('admin_name', sa.String(length=255), nullable=False),
    sa.Column('admin_email', sa.String(length=255), nullable=False),
    sa.Column('admin_phone', sa.String(length=20), nullable=False),
    sa.Column('invite_token', sa.String(length=255), nullable=True),
    sa.Column('invite_sent_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('status', sa.Enum('INVITED', 'ONBOARDING', 'ACTIVE', 'SUSPENDED', name='school_status_enum', native_enum=False), server_default='invited', nullable=False),
    sa.Column('students_count', sa.Integer(), server_default='0', nullable=False),
    sa.Column('created_by', sa.Uuid(), nullable=False),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['created_by'], ['users.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_schools_board'), 'schools', ['board'], unique=False)
    op.create_index(op.f('ix_schools_created_by'), 'schools', ['created_by'], unique=False)
    op.create_index(op.f('ix_schools_district'), 'schools', ['district'], unique=False)
    op.create_index(op.f('ix_schools_invite_token'), 'schools', ['invite_token'], unique=True)
    op.create_index(op.f('ix_schools_name'), 'schools', ['name'], unique=False)
    op.create_index(op.f('ix_schools_state'), 'schools', ['state'], unique=False)
    op.create_index(op.f('ix_schools_status'), 'schools', ['status'], unique=False)

    # Now add the deferred FK: users.school_id -> schools.id
    op.create_foreign_key('fk_users_school_id', 'users', 'schools', ['school_id'], ['id'], ondelete='SET NULL')

    op.create_table('students',
    sa.Column('user_id', sa.Uuid(), nullable=False),
    sa.Column('school_id', sa.Uuid(), nullable=False),
    sa.Column('class_grade', sa.String(length=20), nullable=False),
    sa.Column('board', sa.Enum('CBSE', 'ICSE', 'RBSE', 'MSBSHSE', 'TN_STATE', 'UP_STATE', 'OTHER', name='board_enum', native_enum=False), nullable=False),
    sa.Column('stream', sa.Enum('SCIENCE_PCM', 'SCIENCE_PCB', 'COMMERCE', 'ARTS', 'VOCATIONAL', 'UNDECIDED', name='student_stream_enum', native_enum=False), nullable=True),
    sa.Column('dob', sa.Date(), nullable=True),
    sa.Column('gender', sa.Enum('MALE', 'FEMALE', 'OTHER', 'PREFER_NOT_TO_SAY', name='gender_enum', native_enum=False), nullable=True),
    sa.Column('ses_level', sa.Enum('LOW', 'MEDIUM', 'HIGH', name='ses_level_enum', native_enum=False), nullable=True),
    sa.Column('location_type', sa.Enum('RURAL', 'SEMI_URBAN', 'URBAN', name='location_type_enum', native_enum=False), nullable=True),
    sa.Column('parent_name', sa.String(length=255), nullable=True),
    sa.Column('parent_phone', sa.String(length=20), nullable=True),
    sa.Column('parent_whatsapp', sa.String(length=20), nullable=True),
    sa.Column('consent_given', sa.Boolean(), server_default=sa.text('false'), nullable=False),
    sa.Column('consent_version', sa.String(length=50), nullable=True),
    sa.Column('consent_timestamp', sa.DateTime(timezone=True), nullable=True),
    sa.Column('onboarding_link_token', sa.String(length=255), nullable=True),
    sa.Column('link_sent_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('profile_stage', sa.Enum('INVITED', 'CONSENTED', 'INTAKE_PARTIAL', 'INTAKE_COMPLETE', 'PROFILED', 'RECOMMENDED', 'REPORT_SENT', name='profile_stage_enum', native_enum=False), server_default='invited', nullable=False),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['school_id'], ['schools.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_students_board'), 'students', ['board'], unique=False)
    op.create_index(op.f('ix_students_onboarding_link_token'), 'students', ['onboarding_link_token'], unique=True)
    op.create_index(op.f('ix_students_profile_stage'), 'students', ['profile_stage'], unique=False)
    op.create_index(op.f('ix_students_school_id'), 'students', ['school_id'], unique=False)
    op.create_index(op.f('ix_students_stream'), 'students', ['stream'], unique=False)
    op.create_index(op.f('ix_students_user_id'), 'students', ['user_id'], unique=True)

    op.create_table('intake_sessions',
    sa.Column('student_id', sa.Uuid(), nullable=False),
    sa.Column('agent_id', sa.String(length=20), server_default='A3', nullable=False),
    sa.Column('language', sa.Enum('EN', 'HI', name='language_enum', native_enum=False), server_default='en', nullable=False),
    sa.Column('status', sa.Enum('ACTIVE', 'PAUSED', 'COMPLETE', 'ABANDONED', name='intake_session_status_enum', native_enum=False), server_default='active', nullable=False),
    sa.Column('conversation_history', sa.JSON(), nullable=False),
    sa.Column('current_question_index', sa.Integer(), server_default='0', nullable=False),
    sa.Column('collected_data', sa.JSON(), nullable=False),
    sa.Column('started_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('completed_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['student_id'], ['students.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_intake_sessions_status'), 'intake_sessions', ['status'], unique=False)
    op.create_index(op.f('ix_intake_sessions_student_id'), 'intake_sessions', ['student_id'], unique=False)

    op.create_table('recommendations',
    sa.Column('student_id', sa.Uuid(), nullable=False),
    sa.Column('career_cluster', sa.String(length=255), nullable=False),
    sa.Column('path_score', sa.Float(), nullable=False),
    sa.Column('score_a', sa.Float(), nullable=False),
    sa.Column('score_b', sa.Float(), nullable=False),
    sa.Column('score_c', sa.Float(), nullable=False),
    sa.Column('confidence_band', sa.Enum('HIGH', 'MEDIUM', 'WATCH', 'LOW', name='recommendation_confidence_band_enum', native_enum=False), nullable=False),
    sa.Column('rank', sa.Integer(), nullable=False),
    sa.Column('sample_roles', sa.JSON(), nullable=False),
    sa.Column('entry_paths', sa.JSON(), nullable=False),
    sa.Column('explanation_rule_trace', sa.JSON(), nullable=True),
    sa.Column('explanation_features', sa.JSON(), nullable=True),
    sa.Column('explanation_contextual', sa.Text(), nullable=True),
    sa.Column('verified_by_agent_11b', sa.Boolean(), server_default=sa.text('false'), nullable=False),
    sa.Column('counselor_approved', sa.Boolean(), server_default=sa.text('false'), nullable=False),
    sa.Column('counselor_notes', sa.Text(), nullable=True),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['student_id'], ['students.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_recommendations_career_cluster'), 'recommendations', ['career_cluster'], unique=False)
    op.create_index(op.f('ix_recommendations_confidence_band'), 'recommendations', ['confidence_band'], unique=False)
    op.create_index(op.f('ix_recommendations_rank'), 'recommendations', ['rank'], unique=False)
    op.create_index(op.f('ix_recommendations_student_id'), 'recommendations', ['student_id'], unique=False)

    op.create_table('student_profiles',
    sa.Column('student_id', sa.Uuid(), nullable=False),
    sa.Column('profile_vector', sa.JSON(), nullable=False),
    sa.Column('riasec_scores', sa.JSON(), nullable=False),
    sa.Column('big5_scores', sa.JSON(), nullable=False),
    sa.Column('academic_scores', sa.JSON(), nullable=False),
    sa.Column('social_signals', sa.JSON(), nullable=True),
    sa.Column('confidence_score', sa.Float(), server_default='0', nullable=False),
    sa.Column('gaps_flagged', sa.JSON(), nullable=False),
    sa.Column('built_by_agent', sa.String(length=20), server_default='A7', nullable=False),
    sa.Column('version', sa.Integer(), server_default='1', nullable=False),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['student_id'], ['students.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_student_profiles_student_id'), 'student_profiles', ['student_id'], unique=True)


def downgrade() -> None:
    op.drop_index(op.f('ix_student_profiles_student_id'), table_name='student_profiles')
    op.drop_table('student_profiles')
    op.drop_index(op.f('ix_recommendations_student_id'), table_name='recommendations')
    op.drop_index(op.f('ix_recommendations_rank'), table_name='recommendations')
    op.drop_index(op.f('ix_recommendations_confidence_band'), table_name='recommendations')
    op.drop_index(op.f('ix_recommendations_career_cluster'), table_name='recommendations')
    op.drop_table('recommendations')
    op.drop_index(op.f('ix_intake_sessions_student_id'), table_name='intake_sessions')
    op.drop_index(op.f('ix_intake_sessions_status'), table_name='intake_sessions')
    op.drop_table('intake_sessions')
    op.drop_index(op.f('ix_students_user_id'), table_name='students')
    op.drop_index(op.f('ix_students_stream'), table_name='students')
    op.drop_index(op.f('ix_students_school_id'), table_name='students')
    op.drop_index(op.f('ix_students_profile_stage'), table_name='students')
    op.drop_index(op.f('ix_students_onboarding_link_token'), table_name='students')
    op.drop_index(op.f('ix_students_board'), table_name='students')
    op.drop_table('students')
    op.drop_constraint('fk_users_school_id', 'users', type_='foreignkey')
    op.drop_index(op.f('ix_schools_status'), table_name='schools')
    op.drop_index(op.f('ix_schools_state'), table_name='schools')
    op.drop_index(op.f('ix_schools_name'), table_name='schools')
    op.drop_index(op.f('ix_schools_invite_token'), table_name='schools')
    op.drop_index(op.f('ix_schools_district'), table_name='schools')
    op.drop_index(op.f('ix_schools_created_by'), table_name='schools')
    op.drop_index(op.f('ix_schools_board'), table_name='schools')
    op.drop_table('schools')
    op.drop_index(op.f('ix_users_school_id'), table_name='users')
    op.drop_index(op.f('ix_users_role'), table_name='users')
    op.drop_index(op.f('ix_users_phone'), table_name='users')
    op.drop_index(op.f('ix_users_email'), table_name='users')
    op.drop_table('users')
    op.drop_index(op.f('ix_audit_logs_resource_type'), table_name='audit_logs')
    op.drop_index(op.f('ix_audit_logs_resource_id'), table_name='audit_logs')
    op.drop_index(op.f('ix_audit_logs_actor_role'), table_name='audit_logs')
    op.drop_index(op.f('ix_audit_logs_actor_id'), table_name='audit_logs')
    op.drop_index(op.f('ix_audit_logs_action'), table_name='audit_logs')
    op.drop_table('audit_logs')
