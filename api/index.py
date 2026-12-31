"""FastAPI backend for the Crop Yield and Irrigation Decision-Support System.

Designed for lightweight Vercel Python serverless deployment:
- Uses ONLY fastapi and pydantic (no numpy, xgboost, scipy, pandas, shap, sklearn, joblib).
- Loads backend/model.json, backend/model_metrics.json, and backend/reference_data.json once.
- Evaluates XGBoost JSON trees (numeric & categorical splits) and exact path-dependent
  TreeSHAP contributions in pure Python standard library.
- Computes FAO-56 water balance via backend/irrigation.py (never derived from predicted yield).
- Returns proper HTTP status codes (404, 422, 503); never fabricates fallback predictions.
"""

from __future__ import annotations

import json
import math
import struct
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parent.parent
BACKEND_DIR = ROOT / "backend"
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.irrigation import compute_irrigation_plan, load_crop_params

MODEL_PATH = BACKEND_DIR / "model.json"
METRICS_PATH = BACKEND_DIR / "model_metrics.json"
REF_PATH = BACKEND_DIR / "reference_data.json"

SHAP_DISCLAIMER = (
    "SHAP values describe how each input shifted this model's prediction relative to the "
    "training baseline. They reflect statistical associations in historical data, not causation."
)

RISK_RULES = [
    "High: predicted yield < 80% of district historical mean, OR seasonal rainfall < 65% of normal, "
    "OR net irrigation need > 900 mm (Rice) / > 500 mm (Maize/Cotton).",
    "Moderate: predicted yield 80–95% of district historical mean, OR rainfall 65–85% of normal, "
    "OR 90% interval width > 85% of predicted yield.",
    "Low: all thresholds within normal operating bounds.",
]

VALID_CROPS = {"Rice", "Maize", "Cotton"}
VALID_SEASONS = {"Kharif", "Rabi", "Summer"}
VALID_STAGES = {"full_season", "initial", "development", "mid", "late"}
VALID_METHODS = {"flood", "surface", "furrow", "awd_rice", "sprinkler", "drip"}


# --- Lightweight pure-Python XGBoost JSON evaluator ---

def _f32(val: float) -> float:
    """Round a Python float to IEEE 754 float32 precision to match XGBoost."""
    return struct.unpack("f", struct.pack("f", float(val)))[0]


def _parse_base_score(raw: Any) -> float:
    """Parse base_score across XGBoost JSON versions (e.g. '2.19358' or '[2.1935802E0]')."""
    if isinstance(raw, (int, float)):
        return float(raw)
    if isinstance(raw, (list, tuple)):
        return float(raw[0])
    s = str(raw).strip()
    if s.startswith("[") and s.endswith("]"):
        s = s[1:-1].split(",")[0].strip()
    return float(s)


