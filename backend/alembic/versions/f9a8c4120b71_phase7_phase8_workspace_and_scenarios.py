"""phase7_phase8_workspace_and_scenarios

Revision ID: f9a8c4120b71
Revises: e47d0b581e2a
Create Date: 2026-12-10 23:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "f9a8c4120b71"
down_revision: Union[str, None] = "e47d0b581e2a"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    existing_tables = set(sa.inspect(bind).get_table_names())

    if "market_scenarios" not in existing_tables:
        op.create_table(
            "market_scenarios",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("user_id", sa.Integer(), nullable=False),
            sa.Column("city_id", sa.Integer(), nullable=False),
            sa.Column("locality_id", sa.Integer(), nullable=True),
            sa.Column("name", sa.String(length=120), nullable=False),
            sa.Column("notes", sa.Text(), nullable=False),
            sa.Column("assumptions_json", sa.JSON(), nullable=False),
            sa.Column("latest_result_json", sa.JSON(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(["city_id"], ["cities.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["locality_id"], ["localities.id"], ondelete="SET NULL"),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index(op.f("ix_market_scenarios_id"), "market_scenarios", ["id"], unique=False)
        op.create_index(op.f("ix_market_scenarios_user_id"), "market_scenarios", ["user_id"], unique=False)
        op.create_index(op.f("ix_market_scenarios_city_id"), "market_scenarios", ["city_id"], unique=False)
        op.create_index(op.f("ix_market_scenarios_locality_id"), "market_scenarios", ["locality_id"], unique=False)

    if "user_preferences" not in existing_tables:
        op.create_table(
            "user_preferences",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("user_id", sa.Integer(), nullable=False),
            sa.Column("default_city_id", sa.Integer(), nullable=True),
            sa.Column("default_locality_id", sa.Integer(), nullable=True),
            sa.Column("preferred_property_category", sa.String(length=48), nullable=False),
            sa.Column("preferred_property_segment", sa.String(length=32), nullable=False),
            sa.Column("preferred_theme", sa.String(length=24), nullable=False),
            sa.Column("compact_density", sa.Boolean(), nullable=False),
            sa.Column("notify_price_alerts", sa.Boolean(), nullable=False),
            sa.Column("notify_drift_alerts", sa.Boolean(), nullable=False),
            sa.Column("dashboard_widgets_json", sa.JSON(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(["default_city_id"], ["cities.id"], ondelete="SET NULL"),
            sa.ForeignKeyConstraint(["default_locality_id"], ["localities.id"], ondelete="SET NULL"),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("user_id"),
        )
        op.create_index(op.f("ix_user_preferences_id"), "user_preferences", ["id"], unique=False)
        op.create_index(op.f("ix_user_preferences_user_id"), "user_preferences", ["user_id"], unique=True)

    if "watchlist_localities" not in existing_tables:
        op.create_table(
            "watchlist_localities",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("user_id", sa.Integer(), nullable=False),
            sa.Column("city_id", sa.Integer(), nullable=False),
            sa.Column("locality_id", sa.Integer(), nullable=False),
            sa.Column("notes", sa.String(length=240), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(["city_id"], ["cities.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["locality_id"], ["localities.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index(op.f("ix_watchlist_localities_id"), "watchlist_localities", ["id"], unique=False)
        op.create_index(op.f("ix_watchlist_localities_user_id"), "watchlist_localities", ["user_id"], unique=False)
        op.create_index(op.f("ix_watchlist_localities_city_id"), "watchlist_localities", ["city_id"], unique=False)
        op.create_index(op.f("ix_watchlist_localities_locality_id"), "watchlist_localities", ["locality_id"], unique=False)

    if "saved_searches" not in existing_tables:
        op.create_table(
            "saved_searches",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("user_id", sa.Integer(), nullable=False),
            sa.Column("name", sa.String(length=120), nullable=False),
            sa.Column("target_module", sa.String(length=48), nullable=False),
            sa.Column("city_id", sa.Integer(), nullable=True),
            sa.Column("locality_id", sa.Integer(), nullable=True),
            sa.Column("property_category", sa.String(length=48), nullable=False),
            sa.Column("property_segment", sa.String(length=32), nullable=False),
            sa.Column("filters_json", sa.JSON(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(["city_id"], ["cities.id"], ondelete="SET NULL"),
            sa.ForeignKeyConstraint(["locality_id"], ["localities.id"], ondelete="SET NULL"),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index(op.f("ix_saved_searches_id"), "saved_searches", ["id"], unique=False)
        op.create_index(op.f("ix_saved_searches_user_id"), "saved_searches", ["user_id"], unique=False)

    if "generated_reports" not in existing_tables:
        op.create_table(
            "generated_reports",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("user_id", sa.Integer(), nullable=False),
            sa.Column("report_id", sa.String(length=64), nullable=False),
            sa.Column("report_type", sa.String(length=48), nullable=False),
            sa.Column("title", sa.String(length=240), nullable=False),
            sa.Column("city_id", sa.Integer(), nullable=True),
            sa.Column("locality_id", sa.Integer(), nullable=True),
            sa.Column("request_params_json", sa.JSON(), nullable=False),
            sa.Column("payload_json", sa.JSON(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(["city_id"], ["cities.id"], ondelete="SET NULL"),
            sa.ForeignKeyConstraint(["locality_id"], ["localities.id"], ondelete="SET NULL"),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index(op.f("ix_generated_reports_id"), "generated_reports", ["id"], unique=False)
        op.create_index(op.f("ix_generated_reports_user_id"), "generated_reports", ["user_id"], unique=False)
        op.create_index(op.f("ix_generated_reports_report_id"), "generated_reports", ["report_id"], unique=False)


def downgrade() -> None:
    bind = op.get_bind()
    existing_tables = set(sa.inspect(bind).get_table_names())

    if "generated_reports" in existing_tables:
        op.drop_table("generated_reports")
    if "saved_searches" in existing_tables:
        op.drop_table("saved_searches")
    if "watchlist_localities" in existing_tables:
        op.drop_table("watchlist_localities")
    if "user_preferences" in existing_tables:
        op.drop_table("user_preferences")
    if "market_scenarios" in existing_tables:
        op.drop_table("market_scenarios")
