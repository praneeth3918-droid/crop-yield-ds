"""Phase 3 automated tests: dataset integrity, leakage controls, FAO-56 irrigation, and FastAPI."""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from api import index as api_mod
from backend.irrigation import (
    compute_et0_hargreaves,
    compute_et0_penman_monteith,
    compute_irrigation_plan,
    effective_rainfall_usda_scs,
)
from backend.train import add_strict_prior_year_lags, build_sowing_time_weather, FEATURE_COLS


# --- 1. Dataset & Tumkur 2017 outlier drop tests ---

def test_dataset_clean_and_tumkur_dropped():
    df = pd.read_csv(ROOT / "data" / "processed" / "crop_yield_dataset.csv")
    assert len(df) == 11082
    assert df.isna().sum().sum() == 0
    assert df.duplicated(subset=["state", "district", "crop", "season", "year"]).sum() == 0
    # Tumkur Cotton Kharif 2017 must be removed
    tumkur = df[
        (df["state"] == "Karnataka")
        & (df["district"] == "Tumkur")
        & (df["crop"] == "Cotton")
        & (df["season"] == "Kharif")
        & (df["year"] == 2017)
    ]
    assert len(tumkur) == 0
    assert df[df["crop"] == "Cotton"]["yield_t_ha"].max() < 1.5
    # Solapur 2002 drought & AP Rabi hybrid maize must be retained
    solapur = df[(df["district"] == "Solapur") & (df["crop"] == "Maize") & (df["season"] == "Kharif") & (df["year"] == 2002)]
    assert len(solapur) == 1
    assert df[(df["state"] == "Andhra Pradesh") & (df["crop"] == "Maize") & (df["season"] == "Rabi")]["yield_t_ha"].max() > 11.0
    # No Chhattisgarh
    assert "Chhattisgarh" not in set(df["state"].unique())


# --- 2. Leakage control tests ---

def test_no_target_or_same_season_production_in_features():
    forbidden = {"area_ha", "production_tonnes", "yield_t_ha", "yield", "production", "area", "year"}
    assert forbidden.isdisjoint(set(FEATURE_COLS))


def test_prior_year_lags_strictly_exclude_current_and_future_years():
    # Synthetic mini-panel to test mutation of year 2024 & 2025 cannot affect <= 2024 lags
    rows = []
    for yr, val in [(2020, 2.0), (2021, 2.5), (2022, 3.0), (2023, 3.5), (2024, 4.0), (2025, 4.5)]:
        rows.append({
            "state": "Telangana", "district": "Warangal", "crop": "Rice", "season": "Kharif",
            "year": yr, "yield_t_ha": val,
        })
    df1 = pd.DataFrame(rows)
    df2 = df1.copy()
    # Massively perturb 2024 and 2025 yields
    df2.loc[df2["year"] == 2024, "yield_t_ha"] = 999.0
    df2.loc[df2["year"] == 2025, "yield_t_ha"] = 888.0

    l1 = add_strict_prior_year_lags(df1)
    l2 = add_strict_prior_year_lags(df2)

    # First year must have NaN lags
    assert np.isnan(l1.loc[l1["year"] == 2020, "prev_year_yield"].iloc[0])
    # Rows up through 2024 must be IDENTICAL despite perturbing 2024 & 2025
    for col in ["prev_year_yield", "prev_3yr_avg_yield", "prev_5yr_avg_yield", "prev_all_avg_yield"]:
        a = l1.loc[l1["year"] <= 2024, col].to_numpy(dtype=float)
        b = l2.loc[l2["year"] <= 2024, col].to_numpy(dtype=float)
        np.testing.assert_allclose(a, b, equal_nan=True)

    # Verify exact expected value for 2023: prior years are 2020, 2021, 2022 -> mean 2.5
    assert math.isclose(l1.loc[l1["year"] == 2023, "prev_year_yield"].iloc[0], 3.0)
    assert math.isclose(l1.loc[l1["year"] == 2023, "prev_3yr_avg_yield"].iloc[0], 2.5)


def test_sowing_time_weather_strictly_excludes_current_and_future_years():
    wx_rows = []
    for yr, rain in [(2020, 500.0), (2021, 700.0), (2022, 600.0), (2023, 2000.0)]:
        wx_rows.append({
            "state": "Telangana", "district": "Nalgonda", "crop": "Cotton", "season": "Kharif", "year": yr,
            "temp_mean_c": 28.0, "temp_max_mean_c": 33.0, "temp_min_mean_c": 23.0,
            "temp_max_abs_c": 41.0, "temp_min_abs_c": 18.0, "rainfall_mm": rain,
            "rainy_days": 40, "max_daily_rain_mm": 60.0, "humidity_mean_pct": 68.0,
            "solar_mean_mj_m2_day": 18.0, "wind_mean_ms": 2.4, "gdd_c_days": 2200.0,
        })
    wx_df = pd.DataFrame(wx_rows)
    sow = build_sowing_time_weather(wx_df.copy(), wx_df)
    # 2023 sowing-time rainfall must equal mean(500, 700, 600) = 600.0, NOT include 2000.0
    assert math.isclose(sow.loc[sow["year"] == 2023, "rainfall_mm"].iloc[0], 600.0)
    # 2020 has no prior year -> NaN
    assert np.isnan(sow.loc[sow["year"] == 2020, "rainfall_mm"].iloc[0])


