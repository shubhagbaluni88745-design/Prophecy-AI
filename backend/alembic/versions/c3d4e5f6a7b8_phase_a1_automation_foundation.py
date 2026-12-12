"""phase_a1_automation_foundation

Revision ID: c3d4e5f6a7b8
Revises: b2c3d4e5f6a7
Create Date: 2026-12-12 13:45:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "c3d4e5f6a7b8"
down_revision: Union[str, None] = "b2c3d4e5f6a7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _table_exists(bind, table: str) -> bool:
    return table in sa.inspect(bind).get_table_names()


def upgrade() -> None:
    bind = op.get_bind()

    if not _table_exists(bind, "automation_jobs"):
        op.create_table(
            "automation_jobs",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("job_key", sa.String(length=80), nullable=False),
            sa.Column("job_name", sa.String(length=160), nullable=False),
            sa.Column("job_type", sa.String(length=64), nullable=False),
            sa.Column("description", sa.Text(), nullable=False, server_default=""),
            sa.Column("is_enabled", sa.Boolean(), nullable=False, server_default="1"),
            sa.Column("schedule_type", sa.String(length=24), nullable=False, server_default="interval"),
            sa.Column("schedule_config_json", sa.JSON(), nullable=False),
            sa.Column("max_retries", sa.Integer(), nullable=False, server_default="2"),
            sa.Column("timeout_seconds", sa.Integer(), nullable=False, server_default="120"),
            sa.Column("last_execution_id", sa.Integer(), nullable=True),
            sa.Column("last_execution_status", sa.String(length=24), nullable=True),
            sa.Column("last_execution_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("last_success_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("next_execution_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("job_key"),
        )
        op.create_index(op.f("ix_automation_jobs_id"), "automation_jobs", ["id"], unique=False)
        op.create_index(op.f("ix_automation_jobs_job_key"), "automation_jobs", ["job_key"], unique=True)
        op.create_index(op.f("ix_automation_jobs_job_type"), "automation_jobs", ["job_type"], unique=False)
        op.create_index(op.f("ix_automation_jobs_is_enabled"), "automation_jobs", ["is_enabled"], unique=False)
        op.create_index(
            op.f("ix_automation_jobs_last_execution_status"),
            "automation_jobs",
            ["last_execution_status"],
            unique=False,
        )
        op.create_index(
            op.f("ix_automation_jobs_next_execution_at"),
            "automation_jobs",
            ["next_execution_at"],
            unique=False,
        )

    if not _table_exists(bind, "automation_executions"):
        op.create_table(
            "automation_executions",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("job_id", sa.Integer(), nullable=False),
            sa.Column("triggered_by_user_id", sa.Integer(), nullable=True),
            sa.Column("execution_status", sa.String(length=24), nullable=False),
            sa.Column("trigger_type", sa.String(length=24), nullable=False),
            sa.Column("attempt_number", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("duration_ms", sa.Float(), nullable=True),
            sa.Column("error_message", sa.Text(), nullable=True),
            sa.Column("execution_summary_json", sa.JSON(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(["job_id"], ["automation_jobs.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["triggered_by_user_id"], ["users.id"], ondelete="SET NULL"),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index(op.f("ix_automation_executions_id"), "automation_executions", ["id"], unique=False)
        op.create_index(op.f("ix_automation_executions_job_id"), "automation_executions", ["job_id"], unique=False)
        op.create_index(
            op.f("ix_automation_executions_triggered_by_user_id"),
            "automation_executions",
            ["triggered_by_user_id"],
            unique=False,
        )
        op.create_index(
            op.f("ix_automation_executions_execution_status"),
            "automation_executions",
            ["execution_status"],
            unique=False,
        )
        op.create_index(op.f("ix_automation_executions_started_at"), "automation_executions", ["started_at"], unique=False)
        op.create_index(
            "ix_automation_exec_job_started",
            "automation_executions",
            ["job_id", "started_at"],
            unique=False,
        )


def downgrade() -> None:
    bind = op.get_bind()

    if _table_exists(bind, "automation_executions"):
        op.drop_index("ix_automation_exec_job_started", table_name="automation_executions")
        op.drop_index(op.f("ix_automation_executions_started_at"), table_name="automation_executions")
        op.drop_index(op.f("ix_automation_executions_execution_status"), table_name="automation_executions")
        op.drop_index(op.f("ix_automation_executions_triggered_by_user_id"), table_name="automation_executions")
        op.drop_index(op.f("ix_automation_executions_job_id"), table_name="automation_executions")
        op.drop_index(op.f("ix_automation_executions_id"), table_name="automation_executions")
        op.drop_table("automation_executions")

    if _table_exists(bind, "automation_jobs"):
        op.drop_index(op.f("ix_automation_jobs_next_execution_at"), table_name="automation_jobs")
        op.drop_index(op.f("ix_automation_jobs_last_execution_status"), table_name="automation_jobs")
        op.drop_index(op.f("ix_automation_jobs_is_enabled"), table_name="automation_jobs")
        op.drop_index(op.f("ix_automation_jobs_job_type"), table_name="automation_jobs")
        op.drop_index(op.f("ix_automation_jobs_job_key"), table_name="automation_jobs")
        op.drop_index(op.f("ix_automation_jobs_id"), table_name="automation_jobs")
        op.drop_table("automation_jobs")
