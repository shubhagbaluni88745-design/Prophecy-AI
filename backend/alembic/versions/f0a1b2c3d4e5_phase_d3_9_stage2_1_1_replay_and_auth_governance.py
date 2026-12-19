"""phase_d3_9_stage2_1_1_replay_and_auth_governance

Revision ID: f0a1b2c3d4e5
Revises: e5f6a7b8c9d0
Create Date: 2026-12-18 15:10:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "f0a1b2c3d4e5"
down_revision: Union[str, None] = "e5f6a7b8c9d0"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _table_exists(bind, table: str) -> bool:
    return table in sa.inspect(bind).get_table_names()


def _column_exists(bind, table: str, col: str) -> bool:
    if not _table_exists(bind, table):
        return False
    return any(c["name"] == col for c in sa.inspect(bind).get_columns(table))


def _index_exists(bind, table: str, index_name: str) -> bool:
    if not _table_exists(bind, table):
        return False
    return any(i["name"] == index_name for i in sa.inspect(bind).get_indexes(table))


def upgrade() -> None:
    bind = op.get_bind()

    if _table_exists(bind, "official_datasets"):
        missing_cols = [
            c
            for c in [
                sa.Column("authorization_review_status", sa.String(length=32), nullable=False, server_default="unreviewed"),
                sa.Column("approved_by_user_id", sa.Integer(), nullable=True),
                sa.Column("approved_by_email", sa.String(length=180), nullable=True),
                sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
                sa.Column("allow_storage", sa.Boolean(), nullable=False, server_default="0"),
                sa.Column("allow_commercial_use", sa.Boolean(), nullable=False, server_default="0"),
                sa.Column("license_expires_at", sa.DateTime(timezone=True), nullable=True),
                sa.Column("licensing_evidence_summary", sa.Text(), nullable=False, server_default=""),
            ]
            if not _column_exists(bind, "official_datasets", c.name)
        ]
        if missing_cols:
            with op.batch_alter_table("official_datasets", schema=None) as batch_op:
                for col in missing_cols:
                    batch_op.add_column(col)
        if not _index_exists(bind, "official_datasets", "ix_official_datasets_authorization_review_status"):
            op.create_index(
                "ix_official_datasets_authorization_review_status",
                "official_datasets",
                ["authorization_review_status"],
                unique=False,
            )

    if not _table_exists(bind, "dataset_authorization_reviews"):
        op.create_table(
            "dataset_authorization_reviews",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("dataset_id", sa.Integer(), nullable=False),
            sa.Column("reviewer_user_id", sa.Integer(), nullable=True),
            sa.Column("reviewer_email", sa.String(length=180), nullable=False),
            sa.Column("decision", sa.String(length=32), nullable=False),
            sa.Column("approved_allow_storage", sa.Boolean(), nullable=False, server_default="0"),
            sa.Column("approved_allow_commercial_use", sa.Boolean(), nullable=False, server_default="0"),
            sa.Column("license_status_at_review", sa.String(length=32), nullable=False),
            sa.Column("license_expires_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("evidence_reference", sa.String(length=400), nullable=False),
            sa.Column("review_notes", sa.Text(), nullable=False),
            sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
            sa.ForeignKeyConstraint(["dataset_id"], ["official_datasets.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["reviewer_user_id"], ["users.id"], ondelete="SET NULL"),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index("ix_dataset_authorization_reviews_dataset_id", "dataset_authorization_reviews", ["dataset_id"], unique=False)
        op.create_index("ix_dataset_authorization_reviews_decision", "dataset_authorization_reviews", ["decision"], unique=False)
        op.create_index("ix_dataset_authorization_reviews_reviewed_at", "dataset_authorization_reviews", ["reviewed_at"], unique=False)

    if not _table_exists(bind, "preview_confirmation_tokens"):
        op.create_table(
            "preview_confirmation_tokens",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("jti", sa.String(length=64), nullable=False),
            sa.Column("token_version", sa.Integer(), nullable=False, server_default="2"),
            sa.Column("source_slug", sa.String(length=80), nullable=False),
            sa.Column("dataset_key", sa.String(length=100), nullable=False),
            sa.Column("dataset_type", sa.String(length=40), nullable=False, server_default=""),
            sa.Column("sha256_checksum", sa.String(length=64), nullable=False),
            sa.Column("issued_by_user_id", sa.Integer(), nullable=True),
            sa.Column("consumed_by_user_id", sa.Integer(), nullable=True),
            sa.Column("status", sa.String(length=24), nullable=False, server_default="issued"),
            sa.Column("issued_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
            sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("ingestion_run_id", sa.Integer(), nullable=True),
            sa.Column("failure_reason", sa.Text(), nullable=True),
            sa.ForeignKeyConstraint(["issued_by_user_id"], ["users.id"], ondelete="SET NULL"),
            sa.ForeignKeyConstraint(["consumed_by_user_id"], ["users.id"], ondelete="SET NULL"),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("jti", name="uq_preview_confirmation_tokens_jti"),
        )
        op.create_index("ix_preview_confirmation_tokens_jti", "preview_confirmation_tokens", ["jti"], unique=True)
        op.create_index("ix_preview_confirmation_tokens_dataset_key", "preview_confirmation_tokens", ["dataset_key"], unique=False)
        op.create_index("ix_preview_confirmation_tokens_status", "preview_confirmation_tokens", ["status"], unique=False)
        op.create_index("ix_preview_confirmation_tokens_expires_at", "preview_confirmation_tokens", ["expires_at"], unique=False)

    # Auditable preservation of existing D2/D3 verified official authority baselines ONLY
    if _table_exists(bind, "official_datasets") and _table_exists(bind, "dataset_authorization_reviews"):
        bind.execute(
            sa.text(
                """
                UPDATE official_datasets
                SET authorization_review_status = 'approved',
                    approved_by_email = 'system-d3-baseline@prophecy.ai',
                    approved_at = COALESCE(last_verified_at, CURRENT_TIMESTAMP),
                    allow_storage = TRUE,
                    allow_commercial_use = FALSE,
                    licensing_evidence_summary = 'Pre-Stage-2.1.1 baseline official authority authorization (D2/D3 registry)'
                WHERE approved_for_ingestion = TRUE
                  AND license_status = 'verified'
                  AND source_classification LIKE 'official_%'
                  AND authorization_review_status = 'unreviewed'
                """
            )
        )
        bind.execute(
            sa.text(
                """
                INSERT INTO dataset_authorization_reviews (
                    dataset_id, reviewer_email, decision,
                    approved_allow_storage, approved_allow_commercial_use,
                    license_status_at_review, evidence_reference, review_notes, reviewed_at
                )
                SELECT
                    od.id,
                    'system-d3-baseline@prophecy.ai',
                    'baseline_seed',
                    TRUE,
                    FALSE,
                    od.license_status,
                    COALESCE(od.dataset_url, 'D2/D3 official registry'),
                    'Baseline official authority dataset grandfathered during Stage 2.1.1 migration.',
                    COALESCE(od.approved_at, CURRENT_TIMESTAMP)
                FROM official_datasets od
                WHERE od.authorization_review_status = 'approved'
                  AND od.source_classification LIKE 'official_%'
                  AND NOT EXISTS (
                      SELECT 1 FROM dataset_authorization_reviews dar WHERE dar.dataset_id = od.id
                  )
                """
            )
        )


def downgrade() -> None:
    bind = op.get_bind()
    if _table_exists(bind, "preview_confirmation_tokens"):
        op.drop_table("preview_confirmation_tokens")
    if _table_exists(bind, "dataset_authorization_reviews"):
        op.drop_table("dataset_authorization_reviews")
    if _table_exists(bind, "official_datasets"):
        if _index_exists(bind, "official_datasets", "ix_official_datasets_authorization_review_status"):
            op.drop_index("ix_official_datasets_authorization_review_status", table_name="official_datasets")
        existing = {c["name"] for c in sa.inspect(bind).get_columns("official_datasets")}
        cols_to_drop = [
            c
            for c in (
                "authorization_review_status",
                "approved_by_user_id",
                "approved_by_email",
                "approved_at",
                "allow_storage",
                "allow_commercial_use",
                "license_expires_at",
                "licensing_evidence_summary",
            )
            if c in existing
        ]
        if cols_to_drop:
            with op.batch_alter_table("official_datasets", schema=None) as batch_op:
                for c in cols_to_drop:
                    batch_op.drop_column(c)