# --- 3. FAO-56 worked irrigation tests ---

def test_fao56_penman_monteith_worked_example():
    # Typical warm Deccan Kharif day (Hyderabad ~17.4 N, DOY 225, z=400 m)
    et0 = compute_et0_penman_monteith(
        temp_mean_c=28.0,
        temp_max_c=33.0,
        temp_min_c=23.0,
        humidity_mean_pct=65.0,
        solar_mj_m2_day=18.5,
        wind_ms=2.5,
        latitude_deg=17.4,
        elevation_m=400.0,
        day_of_year=225,
    )
    # Physically realistic range for semi-arid tropical monsoon day
    assert 3.5 <= et0 <= 6.5


def test_fao56_hargreaves_fallback_when_inputs_missing():
    et0_h = compute_et0_hargreaves(
        temp_mean_c=28.0, temp_max_c=34.0, temp_min_c=22.0, latitude_deg=17.4, day_of_year=225
    )
    assert 3.5 <= et0_h <= 7.5
    plan = compute_irrigation_plan(
        crop="Maize",
        season="Rabi",
        temp_mean_c=24.0,
        temp_max_mean_c=31.0,
        temp_min_mean_c=17.0,
        rainfall_mm=30.0,
        humidity_mean_pct=None,
        solar_mean_mj_m2_day=None,
        wind_mean_ms=None,
        area_ha=2.0,
        irrigation_method="drip",
    )
    assert "Hargreaves" in plan["et0_method"]
    assert plan["gross_requirement_mm"] > plan["net_requirement_mm"] > 0
    assert math.isclose(plan["total_volume_m3"], plan["gross_m3_per_ha"] * 2.0, rel_tol=1e-2)


def test_usda_scs_effective_rainfall_worked_values():
    # 100 mm in 1 month (<=250): 100 * (125 - 20) / 125 = 84.0 mm
    assert math.isclose(effective_rainfall_usda_scs(100.0, 30), 84.0, rel_tol=1e-3)
    # 300 mm in 1 month (>250): 125 + 0.1 * 300 = 155.0 mm
    assert math.isclose(effective_rainfall_usda_scs(300.0, 30), 155.0, rel_tol=1e-3)
    # Zero rain -> zero effective rainfall
    assert effective_rainfall_usda_scs(0.0, 120) == 0.0


def test_paddy_rice_percolation_and_awd_savings():
    base = dict(
        crop="Rice", season="Kharif",
        temp_mean_c=28.0, temp_max_mean_c=32.5, temp_min_mean_c=23.5,
        rainfall_mm=650.0, humidity_mean_pct=78.0, solar_mean_mj_m2_day=16.5, wind_mean_ms=2.2,
        soil_texture="Clay Loam", area_ha=1.0,
    )
    flood = compute_irrigation_plan(**base, irrigation_method="flood")
    awd = compute_irrigation_plan(**base, irrigation_method="awd_rice")
    assert flood["percolation_loss_mm"] > 0
    assert flood["ponding_mm"] == 50.0
    assert flood["land_prep_mm"] == 150.0
    # AWD saves substantial water over continuous flooding
    assert awd["percolation_loss_mm"] < flood["percolation_loss_mm"]
    assert awd["gross_requirement_mm"] < flood["gross_requirement_mm"]


def test_irrigation_function_has_no_yield_parameter():
    import inspect
    sig = inspect.signature(compute_irrigation_plan)
    assert all("yield" not in name.lower() for name in sig.parameters)


# --- 4. FastAPI endpoint tests ---

@pytest.fixture()
def client():
    api_mod.reset_artifacts_cache()
    return TestClient(api_mod.app)


def test_api_health_and_metrics(client: TestClient):
    h = client.get("/api/health")
    assert h.status_code == 200
    hb = h.json()
    assert hb["status"] == "ok"
    assert hb["model_loaded"] is True
    assert hb["districts_count"] == 82

    m = client.get("/api/metrics")
    assert m.status_code == 200
    mb = m.json()
    assert "test" in mb and "conformal" in mb
    assert mb["shap_verification"]["max_additivity_error"] < 1e-3

    r = client.get("/api/reference")
    assert r.status_code == 200
    assert len(r.json()["districts"]) == 82


