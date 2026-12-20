# PROPHECY AI — PHASE H5: ML ARTIFACT & RENDER FREE STRATEGY

**Constraint:** Render Free Web Service provides `512 MB` RAM and an **ephemeral container filesystem** (local files under `models/artifacts/` written outside the build slug disappear on restart/redeploy), while `models/artifacts/*` is gitignored (`~82 MB` locally across `5` training runs, including `15.5 MB` `RandomForestValuation_*.joblib` files).

---

## 1. Engine-by-Engine Artifact Dependency Audit

| Engine | Implementation | Storage Requirement | Behavior When Container Disk Is Fresh / Empty |
|---|---|---|---|
| **Engine A — Property Valuation** (`ml_engine/valuation/predictor.py`, `trainer.py`) | **File-backed (`joblib.load`)** via `ModelRegistry.artifact_path` + `resolve_artifact_path()` fallback | Needs trained `.joblib` artifact (`LightGBMValuation_*.joblib` `~365 KB`, `RidgeLinearBaseline_*.joblib` `~8 KB`, `XGBoostValuation_*.joblib` `~559 KB`; `RandomForestValuation_*.joblib` `~15.5 MB`) | `_get_production_valuation_bundle()` raises `RuntimeError` -> `/api/v1/property/valuation` and `/coverage` return **`HTTP 503`** ("Model artifact missing"), and `monitor.py` classifies the model **`untrained` / unavailable**. **Zero fake predictions are emitted.** |
| **Engine B — Market Forecasting** (`ml_engine/forecasting/forecaster.py:458`) | **Dynamic in-DB time-series fit** (`artifact_path="dynamic-time-series-fit"`) | **Zero `.joblib` files required** | Fits ARIMA / Holt-Winters / Ridge dynamically from `MarketObservation` rows in PostgreSQL (synthetic NCR baseline only; insufficient cities like Mumbai cleanly withhold forecasts). |
| **Engine C — Market Surveillance & Anomaly Detection** (`ml_engine/anomaly/detector.py:116`) | **Inline statistical + DB queries** (`artifact_path="inline://prophecy/anomaly/v1.1.0"`) | **Zero `.joblib` files required** | Reads `Anomaly`, `MarketObservation`, and `InfrastructureProject` rows directly from PostgreSQL. |
| **Model Registry, Versioning & Evaluations** (`model_registry`, `model_evaluations`) | **PostgreSQL DB tables** | Persisted cleanly in Supabase Postgres | Preserved across Render restarts (`version` timestamps + `MLflow` run metadata + `artifact_verified` live disk check in `monitor.py`). |

---

## 2. Safe ₹0 Options for Valuation Artifacts on Render Free

Do **not** blindly commit `82 MB` of local `.joblib` files to Git or fabricate predictions when artifacts are absent. Choose one of two clean, honest ₹0 strategies:

### Option A — Recommended Default for ₹0 Public Demo (`Zero-Ephemeral-Disk Reliance`)
1. Run `prepare_demo_database(train_models=False)` when initializing Supabase.
2. Keep Engine B (Forecasting) and Engine C (Surveillance) — plus Explorer, Comparison, Simulation, Investment, Market Intelligence, News & Infra, Data Reliability, and AI Assistant — **100% live from Supabase PostgreSQL**.
3. `/api/v1/property/valuation` and `/coverage` honestly report `HTTP 503` (unavailable in ₹0 stateless container mode), and the Model Reliability Scorecard shows real disk-verification state (`artifact_verified: false` / `untrained`), never faking predictions.

### Option B — Optional Demo NCR Valuation via Free Object Storage (`Cloudflare R2 Free Tier — ₹0 / 10 GB / Zero Egress`)
If live synthetic-NCR `/property/valuation` demo predictions are desired on Render without paying for persistent Render disks:
1. Run `prepare_demo_database(train_models=True)` once in a controlled environment (`LightGBMValuation` production artifact = `~365 KB`).
2. Upload ONLY the single `status="production"` `.joblib` artifact (verified via `SHA-256` checksum!) to a private **Cloudflare R2** bucket (or signed private GitHub Release asset).
3. At Render build time (`render.yaml` `buildCommand`), fetch that checksum-verified artifact into `/opt/render/project/src/models/artifacts/` so `resolve_artifact_path(prod_model.artifact_path)` locates it cleanly on disk inside the read-only build slug, **with zero training inside the `512 MB` runtime request worker**.
4. **Strict Safeguard:** Any missing/corrupted checksum immediately leaves the valuation route returning `HTTP 503` rather than serving unverified outputs.