class _XGBTree:
    """Single XGBoost decision tree parsed from model.json."""

    __slots__ = (
        "left",
        "right",
        "feat",
        "cond",
        "is_cat",
        "default_left",
        "cover",
        "cat_sets",
        "expected_value",
        "max_depth",
    )

    def __init__(self, tree_json: dict[str, Any]) -> None:
        self.left: list[int] = [int(v) for v in tree_json["left_children"]]
        self.right: list[int] = [int(v) for v in tree_json["right_children"]]
        self.feat: list[int] = [int(v) for v in tree_json["split_indices"]]
        raw_cond = tree_json["split_conditions"]
        # Store numeric thresholds & leaf values as float32-rounded floats to match XGBoost
        self.cond: list[float] = [_f32(v) for v in raw_cond]
        raw_st = tree_json.get("split_type")
        self.is_cat: list[bool] = (
            [int(v) == 1 for v in raw_st] if raw_st is not None else [False] * len(self.left)
        )
        self.default_left: list[bool] = [int(v) == 1 for v in tree_json["default_left"]]
        self.cover: list[float] = [float(v) for v in tree_json["sum_hessian"]]

        # Build node_idx -> frozenset(category_codes) for partition-based categorical splits
        cat_sets: dict[int, frozenset[int]] = {}
        cat_nodes = tree_json.get("categories_nodes") or []
        cat_segs = tree_json.get("categories_segments") or []
        cat_sizes = tree_json.get("categories_sizes") or []
        cats = tree_json.get("categories") or []
        for nid, seg, sz in zip(cat_nodes, cat_segs, cat_sizes):
            cat_sets[int(nid)] = frozenset(int(c) for c in cats[int(seg):int(seg) + int(sz)])
        self.cat_sets = cat_sets

        # Precompute expected leaf value and max depth for exact TreeSHAP path buffer sizing
        self.expected_value, self.max_depth = self._compute_tree_stats(0)

    def _compute_tree_stats(self, node: int) -> tuple[float, int]:
        lc = self.left[node]
        if lc == -1:
            return self.cond[node], 0
        rc = self.right[node]
        ev_l, d_l = self._compute_tree_stats(lc)
        ev_r, d_r = self._compute_tree_stats(rc)
        cov_l = self.cover[lc]
        cov_r = self.cover[rc]
        denom = cov_l + cov_r
        ev = (cov_l * ev_l + cov_r * ev_r) / denom if denom > 0.0 else 0.5 * (ev_l + ev_r)
        return ev, max(d_l, d_r) + 1

    def _next_child(self, node: int, x: list[float]) -> tuple[int, int]:
        """Return (hot_child, cold_child) for sample x at internal node."""
        lc = self.left[node]
        rc = self.right[node]
        val = x[self.feat[node]]
        if math.isnan(val):
            return (lc, rc) if self.default_left[node] else (rc, lc)
        if self.is_cat[node]:
            # In XGBoost JSON categorical splits, set members route RIGHT; non-members route LEFT.
            cset = self.cat_sets.get(node)
            if cset is not None and math.isfinite(val) and val.is_integer() and int(val) in cset:
                return rc, lc
            return lc, rc
        if val < self.cond[node]:
            return lc, rc
        return rc, lc

    def predict(self, x: list[float]) -> float:
        node = 0
        left = self.left
        while left[node] != -1:
            node, _ = self._next_child(node, x)
        return self.cond[node]

    def tree_shap(self, x: list[float], phi: list[float]) -> None:
        """Add exact path-dependent TreeSHAP contributions (Lundberg Algorithm 2) into phi."""
        cap = self.max_depth + 2
        # Parallel arrays for path entries: feature index, zero frac, one frac, weight
        p_d = [0] * cap
        p_z = [0.0] * cap
        p_o = [0.0] * cap
        p_w = [0.0] * cap

        left = self.left
        feat = self.feat
        cover = self.cover
        cond = self.cond
        next_child = self._next_child

        def extend_path(depth: int, pz: float, po: float, pi: int) -> int:
            l = depth
            p_d[l] = pi
            p_z[l] = pz
            p_o[l] = po
            p_w[l] = 1.0 if l == 0 else 0.0
            for i in range(l - 1, -1, -1):
                p_w[i + 1] += po * p_w[i] * (i + 1) / (l + 1)
                p_w[i] = pz * p_w[i] * (l - i) / (l + 1)
            return l + 1

        def unwind_path(depth: int, idx: int) -> None:
            l = depth - 1
            n = p_w[l]
            one = p_o[idx]
            zero = p_z[idx]
            for j in range(l - 1, -1, -1):
                if one != 0.0:
                    t = p_w[j]
                    p_w[j] = n * (l + 1) / ((j + 1) * one)
                    n = t - p_w[j] * zero * (l - j) / (l + 1)
                else:
                    p_w[j] = (p_w[j] * (l + 1)) / (zero * (l - j))
            for j in range(idx, l):
                p_d[j] = p_d[j + 1]
                p_z[j] = p_z[j + 1]
                p_o[j] = p_o[j + 1]

        def unwound_path_sum(depth: int, idx: int) -> float:
            l = depth - 1
            one = p_o[idx]
            zero = p_z[idx]
            n = p_w[l]
            total = 0.0
            if one != 0.0:
                for j in range(l - 1, -1, -1):
                    t = n / ((j + 1) * one)
                    total += t
                    n = p_w[j] - t * zero * (l - j)
            else:
                for j in range(l - 1, -1, -1):
                    total += p_w[j] / (zero * (l - j))
            return total * (l + 1)

        def recurse(node: int, unique_depth: int, parent_z: float, parent_o: float, parent_feat: int) -> None:
            depth = extend_path(unique_depth, parent_z, parent_o, parent_feat)
            if left[node] == -1:
                leaf_val = cond[node]
                for i in range(1, depth):
                    w = unwound_path_sum(depth, i)
                    phi[p_d[i]] += w * (p_o[i] - p_z[i]) * leaf_val
                return

            fidx = feat[node]
            hot, cold = next_child(node, x)
            r_j = cover[node]
            if r_j <= 0.0:
                return
            r_hot = cover[hot]
            r_cold = cover[cold]

            in_z = 1.0
            in_o = 1.0
            saved_d = list(p_d[:depth])
            saved_z = list(p_z[:depth])
            saved_o = list(p_o[:depth])
            saved_w = list(p_w[:depth])

            # Check if splitting on a feature already on the path
            k = 1
            while k < depth:
                if p_d[k] == fidx:
                    in_z = p_z[k]
                    in_o = p_o[k]
                    unwind_path(depth, k)
                    depth -= 1
                    break
                k += 1

            # Save post-unwind path state before first recursive call
            post_d = p_d[:depth]
            post_z = p_z[:depth]
            post_o = p_o[:depth]
            post_w = p_w[:depth]

            recurse(hot, depth, in_z * r_hot / r_j, in_o, fidx)

            # Restore post-unwind path state for cold branch
            p_d[:depth] = post_d
            p_z[:depth] = post_z
            p_o[:depth] = post_o
            p_w[:depth] = post_w

            recurse(cold, depth, in_z * r_cold / r_j, 0.0, fidx)

            # Restore caller's path state (depth may have changed if unwound)
            orig_depth = len(saved_d)
            p_d[:orig_depth] = saved_d
            p_z[:orig_depth] = saved_z
            p_o[:orig_depth] = saved_o
            p_w[:orig_depth] = saved_w

        # Start at root with sentinel parent_feat=-1
        recurse(0, 0, 1.0, 1.0, -1)


