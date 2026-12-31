"""FAO-56 crop water balance & irrigation scheduling module.

Pure Python (math + json only) so it runs identically in training, tests, and the
lightweight Vercel serverless FastAPI runtime.

STRICT INVARIANT: Water requirements depend ONLY on weather, soil, crop/stage
parameters, area, and irrigation efficiency — NEVER on predicted yield.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

PARAMS_PATH = Path(__file__).resolve().parent / "crop_params.json"
_PARAMS_CACHE: dict[str, Any] | None = None

DISCLAIMER = (
    "Advisory estimate based on FAO-56 water-balance guidelines and regional data. "
    "Always verify schedules and local water availability with your agricultural "
    "extension officer, Krishi Vigyan Kendra (KVK), or state irrigation department."
)


def load_crop_params(path: Path | None = None) -> dict[str, Any]:
    global _PARAMS_CACHE
    target = path or PARAMS_PATH
    if path is None and _PARAMS_CACHE is not None:
        return _PARAMS_CACHE
    data = json.loads(target.read_text(encoding="utf-8"))
    if path is None:
        _PARAMS_CACHE = data
    return data


def _saturation_vapor_pressure(temp_c: float) -> float:
    """FAO-56 Eq. 11: e0(T) in kPa."""
    return 0.6108 * math.exp((17.27 * temp_c) / (temp_c + 237.3))


def _extraterrestrial_radiation_ra(latitude_deg: float, day_of_year: int) -> float:
    """FAO-56 Eq. 21-25: Ra in MJ/m^2/day."""
    gsc = 0.0820  # MJ m^-2 min^-1
    lat_rad = math.radians(latitude_deg)
    dr = 1.0 + 0.033 * math.cos(2.0 * math.pi * day_of_year / 365.0)
    delta = 0.409 * math.sin(2.0 * math.pi * day_of_year / 365.0 - 1.39)
    ws_arg = max(-1.0, min(1.0, -math.tan(lat_rad) * math.tan(delta)))
    ws = math.acos(ws_arg)
    ra = (
        (24.0 * 60.0 / math.pi)
        * gsc
        * dr
        * (ws * math.sin(lat_rad) * math.sin(delta) + math.cos(lat_rad) * math.cos(delta) * math.sin(ws))
    )
    return max(0.0, ra)


def compute_et0_penman_monteith(
    temp_mean_c: float,
    temp_max_c: float,
    temp_min_c: float,
    humidity_mean_pct: float,
    solar_mj_m2_day: float,
    wind_ms: float,
    latitude_deg: float = 17.5,
    elevation_m: float = 400.0,
    day_of_year: int = 215,
) -> float:
    """FAO-56 Penman-Monteith daily reference ET0 (mm/day), Eq. 6.

    Assumes G ≈ 0 at daily/seasonal time step (FAO-56 Eq. 42) and albedo = 0.23.
    """
    t_max = max(temp_max_c, temp_min_c + 0.5)
    t_min = min(temp_min_c, t_max - 0.5)
    t_mean = temp_mean_c

    # Atmospheric pressure & psychrometric constant (FAO-56 Eq. 7, 8)
    pressure_kpa = 101.3 * ((293.0 - 0.0065 * elevation_m) / 293.0) ** 5.26
    gamma = 0.000665 * pressure_kpa

    # Slope of saturation vapor pressure curve (FAO-56 Eq. 13)
    delta = (4098.0 * _saturation_vapor_pressure(t_mean)) / ((t_mean + 237.3) ** 2)

    # Vapor pressures (FAO-56 Eq. 12, 19 using RHmean)
    es = 0.5 * (_saturation_vapor_pressure(t_max) + _saturation_vapor_pressure(t_min))
    rh = max(5.0, min(100.0, humidity_mean_pct))
    ea = es * (rh / 100.0)
    vpd = max(0.0, es - ea)

    # Wind speed clamped to small positive floor (FAO-56 recommendation >= 0.5 m/s)
    u2 = max(0.5, wind_ms)

    # Net radiation Rn = Rns - Rnl (FAO-56 Eq. 37-40)
    ra = _extraterrestrial_radiation_ra(latitude_deg, day_of_year)
    rso = (0.75 + 2e-5 * elevation_m) * ra
    rs = max(0.0, min(solar_mj_m2_day, max(rso * 1.05, solar_mj_m2_day)))
    rns = (1.0 - 0.23) * rs

    rs_ratio = max(0.25, min(1.0, rs / max(rso, 1e-6)))
    sigma = 4.903e-9  # Stefan-Boltzmann constant MJ K^-4 m^-2 day^-1
    t_max_k = t_max + 273.16
    t_min_k = t_min + 273.16
    rnl = (
        sigma
        * 0.5 * (t_max_k ** 4 + t_min_k ** 4)
        * (0.34 - 0.14 * math.sqrt(max(ea, 0.0)))
        * (1.35 * rs_ratio - 0.35)
    )
    rn = rns - max(0.0, rnl)

    # FAO-56 Eq. 6
    numerator = 0.408 * delta * rn + gamma * (900.0 / (t_mean + 273.0)) * u2 * vpd
    denominator = delta + gamma * (1.0 + 0.34 * u2)
    et0 = numerator / denominator
    return max(0.5, et0)


def compute_et0_hargreaves(
    temp_mean_c: float,
    temp_max_c: float,
    temp_min_c: float,
    latitude_deg: float = 17.5,
    day_of_year: int = 215,
) -> float:
    """FAO-56 Hargreaves-Samani fallback ET0 (mm/day), Eq. 52.

    Converted from Ra (MJ/m^2/day) to mm/day using latent heat factor 0.408.
    """
    ra_mj = _extraterrestrial_radiation_ra(latitude_deg, day_of_year)
    ra_mm = 0.408 * ra_mj
    t_diff = max(0.5, temp_max_c - temp_min_c)
    et0 = 0.0023 * (temp_mean_c + 17.8) * math.sqrt(t_diff) * ra_mm
    return max(0.5, et0)


def effective_rainfall_usda_scs(seasonal_rainfall_mm: float, season_days: int) -> float:
    """USDA SCS monthly effective rainfall formula scaled across the season (FAO-25 / CROPWAT).

    For monthly rainfall P_m:
        P_eff_m = P_m * (125 - 0.2 * P_m) / 125    if P_m <= 250 mm
        P_eff_m = 125 + 0.1 * P_m                  if P_m > 250 mm
    """
    if seasonal_rainfall_mm <= 0 or season_days <= 0:
        return 0.0
    n_months = max(1.0, season_days / 30.4)
    p_month = seasonal_rainfall_mm / n_months
    if p_month <= 250.0:
        peff_month = p_month * (125.0 - 0.2 * p_month) / 125.0
    else:
        peff_month = 125.0 + 0.1 * p_month
    return max(0.0, min(seasonal_rainfall_mm, peff_month * n_months))


def _representative_doy(season: str) -> int:
    """Mid-season day-of-year for extraterrestrial radiation Ra calculation."""
    return {
        "Kharif": 225,  # mid-August
        "Rabi": 15,     # mid-January
        "Summer": 90,   # late March
    }.get(season, 215)


def compute_irrigation_plan(
    *,
    crop: str,
    season: str,
    temp_mean_c: float,
    temp_max_mean_c: float,
    temp_min_mean_c: float,
    rainfall_mm: float,
    humidity_mean_pct: float | None = None,
    solar_mean_mj_m2_day: float | None = None,
    wind_mean_ms: float | None = None,
    latitude_deg: float = 17.5,
    elevation_m: float | None = None,
    soil_texture: str = "Clay Loam",
    soil_awc_mm_m: float = 140.0,
    soil_moisture_pct_awc: float = 50.0,
    growth_stage: str = "full_season",
    area_ha: float = 1.0,
    irrigation_method: str = "surface",
    season_days: int | None = None,
) -> dict[str, Any]:
    """Compute a complete FAO-56 seasonal irrigation recommendation.

    Notice this function intentionally accepts NO yield argument — water
    quantities are strictly independent of predicted crop yield.
    """
    params = load_crop_params()
    if crop not in params["crops"]:
        raise ValueError(f"Unsupported crop for irrigation calculation: {crop}")
    cp = params["crops"][crop]

    method_key = irrigation_method.lower().strip()
    if method_key not in params["irrigation_methods"]:
        method_key = "surface"
    method_info = params["irrigation_methods"][method_key]
    efficiency = float(method_info["efficiency"])

    stage_key = growth_stage.lower().strip()
    stage_weights = cp["season_stage_weights"]
    if stage_key not in stage_weights:
        stage_key = "full_season"
    active_stages: list[str] = stage_weights[stage_key]

    elev = float(elevation_m) if elevation_m is not None else float(params["default_elevation_m"])
    doy = _representative_doy(season)
    assumptions: list[str] = []

    # 1. Reference evapotranspiration ET0 (Penman-Monteith, Hargreaves fallback if incomplete)
    if (
        humidity_mean_pct is not None
        and solar_mean_mj_m2_day is not None
        and wind_mean_ms is not None
    ):
        et0_day = compute_et0_penman_monteith(
            temp_mean_c=temp_mean_c,
            temp_max_c=temp_max_mean_c,
            temp_min_c=temp_min_mean_c,
            humidity_mean_pct=humidity_mean_pct,
            solar_mj_m2_day=solar_mean_mj_m2_day,
            wind_ms=wind_mean_ms,
            latitude_deg=latitude_deg,
            elevation_m=elev,
            day_of_year=doy,
        )
        et0_method = "FAO-56 Penman-Monteith"
    else:
        et0_day = compute_et0_hargreaves(
            temp_mean_c=temp_mean_c,
            temp_max_c=temp_max_mean_c,
            temp_min_c=temp_min_mean_c,
            latitude_deg=latitude_deg,
            day_of_year=doy,
        )
        et0_method = "Hargreaves-Samani (fallback: missing RH/solar/wind)"
        assumptions.append("Hargreaves-Samani ET0 fallback used because humidity, solar radiation, or wind speed was omitted.")

    # 2. Crop evapotranspiration ETc over active (remaining) stages
    full_lengths = cp["stage_lengths_days"]
    total_ref_days = sum(full_lengths.values())
    active_ref_days = sum(full_lengths[s] for s in active_stages)
    if season_days is not None and season_days > 0:
        scale = (season_days / total_ref_days)
    else:
        scale = 1.0
    effective_days = max(1, int(round(active_ref_days * scale)))

    etc_mm = 0.0
    stage_breakdown = []
    for st_name in active_stages:
        st_days = full_lengths[st_name] * scale
        st_kc = float(cp["kc"][st_name])
        st_etc = et0_day * st_kc * st_days
        etc_mm += st_etc
        stage_breakdown.append({
            "stage": st_name,
            "days": round(st_days, 1),
            "kc": st_kc,
            "etc_mm": round(st_etc, 1),
        })
    et0_season_mm = et0_day * effective_days

    # 3. Effective rainfall (pro-rated to remaining fraction of season)
    remaining_fraction = active_ref_days / total_ref_days
    rain_window_mm = max(0.0, rainfall_mm) * remaining_fraction
    peff_mm = effective_rainfall_usda_scs(rain_window_mm, effective_days)

    # 4. Soil water storage credit (TAW & RAW per FAO-56 Eq. 82-83)
    root_depth_m = float(cp["root_depth_m"])
    depletion_p = float(cp["depletion_fraction_p"])
    taw_mm = max(20.0, float(soil_awc_mm_m)) * root_depth_m
    raw_mm = taw_mm * depletion_p
    init_frac = max(0.0, min(1.0, float(soil_moisture_pct_awc) / 100.0))
    # Usable stored moisture above wilting-point depletion threshold
    soil_credit_mm = max(0.0, min(raw_mm, taw_mm * init_frac))

    # 5. Paddy rice special components (percolation + ponding + land prep)
    percolation_mm = 0.0
    ponding_mm = 0.0
    land_prep_mm = 0.0
    if cp.get("is_paddy"):
        paddy = cp["paddy_params"]
        perc_rate = float(paddy["percolation_mm_day_by_texture"].get(soil_texture, paddy["default_percolation_mm_day"]))
        ponding_days = sum(full_lengths[s] * scale for s in active_stages if s in paddy["ponding_stages"])
        if method_key == "awd_rice":
            # AWD reduces percolation & ponding water demand by ~25% (IRRI practice)
            perc_rate *= 0.75
            ponding_factor = 0.60
            assumptions.append("AWD rice practice applied: deep percolation reduced by 25% and standing ponding reduced by 40% vs continuous flooding.")
        else:
            ponding_factor = 1.0
        percolation_mm = perc_rate * ponding_days
        ponding_mm = float(paddy["standing_ponding_mm"]) * ponding_factor if ponding_days > 0 else 0.0
        if "initial" in active_stages:
            land_prep_mm = float(paddy["land_prep_puddling_mm"])
        assumptions.append(
            f"Paddy rice balance includes land prep/saturation ({land_prep_mm:.0f} mm), "
            f"standing ponding ({ponding_mm:.0f} mm), and deep percolation ({perc_rate:.2f} mm/day for {soil_texture})."
        )

    # 6. Net & gross seasonal irrigation requirement (never derived from predicted yield)
    total_demand_mm = etc_mm + percolation_mm + ponding_mm + land_prep_mm
    net_irrigation_mm = max(0.0, total_demand_mm - peff_mm - soil_credit_mm)
    gross_irrigation_mm = net_irrigation_mm / efficiency if net_irrigation_mm > 0 else 0.0

    # 1 mm over 1 ha = 10 m^3/ha
    net_m3_ha = net_irrigation_mm * 10.0
    gross_m3_ha = gross_irrigation_mm * 10.0
    area = max(0.01, float(area_ha))
    total_volume_m3 = gross_m3_ha * area

    # 7. Practical irrigation interval & depth per event
    base_interval = int(cp["recommended_interval_days_by_method"].get(method_key, 7))
    if gross_irrigation_mm <= 0.1:
        frequency_days = None
        events_count = 0
        net_per_event_mm = 0.0
        gross_per_event_mm = 0.0
        volume_per_event_m3 = 0.0
    else:
        if cp.get("is_paddy"):
            interval_days = max(2, base_interval)
        else:
            # Cap interval by RAW / daily ETc so soil doesn't stress between irrigations
            avg_daily_etc = max(0.5, etc_mm / effective_days)
            raw_interval = max(2, int(round(raw_mm / avg_daily_etc)))
            interval_days = max(2, min(base_interval, raw_interval)) if method_key in ("surface", "flood", "furrow") else min(base_interval, raw_interval)
        events_count = max(1, int(math.ceil(effective_days / interval_days)))
        # Keep realistic per-event net depth bounded when net demand is small
        min_events = max(1, int(math.floor(net_irrigation_mm / max(15.0, raw_mm)))) if not cp.get("is_paddy") else events_count
        events_count = max(min(events_count, max(1, int(math.ceil(net_irrigation_mm / 10.0)))), min_events)
        frequency_days = max(1, int(round(effective_days / events_count)))
        net_per_event_mm = net_irrigation_mm / events_count
        gross_per_event_mm = gross_irrigation_mm / events_count
        volume_per_event_m3 = gross_per_event_mm * 10.0 * area

    # 8. Plain-English agronomic rationale
    if net_irrigation_mm <= 1.0:
        reason = (
            f"Effective rainfall ({peff_mm:.0f} mm) and stored soil moisture ({soil_credit_mm:.0f} mm) "
            f"cover the estimated {crop} water demand ({total_demand_mm:.0f} mm) for the selected window; "
            f"no supplemental irrigation is required unless a dry spell occurs."
        )
    else:
        paddy_note = f", including {percolation_mm + ponding_mm + land_prep_mm:.0f} mm for paddy land prep, ponding, and percolation" if cp.get("is_paddy") else ""
        reason = (
            f"Estimated {crop} water demand is {total_demand_mm:.0f} mm (ETc {etc_mm:.0f} mm{paddy_note}). "
            f"After subtracting effective rainfall ({peff_mm:.0f} mm) and initial soil moisture ({soil_credit_mm:.0f} mm), "
            f"net irrigation need is {net_irrigation_mm:.0f} mm. At {efficiency * 100:.0f}% {method_info['label'].lower()} efficiency, "
            f"apply {gross_irrigation_mm:.0f} mm ({gross_m3_ha:,.0f} m³/ha), roughly {gross_per_event_mm:.0f} mm every {frequency_days} days."
        )

    assumptions.extend([
        f"ET0 calculated with {et0_method} (elevation {elev:.0f} m, representative DOY {doy}).",
        f"Effective rainfall uses USDA SCS monthly equation scaled across {effective_days} active days.",
        f"Soil TAW = {taw_mm:.0f} mm ({soil_awc_mm_m:.0f} mm/m × {root_depth_m:.1f} m root depth); RAW = {raw_mm:.0f} mm (p = {depletion_p:.2f}).",
        f"Irrigation efficiency = {efficiency * 100:.0f}% ({method_info['label']}).",
        "Water quantities are derived purely from the FAO-56 physical water balance, never from predicted yield.",
    ])

    return {
        "crop": crop,
        "season": season,
        "growth_stage": stage_key,
        "irrigation_method": method_key,
        "irrigation_method_label": method_info["label"],
        "efficiency": efficiency,
        "et0_method": et0_method,
        "et0_mm_day": round(et0_day, 2),
        "et0_season_mm": round(et0_season_mm, 1),
        "etc_mm": round(etc_mm, 1),
        "effective_rainfall_mm": round(peff_mm, 1),
        "soil_moisture_credit_mm": round(soil_credit_mm, 1),
        "taw_mm": round(taw_mm, 1),
        "raw_mm": round(raw_mm, 1),
        "percolation_loss_mm": round(percolation_mm, 1),
        "ponding_mm": round(ponding_mm, 1),
        "land_prep_mm": round(land_prep_mm, 1),
        "total_demand_mm": round(total_demand_mm, 1),
        "net_requirement_mm": round(net_irrigation_mm, 1),
        "gross_requirement_mm": round(gross_irrigation_mm, 1),
        "net_m3_per_ha": round(net_m3_ha, 1),
        "gross_m3_per_ha": round(gross_m3_ha, 1),
        "area_ha": round(area, 2),
        "total_volume_m3": round(total_volume_m3, 1),
        "active_days": effective_days,
        "events_count": events_count,
        "frequency_days": frequency_days,
        "net_per_event_mm": round(net_per_event_mm, 1),
        "gross_per_event_mm": round(gross_per_event_mm, 1),
        "volume_per_event_m3": round(volume_per_event_m3, 1),
        "stage_breakdown": stage_breakdown,
        "reason": reason,
        "assumptions": assumptions,
        "disclaimer": DISCLAIMER,
    }
