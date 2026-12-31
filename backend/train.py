"""Leak-free sowing-time XGBoost training with per-crop conformal intervals.

Follows MASTER_PROMPT.md Sections 7, 8, and 13:
- Strict chronological split:
    train       : 1998-2016 (19 years)
    validation  : 2017-2019 (3 years, early stopping only)
    calibration : 2020-2022 (3 years, conformal quantiles using sowing-time weather)
    test        : 2023-2025 (3 years, untouched evaluation)
- Previous-year district yield averages use strictly years < target year.
- Model trains on observed seasonal weather so it learns true weather sensitivity
  (required for Dry/Normal/Wet scenarios). Calibration and test evaluate with
  sowing-time weather estimates (mean of prior years only), so conformal intervals
  capture weather uncertainty. Observed-weather test accuracy is also reported as
  an upper bound.
- Compares honestly against a district historical-average baseline.
- Exports:
    backend/model.joblib
    backend/model.json            (lightweight XGBoost booster for Vercel + pred_contribs)
    backend/model_metrics.json    (metrics, conformal quantiles, split details, metadata)
    backend/reference_data.json   (82 district defaults, soil, lag yields, Dry/Normal/Wet scenarios)
"""

from __future__ import annotations

import datetime as dt
import json
import math
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
import shap
import xgboost as xgb
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score

ROOT = Path(__file__).resolve().parent.parent
PROC_DIR = ROOT / "data" / "processed"
OUT_DIR = ROOT / "backend"

DATA_PATH = PROC_DIR / "crop_yield_dataset.csv"
WEATHER_ALL_PATH = PROC_DIR / "seasonal_weather_all_years.csv"
DISTRICT_META_PATH = PROC_DIR / "district_metadata.csv"

MODEL_VERSION = "xgb-sowing-v1.0.0"
RANDOM_SEED = 42
CONFORMAL_ALPHA = 0.10  # 90% nominal coverage

TRAIN_END = 2016
VAL_END = 2019
CAL_END = 2022
# TEST: 2023-2025

WEATHER_COLS = [
    "temp_mean_c",
    "temp_max_mean_c",
    "temp_min_mean_c",
    "temp_max_abs_c",
    "temp_min_abs_c",
    "rainfall_mm",
    "rainy_days",
    "max_daily_rain_mm",
    "humidity_mean_pct",
    "solar_mean_mj_m2_day",
    "wind_mean_ms",
    "gdd_c_days",
]

LAG_COLS = [
    "prev_year_yield",
    "prev_3yr_avg_yield",
    "prev_5yr_avg_yield",
    "prev_all_avg_yield",
    "prev_3yr_std_yield",
]

SOIL_NUM_COLS = [
    "soil_ph",
    "soil_nitrogen_g_kg",
    "soil_clay_pct",
    "soil_sand_pct",
    "soil_silt_pct",
    "soil_fc_pct",
    "soil_wp_pct",
    "soil_awc_mm_m",
]

CAT_COLS = ["state", "district", "crop", "season", "soil_texture"]

FEATURE_COLS = [
    "state",
    "district",
    "crop",
    "season",
    "soil_texture",
    "latitude",
    "longitude",
    *SOIL_NUM_COLS,
    *WEATHER_COLS,
    "pre_sowing_rain_30d_mm",
    *LAG_COLS,
]