class _XGBJsonModel:
    """Pure-Python evaluator for XGBoost gbtree reg:squarederror JSON models."""

    def __init__(self, model_path: Path) -> None:
        raw = json.loads(model_path.read_text(encoding="utf-8"))
        learner = raw["learner"]
        obj_name = learner.get("objective", {}).get("name", "reg:squarederror")
        if obj_name != "reg:squarederror":
            raise ValueError(f"Unsupported XGBoost objective for lightweight evaluator: {obj_name}")
        lmp = learner["learner_model_param"]
        self.base_score: float = _parse_base_score(lmp["base_score"])
        self.num_feature: int = int(lmp["num_feature"])
        gb = learner["gradient_booster"]
        if gb.get("name") != "gbtree":
            raise ValueError(f"Unsupported gradient booster: {gb.get('name')}")
        self.trees: list[_XGBTree] = [_XGBTree(t) for t in gb["model"]["trees"]]
        self.expected_value: float = self.base_score + sum(t.expected_value for t in self.trees)

    def predict(self, row: list[float]) -> float:
        x = [_f32(v) for v in row]
        total = self.base_score
        for tree in self.trees:
            total += tree.predict(x)
        return float(total)

    def predict_with_contribs(self, row: list[float]) -> tuple[float, list[float], float]:
        """Return (raw_prediction, shap_contributions, base_value)."""
        x = [_f32(v) for v in row]
        phi = [0.0] * self.num_feature
        total = self.base_score
        for tree in self.trees:
            total += tree.predict(x)
            tree.tree_shap(x, phi)
        return float(total), phi, float(self.expected_value)


@dataclass
class _Artifacts:
    model: _XGBJsonModel
    metrics: dict[str, Any]
    ref: dict[str, Any]
    q_by_crop: dict[str, float]
    q_global: float
    model_version: str


_STATE: dict[str, _Artifacts | None] = {"artifacts": None}


def reset_artifacts_cache() -> None:
    """Clear cached model artifacts (used in tests for missing-model verification)."""
    _STATE["artifacts"] = None


def load_artifacts() -> _Artifacts:
    cached = _STATE["artifacts"]
    if cached is not None:
        return cached
    missing = [str(p.name) for p in (MODEL_PATH, METRICS_PATH, REF_PATH) if not p.exists()]
    if missing:
        raise HTTPException(
            status_code=503,
            detail=f"Model artifacts unavailable ({', '.join(missing)}). Run backend/train.py first.",
        )
    try:
        model = _XGBJsonModel(MODEL_PATH)
        metrics = json.loads(METRICS_PATH.read_text(encoding="utf-8"))
        ref = json.loads(REF_PATH.read_text(encoding="utf-8"))
        conformal = metrics["conformal"]
        q_by_crop = {c: float(info["q_90"]) for c, info in conformal["by_crop"].items()}
        q_global = float(conformal["global_q_90"])
        art = _Artifacts(
            model=model,
            metrics=metrics,
            ref=ref,
            q_by_crop=q_by_crop,
            q_global=q_global,
            model_version=str(metrics.get("model_version", "unknown")),
        )
        _STATE["artifacts"] = art
        return art
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Failed to load model artifacts: {exc}") from exc


# --- Pydantic Schemas ---

