"""phase_d1_ingestion_provenance

Revision ID: b2c3d4e5f6a7
Revises: a1b2c3d4e5f6
Create Date: 2026-12-11 12:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "b2c3d4e5f6a7"
down_revision: Union[str, None] = "a1b2c3d4e5f6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _cols(bind, table: str) -> set[str]:
    return {c["name"] for c in sa.inspect(bind).get_columns(table)}


def _add_if_missing(bind, table: str, columns: list[sa.Column]) -> None:
    existing = _cols(bind, table)
    missing = [c for c in columns if c.name not in existing]
    if not missing:
        return
    with op.batch_alter_table(table, schema=None) as batch_op:
        for col in missing:
            batch_op.add_column(col)


def _drop_if_present(bind, table: str, col_names: list[str]) -> None:
    existing = _cols(bind, table)
    to_drop = [name for name in col_names if name in existing]
    if not to_drop:
        return
    with op.batch_alter_table(table, schema=None) as batch_op:
        for name in to_drop:
            batch_op.drop_column(name)


def upgrade() -> None:
    bind = op.get_bind()
    tables = set(sa.inspect(bind).get_table_names())

    if "property_listings" in tables:
        _add_if_missing(
            bind,
            "property_listings",
            [
                sa.Column("currency", sa.String(length=8), server_default="INR", nullable=False),
                sa.Column("measurement_unit", sa.String(length=16), server_default="sqft", nullable=False),
                sa.Column("source_reference", sa.String(length=240), server_default="", nullable=False),
                sa.Column("license_classification", sa.String(length=48), server_default="synthetic_demo", nullable=False),
                sa.Column("verification_status", sa.String(length=32), server_default="synthetic_baseline", nullable=False),
            ],
        )

    if "transactions" in tables:
        _add_if_missing(
            bind,
            "transactions",
            [
                sa.Column("publication_date", sa.Date(), nullable=True),
                sa.Column("currency", sa.String(length=8), server_default="INR", nullable=False),
                sa.Column("measurement_unit", sa.String(length=16), server_default="sqft", nullable=False),
                sa.Column("source_reference", sa.String(length=240), server_default="", nullable=False),
                sa.Column("license_classification", sa.String(length=48), server_default="synthetic_demo", nullable=False),
                sa.Column("verification_status", sa.String(length=32), server_default="synthetic_baseline", nullable=False),
            ],
        )

    if "market_observations" in tables:
        _add_if_missing(
            bind,
            "market_observations",
            [
                sa.Column("publication_date", sa.Date(), nullable=True),
                sa.Column("currency", sa.String(length=8), server_default="INR", nullable=False),
                sa.Column("measurement_unit", sa.String(length=16), server_default="sqft", nullable=False),
                sa.Column("source_reference", sa.String(length=240), server_default="", nullable=False),
                sa.Column("license_classification", sa.String(length=48), server_default="synthetic_demo", nullable=False),
                sa.Column("verification_status", sa.String(length=32), server_default="synthetic_baseline", nullable=False),
            ],
        )

    if "market_indices" in tables:
        _add_if_missing(
            bind,
            "market_indices",
            [
                sa.Column("index_category", sa.String(length=48), server_default="official_residential_index", nullable=False),
                sa.Column("property_category", sa.String(length=64), nullable=True),
                sa.Column("publication_date", sa.Date(), nullable=True),
                sa.Column("measurement_unit", sa.String(length=32), server_default="index_points", nullable=False),
                sa.Column("currency", sa.String(length=8), nullable=True),
                sa.Column("verification_status", sa.String(length=32), server_default="verified_official", nullable=False),
                sa.Column("source_reference", sa.String(length=240), server_default="", nullable=False),
                sa.Column("license_classification", sa.String(length=48), server_default="public_authority_attribution", nullable=False),
            ],
        )

    if "economic_indicators" in tables:
        _add_if_missing(
            bind,
            "economic_indicators",
            [
                sa.Column("publication_date", sa.Date(), nullable=True),
                sa.Column("validation_status", sa.String(length=32), server_default="validated", nullable=False),
                sa.Column("verification_status", sa.String(length=32), server_default="verified_official", nullable=False),
                sa.Column("source_reference", sa.String(length=240), server_default="", nullable=False),
                sa.Column("license_classification", sa.String(length=48), server_default="public_authority_attribution", nullable=False),
            ],
        )

    if "rental_observations" not in tables:
        op.create_table(
            "rental_observations",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("locality_id", sa.Integer(), nullable=True),
            sa.Column("city_id", sa.Integer(), nullable=False),
            sa.Column("source_id", sa.Integer(), nullable=False),
            sa.Column("property_segment", sa.String(length=32), server_default="residential", nullable=False),
            sa.Column("property_category", sa.String(length=64), server_default="apartment", nullable=False),
            sa.Column("observation_type", sa.String(length=48), nullable=False),
            sa.Column("period_date", sa.Date(), nullable=False),
            sa.Column("publication_date", sa.Date(), nullable=True),
            sa.Column("monthly_rent_inr", sa.Float(), nullable=True),
            sa.Column("rent_per_sqft_inr", sa.Float(), nullable=True),
            sa.Column("currency", sa.String(length=8), server_default="INR", nullable=False),
            sa.Column("measurement_unit", sa.String(length=16), server_default="sqft", nullable=False),
            sa.Column("sample_count", sa.Integer(), nullable=False),
            sa.Column("collection_timestamp", sa.DateTime(timezone=True), nullable=False),
            sa.Column("validation_status", sa.String(length=32), nullable=False),
            sa.Column("verification_status", sa.String(length=32), server_default="verified_official", nullable=False),
            sa.Column("is_synthetic", sa.Boolean(), nullable=False),
            sa.Column("data_origin", sa.String(length=48), nullable=False),
            sa.Column("source_reference", sa.String(length=240), server_default="", nullable=False),
            sa.Column("license_classification", sa.String(length=48), server_default="commercial_licensed", nullable=False),
            sa.Column("raw_payload_json", sa.JSON(), nullable=True),
            sa.ForeignKeyConstraint(["city_id"], ["cities.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["locality_id"], ["localities.id"], ondelete="SET NULL"),
            sa.ForeignKeyConstraint(["source_id"], ["data_sources.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index("ix_rental_observations_id", "rental_observations", ["id"], unique=False)
        op.create_index("ix_rental_observations_city_id", "rental_observations", ["city_id"], unique=False)
        op.create_index("ix_rental_observations_locality_id", "rental_observations", ["locality_id"], unique=False)
        op.create_index("ix_rental_observations_period_date", "rental_observations", ["period_date"], unique=False)
        op.create_index("ix_rental_city_loc_type_period", "rental_observations", ["city_id", "locality_id", "observation_type", "period_date"], unique=False)

    if "quarantined_records" not in tables:
        op.create_table(
            "quarantined_records",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("ingestion_run_id", sa.Integer(), nullable=True),
            sa.Column("source_id", sa.Integer(), nullable=False),
            sa.Column("entity_type", sa.String(length=64), nullable=False),
            sa.Column("source_record_id", sa.String(length=160), nullable=True),
            sa.Column("city_id", sa.Integer(), nullable=True),
            sa.Column("locality_id", sa.Integer(), nullable=True),
            sa.Column("rejection_reason", sa.String(length=180), nullable=False),
            sa.Column("validation_issues_json", sa.JSON(), nullable=False),
            sa.Column("raw_payload_json", sa.JSON(), nullable=True),
            sa.Column("quarantined_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(["city_id"], ["cities.id"], ondelete="SET NULL"),
            sa.ForeignKeyConstraint(["ingestion_run_id"], ["ingestion_runs.id"], ondelete="SET NULL"),
            sa.ForeignKeyConstraint(["locality_id"], ["localities.id"], ondelete="SET NULL"),
            sa.ForeignKeyConstraint(["source_id"], ["data_sources.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index("ix_quarantined_records_id", "quarantined_records", ["id"], unique=False)
        op.create_index("ix_quarantined_records_entity_type", "quarantined_records", ["entity_type"], unique=False)
        op.create_index("ix_quarantined_records_quarantined_at", "quarantined_records", ["quarantined_at"], unique=False)


def downgrade() -> None:
    bind = op.get_bind()
    tables = set(sa.inspect(bind).get_table_names())

    if "quarantined_records" in tables:
        op.drop_table("quarantined_records")
    if "rental_observations" in tables:
        op.drop_table("rental_observations")

    if "economic_indicators" in tables:
        _drop_if_present(bind, "economic_indicators", ["license_classification", "source_reference", "verification_status", "validation_status", "publication_date"])
    if "market_indices" in tables:
        _drop_if_present(bind, "market_indices", ["license_classification", "source_reference", "verification_status", "currency", "measurement_unit", "publication_date", "property_category", "index_category"])
    if "market_observations" in tables:
        _drop_if_present(bind, "market_observations", ["verification_status", "license_classification", "source_reference", "measurement_unit", "currency", "publication_date"])
    if "transactions" in tables:
        _drop_if_present(bind, "transactions", ["verification_status", "license_classification", "source_reference", "measurement_unit", "currency", "publication_date"])
    if "property_listings" in tables:
        _drop_if_present(bind, "property_listings", ["verification_status", "license_classification", "source_reference", "measurement_unit", "currency"])