FEATURE_LABELS = {
    "state": "State",
    "district": "District",
    "crop": "Crop",
    "season": "Season",
    "soil_texture": "Soil Texture",
    "latitude": "Latitude",
    "longitude": "Longitude",
    "soil_ph": "Soil pH",
    "soil_nitrogen_g_kg": "Soil Nitrogen (g/kg)",
    "soil_clay_pct": "Soil Clay (%)",
    "soil_sand_pct": "Soil Sand (%)",
    "soil_silt_pct": "Soil Silt (%)",
    "soil_fc_pct": "Field Capacity (% vol)",
    "soil_wp_pct": "Wilting Point (% vol)",
    "soil_awc_mm_m": "Available Water Capacity (mm/m)",
    "temp_mean_c": "Mean Temperature (°C)",
    "temp_max_mean_c": "Mean Max Temp (°C)",
    "temp_min_mean_c": "Mean Min Temp (°C)",
    "temp_max_abs_c": "Extreme Max Temp (°C)",
    "temp_min_abs_c": "Extreme Min Temp (°C)",
    "rainfall_mm": "Seasonal Rainfall (mm)",
    "rainy_days": "Rainy Days (≥2.5 mm)",
    "max_daily_rain_mm": "Max Daily Rainfall (mm)",
    "humidity_mean_pct": "Mean Humidity (%)",
    "solar_mean_mj_m2_day": "Solar Radiation (MJ/m²/d)",
    "wind_mean_ms": "Wind Speed (m/s)",
    "gdd_c_days": "Growing Degree Days (°C·d)",
    "pre_sowing_rain_30d_mm": "Pre-Sowing 30d Rain (mm)",
    "prev_year_yield": "Prior-Year Yield (t/ha)",
    "prev_3yr_avg_yield": "Prior 3-Yr Avg Yield (t/ha)",
    "prev_5yr_avg_yield": "Prior 5-Yr Avg Yield (t/ha)",
    "prev_all_avg_yield": "Historical Avg Yield (t/ha)",
    "prev_3yr_std_yield": "Prior 3-Yr Yield Std (t/ha)",
}


def compute_metrics(y_true: np.ndarray, y_pred: np.ndarray) -> dict[str, float]:
    y_t = np.asarray(y_true, dtype=float)
    y_p = np.asarray(y_pred, dtype=float)
    mae = float(mean_absolute_error(y_t, y_p))
    rmse = float(math.sqrt(mean_squared_error(y_t, y_p)))
    r2 = float(r2_score(y_t, y_p)) if len(y_t) > 1 and np.var(y_t) > 0 else float("nan")
    return {
        "n": int(len(y_t)),
        "mae": round(mae, 4),
        "rmse": round(rmse, 4),
        "r2": round(r2, 4),
    }


def add_strict_prior_year_lags(df: pd.DataFrame) -> pd.DataFrame:
    """Compute strictly prior-year yield lags (years < current year only).

    Fallback hierarchy when a district has no prior record for a crop-season yet:
      1. prior years of same (state, district, crop, season)
      2. prior years of same (state, crop, season)
      3. prior years of same (crop, season)
      4. prior years of same (crop)
    Never uses the current row's target or any future year.
    """
    out = df.sort_values(["year", "state", "district", "crop", "season"]).copy()
    for c in LAG_COLS:
        out[c] = np.nan

    # Store sorted lists of (year, yield) strictly populated year-by-year
    dist_hist: dict[tuple[str, str, str, str], list[float]] = {}
    state_hist: dict[tuple[str, str, str], list[float]] = {}
    crop_season_hist: dict[tuple[str, str], list[float]] = {}
    crop_hist: dict[str, list[float]] = {}

    # Track fallback values for first year (1998) — strictly NaN (XGBoost handles missing natively)
    for yr in sorted(out["year"].unique()):
        idx = out.index[out["year"] == yr]
        # 1. Read ONLY from histories containing strictly years < yr
        for i in idx:
            r = out.loc[i]
            dk = (r["state"], r["district"], r["crop"], r["season"])
            sk = (r["state"], r["crop"], r["season"])
            ck = (r["crop"], r["season"])
            cr = r["crop"]

            hist = dist_hist.get(dk)
            if not hist:
                hist = state_hist.get(sk) or crop_season_hist.get(ck) or crop_hist.get(cr)

            if hist:
                last3 = hist[-3:]
                last5 = hist[-5:]
                out.at[i, "prev_year_yield"] = float(hist[-1])
                out.at[i, "prev_3yr_avg_yield"] = float(np.mean(last3))
                out.at[i, "prev_5yr_avg_yield"] = float(np.mean(last5))
                out.at[i, "prev_all_avg_yield"] = float(np.mean(hist))
                out.at[i, "prev_3yr_std_yield"] = float(np.std(last3)) if len(last3) >= 2 else 0.0

        # 2. Only AFTER assigning all rows of year `yr`, append year `yr` outcomes
        for i in idx:
            r = out.loc[i]
            y_val = float(r["yield_t_ha"])
            dk = (r["state"], r["district"], r["crop"], r["season"])
            sk = (r["state"], r["crop"], r["season"])
            ck = (r["crop"], r["season"])
            cr = r["crop"]
            dist_hist.setdefault(dk, []).append(y_val)
            state_hist.setdefault(sk, []).append(y_val)
            crop_season_hist.setdefault(ck, []).append(y_val)
            crop_hist.setdefault(cr, []).append(y_val)

    return out.sort_index()


