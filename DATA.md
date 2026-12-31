# DATA.md — Dataset Sources, Processing & Schema

Built on **2026-12-31** via [build_dataset.py](backend/build_dataset.py) from real public datasets only (no synthetic data, no unverified Kaggle files).

## 1. Geographic, Crop & Temporal Scope
- **States (4)**: Telangana (9 parent districts), Andhra Pradesh (13), Maharashtra (33), Karnataka (27) — **82 harmonized agricultural parent districts** total (Chhattisgarh excluded per user request).
- **Crops (3)**: `Rice`, `Maize`, `Cotton` (lint equivalent).
- **Seasons (3)**: `Kharif`, `Rabi`, `Summer`.
- **Years**: `1998–2025` (`crop_year` **`1997-1998`** through **`2024-2025`**, 28 agricultural years).
- **Granularity**: One row per `(state, district, crop, season, year)`.

## 2. Public Data Sources, Licences & Download Dates

| Component | Source | Access URL / Endpoint | Licence | Download Date |
| :--- | :--- | :--- | :--- | :--- |
| Crop Area, Production & Yield | MoA&FW Directorate of Economics & Statistics (DES) district APY panel, mirrored by IndiaSets (from India Data Portal & India Geodata) | `https://indiasets.org/downloads/ds_des_india_district_crop_apy_1997_2023.parquet` | CC BY 4.0 (underlying DES government statistics) | 2026-12-31 |
| District Boundaries & Centroids | `geohacker/india` GADM-derived district polygons (`india_district.geojson`) | `https://raw.githubusercontent.com/geohacker/india/master/district/india_district.geojson` | Open / GADM academic & non-commercial redistribution terms | 2026-12-31 |
| Daily Weather | NASA POWER Daily Point API (`community=AG`, `1997-01-01` to `2025-06-30`) at shoelace polygon centroids of all 82 districts | `https://power.larc.nasa.gov/api/temporal/daily/point` | Public domain / NASA open data | 2026-12-31 (fetched via Google Colab with TLS `verify=True`) |
| Soil Properties | ISRIC SoilGrids v2.0 WCS (`maps.isric.org`), regional GeoTIFFs over bbox `(72.5, 11.5, 85.0, 22.2)` at `0.05°` (~5.5 km) resolution, depths `0-5cm`, `5-15cm`, `15-30cm` | `https://maps.isric.org/mapserv?map=/map/{prop}.map` | CC BY 4.0 | 2026-12-31 (fetched via Google Colab with TLS `verify=True`) |

Raw cached files (all under `data/raw/`):
- `des_district_crop_apy.parquet` (5,797,445 bytes; 451,446 all-India rows)
- `india_district.geojson` (34,510,725 bytes; 594 polygons)
- `nasa_power/{state}__{district}.json` (82 files)
- `soilgrids/{prop}_{depth}_mean.tif` (21 files: 7 properties × 3 depths)

## 3. Processed Outputs (`data/processed/`)

| File | Rows × Cols | Description |
| :--- | :--- | :--- |
| `crop_yield_dataset.csv` | **11,082 × 39** | Final joined ML panel (yield + growing-season weather + root-zone soil) |
| `district_metadata.csv` | **82 × 14** | Harmonized parent district centroids, polygon pixel counts, SoilGrids 0–30 cm properties |
| `district_mapping.csv` | **118 × 5** | Full raw DES district name → parent district mapping with reason (`unchanged`, `renamed`, `split_*`, `dropped_urban`) |
| `seasonal_weather_all_years.csv` | **20,664 × 22** | Complete 1998–2025 growing-season weather table per district × crop × season (used in Phase 3 for strictly prior-year weather expectations and Dry/Normal/Wet percentiles) |
| `dataset_summary.json` | JSON | Machine-readable build summary and cleaning counts |

## 4. Unit Standardization & Harmonization Rules

### Cotton lint unit conversion (critical upstream fix)
In the source DES parquet, raw `production` is reported in **170-kg lint bales** across **all** years (`1998–2025`), even though the upstream `production_unit` column is labelled `"Tonnes"`. Verified by comparing `yield / (production / area)` across all states:
- `Cotton(Lint)` (`1998–2023`): median ratio = `1.000` (yield reported in bales/ha)
- `Cotton` (`2024–2025`): median ratio = `0.170` (AP `0.1707–0.1708`, KA `0.1694–0.1697`, MH `0.1701`, TG `0.1698–0.1702`) — yield already converted to tonnes/ha while `production` stayed in bales.

Fix applied in `build_dataset.py`:
- Canonical crop name: `Cotton(Lint)` → `Cotton`.
- `production_tonnes = raw_production × 0.170` (1 bale = 170 kg = 0.170 metric tonnes).
- `yield_t_ha = production_tonnes / area_ha` (recomputed uniformly for all crops and years).

