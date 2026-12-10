"""india_wide_geographic_master

Revision ID: a1b2c3d4e5f6
Revises: f9a8c4120b71
Create Date: 2026-12-10 23:45:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "a1b2c3d4e5f6"
down_revision: Union[str, None] = "f9a8c4120b71"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _cols(bind, table: str) -> set[str]:
    return {c["name"] for c in sa.inspect(bind).get_columns(table)}


def upgrade() -> None:
    bind = op.get_bind()
    tables = set(sa.inspect(bind).get_table_names())

    if "districts" not in tables:
        op.create_table(
            "districts",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("state_id", sa.Integer(), nullable=False),
            sa.Column("name", sa.String(length=120), nullable=False),
            sa.Column("lgd_code", sa.String(length=16), nullable=True),
            sa.Column("census_2011_code", sa.String(length=16), nullable=True),
            sa.Column("headquarters", sa.String(length=120), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(["state_id"], ["states.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("state_id", "name", name="uq_district_state_name"),
        )
        op.create_index(op.f("ix_districts_id"), "districts", ["id"], unique=False)
        op.create_index(op.f("ix_districts_state_id"), "districts", ["state_id"], unique=False)
        op.create_index(op.f("ix_districts_name"), "districts", ["name"], unique=False)

    st_cols = _cols(bind, "states")
    with op.batch_alter_table("states", schema=None) as batch_op:
        if "is_union_territory" not in st_cols:
            batch_op.add_column(sa.Column("is_union_territory", sa.Boolean(), server_default="0", nullable=False))
        if "lgd_code" not in st_cols:
            batch_op.add_column(sa.Column("lgd_code", sa.String(length=16), nullable=True))
        if "census_2011_code" not in st_cols:
            batch_op.add_column(sa.Column("census_2011_code", sa.String(length=16), nullable=True))
        if "capital" not in st_cols:
            batch_op.add_column(sa.Column("capital", sa.String(length=120), nullable=True))
        if "census_2011_population" not in st_cols:
            batch_op.add_column(sa.Column("census_2011_population", sa.Integer(), nullable=True))
        if "source_attribution" not in st_cols:
            batch_op.add_column(sa.Column("source_attribution", sa.String(length=240), server_default="LGD / Census of India 2011", nullable=False))

    city_cols = _cols(bind, "cities")
    with op.batch_alter_table("cities", schema=None) as batch_op:
        if "district_id" not in city_cols:
            batch_op.add_column(sa.Column("district_id", sa.Integer(), nullable=True))
        if "district_name" not in city_cols:
            batch_op.add_column(sa.Column("district_name", sa.String(length=120), nullable=True))
        if "metropolitan_region" not in city_cols:
            batch_op.add_column(sa.Column("metropolitan_region", sa.String(length=140), nullable=True))
        if "alternative_names" not in city_cols:
            batch_op.add_column(sa.Column("alternative_names", sa.JSON(), nullable=True))
        if "lgd_code" not in city_cols:
            batch_op.add_column(sa.Column("lgd_code", sa.String(length=32), nullable=True))
        if "urban_classification" not in city_cols:
            batch_op.add_column(sa.Column("urban_classification", sa.String(length=64), nullable=True))
        if "census_population" not in city_cols:
            batch_op.add_column(sa.Column("census_population", sa.Integer(), nullable=True))
        if "census_population_year" not in city_cols:
            batch_op.add_column(sa.Column("census_population_year", sa.Integer(), nullable=True))
        if "nhb_residex_covered" not in city_cols:
            batch_op.add_column(sa.Column("nhb_residex_covered", sa.Boolean(), server_default="0", nullable=False))
        if "rbi_hpi_covered" not in city_cols:
            batch_op.add_column(sa.Column("rbi_hpi_covered", sa.Boolean(), server_default="0", nullable=False))
        if "smart_city" not in city_cols:
            batch_op.add_column(sa.Column("smart_city", sa.Boolean(), server_default="0", nullable=False))
        if "real_data_coverage_score" not in city_cols:
            batch_op.add_column(sa.Column("real_data_coverage_score", sa.Float(), server_default="0.0", nullable=False))
        if "last_verified_date" not in city_cols:
            batch_op.add_column(sa.Column("last_verified_date", sa.Date(), nullable=True))
        if "source_attribution" not in city_cols:
            batch_op.add_column(sa.Column("source_attribution", sa.String(length=240), server_default="LGD / Census of India 2011 / MoHUA", nullable=False))

    loc_cols = _cols(bind, "localities")
    with op.batch_alter_table("localities", schema=None) as batch_op:
        if "urban_area_name" not in loc_cols:
            batch_op.add_column(sa.Column("urban_area_name", sa.String(length=140), nullable=True))
        if "source_attribution" not in loc_cols:
            batch_op.add_column(sa.Column("source_attribution", sa.String(length=240), nullable=True))


def downgrade() -> None:
    bind = op.get_bind()
    tables = set(sa.inspect(bind).get_table_names())

    if "localities" in tables:
        loc_cols = _cols(bind, "localities")
        with op.batch_alter_table("localities", schema=None) as batch_op:
            for col in ("source_attribution", "urban_area_name"):
                if col in loc_cols:
                    batch_op.drop_column(col)

    if "cities" in tables:
        city_cols = _cols(bind, "cities")
        with op.batch_alter_table("cities", schema=None) as batch_op:
            for col in (
                "source_attribution",
                "last_verified_date",
                "real_data_coverage_score",
                "smart_city",
                "rbi_hpi_covered",
                "nhb_residex_covered",
                "census_population_year",
                "census_population",
                "urban_classification",
                "lgd_code",
                "alternative_names",
                "metropolitan_region",
                "district_name",
                "district_id",
            ):
                if col in city_cols:
                    batch_op.drop_column(col)

    if "states" in tables:
        st_cols = _cols(bind, "states")
        with op.batch_alter_table("states", schema=None) as batch_op:
            for col in (
                "source_attribution",
                "census_2011_population",
                "capital",
                "census_2011_code",
                "lgd_code",
                "is_union_territory",
            ):
                if col in st_cols:
                    batch_op.drop_column(col)

    if "districts" in tables:
        op.drop_table("districts")
