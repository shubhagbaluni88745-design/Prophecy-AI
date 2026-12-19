"""phase_d4_1_mumbai_thane_locality_fix

Revision ID: f1a2b3c4d5e6
Revises: f0a1b2c3d4e5
Create Date: 2026-12-19 16:35:00.000000

"""
from __future__ import annotations

from datetime import datetime, timezone
import json
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "f1a2b3c4d5e6"
down_revision: Union[str, None] = "f0a1b2c3d4e5"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


_DEPENDENT_CITY_LOCALITY_TABLES = (
    "market_observations",
    "rental_observations",
    "infrastructure_projects",
    "predictions",
    "alerts",
    "anomalies",
    "market_scenarios",
    "watchlist_localities",
    "saved_searches",
    "generated_reports",
    "notifications",
    "quarantined_records",
)


def _table_exists(bind, table: str) -> bool:
    return table in sa.inspect(bind).get_table_names()


def _column_exists(bind, table: str, col: str) -> bool:
    if not _table_exists(bind, table):
        return False
    return any(c["name"] == col for c in sa.inspect(bind).get_columns(table))


def _move_locality(bind, *, from_city_name: str, to_city_name: str, locality_name: str, pin_code: str, audit_action: str) -> None:
    if not _table_exists(bind, "cities") or not _table_exists(bind, "localities"):
        return

    from_city = bind.execute(
        sa.text("SELECT id FROM cities WHERE name = :name ORDER BY id ASC LIMIT 1"),
        {"name": from_city_name},
    ).fetchone()
    to_city = bind.execute(
        sa.text("SELECT id FROM cities WHERE name = :name ORDER BY id ASC LIMIT 1"),
        {"name": to_city_name},
    ).fetchone()
    if not from_city or not to_city:
        return

    from_city_id = int(from_city[0])
    to_city_id = int(to_city[0])

    src_loc = bind.execute(
        sa.text(
            "SELECT id FROM localities "
            "WHERE city_id = :cid AND name = :lname AND (pin_code = :pin OR pin_code IS NULL) "
            "ORDER BY id ASC LIMIT 1"
        ),
        {"cid": from_city_id, "lname": locality_name, "pin": pin_code},
    ).fetchone()
    if not src_loc:
        return

    loc_id = int(src_loc[0])
    existing_target_loc = bind.execute(
        sa.text("SELECT id FROM localities WHERE city_id = :cid AND name = :lname ORDER BY id ASC LIMIT 1"),
        {"cid": to_city_id, "lname": locality_name},
    ).fetchone()

    moved_rows: dict[str, int] = {}
    target_loc_id = int(existing_target_loc[0]) if existing_target_loc else loc_id

    for tbl in _DEPENDENT_CITY_LOCALITY_TABLES:
        if _column_exists(bind, tbl, "locality_id") and _column_exists(bind, tbl, "city_id"):
            res = bind.execute(
                sa.text(
                    f"UPDATE {tbl} SET city_id = :to_cid, locality_id = :to_lid "
                    f"WHERE locality_id = :from_lid AND city_id = :from_cid"
                ),
                {
                    "to_cid": to_city_id,
                    "to_lid": target_loc_id,
                    "from_lid": loc_id,
                    "from_cid": from_city_id,
                },
            )
            if res.rowcount:
                moved_rows[tbl] = int(res.rowcount)

    # Also update locality-only references if two rows needed merging
    if target_loc_id != loc_id:
        for tbl in ("properties", "property_listings", "transactions"):
            if _column_exists(bind, tbl, "locality_id"):
                res = bind.execute(
                    sa.text(f"UPDATE {tbl} SET locality_id = :to_lid WHERE locality_id = :from_lid"),
                    {"to_lid": target_loc_id, "from_lid": loc_id},
                )
                if res.rowcount:
                    moved_rows[tbl] = int(res.rowcount)
        bind.execute(sa.text("DELETE FROM localities WHERE id = :from_lid"), {"from_lid": loc_id})
    else:
        bind.execute(
            sa.text("UPDATE localities SET city_id = :to_cid WHERE id = :loc_id"),
            {"to_cid": to_city_id, "loc_id": loc_id},
        )

    if _table_exists(bind, "audit_logs"):
        details = json.dumps(
            {
                "locality_name": locality_name,
                "pin_code": pin_code,
                "locality_id": target_loc_id,
                "from_city_id": from_city_id,
                "from_city": from_city_name,
                "to_city_id": to_city_id,
                "to_city": to_city_name,
                "updated_child_rows": moved_rows,
                "records_deleted": 0,
            }
        )
        bind.execute(
            sa.text(
                "INSERT INTO audit_logs (user_id, action, resource, status_code, ip_address, details, created_at) "
                "VALUES (NULL, :action, :resource, 200, 'migration', :details, :created_at)"
            ),
            {
                "action": audit_action,
                "resource": f"localities:{target_loc_id}",
                "details": details,
                "created_at": datetime.now(timezone.utc),
            },
        )


def upgrade() -> None:
    bind = op.get_bind()
    _move_locality(
        bind,
        from_city_name="Mumbai",
        to_city_name="Thane",
        locality_name="Thane West",
        pin_code="400601",
        audit_action="d4_1_mumbai_thane_locality_fix",
    )


def downgrade() -> None:
    bind = op.get_bind()
    _move_locality(
        bind,
        from_city_name="Thane",
        to_city_name="Mumbai",
        locality_name="Thane West",
        pin_code="400601",
        audit_action="d4_1_mumbai_thane_locality_fix_revert",
    )
