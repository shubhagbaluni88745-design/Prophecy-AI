"""
Idempotent CLI script to import the India-wide National Geographic Master Dataset
and public reference indicators into PROPHECY AI's database and export data/national/.

Usage:
    python scripts/import_national_data.py
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.app.db.session import SessionLocal
from data_engine.pipeline.national_exporter import export_national_datasets, run_national_import


def main() -> None:
    db = SessionLocal()
    try:
        summary = run_national_import(db)
        export_info = export_national_datasets(db, str(ROOT / "data" / "national"))
        print(json.dumps({"import_summary": summary, "export_summary": export_info["inventory_summary"]}, indent=2))
    finally:
        db.close()


if __name__ == "__main__":
    main()