class PredictRequest(BaseModel):
    state: str = Field(..., min_length=2, max_length=60)
    district: str = Field(..., min_length=2, max_length=80)
    crop: Literal["Rice", "Maize", "Cotton"]
    season: Literal["Kharif", "Rabi", "Summer"]
    scenario: Literal["dry", "normal", "wet", "custom", "sowing_default"] = "sowing_default"

    # Weather (optional -> district climatology/scenario defaults)
    temp_mean_c: float | None = Field(default=None, ge=-5.0, le=50.0)
    temp_max_mean_c: float | None = Field(default=None, ge=-5.0, le=55.0)
    temp_min_mean_c: float | None = Field(default=None, ge=-10.0, le=45.0)
    temp_max_abs_c: float | None = Field(default=None, ge=0.0, le=60.0)
    temp_min_abs_c: float | None = Field(default=None, ge=-15.0, le=45.0)
    rainfall_mm: float | None = Field(default=None, ge=0.0, le=8000.0)
    rainy_days: float | None = Field(default=None, ge=0.0, le=200.0)
    max_daily_rain_mm: float | None = Field(default=None, ge=0.0, le=1000.0)
    humidity_mean_pct: float | None = Field(default=None, ge=0.0, le=100.0)
    solar_mean_mj_m2_day: float | None = Field(default=None, ge=0.0, le=40.0)
    wind_mean_ms: float | None = Field(default=None, ge=0.0, le=30.0)
    gdd_c_days: float | None = Field(default=None, ge=0.0, le=6000.0)
    pre_sowing_rain_30d_mm: float | None = Field(default=None, ge=0.0, le=2000.0)

    # Soil (optional -> SoilGrids 0-30 cm district defaults)
    soil_texture: str | None = Field(default=None, max_length=40)
    soil_ph: float | None = Field(default=None, ge=3.0, le=10.5)
    soil_nitrogen_g_kg: float | None = Field(default=None, ge=0.0, le=20.0)
    soil_clay_pct: float | None = Field(default=None, ge=0.0, le=100.0)
    soil_sand_pct: float | None = Field(default=None, ge=0.0, le=100.0)
    soil_silt_pct: float | None = Field(default=None, ge=0.0, le=100.0)
    soil_fc_pct: float | None = Field(default=None, ge=1.0, le=80.0)
    soil_wp_pct: float | None = Field(default=None, ge=0.5, le=60.0)
    soil_awc_mm_m: float | None = Field(default=None, ge=10.0, le=400.0)

    # Irrigation-only inputs (never passed into yield prediction)
    growth_stage: Literal["full_season", "initial", "development", "mid", "late"] = "full_season"
    area_ha: float = Field(default=1.0, gt=0.0, le=50000.0)
    irrigation_method: Literal["flood", "surface", "furrow", "awd_rice", "sprinkler", "drip"] = "surface"
    soil_moisture_pct_awc: float = Field(default=50.0, ge=0.0, le=100.0)


class ScenariosRequest(BaseModel):
    state: str = Field(..., min_length=2, max_length=60)
    district: str = Field(..., min_length=2, max_length=80)
    crop: Literal["Rice", "Maize", "Cotton"]
    season: Literal["Kharif", "Rabi", "Summer"]

    # Optional soil overrides shared across all scenarios
    soil_texture: str | None = Field(default=None, max_length=40)
    soil_ph: float | None = Field(default=None, ge=3.0, le=10.5)
    soil_nitrogen_g_kg: float | None = Field(default=None, ge=0.0, le=20.0)
    soil_clay_pct: float | None = Field(default=None, ge=0.0, le=100.0)
    soil_sand_pct: float | None = Field(default=None, ge=0.0, le=100.0)
    soil_silt_pct: float | None = Field(default=None, ge=0.0, le=100.0)
    soil_fc_pct: float | None = Field(default=None, ge=1.0, le=80.0)
    soil_wp_pct: float | None = Field(default=None, ge=0.5, le=60.0)
    soil_awc_mm_m: float | None = Field(default=None, ge=10.0, le=400.0)

    # Irrigation-only inputs shared across all scenarios
    growth_stage: Literal["full_season", "initial", "development", "mid", "late"] = "full_season"
    area_ha: float = Field(default=1.0, gt=0.0, le=50000.0)
    irrigation_method: Literal["flood", "surface", "furrow", "awd_rice", "sprinkler", "drip"] = "surface"
    soil_moisture_pct_awc: float = Field(default=50.0, ge=0.0, le=100.0)

    # Optional custom weather scenario
    include_custom: bool = False
    custom_weather: dict[str, float] | None = None


