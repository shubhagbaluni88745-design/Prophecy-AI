"""Deterministic unit tests for Phase 6 statistical drift helpers."""

import numpy as np

from ml_engine.reliability.drift import (
    compute_categorical_drift,
    compute_missing_rate_drift,
    compute_numeric_drift,
)


def test_stable_numerical_distribution():
    rng = np.random.default_rng(42)
    ref = rng.normal(10000, 1200, size=60).tolist()
    cur = rng.normal(10050, 1180, size=60).tolist()

    res = compute_numeric_drift(ref, cur, "price_per_sqft_inr")
    assert res["data_sufficiency"] == "sufficient"
    assert res["severity"] == "normal"
    assert res["psi"] < 0.10
    assert res["ks_p_value"] >= 0.05


def test_detectable_numerical_feature_drift():
    rng = np.random.default_rng(7)
    ref = rng.normal(8500, 700, size=60).tolist()
    cur = rng.normal(14500, 900, size=60).tolist()

    res = compute_numeric_drift(ref, cur, "price_per_sqft_inr")
    assert res["data_sufficiency"] == "sufficient"
    assert res["severity"] == "critical"
    assert res["psi"] >= 0.25
    assert res["ks_p_value"] < 0.01
    assert res["mean_shift_pct"] > 50.0


def test_categorical_distribution_and_missing_value_drift():
    ref_cats = ["apartment"] * 45 + ["builder_floor"] * 5
    cur_cats = ["apartment"] * 20 + ["builder_floor"] * 15 + ["villa"] * 15
    cat_res = compute_categorical_drift(ref_cats, cur_cats, "property_type")

    assert cat_res["data_sufficiency"] == "sufficient"
    assert cat_res["severity"] == "critical"
    assert cat_res["tvd"] >= 0.20

    miss_res = compute_missing_rate_drift(2, 50, 18, 50, "carpet_area_sqft_missing_rate")
    assert miss_res["data_sufficiency"] == "sufficient"
    assert miss_res["severity"] == "critical"
    assert miss_res["rate_delta_pp"] == 32.0


def test_insufficient_sample_sizes_do_not_fabricate_drift_scores():
    num_res = compute_numeric_drift([9000, 9200, 9400], [12000, 12500], "built_up_area_sqft")
    assert num_res["data_sufficiency"] == "insufficient_data"
    assert num_res["severity"] == "insufficient_data"
    assert num_res["psi"] is None
    assert num_res["ks_statistic"] is None

    cat_res = compute_categorical_drift(["apartment"] * 5, ["villa"] * 5, "property_type")
    assert cat_res["data_sufficiency"] == "insufficient_data"
    assert cat_res["tvd"] is None
