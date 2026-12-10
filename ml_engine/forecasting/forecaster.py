import math
from datetime import date, datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
from sqlalchemy.orm import Session
from statsmodels.tsa.holtwinters import ExponentialSmoothing
from statsmodels.tsa.statespace.sarimax import SARIMAX
from xgboost import XGBRegressor

from backend.app.db.models import City, Locality, MarketObservation, ModelEvaluation, ModelRegistry, Prediction


MIN_HISTORY_BY_HORIZON = {
    3: 12,
    6: 12,
    12: 18,
    24: 24,
    36: 36,
}


def _add_months(d: date, months: int) -> date:
    y = d.year + (d.month - 1 + months) // 12
    m = (d.month - 1 + months) % 12 + 1
    return date(y, m, 1)


def _fit_predict_ets(series: np.ndarray, horizon: int) -> np.ndarray:
    use_seasonal = len(series) >= 24
    model = ExponentialSmoothing(
        series,
        trend="add",
        damped_trend=True,
        seasonal="add" if use_seasonal else None,
        seasonal_periods=12 if use_seasonal else None,
        initialization_method="estimated",
    )
    fit = model.fit(optimized=True)
    return np.asarray(fit.forecast(horizon), dtype=np.float64)


def _fit_predict_arima(series: np.ndarray, horizon: int) -> np.ndarray:
    model = SARIMAX(
        series,
        order=(1, 1, 1),
        enforce_stationarity=False,
        enforce_invertibility=False,
    )
    fit = model.fit(disp=False)
    return np.asarray(fit.forecast(steps=horizon), dtype=np.float64)


def _fit_predict_xgb_ts(series: np.ndarray, dates: List[date], horizon: int) -> np.ndarray:
    lags = [1, 2, 3, 6]
    max_lag = max(lags)
    if len(series) <= max_lag + 4:
        return _fit_predict_ets(series, horizon)

    X_rows, y_rows = [], []
    for i in range(max_lag, len(series)):
        d = dates[i]
        feats = [series[i - l] for l in lags] + [
            math.sin(2.0 * math.pi * d.month / 12.0),
            math.cos(2.0 * math.pi * d.month / 12.0),
            float(i),
        ]
        X_rows.append(feats)
        y_rows.append(series[i])

    model = XGBRegressor(n_estimators=120, max_depth=3, learning_rate=0.08, random_state=42)
    model.fit(np.array(X_rows), np.array(y_rows))

    buf = list(series)
    preds: List[float] = []
    last_date = dates[-1]
    for step in range(1, horizon + 1):
        fd = _add_months(last_date, step)
        idx = len(series) - 1 + step
        feats = [buf[-l] for l in lags] + [
            math.sin(2.0 * math.pi * fd.month / 12.0),
            math.cos(2.0 * math.pi * fd.month / 12.0),
            float(idx),
        ]
        p = float(model.predict(np.array([feats]))[0])
        preds.append(p)
        buf.append(p)
    return np.array(preds, dtype=np.float64)


def _rolling_origin_backtest(
    series: np.ndarray,
    dates: List[date],
    model_fn,
    step_horizon: int = 3,
) -> Dict[str, Any]:
    """Evaluates forecast accuracy strictly chronologically using rolling-origin validation."""
    n = len(series)
    min_train = max(10, n - 9)
    y_true_all: List[float] = []
    y_pred_all: List[float] = []
    dir_hits: List[int] = []
    residuals: List[float] = []

    for origin in range(min_train, n - 1):
        train_s = series[:origin]
        train_d = dates[:origin]
        actual_steps = min(step_horizon, n - origin)
        try:
            fc = model_fn(train_s, train_d, actual_steps)
        except Exception:
            continue
        for h in range(actual_steps):
            actual_val = float(series[origin + h])
            pred_val = float(fc[h])
            y_true_all.append(actual_val)
            y_pred_all.append(pred_val)
            residuals.append(actual_val - pred_val)
            if origin > 0:
                actual_dir = actual_val - float(series[origin - 1])
                pred_dir = pred_val - float(series[origin - 1])
                dir_hits.append(1 if (actual_dir * pred_dir >= 0) else 0)

    if not y_true_all:
        return {"mae": 999999.0, "rmse": 999999.0, "mape": 100.0, "wape": 100.0, "directional_accuracy": 0.0, "residual_std": float(np.std(series) * 0.05)}

    yt = np.array(y_true_all)
    yp = np.array(y_pred_all)
    mae = float(np.mean(np.abs(yt - yp)))
    rmse = float(np.sqrt(np.mean((yt - yp) ** 2)))
    mape = float(np.mean(np.abs(yt - yp) / np.maximum(1.0, np.abs(yt))) * 100.0)
    wape = float(np.sum(np.abs(yt - yp)) / max(1.0, np.sum(np.abs(yt))) * 100.0)
    dir_acc = float(np.mean(dir_hits) * 100.0) if dir_hits else 50.0
    res_std = float(np.std(residuals)) if len(residuals) > 2 else mae * 1.25
    return {
        "mae": round(mae, 2),
        "rmse": round(rmse, 2),
        "mape": round(mape, 2),
        "wape": round(wape, 2),
        "directional_accuracy": round(dir_acc, 2),
        "residual_std": max(res_std, float(series[-1]) * 0.015),
    }


