import os
import shutil
import sys
import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# Isolate all test databases, MLflow runs, and model artifacts inside a temp folder
TEST_TMP_DIR = Path(tempfile.mkdtemp(prefix="prophecy_pytest_"))
TEST_DB_PATH = TEST_TMP_DIR / "test_prophecy.db"
TEST_MLFLOW_PATH = TEST_TMP_DIR / "test_mlflow.db"
TEST_ARTIFACTS_DIR = TEST_TMP_DIR / "artifacts"
TEST_ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
TEST_RAW_DIR = TEST_TMP_DIR / "raw"
TEST_RAW_DIR.mkdir(parents=True, exist_ok=True)

os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB_PATH.as_posix()}"
os.environ["MLFLOW_TRACKING_URI"] = f"sqlite:///{TEST_MLFLOW_PATH.as_posix()}"
os.environ["MODEL_ARTIFACTS_DIR"] = str(TEST_ARTIFACTS_DIR)
os.environ["DATA_RAW_DIR"] = str(TEST_RAW_DIR)
os.environ["RATE_LIMIT_DEFAULT"] = "1000/minute"
os.environ["RATE_LIMIT_AGENT"] = "1000/minute"
os.environ["APP_ENV"] = "test"
os.environ["SECRET_KEY"] = "prophecy-isolated-pytest-signing-key-2026-32bytes-ok"
os.environ["PREVIEW_TOKEN_SIGNING_KEY"] = ""

from backend.app.core.config import get_settings

get_settings.cache_clear()

from backend.app.db.base import Base
from backend.app.db.session import SessionLocal, engine
from backend.app.main import app
from data_engine.pipeline.demo_generator import seed_geography_and_sources, seed_synthetic_demo_data
from ml_engine.anomaly.detector import run_anomaly_detection
from ml_engine.valuation.trainer import train_valuation_models


@pytest.fixture(scope="session", autouse=True)
def setup_test_database():
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        seed_geography_and_sources(db)
        seed_synthetic_demo_data(db)
        train_valuation_models(db)
        run_anomaly_detection(db)
    yield
    engine.dispose()
    shutil.rmtree(TEST_TMP_DIR, ignore_errors=True)


@pytest.fixture()
def client():
    with TestClient(app) as c:
        yield c