def test_api_predict_provenance_shap_and_bounds(client: TestClient):
    payload = {
        "state": "Telangana",
        "district": "Warangal",
        "crop": "Rice",
        "season": "Kharif",
        "rainfall_mm": 720.0,
        "area_ha": 2.5,
        "irrigation_method": "awd_rice",
    }
    resp = client.post("/api/predict", json=payload)
    assert resp.status_code == 200
    data = resp.json()

    # Check bounds & positive yield
    p = data["prediction"]
    assert 0.0 <= p["lower_t_ha"] <= p["yield_t_ha"] <= p["upper_t_ha"]

    # Check provenance tagging ("user-provided" vs "assumed")
    fs = data["inputs_used"]["field_sources"]
    assert fs["rainfall_mm"] == "user-provided"
    assert fs["temp_mean_c"] == "assumed"
    assert fs["soil_ph"] == "assumed"

    # Check real TreeSHAP additivity: base + sum(shap) == raw model output
    ex = data["explainability"]
    shap_sum = ex["base_value_t_ha"] + sum(c["shap_value"] for c in ex["contributions"])
    assert math.isclose(shap_sum, ex["raw_model_output_t_ha"], abs_tol=5e-3)
    assert "not causation" in ex["disclaimer"].lower()

    # Check irrigation volume scales with area
    irr = data["irrigation"]
    assert irr["area_ha"] == 2.5
    assert math.isclose(irr["total_volume_m3"], irr["gross_m3_per_ha"] * 2.5, rel_tol=1e-2)
    assert data["risk"]["level"] in {"Low", "Moderate", "High"}


def test_api_predict_irrigation_only_change_leaves_yield_identical(client: TestClient):
    base = {
        "state": "Telangana", "district": "Nalgonda", "crop": "Cotton", "season": "Kharif",
        "area_ha": 1.0, "irrigation_method": "flood", "growth_stage": "full_season", "soil_moisture_pct_awc": 40.0,
    }
    alt = {
        **base,
        "area_ha": 5.0, "irrigation_method": "drip", "growth_stage": "mid", "soil_moisture_pct_awc": 80.0,
    }
    r1 = client.post("/api/predict", json=base).json()
    r2 = client.post("/api/predict", json=alt).json()
    # Yield must be EXACTLY identical; irrigation MUST change
    assert r1["prediction"]["yield_t_ha"] == r2["prediction"]["yield_t_ha"]
    assert r1["irrigation"]["gross_requirement_mm"] != r2["irrigation"]["gross_requirement_mm"]


def test_api_scenarios(client: TestClient):
    resp = client.post("/api/scenarios", json={
        "state": "Telangana",
        "district": "Nalgonda",
        "crop": "Cotton",
        "season": "Kharif",
        "area_ha": 2.0,
        "irrigation_method": "drip",
        "include_custom": True,
        "custom_weather": {"rainfall_mm": 450.0, "temp_mean_c": 29.0},
    })
    assert resp.status_code == 200
    body = resp.json()
    names = [s["scenario"] for s in body["scenarios"]]
    assert names == ["dry", "normal", "wet", "custom"]
    # Wet rainfall >= Normal rainfall >= Dry rainfall
    rains = {s["scenario"]: s["rainfall_mm"] for s in body["scenarios"]}
    assert rains["dry"] <= rains["normal"] <= rains["wet"]
    # Dry irrigation demand >= Wet irrigation demand
    irrs = {s["scenario"]: s["irrigation_gross_mm"] for s in body["scenarios"]}
    assert irrs["dry"] >= irrs["wet"]


def test_api_invalid_input_and_unknown_district(client: TestClient):
    # Invalid crop -> 422
    r422 = client.post("/api/predict", json={
        "state": "Telangana", "district": "Warangal", "crop": "Sugarcane", "season": "Kharif",
    })
    assert r422.status_code == 422

    # Tmax < Tmin -> 422
    r_temp = client.post("/api/predict", json={
        "state": "Telangana", "district": "Warangal", "crop": "Rice", "season": "Kharif",
        "temp_max_mean_c": 20.0, "temp_min_mean_c": 30.0,
    })
    assert r_temp.status_code == 422

    # Unknown district -> 404
    r404 = client.post("/api/predict", json={
        "state": "Telangana", "district": "NonExistentDistrict", "crop": "Rice", "season": "Kharif",
    })
    assert r404.status_code == 404


def test_api_missing_model_returns_503(monkeypatch):
    api_mod.reset_artifacts_cache()
    monkeypatch.setattr(api_mod, "MODEL_PATH", ROOT / "backend" / "does_not_exist.json")
    client = TestClient(api_mod.app)
    h = client.get("/api/health")
    assert h.status_code == 503
    p = client.post("/api/predict", json={
        "state": "Telangana", "district": "Warangal", "crop": "Rice", "season": "Kharif",
    })
    assert p.status_code == 503
    api_mod.reset_artifacts_cache()