app = FastAPI(
    title="Crop Yield and Irrigation Decision-Support System API",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _encode_row(feature_values: dict[str, Any], art: _Artifacts) -> list[float]:
    fcols = art.ref["feature_cols"]
    cat_cols = set(art.ref["cat_cols"])
    cat_levels = art.ref["cat_levels"]

    vals: list[float] = []
    for c in fcols:
        v = feature_values.get(c)
        if c in cat_cols:
            levels = cat_levels[c]
            try:
                vals.append(_f32(levels.index(str(v))))
            except ValueError:
                vals.append(-1.0)
        else:
            vals.append(_f32(v) if v is not None else math.nan)

    return vals


def _assess_risk(
    *,
    crop: str,
    predicted_yield: float,
    lower: float,
    upper: float,
    hist_avg_yield: float,
    rainfall_mm: float,
    normal_rainfall_mm: float,
    net_irrigation_mm: float,
) -> tuple[str, list[str]]:
    reasons: list[str] = []
    yield_ratio = predicted_yield / max(hist_avg_yield, 0.05)
    rain_ratio = rainfall_mm / max(normal_rainfall_mm, 1.0)
    rel_width = (upper - lower) / max(predicted_yield, 0.05)
    irr_high_thresh = 900.0 if crop == "Rice" else 500.0

    high = False
    moderate = False
    if yield_ratio < 0.80:
        high = True
        reasons.append(f"Predicted yield is {(1 - yield_ratio) * 100:.0f}% below the district historical mean.")
    elif yield_ratio < 0.95:
        moderate = True
        reasons.append(f"Predicted yield is {(1 - yield_ratio) * 100:.0f}% below the district historical mean.")

    if rain_ratio < 0.65:
        high = True
        reasons.append(f"Seasonal rainfall is {(1 - rain_ratio) * 100:.0f}% below the normal scenario.")
    elif rain_ratio < 0.85:
        moderate = True
        reasons.append(f"Seasonal rainfall is {(1 - rain_ratio) * 100:.0f}% below the normal scenario.")

    if net_irrigation_mm > irr_high_thresh:
        high = True
        reasons.append(f"High supplemental irrigation demand ({net_irrigation_mm:.0f} mm > {irr_high_thresh:.0f} mm threshold).")

    if rel_width > 0.85:
        moderate = True
        reasons.append(f"Wide 90% prediction interval ({rel_width * 100:.0f}% of point forecast).")

    if high:
        return "High", reasons
    if moderate:
        return "Moderate", reasons
    return "Low", ["Yield forecast, seasonal rainfall, and irrigation demand are within normal bounds."]


def _build_shap_summary(
    crop: str,
    predicted_yield: float,
    base_value: float,
    contributions: list[dict[str, Any]],
) -> str:
    pos = [c for c in contributions if c["shap_value"] > 0.005][:3]
    neg = [c for c in contributions if c["shap_value"] < -0.005][:3]
    parts = [f"Starting from the model baseline of {base_value:.2f} t/ha, the forecast for {crop} is {predicted_yield:.2f} t/ha."]
    if pos:
        pos_txt = ", ".join(f"{c['label']} (+{c['shap_value']:.2f})" for c in pos)
        parts.append(f"Largest upward shifts: {pos_txt}.")
    if neg:
        neg_txt = ", ".join(f"{c['label']} ({c['shap_value']:.2f})" for c in neg)
        parts.append(f"Largest downward shifts: {neg_txt}.")
    parts.append(SHAP_DISCLAIMER)
    return " ".join(parts)


def _run_prediction(req: PredictRequest, art: _Artifacts) -> dict[str, Any]:
    dist_key = f"{req.state}|{req.district}"
    if dist_key not in art.ref["districts"]:
        raise HTTPException(
            status_code=404,
            detail=f"Unknown state/district pair: '{req.state}' / '{req.district}'.",
        )
    dist_info = art.ref["districts"][dist_key]

    combo_key = f"{req.state}|{req.district}|{req.crop}|{req.season}"
    if combo_key not in art.ref["scenarios"]:
        raise HTTPException(
            status_code=404,
            detail=f"No seasonal climate profile for {combo_key}.",
        )
    wx_bundle = art.ref["scenarios"][combo_key]
    season_days = int(wx_bundle["season_days"])

    # Choose base weather defaults according to requested scenario
    scenario_meta: dict[str, Any] = {"scenario": req.scenario}
    if req.scenario in ("dry", "normal", "wet"):
        sc = wx_bundle["scenarios"][req.scenario]
        base_wx = sc["weather"]
        base_pre_rain = sc["pre_sowing_rain_30d_mm"]
        scenario_meta.update({
            "percentile": sc["percentile"],
            "matched_year": sc["matched_year"],
            "target_rainfall_mm": sc["target_rainfall_mm"],
        })
    else:
        base_wx = wx_bundle["mean_weather"]
        base_pre_rain = wx_bundle["pre_sowing_rain_30d_mm"]
        scenario_meta.update({"note": "Historical mean sowing-time weather estimate" if req.scenario == "sowing_default" else "User-edited custom inputs"})

    # Previous-year yield lags (latest historical observations; fallback to crop-season mean)
    lag_info = art.ref["lags"].get(combo_key) or art.ref["crop_season_fallback_lags"][f"{req.crop}|{req.season}"]
    lag_source = "district_history" if combo_key in art.ref["lags"] else "crop_season_fallback"

    field_sources: dict[str, str] = {}
    def pick(field_name: str, user_val: Any, default_val: Any) -> Any:
        if user_val is not None:
            field_sources[field_name] = "user-provided"
            return user_val
        field_sources[field_name] = "assumed"
        return default_val

    # Resolve weather & soil inputs with provenance tagging
    weather_fields = [
        "temp_mean_c", "temp_max_mean_c", "temp_min_mean_c", "temp_max_abs_c", "temp_min_abs_c",
        "rainfall_mm", "rainy_days", "max_daily_rain_mm",
        "humidity_mean_pct", "solar_mean_mj_m2_day", "wind_mean_ms", "gdd_c_days",
    ]
    resolved_wx: dict[str, float] = {}
    for wf in weather_fields:
        resolved_wx[wf] = float(pick(wf, getattr(req, wf), base_wx[wf]))

    # Recompute GDD cleanly if user overrode temps without overriding gdd
    if req.gdd_c_days is None and (req.temp_max_mean_c is not None or req.temp_min_mean_c is not None):
        base_t = 12.0 if req.crop == "Cotton" else 10.0
        resolved_wx["gdd_c_days"] = round(
            max(0.0, 0.5 * (resolved_wx["temp_max_mean_c"] + resolved_wx["temp_min_mean_c"]) - base_t) * season_days,
            1,
        )

    pre_rain = float(pick("pre_sowing_rain_30d_mm", req.pre_sowing_rain_30d_mm, base_pre_rain))

    soil_fields = [
        "soil_texture", "soil_ph", "soil_nitrogen_g_kg",
        "soil_clay_pct", "soil_sand_pct", "soil_silt_pct",
        "soil_fc_pct", "soil_wp_pct", "soil_awc_mm_m",
    ]
    resolved_soil: dict[str, Any] = {}
    for sf in soil_fields:
        resolved_soil[sf] = pick(sf, getattr(req, sf), dist_info[sf])

    # Consistency check on Tmax >= Tmin
    if resolved_wx["temp_max_mean_c"] < resolved_wx["temp_min_mean_c"]:
        raise HTTPException(
            status_code=422,
            detail="temp_max_mean_c must be greater than or equal to temp_min_mean_c.",
        )

    # Assemble exact feature dictionary matching training order
    features: dict[str, Any] = {
        "state": req.state,
        "district": req.district,
        "crop": req.crop,
        "season": req.season,
        "latitude": dist_info["latitude"],
        "longitude": dist_info["longitude"],
        **resolved_soil,
        **resolved_wx,
        "pre_sowing_rain_30d_mm": pre_rain,
        "prev_year_yield": float(lag_info["prev_year_yield"]),
        "prev_3yr_avg_yield": float(lag_info["prev_3yr_avg_yield"]),
        "prev_5yr_avg_yield": float(lag_info["prev_5yr_avg_yield"]),
        "prev_all_avg_yield": float(lag_info["prev_all_avg_yield"]),
        "prev_3yr_std_yield": float(lag_info["prev_3yr_std_yield"]),
    }

    # Predict yield & exact TreeSHAP contributions using pure-Python JSON tree evaluator
    row = _encode_row(features, art)
    raw_pred, contribs, base_value = art.model.predict_with_contribs(row)
    pred_yield = max(0.0, raw_pred)
    fcols = art.ref["feature_cols"]
    flabels = art.ref["feature_labels"]

    shap_list = []
    for idx, col in enumerate(fcols):
        val = features[col]
        shap_list.append({
            "feature": col,
            "label": flabels.get(col, col),
            "value": round(float(val), 3) if isinstance(val, (int, float)) else str(val),
            "shap_value": round(float(contribs[idx]), 4),
        })
    shap_list.sort(key=lambda x: abs(x["shap_value"]), reverse=True)

    # Per-crop 90% split-conformal prediction interval
    q_90 = float(art.q_by_crop.get(req.crop, art.q_global))
    lower = max(0.0, pred_yield - q_90)
    upper = pred_yield + q_90

    # FAO-56 Irrigation Plan (NEVER takes pred_yield!)
    irrigation = compute_irrigation_plan(
        crop=req.crop,
        season=req.season,
        temp_mean_c=resolved_wx["temp_mean_c"],
        temp_max_mean_c=resolved_wx["temp_max_mean_c"],
        temp_min_mean_c=resolved_wx["temp_min_mean_c"],
        rainfall_mm=resolved_wx["rainfall_mm"],
        humidity_mean_pct=resolved_wx["humidity_mean_pct"],
        solar_mean_mj_m2_day=resolved_wx["solar_mean_mj_m2_day"],
        wind_mean_ms=resolved_wx["wind_mean_ms"],
        latitude_deg=float(dist_info["latitude"]),
        soil_texture=str(resolved_soil["soil_texture"]),
        soil_awc_mm_m=float(resolved_soil["soil_awc_mm_m"]),
        soil_moisture_pct_awc=float(req.soil_moisture_pct_awc),
        growth_stage=req.growth_stage,
        area_ha=float(req.area_ha),
        irrigation_method=req.irrigation_method,
        season_days=season_days,
    )

    normal_rain = float(wx_bundle["scenarios"]["normal"]["weather"]["rainfall_mm"])
    risk_level, risk_reasons = _assess_risk(
        crop=req.crop,
        predicted_yield=pred_yield,
        lower=lower,
        upper=upper,
        hist_avg_yield=float(lag_info["prev_all_avg_yield"]),
        rainfall_mm=resolved_wx["rainfall_mm"],
        normal_rainfall_mm=normal_rain,
        net_irrigation_mm=float(irrigation["net_requirement_mm"]),
    )

    return {
        "model_version": art.model_version,
        "location": {
            "state": req.state,
            "district": req.district,
            "latitude": dist_info["latitude"],
            "longitude": dist_info["longitude"],
        },
        "crop": req.crop,
        "season": req.season,
        "scenario_info": scenario_meta,
        "prediction": {
            "yield_t_ha": round(pred_yield, 4),
            "lower_t_ha": round(lower, 4),
            "upper_t_ha": round(upper, 4),
            "conformal_half_width_t_ha": round(q_90, 4),
            "nominal_coverage": 0.90,
            "historical_avg_yield_t_ha": round(float(lag_info["prev_all_avg_yield"]), 4),
            "prev_3yr_avg_yield_t_ha": round(float(lag_info["prev_3yr_avg_yield"]), 4),
            "lag_source": lag_source,
            "unit": "t/ha",
        },
        "risk": {
            "level": risk_level,
            "reasons": risk_reasons,
            "rules": RISK_RULES,
        },
        "irrigation": irrigation,
        "explainability": {
            "method": "Exact TreeSHAP (pure-Python evaluator on model.json)",
            "base_value_t_ha": round(base_value, 4),
            "raw_model_output_t_ha": round(raw_pred, 4),
            "contributions": shap_list,
            "summary": _build_shap_summary(req.crop, pred_yield, base_value, shap_list),
            "disclaimer": SHAP_DISCLAIMER,
        },
        "inputs_used": {
            "weather": {**resolved_wx, "pre_sowing_rain_30d_mm": pre_rain},
            "soil": resolved_soil,
            "irrigation_only": {
                "growth_stage": req.growth_stage,
                "area_ha": req.area_ha,
                "irrigation_method": req.irrigation_method,
                "soil_moisture_pct_awc": req.soil_moisture_pct_awc,
            },
            "field_sources": field_sources,
        },
    }


# --- Routes ---

@app.get("/api/health")
def health() -> dict[str, Any]:
    art = load_artifacts()
    return {
        "status": "ok",
        "model_loaded": True,
        "model_version": art.model_version,
        "districts_count": len(art.ref["districts"]),
        "latest_data_year": art.ref["latest_data_year"],
    }


@app.get("/api/metrics")
def get_metrics() -> dict[str, Any]:
    art = load_artifacts()
    return art.metrics


@app.get("/api/reference")
def get_reference() -> dict[str, Any]:
    """Lightweight metadata for frontend dropdowns, district defaults, and crop params."""
    art = load_artifacts()
    crop_params = load_crop_params()
    return {
        "model_version": art.model_version,
        "latest_data_year": art.ref["latest_data_year"],
        "districts": art.ref["districts"],
        "available_combos": art.ref["available_combos"],
        "crop_stats": art.ref["crop_stats"],
        "irrigation_methods": crop_params["irrigation_methods"],
        "growth_stages": ["full_season", "initial", "development", "mid", "late"],
    }


@app.post("/api/predict")
def predict(req: PredictRequest) -> dict[str, Any]:
    art = load_artifacts()
    return _run_prediction(req, art)


@app.post("/api/scenarios")
def scenarios(req: ScenariosRequest) -> dict[str, Any]:
    art = load_artifacts()
    shared_soil = {
        k: getattr(req, k)
        for k in (
            "soil_texture", "soil_ph", "soil_nitrogen_g_kg",
            "soil_clay_pct", "soil_sand_pct", "soil_silt_pct",
            "soil_fc_pct", "soil_wp_pct", "soil_awc_mm_m",
        )
    }

    results = []
    for sc_name in ("dry", "normal", "wet"):
        p_req = PredictRequest(
            state=req.state,
            district=req.district,
            crop=req.crop,
            season=req.season,
            scenario=sc_name,
            **shared_soil,
            growth_stage=req.growth_stage,
            area_ha=req.area_ha,
            irrigation_method=req.irrigation_method,
            soil_moisture_pct_awc=req.soil_moisture_pct_awc,
        )
        res = _run_prediction(p_req, art)
        results.append({
            "scenario": sc_name,
            "label": sc_name.capitalize(),
            "matched_year": res["scenario_info"].get("matched_year"),
            "percentile": res["scenario_info"].get("percentile"),
            "yield_t_ha": res["prediction"]["yield_t_ha"],
            "lower_t_ha": res["prediction"]["lower_t_ha"],
            "upper_t_ha": res["prediction"]["upper_t_ha"],
            "rainfall_mm": res["inputs_used"]["weather"]["rainfall_mm"],
            "effective_rainfall_mm": res["irrigation"]["effective_rainfall_mm"],
            "irrigation_net_mm": res["irrigation"]["net_requirement_mm"],
            "irrigation_gross_mm": res["irrigation"]["gross_requirement_mm"],
            "irrigation_m3_per_ha": res["irrigation"]["gross_m3_per_ha"],
            "total_volume_m3": res["irrigation"]["total_volume_m3"],
            "risk_level": res["risk"]["level"],
            "full_result": res,
        })

    if req.include_custom and req.custom_weather:
        allowed_wx = {
            "temp_mean_c", "temp_max_mean_c", "temp_min_mean_c", "temp_max_abs_c", "temp_min_abs_c",
            "rainfall_mm", "rainy_days", "max_daily_rain_mm",
            "humidity_mean_pct", "solar_mean_mj_m2_day", "wind_mean_ms", "gdd_c_days",
            "pre_sowing_rain_30d_mm",
        }
        custom_kwargs = {k: v for k, v in req.custom_weather.items() if k in allowed_wx}
        p_req = PredictRequest(
            state=req.state,
            district=req.district,
            crop=req.crop,
            season=req.season,
            scenario="custom",
            **custom_kwargs,
            **shared_soil,
            growth_stage=req.growth_stage,
            area_ha=req.area_ha,
            irrigation_method=req.irrigation_method,
            soil_moisture_pct_awc=req.soil_moisture_pct_awc,
        )
        res = _run_prediction(p_req, art)
        results.append({
            "scenario": "custom",
            "label": "Custom",
            "matched_year": None,
            "percentile": None,
            "yield_t_ha": res["prediction"]["yield_t_ha"],
            "lower_t_ha": res["prediction"]["lower_t_ha"],
            "upper_t_ha": res["prediction"]["upper_t_ha"],
            "rainfall_mm": res["inputs_used"]["weather"]["rainfall_mm"],
            "effective_rainfall_mm": res["irrigation"]["effective_rainfall_mm"],
            "irrigation_net_mm": res["irrigation"]["net_requirement_mm"],
            "irrigation_gross_mm": res["irrigation"]["gross_requirement_mm"],
            "irrigation_m3_per_ha": res["irrigation"]["gross_m3_per_ha"],
            "total_volume_m3": res["irrigation"]["total_volume_m3"],
            "risk_level": res["risk"]["level"],
            "full_result": res,
        })

    by_sc = {r["scenario"]: r for r in results}
    dry_y, norm_y, wet_y = by_sc["dry"]["yield_t_ha"], by_sc["normal"]["yield_t_ha"], by_sc["wet"]["yield_t_ha"]
    dry_i, wet_i = by_sc["dry"]["irrigation_gross_mm"], by_sc["wet"]["irrigation_gross_mm"]
    comparison = (
        f"Across historical rainfall scenarios in {req.district} ({req.crop}, {req.season}), "
        f"forecast yield ranges from {dry_y:.2f} t/ha (Dry, 20th pct) to {norm_y:.2f} t/ha (Normal) "
        f"and {wet_y:.2f} t/ha (Wet, 80th pct). Gross irrigation demand shifts from "
        f"{dry_i:,.0f} mm in a dry year to {wet_i:,.0f} mm in a wet year."
    )

    return {
        "model_version": art.model_version,
        "state": req.state,
        "district": req.district,
        "crop": req.crop,
        "season": req.season,
        "scenarios": results,
        "comparison_summary": comparison,
    }