def build_sowing_time_weather(df: pd.DataFrame, wx_all: pd.DataFrame) -> pd.DataFrame:
    """Replace seasonal weather with strictly prior-year mean for each row's (state, district, crop, season, year).

    Uses seasonal_weather_all_years.csv so even if a district didn't plant the crop
    in a prior year, the true meteorological history (< year) is still available.
    `pre_sowing_rain_30d_mm` is left as observed because it happens BEFORE sowing.
    """
    out = df.copy()
    wx_sorted = wx_all.sort_values(["state", "district", "crop", "season", "year"])
    grouped = {
        k: g.reset_index(drop=True)
        for k, g in wx_sorted.groupby(["state", "district", "crop", "season"], sort=False)
    }

    for i, r in out.iterrows():
        key = (r["state"], r["district"], r["crop"], r["season"])
        yr = int(r["year"])
        g = grouped.get(key)
        if g is None:
            continue
        prior = g[g["year"] < yr]
        if len(prior) == 0:
            # First year in record — set weather NaN (no future peeking!)
            for wc in WEATHER_COLS:
                out.at[i, wc] = np.nan
        else:
            for wc in WEATHER_COLS:
                out.at[i, wc] = float(prior[wc].mean())
    return out


def encode_features_numpy(
    df: pd.DataFrame,
    cat_levels: dict[str, list[str]],
) -> tuple[np.ndarray, list[str]]:
    """Convert feature DataFrame to a pure float32 NumPy matrix + XGBoost feature_types."""
    cols = []
    ftypes = []
    for c in FEATURE_COLS:
        if c in CAT_COLS:
            mapping = {v: float(i) for i, v in enumerate(cat_levels[c])}
            vals = df[c].map(mapping).fillna(-1.0).to_numpy(dtype=np.float32)
            cols.append(vals)
            ftypes.append("c")
        else:
            vals = pd.to_numeric(df[c], errors="coerce").to_numpy(dtype=np.float32)
            cols.append(vals)
            ftypes.append("q")
    return np.column_stack(cols), ftypes


def conformal_quantile(abs_residuals: np.ndarray, alpha: float = CONFORMAL_ALPHA) -> float:
    """Finite-sample split-conformal quantile: ceil((n+1)*(1-alpha))/n."""
    r = np.sort(np.asarray(abs_residuals, dtype=float))
    n = len(r)
    if n == 0:
        return float("nan")
    rank = int(math.ceil((n + 1) * (1.0 - alpha)))
    rank = min(max(rank, 1), n)
    return float(r[rank - 1])