### Crop-year growing-season alignment
DES `year` represents the **harvest/ending year** of `crop_year` (e.g., `crop_year = "1997-1998"` → `year = 1998`). Weather windows are aligned to the true calendar year of each season (avoiding a 1-year monsoon shift):

| Crop | Season | Start (`year + offset`) | End (`year + offset`) | GDD Base Temp |
| :--- | :--- | :--- | :--- | :--- |
| Rice | Kharif | `year-1`, Jun 01 | `year-1`, Oct 31 | 10 °C |
| Rice | Rabi | `year-1`, Nov 15 | `year`, Mar 31 | 10 °C |
| Rice | Summer | `year`, Jan 15 | `year`, May 15 | 10 °C |
| Maize | Kharif | `year-1`, Jun 15 | `year-1`, Oct 15 | 10 °C |
| Maize | Rabi | `year-1`, Nov 01 | `year`, Feb 28 | 10 °C |
| Maize | Summer | `year`, Feb 01 | `year`, May 15 | 10 °C |
| Cotton | Kharif | `year-1`, Jun 15 | `year-1`, Nov 30 | 12 °C |
| Cotton | Rabi | `year-1`, Oct 15 | `year`, Mar 31 | 12 °C |
| Cotton | Summer | `year`, Feb 01 | `year`, Jun 30 | 12 °C |

`pre_sowing_rain_30d_mm` sums `PRECTOTCORR` over the 30 days immediately prior to `season_start`.

### District split & rename harmonization
Post-2001 district splits and official renames are mapped back to their **82 GADM/Census parent districts** so every district has a continuous 1998–2025 series without structural breaks. When child districts are merged, `area_ha` and `production_tonnes` are summed and `yield_t_ha` is recomputed (area-weighted). Full row-by-row mapping is in `data/processed/district_mapping.csv`. Key groups:
- **Telangana** (9 parents; 2016 and 2019 splits merged back; urban `Hyderabad` dropped).
- **Andhra Pradesh** (13 parents; April 2022 reorganization merged back; `Bapatla`→`Guntur`, `Alluri Sitharama Raju`→`Vishakhapatnam`, `Annamayya`→`Cuddapah` by majority area).
- **Maharashtra** (33 parents; `Palghar`→`Thane`; renames `Ahilyanagar`→`Ahmednagar`, `Chhatrapati Sambhajinagar`→`Aurangabad`, `Dharashiv`→`Osmanabad`, etc.; urban `Mumbai` and `Mumbai Suburban` dropped).
- **Karnataka** (27 parents; `Bengaluru South`→`Bangalore Rural`, `Chikkaballapura`→`Kolar`, `Yadgir`→`Gulbarga`, `Vijayanagara`→`Bellary`; Kannada-to-GADM spelling standardized).

### SoilGrids v2.0 root-zone aggregation
For each district polygon, all `0.05°` raster pixel centers falling inside the polygon (73–642 pixels per district; median 286) are sampled, masked for nodata (`<= 0`), reduced to the spatial median at each depth, and thickness-weighted across `0–30 cm`: `(5 × d_0-5 + 10 × d_5-15 + 15 × d_15-30) / 30`.
- Unit scaling applied: `phh2o / 10` (pH), `nitrogen / 100` (g/kg), `clay, sand, silt / 10` (%), `wv0033, wv1500 / 10` (vol%).
- `soil_awc_mm_m = (soil_fc_pct - soil_wp_pct) × 10` (mm plant-available water per metre of soil depth).
- `soil_texture` assigned via the standard USDA soil texture triangle (`Clay Loam`: 52, `Clay`: 25, `Sandy Clay Loam`: 5).

## 5. Cleaning Pipeline Counts

| Step | Rows Affected / Remaining |
| :--- | ---: |
| Raw all-India DES parquet | 451,446 |
| Filter to 4 states (TG, AP, MH, KA) | 90,664 |
| Filter to Rice, Maize, Cotton(Lint), Cotton | 13,120 |
| Drop partial `2026` release (Maharashtra Rice only) | −36 |
| Drop `Autumn` season (1998 MH Maize unit-error rows, 725–1494 t/ha) | −7 |
| Remap `Whole Year` Cotton → `Kharif` (0 overlap verified) | 124 remapped |
| Drop urban-only districts (`Hyderabad`, `Mumbai`, `Mumbai Suburban`) | −8 |
| Drop missing `production` | −14 |
| Drop `area <= 0` or `production <= 0` | −285 |
| Aggregate split districts to 82 parents | 11,297 |
| Drop tiny areas (`area_ha < 10`) | −191 |
| Drop implausible yield outliers (`Rice > 12`, `Maize > 16`, `Cotton > 1.5` t/ha; includes `Karnataka / Tumkur / Cotton / Kharif / 2017` at `2.2029 t/ha`, more than double the next-highest cotton yield `1.0200 t/ha`) | −24 |
| **Final merged dataset (`crop_yield_dataset.csv`)** | **11,082** |

