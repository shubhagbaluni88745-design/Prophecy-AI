import os
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# Use isolated test DB for pytest runs
TEST_DB_PATH = ROOT / "test_prophecy.db"
os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB_PATH.as_posix()}"
os.environ["MLFLOW_TRACKING_URI"] = f"sqlite:///{(ROOT / 'test_mlflow.db').as_posix()}"
os.environ["RATE_LIMIT_DEFAULT"] = "1000/minute"
os.environ["RATE_LIMIT_AGENT"] = "1000/minute"

from backend.app.db.base import Base
from backend.app.db.session import SessionLocal, engine
from backend.app.main import app
from data_engine.pipeline.demo_generator import seed_geography_and_sources, seed_synthetic_demo_data
from ml_engine.anomaly.detector import run_anomaly_detection
from ml_engine.valuation.trainer import train_valuation_models


@pytest.fixture(scope="session", autouse=True)
def setup_test_database():
    if TEST_DB_PATH.exists():
        TEST_DB_PATH.unlink()
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        seed_geography_and_sources(db)
        seed_synthetic_demo_data(db)
        train_valuation_models(db)
        run_anomaly_detection(db)
    yield
    engine.dispose()
    for p in (TEST_DB_PATH, ROOT / "test_mlflow.db"):
        if p.exists():
            try:
                p.unlink()
            except PermissionError:
                pass


@pytest.fixture()
def client():
    with TestClient(app) as c:
        yield c
