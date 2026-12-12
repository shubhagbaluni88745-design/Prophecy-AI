"""phase_d2_official_data_acquisition

Revision ID: e5f6a7b8c9d0
Revises: d4e5f6a7b8c9
Create Date: 2026-12-12 15:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "e5f6a7b8c9d0"
down_revision: Union[str, None] = "d4e5f6a7b8c9"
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

    if _table_exists(bind, "data_sources"):
        missing_ds = [
            c
            for c in [
                sa.Column("publisher_organization", sa.String(length=180), nullable=False, server_default=""),
                sa.Column("source_classification", sa.String(length=48), nullable=False, server_default="unknown"),
                sa.Column("license_status", sa.String(length=32), nullable=False, server_default="unverified"),
                sa.Column("permitted_use_notes", sa.Text(), nullable=False, server_default=""),
            ]
            if not _column_exists(bind, "data_sources", c.name)
        ]
        if missing_ds:
            with op.batch_alter_table("data_sources", schema=None) as batch_op:
                for col in missing_ds:
                    batch_op.add_column(col)

    if not _table_exists(bind, "official_datasets"):
        op.create_table(
            "official_datasets",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("dataset_key", sa.String(length=100), nullable=False),
            sa.Column("source_id", sa.Integer(), nullable=False),
            sa.Column("title", sa.String(length=220), nullable=False),
            sa.Column("publisher", sa.String(length=180), nullable=False),
            sa.Column("source_classification", sa.String(length=48), nullable=False, server_default="unknown"),
            sa.Column("dataset_url", sa.String(length=500), nullable=False),
            sa.Column("resource_identifier", sa.String(length=160), nullable=True),
            sa.Column("data_category", sa.String(length=64), nullable=False),
            sa.Column("geographic_resolution", sa.String(length=32), nullable=False, server_default="national"),
            sa.Column("temporal_coverage", sa.String(length=120), nullable=False, server_default=""),
            sa.Column("update_frequency", sa.String(length=48), nullable=False, server_default="quarterly"),
            sa.Column("access_method", sa.String(length=48), nullable=False, server_default="portal_interactive_export"),
            sa.Column("available_formats_json", sa.JSON(), nullable=False),
            sa.Column("license_name", sa.String(length=160), nullable=False, server_default="Unverified"),
            sa.Column("license_status", sa.String(length=32), nullable=False, server_default="unverified"),
            sa.Column("permitted_use", sa.Text(), nullable=False, server_default=""),
            sa.Column("attribution_text", sa.String(length=300), nullable=False, server_default=""),
            sa.Column("approved_for_ingestion", sa.Boolean(), nullable=False, server_default="0"),
            sa.Column("acquisition_status", sa.String(length=40), nullable=False, server_default="discovered"),
            sa.Column("publication_date", sa.Date(), nullable=True),
            sa.Column("last_retrieved_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("last_verified_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("sha256_checksum", sa.String(length=64), nullable=True),
            sa.Column("local_file_path", sa.String(length=300), nullable=True),
            sa.Column("file_size_bytes", sa.Integer(), nullable=True),
            sa.Column("record_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("covered_geo_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("known_limitations", sa.Text(), nullable=False, server_default=""),
            sa.Column("metadata_json", sa.JSON(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(["source_id"], ["data_sources.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("dataset_key"),
        )
        op.create_index(op.f("ix_official_datasets_id"), "official_datasets", ["id"], unique=False)
        op.create_index(op.f("ix_official_datasets_dataset_key"), "official_datasets", ["dataset_key"], unique=True)
        op.create_index(op.f("ix_official_datasets_source_id"), "official_datasets", ["source_id"], unique=False)
        op.create_index(op.f("ix_official_datasets_source_classification"), "official_datasets", ["source_classification"], unique=False)
        op.create_index(op.f("ix_official_datasets_data_category"), "official_datasets", ["data_category"], unique=False)
        op.create_index(op.f("ix_official_datasets_license_status"), "official_datasets", ["license_status"], unique=False)
        op.create_index(op.f("ix_official_datasets_approved_for_ingestion"), "official_datasets", ["approved_for_ingestion"], unique=False)
        op.create_index(op.f("ix_official_datasets_acquisition_status"), "official_datasets", ["acquisition_status"], unique=False)
        op.create_index(op.f("ix_official_datasets_sha256_checksum"), "official_datasets", ["sha256_checksum"], unique=False)

    if not _table_exists(bind, "acquisition_attempts"):
        op.create_table(
            "acquisition_attempts",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("dataset_id", sa.Integer(), nullable=False),
            sa.Column("source_id", sa.Integer(), nullable=False),
            sa.Column("attempted_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("attempt_mode", sa.String(length=48), nullable=False),
            sa.Column("status", sa.String(length=40), nullable=False),
            sa.Column("http_status_code", sa.Integer(), nullable=True),
            sa.Column("target_url", sa.String(length=500), nullable=False, server_default=""),
            sa.Column("local_file_path", sa.String(length=300), nullable=True),
            sa.Column("sha256_checksum", sa.String(length=64), nullable=True),
            sa.Column("is_duplicate_download", sa.Boolean(), nullable=False, server_default="0"),
            sa.Column("error_summary", sa.Text(), nullable=True),
            sa.Column("diagnostics_json", sa.JSON(), nullable=False),
            sa.ForeignKeyConstraint(["dataset_id"], ["official_datasets.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["source_id"], ["data_sources.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index(op.f("ix_acquisition_attempts_id"), "acquisition_attempts", ["id"], unique=False)
        op.create_index(op.f("ix_acquisition_attempts_dataset_id"), "acquisition_attempts", ["dataset_id"], unique=False)
        op.create_index(op.f("ix_acquisition_attempts_source_id"), "acquisition_attempts", ["source_id"], unique=False)
        op.create_index(op.f("ix_acquisition_attempts_attempted_at"), "acquisition_attempts", ["attempted_at"], unique=False)
        op.create_index(op.f("ix_acquisition_attempts_status"), "acquisition_attempts", ["status"], unique=False)

    if _table_exists(bind, "quarantined_records"):
        add_dataset_id = not _column_exists(bind, "quarantined_records", "dataset_id")
        add_res_status = not _column_exists(bind, "quarantined_records", "resolution_status")
        if add_dataset_id or add_res_status:
            with op.batch_alter_table("quarantined_records", schema=None) as batch_op:
                if add_dataset_id:
                    batch_op.add_column(sa.Column("dataset_id", sa.Integer(), nullable=True))
                    batch_op.create_foreign_key(
                        "fk_quarantine_dataset_id",
                        "official_datasets",
                        ["dataset_id"],
                        ["id"],
                        ondelete="SET NULL",
                    )
                    batch_op.create_index(op.f("ix_quarantined_records_dataset_id"), ["dataset_id"], unique=False)
                if add_res_status:
                    batch_op.add_column(sa.Column("resolution_status", sa.String(length=32), nullable=False, server_default="open"))


def downgrade() -> None:
    bind = op.get_bind()

    if _table_exists(bind, "quarantined_records"):
        with op.batch_alter_table("quarantined_records", schema=None) as batch_op:
            if _column_exists(bind, "quarantined_records", "dataset_id"):
                try:
                    batch_op.drop_constraint("fk_quarantine_dataset_id", type_="foreignkey")
                except Exception:
                    pass
                if _index_exists(bind, "quarantined_records", "ix_quarantined_records_dataset_id"):
                    batch_op.drop_index("ix_quarantined_records_dataset_id")
                batch_op.drop_column("dataset_id")
            if _column_exists(bind, "quarantined_records", "resolution_status"):
                batch_op.drop_column("resolution_status")

    if _table_exists(bind, "acquisition_attempts"):
        op.drop_table("acquisition_attempts")

    if _table_exists(bind, "official_datasets"):
        op.drop_table("official_datasets")

    if _table_exists(bind, "data_sources"):
        with op.batch_alter_table("data_sources", schema=None) as batch_op:
            for col in (
                "permitted_use_notes",
                "license_status",
                "source_classification",
                "publisher_organization",
            ):
                if _column_exists(bind, "data_sources", col):
                    batch_op.drop_column(col)