## 6. Column Reference & Units (`crop_yield_dataset.csv`)

| Column | Unit | Source | Missing |
| :--- | :--- | :--- | ---: |
| `state`, `district` | text (harmonized parent name) | DES + GADM | 0 |
| `crop`, `season`, `crop_year`, `year` | text / int (ending year of `crop_year`) | DES | 0 |
| `area_ha` | hectares (ha) | DES | 0 |
| `production_tonnes` | metric tonnes (cotton converted from 170-kg bales) | DES | 0 |
| `n_raw_districts_merged` | count of raw districts summed | derived | 0 |
| `yield_t_ha` | **metric tonnes/ha (target)** | derived (`production / area`) | 0 |
| `season_start`, `season_end`, `season_days` | ISO date / days | calendar | 0 |
| `weather_missing_days` | days missing any NASA POWER variable | NASA POWER | 0 |
| `temp_mean_c`, `temp_max_mean_c`, `temp_min_mean_c` | °C (seasonal mean) | NASA POWER `T2M`, `T2M_MAX`, `T2M_MIN` | 0 |
| `temp_max_abs_c`, `temp_min_abs_c` | °C (seasonal extreme) | NASA POWER | 0 |
| `rainfall_mm`, `max_daily_rain_mm` | mm | NASA POWER `PRECTOTCORR` | 0 |
| `rainy_days` | days with daily rain ≥ 2.5 mm (IMD standard) | NASA POWER | 0 |
| `humidity_mean_pct` | % | NASA POWER `RH2M` | 0 |
| `solar_mean_mj_m2_day` | MJ/m²/day | NASA POWER `ALLSKY_SFC_SW_DWN` | 0 |
| `wind_mean_ms` | m/s | NASA POWER `WS2M` | 0 |
| `gdd_c_days` | °C·days above crop base temp | derived | 0 |
| `pre_sowing_rain_30d_mm` | mm (30 days before sowing) | NASA POWER | 0 |
| `latitude`, `longitude` | decimal degrees (WGS84 centroid) | GADM GeoJSON | 0 |
| `soil_pixel_count` | raster pixels aggregated | SoilGrids WCS | 0 |
| `soil_ph` | pH (H₂O, unitless) | SoilGrids `phh2o` | 0 |
| `soil_nitrogen_g_kg` | g/kg (total N) | SoilGrids `nitrogen` | 0 |
| `soil_clay_pct`, `soil_sand_pct`, `soil_silt_pct` | % mass fraction (0–30 cm) | SoilGrids | 0 |
| `soil_fc_pct`, `soil_wp_pct` | % vol (`cm³/cm³ × 100`) at 33 kPa / 1500 kPa | SoilGrids `wv0033`, `wv1500` | 0 |
| `soil_awc_mm_m` | mm/m (`(FC - WP) × 10`) | derived | 0 |
| `soil_texture` | USDA texture class | derived | 0 |

## 7. Known Edge Cases & Limitations
- **Target-derived lags are intentionally omitted** from `crop_yield_dataset.csv`; Phase 3 will compute previous-year district yield averages strictly chronologically to prevent data leakage.
- **Extreme valid-range values retained**: `Maharashtra / Solapur / Maize / Kharif / 2002` (`yield_t_ha = 0.0013`, 7,800 ha, 10 t during the 2002 Maharashtra drought) and high Rabi Maize yields in coastal/southern Andhra Pradesh (`11.29–13.75 t/ha`, genuine irrigated hybrid maize).
- **Single cotton anomaly dropped per Phase 2 review**: `Karnataka / Tumkur / Cotton / Kharif / 2017` (`yield_t_ha = 2.2029`, 1,101 ha) was dropped by tightening the Cotton upper bound from `2.5` to `1.5 t/ha`; the next-highest Cotton yield retained is `1.0200 t/ha`.
- **Boundary approximations**: Three 2022 AP split districts (`Bapatla`, `Alluri Sitharama Raju`, `Annamayya`) were assigned to their majority-area parent district.
- **Static soil layer**: SoilGrids v2.0 represents a time-static 250m-derived product resampled to `0.05°` (~5.5 km) and does not capture plot-level fertilizer/management changes.
- **Note on `build_dataset.py` stats keys**: Two internal counter keys in `dataset_summary.json` are still named `five_states_*` from an earlier 5-state draft, though the counts reflect the 4 states (`TG`, `AP`, `MH`, `KA`).
