"""phase_a2_events_workflows_notifications

Revision ID: d4e5f6a7b8c9
Revises: c3d4e5f6a7b8
Create Date: 2026-12-12 14:15:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "d4e5f6a7b8c9"
down_revision: Union[str, None] = "c3d4e5f6a7b8"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _table_exists(bind, table: str) -> bool:
    return table in sa.inspect(bind).get_table_names()


def _column_exists(bind, table: str, col: str) -> bool:
    if not _table_exists(bind, table):
        return False
    return any(c["name"] == col for c in sa.inspect(bind).get_columns(table))


def upgrade() -> None:
    bind = op.get_bind()

    if not _table_exists(bind, "automation_workflows"):
        op.create_table(
            "automation_workflows",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("workflow_key", sa.String(length=80), nullable=False),
            sa.Column("name", sa.String(length=160), nullable=False),
            sa.Column("description", sa.Text(), nullable=False, server_default=""),
            sa.Column("is_enabled", sa.Boolean(), nullable=False, server_default="1"),
            sa.Column("steps_json", sa.JSON(), nullable=False),
            sa.Column("last_run_id", sa.Integer(), nullable=True),
            sa.Column("last_run_status", sa.String(length=24), nullable=True),
            sa.Column("last_run_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("workflow_key"),
        )
        op.create_index(op.f("ix_automation_workflows_id"), "automation_workflows", ["id"], unique=False)
        op.create_index(op.f("ix_automation_workflows_workflow_key"), "automation_workflows", ["workflow_key"], unique=True)
        op.create_index(op.f("ix_automation_workflows_is_enabled"), "automation_workflows", ["is_enabled"], unique=False)
        op.create_index(op.f("ix_automation_workflows_last_run_status"), "automation_workflows", ["last_run_status"], unique=False)

    if not _table_exists(bind, "automation_events"):
        op.create_table(
            "automation_events",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("event_uid", sa.String(length=64), nullable=False),
            sa.Column("event_type", sa.String(length=64), nullable=False),
            sa.Column("event_source", sa.String(length=80), nullable=False),
            sa.Column("correlation_id", sa.String(length=64), nullable=False),
            sa.Column("idempotency_key", sa.String(length=128), nullable=False),
            sa.Column("payload_json", sa.JSON(), nullable=False),
            sa.Column("processing_status", sa.String(length=24), nullable=False, server_default="PENDING"),
            sa.Column("retry_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("max_retries", sa.Integer(), nullable=False, server_default="3"),
            sa.Column("next_retry_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("processed_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("processing_duration_ms", sa.Float(), nullable=True),
            sa.Column("error_details", sa.Text(), nullable=True),
            sa.Column("result_summary_json", sa.JSON(), nullable=False),
            sa.Column("source_execution_id", sa.Integer(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(["source_execution_id"], ["automation_executions.id"], ondelete="SET NULL"),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("event_uid"),
            sa.UniqueConstraint("idempotency_key"),
        )
        op.create_index(op.f("ix_automation_events_id"), "automation_events", ["id"], unique=False)
        op.create_index(op.f("ix_automation_events_event_uid"), "automation_events", ["event_uid"], unique=True)
        op.create_index(op.f("ix_automation_events_event_type"), "automation_events", ["event_type"], unique=False)
        op.create_index(op.f("ix_automation_events_event_source"), "automation_events", ["event_source"], unique=False)
        op.create_index(op.f("ix_automation_events_correlation_id"), "automation_events", ["correlation_id"], unique=False)
        op.create_index(op.f("ix_automation_events_idempotency_key"), "automation_events", ["idempotency_key"], unique=True)
        op.create_index(op.f("ix_automation_events_processing_status"), "automation_events", ["processing_status"], unique=False)
        op.create_index(op.f("ix_automation_events_next_retry_at"), "automation_events", ["next_retry_at"], unique=False)
        op.create_index(op.f("ix_automation_events_source_execution_id"), "automation_events", ["source_execution_id"], unique=False)
        op.create_index(op.f("ix_automation_events_created_at"), "automation_events", ["created_at"], unique=False)
        op.create_index(
            "ix_automation_events_status_retry",
            "automation_events",
            ["processing_status", "next_retry_at"],
            unique=False,
        )

    if not _table_exists(bind, "automation_workflow_runs"):
        op.create_table(
            "automation_workflow_runs",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("workflow_id", sa.Integer(), nullable=False),
            sa.Column("triggered_by_user_id", sa.Integer(), nullable=True),
            sa.Column("trigger_type", sa.String(length=24), nullable=False, server_default="manual"),
            sa.Column("correlation_id", sa.String(length=64), nullable=False),
            sa.Column("trigger_event_id", sa.Integer(), nullable=True),
            sa.Column("status", sa.String(length=24), nullable=False, server_default="RUNNING"),
            sa.Column("step_results_json", sa.JSON(), nullable=False),
            sa.Column("summary_json", sa.JSON(), nullable=False),
            sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("duration_ms", sa.Float(), nullable=True),
            sa.Column("error_message", sa.Text(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(["workflow_id"], ["automation_workflows.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["triggered_by_user_id"], ["users.id"], ondelete="SET NULL"),
            sa.ForeignKeyConstraint(["trigger_event_id"], ["automation_events.id"], ondelete="SET NULL"),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index(op.f("ix_automation_workflow_runs_id"), "automation_workflow_runs", ["id"], unique=False)
        op.create_index(op.f("ix_automation_workflow_runs_workflow_id"), "automation_workflow_runs", ["workflow_id"], unique=False)
        op.create_index(op.f("ix_automation_workflow_runs_triggered_by_user_id"), "automation_workflow_runs", ["triggered_by_user_id"], unique=False)
        op.create_index(op.f("ix_automation_workflow_runs_correlation_id"), "automation_workflow_runs", ["correlation_id"], unique=False)
        op.create_index(op.f("ix_automation_workflow_runs_trigger_event_id"), "automation_workflow_runs", ["trigger_event_id"], unique=False)
        op.create_index(op.f("ix_automation_workflow_runs_status"), "automation_workflow_runs", ["status"], unique=False)
        op.create_index(op.f("ix_automation_workflow_runs_started_at"), "automation_workflow_runs", ["started_at"], unique=False)

    if not _table_exists(bind, "automation_event_rules"):
        op.create_table(
            "automation_event_rules",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("rule_key", sa.String(length=80), nullable=False),
            sa.Column("name", sa.String(length=160), nullable=False),
            sa.Column("event_type", sa.String(length=64), nullable=False),
            sa.Column("severity", sa.String(length=24), nullable=False, server_default="warning"),
            sa.Column("is_enabled", sa.Boolean(), nullable=False, server_default="1"),
            sa.Column("cooldown_minutes", sa.Integer(), nullable=False, server_default="60"),
            sa.Column("dedup_window_minutes", sa.Integer(), nullable=False, server_default="120"),
            sa.Column("action_type", sa.String(length=32), nullable=False, server_default="notify"),
            sa.Column("target_workflow_key", sa.String(length=80), nullable=True),
            sa.Column("notification_category", sa.String(length=64), nullable=False),
            sa.Column("threshold_note", sa.Text(), nullable=False, server_default=""),
            sa.Column("last_triggered_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("rule_key"),
        )
        op.create_index(op.f("ix_automation_event_rules_id"), "automation_event_rules", ["id"], unique=False)
        op.create_index(op.f("ix_automation_event_rules_rule_key"), "automation_event_rules", ["rule_key"], unique=True)
        op.create_index(op.f("ix_automation_event_rules_event_type"), "automation_event_rules", ["event_type"], unique=False)
        op.create_index(op.f("ix_automation_event_rules_is_enabled"), "automation_event_rules", ["is_enabled"], unique=False)

    # Extend existing tables safely without duplicating models
    if _table_exists(bind, "automation_executions"):
        with op.batch_alter_table("automation_executions", schema=None) as batch_op:
            if not _column_exists(bind, "automation_executions", "correlation_id"):
                batch_op.add_column(sa.Column("correlation_id", sa.String(length=64), nullable=True))
                batch_op.create_index("ix_automation_executions_correlation_id", ["correlation_id"], unique=False)
            if not _column_exists(bind, "automation_executions", "parent_workflow_run_id"):
                batch_op.add_column(sa.Column("parent_workflow_run_id", sa.Integer(), nullable=True))
                batch_op.create_index("ix_automation_executions_parent_workflow_run_id", ["parent_workflow_run_id"], unique=False)
                batch_op.create_foreign_key(
                    "fk_exec_parent_workflow_run",
                    "automation_workflow_runs",
                    ["parent_workflow_run_id"],
                    ["id"],
                    ondelete="SET NULL",
                )
            if not _column_exists(bind, "automation_executions", "trigger_event_id"):
                batch_op.add_column(sa.Column("trigger_event_id", sa.Integer(), nullable=True))
                batch_op.create_index("ix_automation_executions_trigger_event_id", ["trigger_event_id"], unique=False)
                batch_op.create_foreign_key(
                    "fk_exec_trigger_event",
                    "automation_events",
                    ["trigger_event_id"],
                    ["id"],
                    ondelete="SET NULL",
                )

    if _table_exists(bind, "notifications"):
        with op.batch_alter_table("notifications", schema=None) as batch_op:
            if not _column_exists(bind, "notifications", "category"):
                batch_op.add_column(sa.Column("category", sa.String(length=64), nullable=True))
                batch_op.create_index("ix_notifications_category", ["category"], unique=False)
            if not _column_exists(bind, "notifications", "source_event_id"):
                batch_op.add_column(sa.Column("source_event_id", sa.Integer(), nullable=True))
                batch_op.create_index("ix_notifications_source_event_id", ["source_event_id"], unique=False)
                batch_op.create_foreign_key(
                    "fk_notif_source_event",
                    "automation_events",
                    ["source_event_id"],
                    ["id"],
                    ondelete="SET NULL",
                )
            if not _column_exists(bind, "notifications", "related_execution_id"):
                batch_op.add_column(sa.Column("related_execution_id", sa.Integer(), nullable=True))
                batch_op.create_index("ix_notifications_related_execution_id", ["related_execution_id"], unique=False)
                batch_op.create_foreign_key(
                    "fk_notif_related_execution",
                    "automation_executions",
                    ["related_execution_id"],
                    ["id"],
                    ondelete="SET NULL",
                )
            if not _column_exists(bind, "notifications", "city_id"):
                batch_op.add_column(sa.Column("city_id", sa.Integer(), nullable=True))
                batch_op.create_index("ix_notifications_city_id", ["city_id"], unique=False)
                batch_op.create_foreign_key("fk_notif_city", "cities", ["city_id"], ["id"], ondelete="SET NULL")
            if not _column_exists(bind, "notifications", "locality_id"):
                batch_op.add_column(sa.Column("locality_id", sa.Integer(), nullable=True))
                batch_op.create_index("ix_notifications_locality_id", ["locality_id"], unique=False)
                batch_op.create_foreign_key("fk_notif_locality", "localities", ["locality_id"], ["id"], ondelete="SET NULL")
            if not _column_exists(bind, "notifications", "dedup_key"):
                batch_op.add_column(sa.Column("dedup_key", sa.String(length=128), nullable=True))
                batch_op.create_index("ix_notifications_dedup_key", ["dedup_key"], unique=False)
            if not _column_exists(bind, "notifications", "acknowledged_at"):
                batch_op.add_column(sa.Column("acknowledged_at", sa.DateTime(timezone=True), nullable=True))
            if not _column_exists(bind, "notifications", "acknowledged_by_user_id"):
                batch_op.add_column(sa.Column("acknowledged_by_user_id", sa.Integer(), nullable=True))
                batch_op.create_foreign_key(
                    "fk_notif_ack_user",
                    "users",
                    ["acknowledged_by_user_id"],
                    ["id"],
                    ondelete="SET NULL",
                )
            if not _column_exists(bind, "notifications", "delivery_channel"):
                batch_op.add_column(sa.Column("delivery_channel", sa.String(length=32), nullable=False, server_default="in_app"))
            if not _column_exists(bind, "notifications", "email_delivery_status"):
                batch_op.add_column(
                    sa.Column(
                        "email_delivery_status",
                        sa.String(length=32),
                        nullable=False,
                        server_default="disabled_not_configured",
                    )
                )

    if _table_exists(bind, "user_preferences"):
        with op.batch_alter_table("user_preferences", schema=None) as batch_op:
            if not _column_exists(bind, "user_preferences", "notify_system_failures"):
                batch_op.add_column(sa.Column("notify_system_failures", sa.Boolean(), nullable=False, server_default="1"))
            if not _column_exists(bind, "user_preferences", "notify_data_quality"):
                batch_op.add_column(sa.Column("notify_data_quality", sa.Boolean(), nullable=False, server_default="1"))
            if not _column_exists(bind, "user_preferences", "notify_automation_events"):
                batch_op.add_column(sa.Column("notify_automation_events", sa.Boolean(), nullable=False, server_default="1"))
            if not _column_exists(bind, "user_preferences", "minimum_notification_severity"):
                batch_op.add_column(
                    sa.Column("minimum_notification_severity", sa.String(length=24), nullable=False, server_default="info")
                )
            if not _column_exists(bind, "user_preferences", "in_app_notifications_enabled"):
                batch_op.add_column(sa.Column("in_app_notifications_enabled", sa.Boolean(), nullable=False, server_default="1"))
            if not _column_exists(bind, "user_preferences", "email_notifications_enabled"):
                batch_op.add_column(sa.Column("email_notifications_enabled", sa.Boolean(), nullable=False, server_default="0"))


def downgrade() -> None:
    bind = op.get_bind()

    if _table_exists(bind, "user_preferences"):
        with op.batch_alter_table("user_preferences", schema=None) as batch_op:
            for col in (
                "email_notifications_enabled",
                "in_app_notifications_enabled",
                "minimum_notification_severity",
                "notify_automation_events",
                "notify_data_quality",
                "notify_system_failures",
            ):
                if _column_exists(bind, "user_preferences", col):
                    batch_op.drop_column(col)

    if _table_exists(bind, "notifications"):
        with op.batch_alter_table("notifications", schema=None) as batch_op:
            for fk in ("fk_notif_ack_user", "fk_notif_locality", "fk_notif_city", "fk_notif_related_execution", "fk_notif_source_event"):
                try:
                    batch_op.drop_constraint(fk, type_="foreignkey")
                except Exception:
                    pass
            for idx in (
                "ix_notifications_dedup_key",
                "ix_notifications_locality_id",
                "ix_notifications_city_id",
                "ix_notifications_related_execution_id",
                "ix_notifications_source_event_id",
                "ix_notifications_category",
            ):
                try:
                    batch_op.drop_index(idx)
                except Exception:
                    pass
            for col in (
                "email_delivery_status",
                "delivery_channel",
                "acknowledged_by_user_id",
                "acknowledged_at",
                "dedup_key",
                "locality_id",
                "city_id",
                "related_execution_id",
                "source_event_id",
                "category",
            ):
                if _column_exists(bind, "notifications", col):
                    batch_op.drop_column(col)

    if _table_exists(bind, "automation_executions"):
        with op.batch_alter_table("automation_executions", schema=None) as batch_op:
            for fk in ("fk_exec_trigger_event", "fk_exec_parent_workflow_run"):
                try:
                    batch_op.drop_constraint(fk, type_="foreignkey")
                except Exception:
                    pass
            for idx in (
                "ix_automation_executions_trigger_event_id",
                "ix_automation_executions_parent_workflow_run_id",
                "ix_automation_executions_correlation_id",
            ):
                try:
                    batch_op.drop_index(idx)
                except Exception:
                    pass
            for col in ("trigger_event_id", "parent_workflow_run_id", "correlation_id"):
                if _column_exists(bind, "automation_executions", col):
                    batch_op.drop_column(col)

    if _table_exists(bind, "automation_event_rules"):
        op.drop_table("automation_event_rules")
    if _table_exists(bind, "automation_workflow_runs"):
        op.drop_table("automation_workflow_runs")
    if _table_exists(bind, "automation_events"):
        op.drop_table("automation_events")
    if _table_exists(bind, "automation_workflows"):
        op.drop_table("automation_workflows")