def evaluate_intervals(
    y_true: np.ndarray,
    y_pred: np.ndarray,
    crops: np.ndarray,
    q_by_crop: dict[str, float],
    q_global: float,
) -> dict[str, Any]:
    y_t = np.asarray(y_true, dtype=float)
    y_p = np.asarray(y_pred, dtype=float)
    qs = np.array([q_by_crop.get(str(c), q_global) for c in crops], dtype=float)
    lower = np.maximum(0.0, y_p - qs)
    upper = y_p + qs
    covered = (y_t >= lower) & (y_t <= upper)
    widths = upper - lower

    per_crop = {}
    for c in sorted(np.unique(crops)):
        m = crops == c
        per_crop[str(c)] = {
            "n": int(m.sum()),
            "q_90": round(float(q_by_crop[str(c)]), 4),
            "coverage": round(float(covered[m].mean()), 4),
            "mean_width_t_ha": round(float(widths[m].mean()), 4),
            "median_width_t_ha": round(float(np.median(widths[m])), 4),
        }

    return {
        "nominal_coverage": round(1.0 - CONFORMAL_ALPHA, 2),
        "overall_coverage": round(float(covered.mean()), 4),
        "overall_mean_width_t_ha": round(float(widths.mean()), 4),
        "overall_median_width_t_ha": round(float(np.median(widths)), 4),
        "global_q_90": round(float(q_global), 4),
        "by_crop": per_crop,
    }


def build_reference_data(
    df_obs: pd.DataFrame,
    wx_all: pd.DataFrame,
    dist_meta: pd.DataFrame,
    cat_levels: dict[str, list[str]],
    ftypes: list[str],
) -> dict[str, Any]:
    """Build compact JSON reference file for Vercel serverless inference (no pandas at runtime)."""
    # District static info + SoilGrids defaults
    districts_out: dict[str, dict[str, Any]] = {}
    for _, r in dist_meta.iterrows():
        key = f"{r['state']}|{r['district']}"
        districts_out[key] = {
            "state": str(r["state"]),
            "district": str(r["district"]),
            "latitude": round(float(r["latitude"]), 4),
            "longitude": round(float(r["longitude"]), 4),
            "soil_texture": str(r["soil_texture"]),
            "soil_ph": round(float(r["soil_ph"]), 2),
            "soil_nitrogen_g_kg": round(float(r["soil_nitrogen_g_kg"]), 3),
            "soil_clay_pct": round(float(r["soil_clay_pct"]), 2),
            "soil_sand_pct": round(float(r["soil_sand_pct"]), 2),
            "soil_silt_pct": round(float(r["soil_silt_pct"]), 2),
            "soil_fc_pct": round(float(r["soil_fc_pct"]), 2),
            "soil_wp_pct": round(float(r["soil_wp_pct"]), 2),
            "soil_awc_mm_m": round(float(r["soil_awc_mm_m"]), 1),
        }

    # Scenarios (Dry/Normal/Wet = 20th/50th/80th pct of seasonal rainfall, matched to closest real year)
    # + sowing-time mean weather profile per (state|district|crop|season)
    scenarios_out: dict[str, dict[str, Any]] = {}
    wx_group_cols = ["state", "district", "crop", "season"]
    for (st, dist, crop, season), g in wx_all.groupby(wx_group_cols):
        g = g.sort_values("year").reset_index(drop=True)
        rain = g["rainfall_mm"].to_numpy(dtype=float)
        key = f"{st}|{dist}|{crop}|{season}"
        entry: dict[str, Any] = {
            "season_days": int(round(float(g["season_days"].median()))),
            "mean_weather": {
                wc: round(float(g[wc].mean()), 2) for wc in WEATHER_COLS
            },
            "pre_sowing_rain_30d_mm": round(float(g["pre_sowing_rain_30d_mm"].median()), 1),
            "scenarios": {},
        }
        for label, q in [("dry", 20), ("normal", 50), ("wet", 80)]:
            target_rain = float(np.percentile(rain, q))
            nearest_idx = int(np.argmin(np.abs(rain - target_rain)))
            row = g.iloc[nearest_idx]
            entry["scenarios"][label] = {
                "percentile": q,
                "target_rainfall_mm": round(target_rain, 1),
                "matched_year": int(row["year"]),
                "weather": {wc: round(float(row[wc]), 2) for wc in WEATHER_COLS},
                "pre_sowing_rain_30d_mm": round(float(row["pre_sowing_rain_30d_mm"]), 1),
            }
        scenarios_out[key] = entry

    # Latest available yield lags per (state|district|crop|season), with hierarchical fallback
    lags_out: dict[str, dict[str, float | int]] = {}
    crop_season_fallback: dict[str, dict[str, float | int]] = {}
    for (crop, season), g in df_obs.groupby(["crop", "season"]):
        tail_vals = g.sort_values("year").groupby("year")["yield_t_ha"].mean().to_numpy(dtype=float)
        last3 = tail_vals[-3:]
        last5 = tail_vals[-5:]
        crop_season_fallback[f"{crop}|{season}"] = {
            "prev_year_yield": round(float(tail_vals[-1]), 4),
            "prev_3yr_avg_yield": round(float(np.mean(last3)), 4),
            "prev_5yr_avg_yield": round(float(np.mean(last5)), 4),
            "prev_all_avg_yield": round(float(np.mean(tail_vals)), 4),
            "prev_3yr_std_yield": round(float(np.std(last3)) if len(last3) >= 2 else 0.0, 4),
            "last_year": int(g["year"].max()),
        }

    for (st, dist, crop, season), g in df_obs.groupby(["state", "district", "crop", "season"]):
        g = g.sort_values("year")
        vals = g["yield_t_ha"].to_numpy(dtype=float)
        last3 = vals[-3:]
        last5 = vals[-5:]
        lags_out[f"{st}|{dist}|{crop}|{season}"] = {
            "prev_year_yield": round(float(vals[-1]), 4),
            "prev_3yr_avg_yield": round(float(np.mean(last3)), 4),
            "prev_5yr_avg_yield": round(float(np.mean(last5)), 4),
            "prev_all_avg_yield": round(float(np.mean(vals)), 4),
            "prev_3yr_std_yield": round(float(np.std(last3)) if len(last3) >= 2 else 0.0, 4),
            "last_year": int(g["year"].max()),
            "n_years": int(len(vals)),
        }

    # Global crop-level baseline medians for risk thresholds
    crop_stats = {}
    for crop, g in df_obs.groupby("crop"):
        crop_stats[str(crop)] = {
            "p25": round(float(g["yield_t_ha"].quantile(0.25)), 4),
            "median": round(float(g["yield_t_ha"].median()), 4),
            "p75": round(float(g["yield_t_ha"].quantile(0.75)), 4),
        }

    # Crop-season valid combinations per district (for frontend dropdowns)
    available_combos: dict[str, dict[str, list[str]]] = {}
    for k in sorted(lags_out.keys()):
        st, dist, crop, season = k.split("|")
        dk = f"{st}|{dist}"
        available_combos.setdefault(dk, {}).setdefault(crop, [])
        if season not in available_combos[dk][crop]:
            available_combos[dk][crop].append(season)

    return {
        "model_version": MODEL_VERSION,
        "feature_cols": FEATURE_COLS,
        "feature_types": ftypes,
        "feature_labels": FEATURE_LABELS,
        "cat_cols": CAT_COLS,
        "cat_levels": cat_levels,
        "districts": districts_out,
        "scenarios": scenarios_out,
        "lags": lags_out,
        "crop_season_fallback_lags": crop_season_fallback,
        "crop_stats": crop_stats,
        "available_combos": available_combos,
        "latest_data_year": int(df_obs["year"].max()),
    }