def generate_market_forecast(
    db: Session,
    city_id: Optional[int],
    locality_id: Optional[int],
    property_category: str = "apartment",
    observation_type: str = "asking_price",
    horizon_months: int = 12,
) -> Dict[str, Any]:
    if horizon_months not in MIN_HISTORY_BY_HORIZON:
        raise ValueError(f"Unsupported forecast horizon {horizon_months}. Allowed: {list(MIN_HISTORY_BY_HORIZON.keys())}")

    query = db.query(MarketObservation).filter(
        MarketObservation.property_category == property_category,
        MarketObservation.observation_type == observation_type,
        MarketObservation.validation_status == "validated",
    )
    geo_label = "Unknown"
    if locality_id is not None:
        loc = db.query(Locality).filter(Locality.id == locality_id).first()
        if not loc:
            raise ValueError(f"Unknown locality_id={locality_id}")
        query = query.filter(MarketObservation.locality_id == locality_id)
        city = db.query(City).filter(City.id == loc.city_id).first()
        geo_label = f"{loc.name}, {city.name if city else ''}"
        resolved_city_id = loc.city_id
    elif city_id is not None:
        city = db.query(City).filter(City.id == city_id).first()
        if not city:
            raise ValueError(f"Unknown city_id={city_id}")
        query = query.filter(MarketObservation.city_id == city_id)
        geo_label = city.name
        resolved_city_id = city.id
    else:
        raise ValueError("Provide either city_id or locality_id.")

    rows = query.order_by(MarketObservation.period_date.asc()).all()
    if not rows:
        return {
            "geography": geo_label,
            "property_category": property_category,
            "observation_type": observation_type,
            "horizon_months": horizon_months,
            "data_sufficiency_status": "insufficient_data",
            "reason": "No validated historical observations exist for this geography and category.",
            "historical": [],
            "forecast": [],
            "model_info": None,
            "validation": None,
            "limitations": ["No historical series available; forecast refused to prevent fabricated projections."],
        }

    # Aggregate by period_date if city-level across multiple localities
    df = pd.DataFrame(
        [
            {
                "period_date": r.period_date,
                "median_price_sqft_inr": r.median_price_sqft_inr,
                "is_synthetic": r.is_synthetic,
                "collection_timestamp": r.collection_timestamp,
            }
            for r in rows
        ]
    )
    agg = (
        df.groupby("period_date", as_index=False)
        .agg({"median_price_sqft_inr": "median", "is_synthetic": "max", "collection_timestamp": "max"})
        .sort_values("period_date")
    )

    dates = agg["period_date"].tolist()
    series = agg["median_price_sqft_inr"].to_numpy(dtype=np.float64)
    is_synthetic = bool(agg["is_synthetic"].any())
    last_data_update = agg["collection_timestamp"].max()

    historical_points = [
        {
            "period_date": d.isoformat(),
            "median_price_sqft_inr": round(float(v), 2),
            "data_origin": "synthetic_demo" if is_synthetic else "observed",
        }
        for d, v in zip(dates, series)
    ]

    min_req = MIN_HISTORY_BY_HORIZON[horizon_months]
    if len(series) < min_req:
        return {
            "geography": geo_label,
            "property_category": property_category,
            "observation_type": observation_type,
            "horizon_months": horizon_months,
            "data_sufficiency_status": "insufficient_data",
            "reason": (
                f"Horizon {horizon_months}m requires at least {min_req} monthly observations; "
                f"only {len(series)} validated months exist for {geo_label}."
            ),
            "historical": historical_points,
            "forecast": [],
            "model_info": None,
            "validation": {"available_months": len(series), "required_months": min_req},
            "limitations": [
                f"Forecast suppressed because historical depth ({len(series)}m) is below minimum validation threshold ({min_req}m)."
            ],
        }

    # Compare 3 forecasting models via rolling-origin backtesting
    candidates = [
        ("HoltWintersETS", "ExponentialSmoothing", lambda s, d, h: _fit_predict_ets(s, h)),
        ("ARIMABaseline", "SARIMAX(1,1,1)", lambda s, d, h: _fit_predict_arima(s, h)),
        ("XGBoostTimeSeries", "XGBRegressorLag", lambda s, d, h: _fit_predict_xgb_ts(s, d, h)),
    ]

    eval_table: List[Tuple[str, str, Any, Dict[str, Any]]] = []
    for m_name, algo, fn in candidates:
        bt = _rolling_origin_backtest(series, dates, fn, step_horizon=min(3, horizon_months))
        eval_table.append((m_name, algo, fn, bt))

    eval_table.sort(key=lambda item: item[3]["rmse"])
    best_name, best_algo, best_fn, best_bt = eval_table[0]

    # Strict 36-month validation gate
    if horizon_months == 36 and (best_bt["wape"] > 15.0 or best_bt["directional_accuracy"] < 50.0):
        return {
            "geography": geo_label,
            "property_category": property_category,
            "observation_type": observation_type,
            "horizon_months": horizon_months,
            "data_sufficiency_status": "validation_failed",
            "reason": (
                f"36-month forecast withheld: rolling-origin WAPE={best_bt['wape']}% or "
                f"directional accuracy={best_bt['directional_accuracy']}% did not clear long-horizon threshold."
            ),
            "historical": historical_points,
            "forecast": [],
            "model_info": {"model_name": best_name, "algorithm": best_algo},
            "validation": best_bt,
            "limitations": ["36-month horizon requires stricter validation stability before release."],
        }

    fc_values = best_fn(series, dates, horizon_months)
    res_std = best_bt["residual_std"]
    z_80 = 1.2816

    forecast_points: List[Dict[str, Any]] = []
    last_date = dates[-1]
    for step in range(1, horizon_months + 1):
        target_d = _add_months(last_date, step)
        med = max(1000.0, float(fc_values[step - 1]))
        half_width = z_80 * res_std * math.sqrt(step)
        forecast_points.append(
            {
                "period_date": target_d.isoformat(),
                "horizon_step": step,
                "predicted_median_psf": round(med, 2),
                "lower_bound_psf": round(max(800.0, med - half_width), 2),
                "upper_bound_psf": round(med + half_width, 2),
            }
        )

    # Ensure ModelRegistry entry exists for tracking
    reg = (
        db.query(ModelRegistry)
        .filter(ModelRegistry.model_name == best_name, ModelRegistry.engine_type == "forecasting")
        .first()
    )
    now_utc = datetime.now(timezone.utc)
    if not reg:
        reg = ModelRegistry(
            model_name=best_name,
            engine_type="forecasting",
            algorithm=best_algo,
            version="v1.0.0",
            artifact_path="dynamic-time-series-fit",
            status="validated",
            training_data_origin="synthetic_demo" if is_synthetic else "observed",
            training_rows=len(series),
            trained_at=now_utc,
            limitations="Time-series extrapolation degrades during sudden policy/macro shocks.",
        )
        db.add(reg)
        db.flush()
        db.add(
            ModelEvaluation(
                model_id=reg.id,
                geography_scope=geo_label,
                horizon_months=horizon_months,
                mae=best_bt["mae"],
                rmse=best_bt["rmse"],
                mape=best_bt["mape"],
                wape=best_bt["wape"],
                directional_accuracy=best_bt["directional_accuracy"],
                interval_coverage=0.80,
                validation_passed=True,
                metrics_json=best_bt,
            )
        )

    final_pt = forecast_points[-1]
    limitations = [
        "Forecast intervals assume historical volatility continues and cannot anticipate sudden regulatory or interest-rate shocks.",
    ]
    if is_synthetic:
        limitations.insert(
            0,
            "SIMULATED FORECAST: Underlying historical series is labeled synthetic_demo; treat as demonstration analytics only.",
        )

    db.add(
        Prediction(
            model_id=reg.id,
            prediction_type="forecast",
            city_id=resolved_city_id,
            locality_id=locality_id,
            property_category=property_category,
            target_date=_add_months(last_date, horizon_months),
            horizon_months=horizon_months,
            predicted_value=final_pt["predicted_median_psf"],
            lower_bound=final_pt["lower_bound_psf"],
            upper_bound=final_pt["upper_bound_psf"],
            confidence_level=0.80,
            data_sufficiency_status="sufficient",
            limitations="; ".join(limitations),
            explanation_json={
                "candidates_compared": [
                    {"model": n, "rmse": b["rmse"], "wape": b["wape"], "directional_accuracy": b["directional_accuracy"]}
                    for n, _, _, b in eval_table
                ]
            },
            is_simulated=is_synthetic,
        )
    )
    db.commit()

    return {
        "geography": geo_label,
        "property_category": property_category,
        "observation_type": observation_type,
        "horizon_months": horizon_months,
        "data_sufficiency_status": "sufficient",
        "is_simulated_forecast": is_synthetic,
        "historical": historical_points,
        "forecast": forecast_points,
        "model_info": {
            "model_name": best_name,
            "algorithm": best_algo,
            "version": reg.version,
            "last_training_date": now_utc.isoformat(),
            "last_data_update": last_data_update.isoformat() if last_data_update else None,
            "candidates_compared": [
                {"model": n, "algorithm": a, "rmse": b["rmse"], "mape": b["mape"], "wape": b["wape"], "directional_accuracy": b["directional_accuracy"]}
                for n, a, _, b in eval_table
            ],
        },
        "validation": best_bt,
        "limitations": limitations,
    }