def main() -> None:
    print("=== Loading processed dataset ===")
    df_raw = pd.read_csv(DATA_PATH)
    wx_all = pd.read_csv(WEATHER_ALL_PATH)
    dist_meta = pd.read_csv(DISTRICT_META_PATH)
    print(f"Loaded {len(df_raw):,} rows, years {df_raw['year'].min()}-{df_raw['year'].max()}")

    print("=== Computing strictly prior-year yield lags (no future data) ===")
    df_obs = add_strict_prior_year_lags(df_raw)

    print("=== Building sowing-time weather view (strictly prior-year mean weather) ===")
    df_sow = build_sowing_time_weather(df_obs, wx_all)

    # Chronological splits
    m_train = df_obs["year"] <= TRAIN_END
    m_val = (df_obs["year"] > TRAIN_END) & (df_obs["year"] <= VAL_END)
    m_cal = (df_obs["year"] > VAL_END) & (df_obs["year"] <= CAL_END)
    m_test = df_obs["year"] > CAL_END

    print(
        f"Splits -> train: {m_train.sum():,} (1998-{TRAIN_END}) | "
        f"val: {m_val.sum():,} ({TRAIN_END+1}-{VAL_END}) | "
        f"cal: {m_cal.sum():,} ({VAL_END+1}-{CAL_END}) | "
        f"test: {m_test.sum():,} ({CAL_END+1}-2025)"
    )

    # Fit categorical levels ONLY on train (sorted for determinism)
    cat_levels = {
        c: sorted(df_obs.loc[m_train, c].dropna().astype(str).unique().tolist())
        for c in CAT_COLS
    }

    X_train, ftypes = encode_features_numpy(df_obs.loc[m_train], cat_levels)
    y_train = df_obs.loc[m_train, "yield_t_ha"].to_numpy(dtype=np.float32)

    X_val_obs, _ = encode_features_numpy(df_obs.loc[m_val], cat_levels)
    X_val_sow, _ = encode_features_numpy(df_sow.loc[m_val], cat_levels)
    y_val = df_obs.loc[m_val, "yield_t_ha"].to_numpy(dtype=np.float32)

    X_cal_sow, _ = encode_features_numpy(df_sow.loc[m_cal], cat_levels)
    y_cal = df_obs.loc[m_cal, "yield_t_ha"].to_numpy(dtype=np.float32)
    crops_cal = df_obs.loc[m_cal, "crop"].to_numpy()

    X_test_sow, _ = encode_features_numpy(df_sow.loc[m_test], cat_levels)
    X_test_obs, _ = encode_features_numpy(df_obs.loc[m_test], cat_levels)
    y_test = df_obs.loc[m_test, "yield_t_ha"].to_numpy(dtype=np.float32)
    crops_test = df_obs.loc[m_test, "crop"].to_numpy()

    dtrain = xgb.DMatrix(X_train, label=y_train, feature_names=FEATURE_COLS, feature_types=ftypes, enable_categorical=True)
    dval_obs = xgb.DMatrix(X_val_obs, label=y_val, feature_names=FEATURE_COLS, feature_types=ftypes, enable_categorical=True)
    dval_sow = xgb.DMatrix(X_val_sow, label=y_val, feature_names=FEATURE_COLS, feature_types=ftypes, enable_categorical=True)
    dcal_sow = xgb.DMatrix(X_cal_sow, label=y_cal, feature_names=FEATURE_COLS, feature_types=ftypes, enable_categorical=True)
    dtest_sow = xgb.DMatrix(X_test_sow, label=y_test, feature_names=FEATURE_COLS, feature_types=ftypes, enable_categorical=True)
    dtest_obs = xgb.DMatrix(X_test_obs, label=y_test, feature_names=FEATURE_COLS, feature_types=ftypes, enable_categorical=True)

    params = {
        "objective": "reg:squarederror",
        "eval_metric": "rmse",
        "learning_rate": 0.035,
        "max_depth": 5,
        "min_child_weight": 8,
        "subsample": 0.80,
        "colsample_bytree": 0.80,
        "reg_alpha": 0.2,
        "reg_lambda": 2.0,
        "max_cat_to_onehot": 6,
        "tree_method": "hist",
        "seed": RANDOM_SEED,
        "nthread": 4,
    }

    print("=== Training XGBoost on observed seasonal weather (early stopping on val) ===")
    bst = xgb.train(
        params=params,
        dtrain=dtrain,
        num_boost_round=1500,
        evals=[(dtrain, "train"), (dval_obs, "val_obs")],
        early_stopping_rounds=60,
        verbose_eval=200,
    )
    best_iter = bst.best_iteration + 1
    print(f"Best iteration: {best_iter} (val_obs RMSE={bst.best_score:.4f})")

    # Predictions (clipped >= 0 since physical yield cannot be negative)
    pred_val_obs = np.maximum(0.0, bst.predict(dval_obs))
    pred_val_sow = np.maximum(0.0, bst.predict(dval_sow))
    pred_cal_sow = np.maximum(0.0, bst.predict(dcal_sow))
    pred_test_sow = np.maximum(0.0, bst.predict(dtest_sow))
    pred_test_obs = np.maximum(0.0, bst.predict(dtest_obs))

    # Historical-average baseline (strictly prior-year district mean, with prior-year hierarchy fallback)
    base_test = df_obs.loc[m_test, "prev_all_avg_yield"].to_numpy(dtype=float)
    base_cal = df_obs.loc[m_cal, "prev_all_avg_yield"].to_numpy(dtype=float)

    # Per-crop split conformal quantiles from calibration set (using sowing-time weather)
    cal_abs_res = np.abs(y_cal - pred_cal_sow)
    q_global = conformal_quantile(cal_abs_res, CONFORMAL_ALPHA)
    q_by_crop: dict[str, float] = {}
    for c in sorted(np.unique(crops_cal)):
        q_by_crop[str(c)] = conformal_quantile(cal_abs_res[crops_cal == c], CONFORMAL_ALPHA)

    conformal_test = evaluate_intervals(y_test, pred_test_sow, crops_test, q_by_crop, q_global)

    # Per-crop metric breakdown on test
    per_crop_metrics = {}
    for c in sorted(np.unique(crops_test)):
        m = crops_test == c
        xgb_sow_m = compute_metrics(y_test[m], pred_test_sow[m])
        xgb_obs_m = compute_metrics(y_test[m], pred_test_obs[m])
        base_m = compute_metrics(y_test[m], base_test[m])
        per_crop_metrics[str(c)] = {
            "xgb_sowing": xgb_sow_m,
            "xgb_observed_upper_bound": xgb_obs_m,
            "baseline_hist_avg": base_m,
            "beats_baseline_rmse": xgb_sow_m["rmse"] < base_m["rmse"],
            "beats_baseline_mae": xgb_sow_m["mae"] < base_m["mae"],
        }

    # Verify XGBoost native pred_contribs matches SHAP TreeExplainer
    print("=== Verifying pred_contribs matches SHAP TreeExplainer ===")
    sample_X = X_test_sow[:20]
    dsample = xgb.DMatrix(sample_X, feature_names=FEATURE_COLS, feature_types=ftypes, enable_categorical=True)
    contribs_native = bst.predict(dsample, pred_contribs=True)
    explainer = shap.TreeExplainer(bst)
    shap_vals = explainer.shap_values(dsample)
    max_diff = float(np.max(np.abs(contribs_native[:, :-1] - shap_vals)))
    additivity_err = float(np.max(np.abs(contribs_native.sum(axis=1) - bst.predict(dsample))))
    print(f"Max |pred_contribs - shap.TreeExplainer| = {max_diff:.6e}")
    print(f"Max SHAP additivity error                = {additivity_err:.6e}")

    # Save artifacts
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    model_json_path = OUT_DIR / "model.json"
    model_joblib_path = OUT_DIR / "model.joblib"
    metrics_path = OUT_DIR / "model_metrics.json"
    ref_path = OUT_DIR / "reference_data.json"

    bst.save_model(str(model_json_path))
    joblib.dump(
        {
            "model_version": MODEL_VERSION,
            "booster": bst,
            "feature_cols": FEATURE_COLS,
            "feature_types": ftypes,
            "cat_cols": CAT_COLS,
            "cat_levels": cat_levels,
            "q_by_crop": q_by_crop,
            "q_global": q_global,
            "conformal_alpha": CONFORMAL_ALPHA,
            "params": params,
            "best_iteration": best_iter,
        },
        model_joblib_path,
    )

    test_sow_metrics = compute_metrics(y_test, pred_test_sow)
    test_obs_metrics = compute_metrics(y_test, pred_test_obs)
    test_base_metrics = compute_metrics(y_test, base_test)

    # Top global feature importances (gain)
    raw_imp = bst.get_score(importance_type="gain")
    total_gain = sum(raw_imp.values()) or 1.0
    feat_importance = sorted(
        [
            {"feature": k, "label": FEATURE_LABELS.get(k, k), "gain_share": round(v / total_gain, 4)}
            for k, v in raw_imp.items()
        ],
        key=lambda x: x["gain_share"],
        reverse=True,
    )

    metrics_payload = {
        "model_version": MODEL_VERSION,
        "trained_at": dt.date.today().isoformat(),
        "dataset": {
            "rows_total": int(len(df_obs)),
            "states": sorted(df_obs["state"].unique().tolist()),
            "n_districts": int(df_obs[["state", "district"]].drop_duplicates().shape[0]),
            "crops": sorted(df_obs["crop"].unique().tolist()),
            "seasons": sorted(df_obs["season"].unique().tolist()),
            "year_min": int(df_obs["year"].min()),
            "year_max": int(df_obs["year"].max()),
            "target_unit": "metric tonnes / hectare (cotton lint = 170-kg bale × 0.170)",
        },
        "splits": {
            "train": {"years": f"1998-{TRAIN_END}", "rows": int(m_train.sum()), "weather": "observed"},
            "validation": {"years": f"{TRAIN_END+1}-{VAL_END}", "rows": int(m_val.sum()), "weather": "observed (early stopping)"},
            "calibration": {"years": f"{VAL_END+1}-{CAL_END}", "rows": int(m_cal.sum()), "weather": "sowing-time prior-year mean"},
            "test": {"years": f"{CAL_END+1}-2025", "rows": int(m_test.sum()), "weather": "sowing-time prior-year mean (primary) + observed (upper bound)"},
        },
        "hyperparameters": {**params, "best_iteration": best_iter},
        "validation": {
            "xgb_observed": compute_metrics(y_val, pred_val_obs),
            "xgb_sowing": compute_metrics(y_val, pred_val_sow),
        },
        "calibration": {
            "xgb_sowing": compute_metrics(y_cal, pred_cal_sow),
            "baseline_hist_avg": compute_metrics(y_cal, base_cal),
        },
        "test": {
            "xgb_sowing_primary": test_sow_metrics,
            "xgb_observed_upper_bound": test_obs_metrics,
            "baseline_hist_avg": test_base_metrics,
            "beats_baseline_rmse": test_sow_metrics["rmse"] < test_base_metrics["rmse"],
            "beats_baseline_mae": test_sow_metrics["mae"] < test_base_metrics["mae"],
            "beats_baseline_r2": test_sow_metrics["r2"] > test_base_metrics["r2"],
            "by_crop": per_crop_metrics,
        },
        "conformal": conformal_test,
        "shap_verification": {
            "method": "XGBoost native pred_contribs (exact TreeSHAP)",
            "max_diff_vs_shap_lib": round(max_diff, 8),
            "max_additivity_error": round(additivity_err, 8),
        },
        "feature_importance_gain": feat_importance[:15],
        "artifact_sizes_bytes": {
            "model_json": model_json_path.stat().st_size,
            "model_joblib": model_joblib_path.stat().st_size,
        },
    }
    metrics_path.write_text(json.dumps(metrics_payload, indent=2), encoding="utf-8")

    print("=== Building compact reference_data.json for serverless runtime ===")
    ref_payload = build_reference_data(df_obs, wx_all, dist_meta, cat_levels, ftypes)
    ref_path.write_text(json.dumps(ref_payload, separators=(",", ":")), encoding="utf-8")
    print(f"Saved reference_data.json ({ref_path.stat().st_size:,} bytes)")
    print(f"Saved model.json          ({model_json_path.stat().st_size:,} bytes)")
    print(f"Saved model.joblib        ({model_joblib_path.stat().st_size:,} bytes)")

    print("\n=== TEST RESULTS SUMMARY ===")
    print(json.dumps(metrics_payload["test"], indent=2))
    print("\n=== CONFORMAL 90% INTERVALS (TEST) ===")
    print(json.dumps(metrics_payload["conformal"], indent=2))


if __name__ == "__main__":
    main()
