"""Build the real-data Crop Yield and Irrigation dataset for Telangana and neighbouring states.

Sources (all public, real, cached under data/raw/):
1. Crop APY: MoA&FW Directorate of Economics & Statistics (DES) via IndiaSets mirror
   (https://indiasets.org/downloads/ds_des_india_district_crop_apy_1997_2023.parquet, CC BY 4.0).
2. District boundaries & centroids: geohacker/india GADM-derived GeoJSON
   (https://raw.githubusercontent.com/geohacker/india/master/district/india_district.geojson).
3. Weather: NASA POWER Daily Point API (https://power.larc.nasa.gov/api/temporal/daily/point).
4. Soil: ISRIC SoilGrids v2.0 WCS regional GeoTIFFs (https://maps.isric.org/mapserv).

Run from workspace root:
    .venv\\Scripts\\python.exe backend/build_dataset.py
"""

from __future__ import annotations

import concurrent.futures
import datetime as dt
import io
import json
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import requests
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = ROOT / "data" / "raw"
PROC_DIR = ROOT / "data" / "processed"
NASA_DIR = RAW_DIR / "nasa_power"
SOIL_DIR = RAW_DIR / "soilgrids"

DES_URL = "https://indiasets.org/downloads/ds_des_india_district_crop_apy_1997_2023.parquet"
GEOJSON_URL = "https://raw.githubusercontent.com/geohacker/india/master/district/india_district.geojson"
NASA_POWER_URL = "https://power.larc.nasa.gov/api/temporal/daily/point"
NASA_PARAMS = ["T2M", "T2M_MAX", "T2M_MIN", "PRECTOTCORR", "RH2M", "ALLSKY_SFC_SW_DWN", "WS2M"]
NASA_START = "19970101"
NASA_END = "20250630"

SOIL_BBOX = (72.5, 11.5, 85.0, 22.2)  # (lon_min, lat_min, lon_max, lat_max) covering TG, AP, MH, KA
SOIL_RES = 0.05  # degrees (~5.5 km)
SOIL_PROPS = ["phh2o", "nitrogen", "clay", "sand", "silt", "wv0033", "wv1500"]
SOIL_DEPTHS = [("0-5cm", 5.0), ("5-15cm", 10.0), ("15-30cm", 15.0)]
SOIL_DIVISORS = {
    "phh2o": 10.0,     # pH*10 -> pH
    "nitrogen": 100.0, # cg/kg -> g/kg
    "clay": 10.0,      # g/kg -> %
    "sand": 10.0,      # g/kg -> %
    "silt": 10.0,      # g/kg -> %
    "wv0033": 10.0,    # (10^-2 cm3/cm3)*10 -> vol%
    "wv1500": 10.0,    # (10^-2 cm3/cm3)*10 -> vol%
}

TARGET_STATES = ["Telangana", "Andhra Pradesh", "Maharashtra", "Karnataka"]
COTTON_BALE_TONNES = 0.170  # 1 Indian cotton lint bale = 170 kg = 0.170 metric tonnes
HEADERS = {"User-Agent": "Mozilla/5.0 (crop-yield-dss data pipeline)"}

# Maps (raw_state_name, raw_district_name) -> (harmonized_state, harmonized_district, mapping_reason)
# Parent districts match GADM/Census ~2001 polygons in india_district.geojson so every district
# maintains a continuous 1998-2025 time series across state/district reorganizations.
DISTRICT_MAP: dict[tuple[str, str], tuple[str, str, str] | None] = {
    # --- Telangana (9 agricultural parent districts; Hyderabad urban dropped) ---
    ("Telangana", "Adilabad"): ("Telangana", "Adilabad", "unchanged"),
    ("Telangana", "Kumuram Bheem Asifabad"): ("Telangana", "Adilabad", "split_2016_from_Adilabad"),
    ("Telangana", "Mancherial"): ("Telangana", "Adilabad", "split_2016_from_Adilabad"),
    ("Telangana", "Nirmal"): ("Telangana", "Adilabad", "split_2016_from_Adilabad"),
    ("Telangana", "Karimnagar"): ("Telangana", "Karimnagar", "unchanged"),
    ("Telangana", "Jagitial"): ("Telangana", "Karimnagar", "split_2016_from_Karimnagar"),
    ("Telangana", "Peddapalli"): ("Telangana", "Karimnagar", "split_2016_from_Karimnagar"),
    ("Telangana", "Rajanna Sircilla"): ("Telangana", "Karimnagar", "split_2016_from_Karimnagar"),
    ("Telangana", "Khammam"): ("Telangana", "Khammam", "unchanged"),
    ("Telangana", "Bhadradri Kothagudem"): ("Telangana", "Khammam", "split_2016_from_Khammam"),
    ("Telangana", "Mahabubnagar"): ("Telangana", "Mahbubnagar", "renamed_spelling"),
    ("Telangana", "Jogulamba Gadwal"): ("Telangana", "Mahbubnagar", "split_2016_from_Mahbubnagar"),
    ("Telangana", "Nagarkurnool"): ("Telangana", "Mahbubnagar", "split_2016_from_Mahbubnagar"),
    ("Telangana", "Narayanpet"): ("Telangana", "Mahbubnagar", "split_2019_from_Mahbubnagar"),
    ("Telangana", "Wanaparthy"): ("Telangana", "Mahbubnagar", "split_2016_from_Mahbubnagar"),
    ("Telangana", "Medak"): ("Telangana", "Medak", "unchanged"),
    ("Telangana", "Sangareddy"): ("Telangana", "Medak", "split_2016_from_Medak"),
    ("Telangana", "Siddipet"): ("Telangana", "Medak", "split_2016_from_Medak"),
    ("Telangana", "Nalgonda"): ("Telangana", "Nalgonda", "unchanged"),
    ("Telangana", "Suryapet"): ("Telangana", "Nalgonda", "split_2016_from_Nalgonda"),
    ("Telangana", "Yadadri Bhuvanagiri"): ("Telangana", "Nalgonda", "split_2016_from_Nalgonda"),
    ("Telangana", "Nizamabad"): ("Telangana", "Nizamabad", "unchanged"),
    ("Telangana", "Kamareddy"): ("Telangana", "Nizamabad", "split_2016_from_Nizamabad"),
    ("Telangana", "Ranga Reddy"): ("Telangana", "Rangareddi", "renamed_spelling"),
    ("Telangana", "Medchal Malkajgiri"): ("Telangana", "Rangareddi", "split_2016_from_Rangareddi"),
    ("Telangana", "Vikarabad"): ("Telangana", "Rangareddi", "split_2016_from_Rangareddi"),
    ("Telangana", "Warangal"): ("Telangana", "Warangal", "unchanged"),
    ("Telangana", "Hanumakonda"): ("Telangana", "Warangal", "split_2016_from_Warangal"),
    ("Telangana", "Jangoan"): ("Telangana", "Warangal", "split_2016_from_Warangal"),
    ("Telangana", "Jayashankar Bhupalapally"): ("Telangana", "Warangal", "split_2016_from_Warangal"),
    ("Telangana", "Mahabubabad"): ("Telangana", "Warangal", "split_2016_from_Warangal"),
    ("Telangana", "Mulugu"): ("Telangana", "Warangal", "split_2019_from_Warangal"),
    ("Telangana", "Hyderabad"): None,  # urban core, only 7 rows (1998-2001)
    # --- Andhra Pradesh (13 parent districts; 2022 reorganization merged back) ---
    ("Andhra Pradesh", "Ananthapuramu"): ("Andhra Pradesh", "Anantapur", "renamed_spelling"),
    ("Andhra Pradesh", "Sri Sathya Sai"): ("Andhra Pradesh", "Anantapur", "split_2022_from_Anantapur"),
    ("Andhra Pradesh", "Chittoor"): ("Andhra Pradesh", "Chittoor", "unchanged"),
    ("Andhra Pradesh", "Tirupati"): ("Andhra Pradesh", "Chittoor", "split_2022_from_Chittoor"),
    ("Andhra Pradesh", "Y.S.R. Kadapa"): ("Andhra Pradesh", "Cuddapah", "renamed"),
    ("Andhra Pradesh", "Annamayya"): ("Andhra Pradesh", "Cuddapah", "split_2022_from_Kadapa"),
    ("Andhra Pradesh", "East Godavari"): ("Andhra Pradesh", "East Godavari", "unchanged"),
    ("Andhra Pradesh", "Kakinada"): ("Andhra Pradesh", "East Godavari", "split_2022_from_EastGodavari"),
    ("Andhra Pradesh", "Dr. B.R. Ambedkar Konaseema"): ("Andhra Pradesh", "East Godavari", "split_2022_from_EastGodavari"),
    ("Andhra Pradesh", "Guntur"): ("Andhra Pradesh", "Guntur", "unchanged"),
    ("Andhra Pradesh", "Palnadu"): ("Andhra Pradesh", "Guntur", "split_2022_from_Guntur"),
    ("Andhra Pradesh", "Bapatla"): ("Andhra Pradesh", "Guntur", "split_2022_from_Guntur_majority"),
    ("Andhra Pradesh", "Krishna"): ("Andhra Pradesh", "Krishna", "unchanged"),
    ("Andhra Pradesh", "Ntr"): ("Andhra Pradesh", "Krishna", "split_2022_from_Krishna"),
    ("Andhra Pradesh", "Kurnool"): ("Andhra Pradesh", "Kurnool", "unchanged"),
    ("Andhra Pradesh", "Nandyal"): ("Andhra Pradesh", "Kurnool", "split_2022_from_Kurnool"),
    ("Andhra Pradesh", "Sri Potti Sriramulu Nellore"): ("Andhra Pradesh", "Nellore", "renamed"),
    ("Andhra Pradesh", "Prakasam"): ("Andhra Pradesh", "Prakasam", "unchanged"),
    ("Andhra Pradesh", "Srikakulam"): ("Andhra Pradesh", "Srikakulam", "unchanged"),
    ("Andhra Pradesh", "Visakhapatnam"): ("Andhra Pradesh", "Vishakhapatnam", "renamed_spelling"),
    ("Andhra Pradesh", "Anakapalli"): ("Andhra Pradesh", "Vishakhapatnam", "split_2022_from_Visakhapatnam"),
    ("Andhra Pradesh", "Alluri Sitharama Raju"): ("Andhra Pradesh", "Vishakhapatnam", "split_2022_from_Visakhapatnam_majority"),
    ("Andhra Pradesh", "Vizianagaram"): ("Andhra Pradesh", "Vizianagaram", "unchanged"),
    ("Andhra Pradesh", "Parvathipuram Manyam"): ("Andhra Pradesh", "Vizianagaram", "split_2022_from_Vizianagaram"),
    ("Andhra Pradesh", "West Godavari"): ("Andhra Pradesh", "West Godavari", "unchanged"),
    ("Andhra Pradesh", "Eluru"): ("Andhra Pradesh", "West Godavari", "split_2022_from_WestGodavari"),
    # --- Maharashtra (33 parent districts; Mumbai urban dropped) ---
    ("Maharashtra", "Ahilyanagar"): ("Maharashtra", "Ahmednagar", "renamed_2024"),
    ("Maharashtra", "Akola"): ("Maharashtra", "Akola", "unchanged"),
    ("Maharashtra", "Amravati"): ("Maharashtra", "Amravati", "unchanged"),
    ("Maharashtra", "Beed"): ("Maharashtra", "Bid", "renamed_spelling"),
    ("Maharashtra", "Bhandara"): ("Maharashtra", "Bhandara", "unchanged"),
    ("Maharashtra", "Buldhana"): ("Maharashtra", "Buldana", "renamed_spelling"),
    ("Maharashtra", "Chandrapur"): ("Maharashtra", "Chandrapur", "unchanged"),
    ("Maharashtra", "Chhatrapati Sambhajinagar"): ("Maharashtra", "Aurangabad", "renamed_2023"),
    ("Maharashtra", "Dharashiv"): ("Maharashtra", "Osmanabad", "renamed_2023"),
    ("Maharashtra", "Dhule"): ("Maharashtra", "Dhule", "unchanged"),
    ("Maharashtra", "Gadchiroli"): ("Maharashtra", "Garhchiroli", "renamed_spelling"),
    ("Maharashtra", "Gondia"): ("Maharashtra", "Gondiya", "renamed_spelling"),
    ("Maharashtra", "Hingoli"): ("Maharashtra", "Hingoli", "unchanged"),
    ("Maharashtra", "Jalgaon"): ("Maharashtra", "Jalgaon", "unchanged"),
    ("Maharashtra", "Jalna"): ("Maharashtra", "Jalna", "unchanged"),
    ("Maharashtra", "Kolhapur"): ("Maharashtra", "Kolhapur", "unchanged"),
    ("Maharashtra", "Latur"): ("Maharashtra", "Latur", "unchanged"),
    ("Maharashtra", "Nagpur"): ("Maharashtra", "Nagpur", "unchanged"),
    ("Maharashtra", "Nanded"): ("Maharashtra", "Nanded", "unchanged"),
    ("Maharashtra", "Nandurbar"): ("Maharashtra", "Nandurbar", "unchanged"),
    ("Maharashtra", "Nashik"): ("Maharashtra", "Nashik", "unchanged"),
    ("Maharashtra", "Palghar"): ("Maharashtra", "Thane", "split_2014_from_Thane"),
    ("Maharashtra", "Parbhani"): ("Maharashtra", "Parbhani", "unchanged"),
    ("Maharashtra", "Pune"): ("Maharashtra", "Pune", "unchanged"),
    ("Maharashtra", "Raigad"): ("Maharashtra", "Raigarh", "renamed_spelling"),
    ("Maharashtra", "Ratnagiri"): ("Maharashtra", "Ratnagiri", "unchanged"),
    ("Maharashtra", "Sangli"): ("Maharashtra", "Sangli", "unchanged"),
    ("Maharashtra", "Satara"): ("Maharashtra", "Satara", "unchanged"),
    ("Maharashtra", "Sindhudurg"): ("Maharashtra", "Sindhudurg", "unchanged"),
    ("Maharashtra", "Solapur"): ("Maharashtra", "Solapur", "unchanged"),
    ("Maharashtra", "Thane"): ("Maharashtra", "Thane", "unchanged"),
    ("Maharashtra", "Wardha"): ("Maharashtra", "Wardha", "unchanged"),
    ("Maharashtra", "Washim"): ("Maharashtra", "Washim", "unchanged"),
    ("Maharashtra", "Yavatmal"): ("Maharashtra", "Yavatmal", "unchanged"),
    ("Maharashtra", "Mumbai"): None,           # urban core, 1 row
    ("Maharashtra", "Mumbai Suburban"): None,  # urban core, 1 row
    # --- Karnataka (27 parent districts) ---
    ("Karnataka", "Bagalkote"): ("Karnataka", "Bagalkot", "renamed_spelling"),
    ("Karnataka", "Ballari"): ("Karnataka", "Bellary", "renamed"),
    ("Karnataka", "Vijayanagara"): ("Karnataka", "Bellary", "split_2021_from_Bellary"),
    ("Karnataka", "Belagavi"): ("Karnataka", "Belgaum", "renamed"),
    ("Karnataka", "Bengaluru Rural"): ("Karnataka", "Bangalore Rural", "renamed"),
    ("Karnataka", "Bengaluru South"): ("Karnataka", "Bangalore Rural", "split_2007_from_BangaloreRural"),
    ("Karnataka", "Bengaluru Urban"): ("Karnataka", "Bangalore Urban", "renamed"),
    ("Karnataka", "Bidar"): ("Karnataka", "Bidar", "unchanged"),
    ("Karnataka", "Chamarajanagar"): ("Karnataka", "Chamrajnagar", "renamed_spelling"),
    ("Karnataka", "Chikkaballapura"): ("Karnataka", "Kolar", "split_2007_from_Kolar"),
    ("Karnataka", "Chikkamagaluru"): ("Karnataka", "Chikmagalur", "renamed_spelling"),
    ("Karnataka", "Chitradurga"): ("Karnataka", "Chitradurga", "unchanged"),
    ("Karnataka", "Dakshina Kannada"): ("Karnataka", "Dakshin Kannad", "renamed_spelling"),
    ("Karnataka", "Davanagere"): ("Karnataka", "Davanagere", "unchanged"),
    ("Karnataka", "Dharwad"): ("Karnataka", "Dharwad", "unchanged"),
    ("Karnataka", "Gadag"): ("Karnataka", "Gadag", "unchanged"),
    ("Karnataka", "Hassan"): ("Karnataka", "Hassan", "unchanged"),
    ("Karnataka", "Haveri"): ("Karnataka", "Haveri", "unchanged"),
    ("Karnataka", "Kalaburagi"): ("Karnataka", "Gulbarga", "renamed"),
    ("Karnataka", "Yadgir"): ("Karnataka", "Gulbarga", "split_2009_from_Gulbarga"),
    ("Karnataka", "Kodagu"): ("Karnataka", "Kodagu", "unchanged"),
    ("Karnataka", "Kolar"): ("Karnataka", "Kolar", "unchanged"),
    ("Karnataka", "Koppal"): ("Karnataka", "Koppal", "unchanged"),
    ("Karnataka", "Mandya"): ("Karnataka", "Mandya", "unchanged"),
    ("Karnataka", "Mysuru"): ("Karnataka", "Mysore", "renamed"),
    ("Karnataka", "Raichur"): ("Karnataka", "Raichur", "unchanged"),
    ("Karnataka", "Shivamogga"): ("Karnataka", "Shimoga", "renamed"),
    ("Karnataka", "Tumakuru"): ("Karnataka", "Tumkur", "renamed"),
    ("Karnataka", "Udupi"): ("Karnataka", "Udupi", "unchanged"),
    ("Karnataka", "Uttara Kannada"): ("Karnataka", "Uttar Kannand", "renamed_spelling"),
    ("Karnataka", "Vijayapura"): ("Karnataka", "Bijapur", "renamed"),
}

# Growing season windows: (start_year_offset, start_mmdd, end_year_offset, end_mmdd)
# Relative to DES harvest/ending year `year` (e.g., crop_year "1997-1998" -> year = 1998):
#   Kharif: Jun-Nov 1997 (offset -1)
#   Rabi:   Oct/Nov 1997 - Feb/Mar 1998 (start offset -1, end offset 0)
#   Summer: Jan/Feb 1998 - May/Jun 1998 (offset 0)
SEASON_WINDOWS: dict[tuple[str, str], tuple[int, str, int, str]] = {
    ("Rice", "Kharif"):   (-1, "06-01", -1, "10-31"),
    ("Rice", "Rabi"):     (-1, "11-15",  0, "03-31"),
    ("Rice", "Summer"):   ( 0, "01-15",  0, "05-15"),
    ("Maize", "Kharif"):  (-1, "06-15", -1, "10-15"),
    ("Maize", "Rabi"):    (-1, "11-01",  0, "02-28"),
    ("Maize", "Summer"):  ( 0, "02-01",  0, "05-15"),
    ("Cotton", "Kharif"): (-1, "06-15", -1, "11-30"),
    ("Cotton", "Rabi"):   (-1, "10-15",  0, "03-31"),
    ("Cotton", "Summer"): ( 0, "02-01",  0, "06-30"),
}

GDD_BASE_TEMP = {"Rice": 10.0, "Maize": 10.0, "Cotton": 12.0}

# Biological upper plausibility bounds (metric tonnes/ha) to catch unit/entry errors.
# Cotton capped at 1.5 t/ha (drops single Karnataka/Tumkur/Kharif/2017 anomaly at 2.2029 t/ha;
# next-highest real cotton lint yield in the 4-state panel is 1.0200 t/ha).
MAX_PLAUSIBLE_YIELD = {"Rice": 12.0, "Maize": 16.0, "Cotton": 1.5}
MIN_AREA_HA = 10.0

# Telangana districts were still inside undivided Andhra Pradesh in GADM GeoJSON
GEOJSON_TELANGANA_DISTRICTS = {
    "Adilabad", "Karimnagar", "Khammam", "Mahbubnagar", "Medak",
    "Nalgonda", "Nizamabad", "Rangareddi", "Warangal",
}


def download_file(url: str, path: Path) -> None:
    if path.exists() and path.stat().st_size > 1000:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    print(f"Downloading {url} -> {path} ...")
    with requests.get(url, headers=HEADERS, stream=True, timeout=(20, 120)) as r:
        r.raise_for_status()
        with open(path, "wb") as f:
            for chunk in r.iter_content(chunk_size=1024 * 256):
                if chunk:
                    f.write(chunk)
    print(f"  Saved {path.stat().st_size:,} bytes")


def ring_area_centroid(ring: list[list[float]]) -> tuple[float, float, float]:
    """Return (abs_area, centroid_lon, centroid_lat) using the shoelace formula."""
    pts = np.asarray(ring, dtype=float)
    x, y = pts[:, 0], pts[:, 1]
    x1, y1 = np.roll(x, -1), np.roll(y, -1)
    cross = x * y1 - x1 * y
    signed_area = 0.5 * cross.sum()
    if abs(signed_area) < 1e-12:
        return 0.0, float(x.mean()), float(y.mean())
    cx = ((x + x1) * cross).sum() / (6.0 * signed_area)
    cy = ((y + y1) * cross).sum() / (6.0 * signed_area)
    return abs(float(signed_area)), float(cx), float(cy)


def point_in_ring(lon: float, lat: float, ring: np.ndarray) -> bool:
    """Vector-safe ray-casting point-in-polygon check."""
    x, y = ring[:, 0], ring[:, 1]
    x_next, y_next = np.roll(x, -1), np.roll(y, -1)
    cond = (y > lat) != (y_next > lat)
    if not np.any(cond):
        return False
    x_int = (x_next[cond] - x[cond]) * (lat - y[cond]) / (y_next[cond] - y[cond] + 1e-18) + x[cond]
    return bool(np.sum(lon < x_int) % 2 == 1)


def point_in_geom(lon: float, lat: float, geom: dict[str, Any]) -> bool:
    gtype = geom["type"]
    if gtype == "Polygon":
        outer = np.asarray(geom["coordinates"][0], dtype=float)
        if not point_in_ring(lon, lat, outer):
            return False
        for hole in geom["coordinates"][1:]:
            if point_in_ring(lon, lat, np.asarray(hole, dtype=float)):
                return False
        return True
    elif gtype == "MultiPolygon":
        for poly in geom["coordinates"]:
            outer = np.asarray(poly[0], dtype=float)
            if point_in_ring(lon, lat, outer):
                if not any(point_in_ring(lon, lat, np.asarray(h, dtype=float)) for h in poly[1:]):
                    return True
    return False


def load_district_geometries() -> dict[tuple[str, str], dict[str, Any]]:
    gj_path = RAW_DIR / "india_district.geojson"
    download_file(GEOJSON_URL, gj_path)
    with open(gj_path, "r", encoding="utf-8") as f:
        gj = json.load(f)

    geoms: dict[tuple[str, str], dict[str, Any]] = {}
    for feat in gj["features"]:
        p = feat["properties"]
        st = p.get("NAME_1", "")
        dt_name = p.get("NAME_2", "")
        if st == "Andhra Pradesh" and dt_name in GEOJSON_TELANGANA_DISTRICTS:
            st = "Telangana"
        if st not in TARGET_STATES:
            continue
        geom = feat["geometry"]
        if geom["type"] == "Polygon":
            area, cx, cy = ring_area_centroid(geom["coordinates"][0])
        elif geom["type"] == "MultiPolygon":
            parts = [ring_area_centroid(poly[0]) for poly in geom["coordinates"]]
            total_area = sum(pt[0] for pt in parts)
            cx = sum(pt[0] * pt[1] for pt in parts) / total_area
            cy = sum(pt[0] * pt[2] for pt in parts) / total_area
            area = total_area
        else:
            continue
        geoms[(st, dt_name)] = {"lat": cy, "lon": cx, "area_deg2": area, "geom": geom}
    return geoms


def fetch_nasa_power_district(key: tuple[str, str], lat: float, lon: float) -> tuple[tuple[str, str], Path]:
    st, dist = key
    safe = f"{st}__{dist}".replace(" ", "_").replace("/", "_")
    out_path = NASA_DIR / f"{safe}.json"
    if out_path.exists() and out_path.stat().st_size > 10_000:
        return key, out_path

    params = {
        "parameters": ",".join(NASA_PARAMS),
        "community": "AG",
        "longitude": round(lon, 4),
        "latitude": round(lat, 4),
        "start": NASA_START,
        "end": NASA_END,
        "format": "JSON",
    }
    last_err: Exception | None = None
    for attempt in range(4):
        try:
            r = requests.get(NASA_POWER_URL, params=params, headers=HEADERS, timeout=(20, 90))
            if r.status_code == 429:
                time.sleep(3 * (attempt + 1))
                continue
            r.raise_for_status()
            payload = r.json()
            if "properties" not in payload or "parameter" not in payload["properties"]:
                raise ValueError(f"Unexpected NASA POWER payload for {key}")
            out_path.write_text(json.dumps(payload), encoding="utf-8")
            return key, out_path
        except Exception as e:
            last_err = e
            time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"Failed to download NASA POWER for {key} ({lat}, {lon}): {last_err}")


def fetch_soilgrids_rasters() -> dict[tuple[str, str], tuple[np.ndarray, float, float, float, float]]:
    """Download 21 regional WCS GeoTIFFs (7 properties x 3 depths) and return arrays + geotransform."""
    SOIL_DIR.mkdir(parents=True, exist_ok=True)
    lon_min, lat_min, lon_max, lat_max = SOIL_BBOX
    rasters: dict[tuple[str, str], tuple[np.ndarray, float, float, float, float]] = {}

    for prop in SOIL_PROPS:
        for depth, _ in SOIL_DEPTHS:
            out_tif = SOIL_DIR / f"{prop}_{depth}_mean.tif"
            if not out_tif.exists() or out_tif.stat().st_size < 1000:
                url = (
                    f"https://maps.isric.org/mapserv?map=/map/{prop}.map"
                    f"&SERVICE=WCS&VERSION=1.0.0&REQUEST=GetCoverage"
                    f"&COVERAGE={prop}_{depth}_mean"
                    f"&CRS=EPSG:4326"
                    f"&BBOX={lon_min},{lat_min},{lon_max},{lat_max}"
                    f"&RESX={SOIL_RES}&RESY={SOIL_RES}"
                    f"&FORMAT=GEOTIFF_INT16"
                )
                last_err: Exception | None = None
                for attempt in range(3):
                    try:
                        r = requests.get(url, headers=HEADERS, timeout=(20, 90))
                        r.raise_for_status()
                        if "tiff" not in r.headers.get("Content-Type", "").lower():
                            raise ValueError(f"Non-TIFF response: {r.text[:200]}")
                        out_tif.write_bytes(r.content)
                        break
                    except Exception as e:
                        last_err = e
                        time.sleep(2 * (attempt + 1))
                else:
                    raise RuntimeError(f"SoilGrids WCS failed for {prop} {depth}: {last_err}")

            img = Image.open(out_tif)
            arr = np.array(img, dtype=float)
            # Extract GeoTIFF pixel scale & tiepoint (fallback to requested bbox)
            tags = img.tag_v2
            if 33550 in tags and 33922 in tags:
                sx, sy = float(tags[33550][0]), float(tags[33550][1])
                ox, oy = float(tags[33922][3]), float(tags[33922][4])
            else:
                h, w = arr.shape
                sx = (lon_max - lon_min) / w
                sy = (lat_max - lat_min) / h
                ox, oy = lon_min, lat_max
            # Mask SoilGrids nodata (0 or negative)
            arr[arr <= 0] = np.nan
            rasters[(prop, depth)] = (arr, ox, oy, sx, sy)

    return rasters


def classify_usda_texture(clay: float, sand: float, silt: float) -> str:
    """Classify soil texture using the standard USDA texture triangle."""
    total = clay + sand + silt
    if not np.isfinite(total) or total <= 0:
        return "Unknown"
    c, sa, si = 100.0 * clay / total, 100.0 * sand / total, 100.0 * silt / total
    if si + 1.5 * c < 15:
        return "Sand"
    if si + 2.0 * c < 30:
        return "Loamy Sand"
    if (c >= 7 and c < 20 and sa > 52 and si + 2 * c >= 30) or (c < 7 and si < 50 and si + 2 * c >= 30):
        return "Sandy Loam"
    if c >= 7 and c < 27 and si >= 28 and si < 50 and sa <= 52:
        return "Loam"
    if (si >= 50 and c >= 12 and c < 27) or (si >= 50 and si < 80 and c < 12):
        return "Silt Loam"
    if si >= 80 and c < 12:
        return "Silt"
    if c >= 20 and c < 35 and si < 28 and sa > 45:
        return "Sandy Clay Loam"
    if c >= 27 and c < 40 and sa > 20 and sa <= 45:
        return "Clay Loam"
    if c >= 27 and c < 40 and sa <= 20:
        return "Silty Clay Loam"
    if c >= 35 and sa > 45:
        return "Sandy Clay"
    if c >= 40 and si >= 40:
        return "Silty Clay"
    if c >= 40 and sa <= 45 and si < 40:
        return "Clay"
    return "Loam"


def extract_district_soil(
    geoms: dict[tuple[str, str], dict[str, Any]],
    rasters: dict[tuple[str, str], tuple[np.ndarray, float, float, float, float]],
) -> pd.DataFrame:
    """Compute depth-weighted (0-30 cm) polygon-averaged SoilGrids properties per district."""
    sample_arr, ox, oy, sx, sy = next(iter(rasters.values()))
    h, w = sample_arr.shape
    lons = ox + (np.arange(w) + 0.5) * sx
    lats = oy - (np.arange(h) + 0.5) * sy

    rows = []
    for (st, dist), info in sorted(geoms.items()):
        if (st, dist) not in {v[:2] for v in DISTRICT_MAP.values() if v is not None}:
            continue
        geom = info["geom"]
        # Bounding-box slice first for fast point-in-polygon
        coords_flat = []
        if geom["type"] == "Polygon":
            coords_flat = geom["coordinates"][0]
        else:
            for poly in geom["coordinates"]:
                coords_flat.extend(poly[0])
        pts = np.asarray(coords_flat, dtype=float)
        c_mask = (lons >= pts[:, 0].min()) & (lons <= pts[:, 0].max())
        r_mask = (lats >= pts[:, 1].min()) & (lats <= pts[:, 1].max())
        r_idx = np.where(r_mask)[0]
        c_idx = np.where(c_mask)[0]

        inside_rc = []
        for rr in r_idx:
            for cc in c_idx:
                if point_in_geom(float(lons[cc]), float(lats[rr]), geom):
                    inside_rc.append((rr, cc))

        if len(inside_rc) < 3:
            # Fallback to 5x5 grid window centered on polygon centroid
            cc0 = int(np.clip(round((info["lon"] - ox) / sx), 2, w - 3))
            rr0 = int(np.clip(round((oy - info["lat"]) / sy), 2, h - 3))
            inside_rc = [(rr, cc) for rr in range(rr0 - 2, rr0 + 3) for cc in range(cc0 - 2, cc0 + 3)]

        rs = np.array([p[0] for p in inside_rc])
        cs = np.array([p[1] for p in inside_rc])

        rec: dict[str, Any] = {
            "state": st,
            "district": dist,
            "latitude": round(info["lat"], 4),
            "longitude": round(info["lon"], 4),
            "soil_pixel_count": len(inside_rc),
        }
        for prop in SOIL_PROPS:
            weighted_sum = 0.0
            weight_total = 0.0
            for depth, thickness_cm in SOIL_DEPTHS:
                arr = rasters[(prop, depth)][0]
                vals = arr[rs, cs]
                valid = vals[np.isfinite(vals)]
                if len(valid) > 0:
                    weighted_sum += float(np.median(valid)) / SOIL_DIVISORS[prop] * thickness_cm
                    weight_total += thickness_cm
            rec[prop] = weighted_sum / weight_total if weight_total > 0 else np.nan

        clay = rec["clay"]
        sand = rec["sand"]
        silt = rec["silt"]
        fc = rec["wv0033"]
        wp = rec["wv1500"]
        rec["soil_ph"] = round(rec.pop("phh2o"), 2) if np.isfinite(rec["phh2o"]) else np.nan
        rec["soil_nitrogen_g_kg"] = round(rec.pop("nitrogen"), 3) if np.isfinite(rec["nitrogen"]) else np.nan
        rec["soil_clay_pct"] = round(rec.pop("clay"), 2) if np.isfinite(clay) else np.nan
        rec["soil_sand_pct"] = round(rec.pop("sand"), 2) if np.isfinite(sand) else np.nan
        rec["soil_silt_pct"] = round(rec.pop("silt"), 2) if np.isfinite(silt) else np.nan
        rec["soil_fc_pct"] = round(rec.pop("wv0033"), 2) if np.isfinite(fc) else np.nan
        rec["soil_wp_pct"] = round(rec.pop("wv1500"), 2) if np.isfinite(wp) else np.nan
        rec["soil_awc_mm_m"] = round((fc - wp) * 10.0, 1) if (np.isfinite(fc) and np.isfinite(wp)) else np.nan
        rec["soil_texture"] = classify_usda_texture(clay, sand, silt)
        rows.append(rec)

    return pd.DataFrame(rows)


def parse_nasa_daily(path: Path) -> pd.DataFrame:
    payload = json.loads(path.read_text(encoding="utf-8"))
    params = payload["properties"]["parameter"]
    dates = sorted(params["T2M"].keys())
    df = pd.DataFrame({"date": pd.to_datetime(dates, format="%Y%m%d")})
    for p in NASA_PARAMS:
        vals = np.array([params[p].get(d, -999.0) for d in dates], dtype=float)
        vals[vals <= -990.0] = np.nan
        df[p] = vals
    df = df.set_index("date").sort_index()
    return df


def compute_seasonal_weather(daily_by_dist: dict[tuple[str, str], pd.DataFrame], years: list[int]) -> pd.DataFrame:
    """Aggregate daily NASA POWER weather into crop-year growing season windows."""
    rows = []
    for (st, dist), daily in sorted(daily_by_dist.items()):
        for (crop, season), (s_off, s_md, e_off, e_md) in SEASON_WINDOWS.items():
            base_t = GDD_BASE_TEMP[crop]
            for yr in years:
                s_date = pd.Timestamp(f"{yr + s_off}-{s_md}")
                e_date = pd.Timestamp(f"{yr + e_off}-{e_md}")
                if s_date < daily.index.min() or e_date > daily.index.max():
                    continue
                win = daily.loc[s_date:e_date]
                if len(win) == 0:
                    continue
                pre_start = s_date - pd.Timedelta(days=30)
                pre_end = s_date - pd.Timedelta(days=1)
                pre_win = daily.loc[pre_start:pre_end]

                t_mean = win["T2M"]
                t_max = win["T2M_MAX"]
                t_min = win["T2M_MIN"]
                rain = win["PRECTOTCORR"]
                rh = win["RH2M"]
                sol = win["ALLSKY_SFC_SW_DWN"]
                ws = win["WS2M"]

                gdd_daily = np.maximum(0.0, 0.5 * (t_max + t_min) - base_t)
                n_missing = int(win[NASA_PARAMS].isna().any(axis=1).sum())

                rows.append({
                    "state": st,
                    "district": dist,
                    "crop": crop,
                    "season": season,
                    "year": yr,
                    "season_start": s_date.strftime("%Y-%m-%d"),
                    "season_end": e_date.strftime("%Y-%m-%d"),
                    "season_days": len(win),
                    "weather_missing_days": n_missing,
                    "temp_mean_c": round(float(t_mean.mean()), 2) if t_mean.notna().any() else np.nan,
                    "temp_max_mean_c": round(float(t_max.mean()), 2) if t_max.notna().any() else np.nan,
                    "temp_min_mean_c": round(float(t_min.mean()), 2) if t_min.notna().any() else np.nan,
                    "temp_max_abs_c": round(float(t_max.max()), 2) if t_max.notna().any() else np.nan,
                    "temp_min_abs_c": round(float(t_min.min()), 2) if t_min.notna().any() else np.nan,
                    "rainfall_mm": round(float(rain.sum()), 1) if rain.notna().any() else np.nan,
                    "rainy_days": int((rain >= 2.5).sum()),
                    "max_daily_rain_mm": round(float(rain.max()), 1) if rain.notna().any() else np.nan,
                    "humidity_mean_pct": round(float(rh.mean()), 2) if rh.notna().any() else np.nan,
                    "solar_mean_mj_m2_day": round(float(sol.mean()), 2) if sol.notna().any() else np.nan,
                    "wind_mean_ms": round(float(ws.mean()), 2) if ws.notna().any() else np.nan,
                    "gdd_c_days": round(float(gdd_daily.sum()), 1) if gdd_daily.notna().any() else np.nan,
                    "pre_sowing_rain_30d_mm": round(float(pre_win["PRECTOTCORR"].sum()), 1) if len(pre_win) and pre_win["PRECTOTCORR"].notna().any() else np.nan,
                })
    return pd.DataFrame(rows)


def build_yield_table() -> tuple[pd.DataFrame, pd.DataFrame, dict[str, int]]:
    """Load, filter, unit-standardize, harmonize district splits, and clean DES crop APY data."""
    des_path = RAW_DIR / "des_district_crop_apy.parquet"
    download_file(DES_URL, des_path)
    raw = pd.read_parquet(des_path)

    stats: dict[str, int] = {"raw_all_india_rows": len(raw)}
    df = raw[raw["state_name"].isin(TARGET_STATES)].copy()
    stats["five_states_all_crops_rows"] = len(df)
    df = df[df["crop_name"].isin(["Rice", "Maize", "Cotton(Lint)", "Cotton"])].copy()
    stats["five_states_3crops_rows"] = len(df)

    # Exclude partial 2026 release (only 36 Maharashtra Rice rows)
    stats["dropped_partial_2026"] = int((df["year"] > 2025).sum())
    df = df[df["year"] <= 2025].copy()

    # Drop Autumn anomaly (7 rows in Maharashtra 1998 Maize with area 1-5 ha, yield 725-1494)
    stats["dropped_autumn_season"] = int((df["season"] == "Autumn").sum())
    df = df[df["season"] != "Autumn"].copy()

    # Remap Whole Year cotton -> Kharif (verified zero overlap with Kharif cotton)
    wy_mask = (df["season"] == "Whole Year") & df["crop_name"].isin(["Cotton(Lint)", "Cotton"])
    stats["remapped_whole_year_cotton_to_kharif"] = int(wy_mask.sum())
    df.loc[wy_mask, "season"] = "Kharif"

    # Canonical crop name
    df["crop"] = df["crop_name"].replace({"Cotton(Lint)": "Cotton"})

    # Convert cotton production from 170-kg bales to metric tonnes (verified across all 5 states)
    df["production_raw"] = df["production"]
    df["production_tonnes"] = np.where(
        df["crop"] == "Cotton",
        df["production"] * COTTON_BALE_TONNES,
        df["production"],
    )
    df["area_ha"] = df["area"]

    # Map every raw (state_name, district_name) to parent district
    unmapped = sorted(set(zip(df["state_name"], df["district_name"])) - set(DISTRICT_MAP.keys()))
    if unmapped:
        raise ValueError(f"Unmapped districts found in DES data: {unmapped}")

    mapping_rows = []
    for (rst, rdt), target in sorted(DISTRICT_MAP.items()):
        if target is None:
            mapping_rows.append({
                "raw_state": rst, "raw_district": rdt,
                "parent_state": None, "parent_district": None,
                "status": "dropped_urban",
            })
        else:
            mapping_rows.append({
                "raw_state": rst, "raw_district": rdt,
                "parent_state": target[0], "parent_district": target[1],
                "status": target[2],
            })
    mapping_df = pd.DataFrame(mapping_rows)

    df["mapped"] = [DISTRICT_MAP[(s, d)] for s, d in zip(df["state_name"], df["district_name"])]
    stats["dropped_urban_districts"] = int(df["mapped"].isna().sum())
    df = df[df["mapped"].notna()].copy()
    df["state"] = [m[0] for m in df["mapped"]]
    df["district"] = [m[1] for m in df["mapped"]]

    # Remove rows with missing or non-positive area/production before aggregating splits
    stats["dropped_missing_production"] = int(df["production_tonnes"].isna().sum())
    df = df[df["production_tonnes"].notna()].copy()
    stats["dropped_zero_or_negative_area_or_prod"] = int(((df["area_ha"] <= 0) | (df["production_tonnes"] <= 0)).sum())
    df = df[(df["area_ha"] > 0) & (df["production_tonnes"] > 0)].copy()

    # Aggregate child split districts back into parent district (area-weighted yield)
    agg = (
        df.groupby(["state", "district", "crop", "season", "year", "crop_year"], as_index=False)
        .agg(
            area_ha=("area_ha", "sum"),
            production_tonnes=("production_tonnes", "sum"),
            n_raw_districts_merged=("district_name", "nunique"),
        )
    )
    agg["yield_t_ha"] = agg["production_tonnes"] / agg["area_ha"]
    stats["post_aggregation_rows"] = len(agg)

    # Filter tiny areas (<10 ha) and biologically impossible unit-error outliers
    tiny_mask = agg["area_ha"] < MIN_AREA_HA
    stats["dropped_area_lt_10ha"] = int(tiny_mask.sum())
    agg = agg[~tiny_mask].copy()

    outlier_mask = agg.apply(lambda r: r["yield_t_ha"] > MAX_PLAUSIBLE_YIELD[r["crop"]], axis=1)
    stats["dropped_implausible_yield_outliers"] = int(outlier_mask.sum())
    if outlier_mask.any():
        print("Dropped implausible yield outliers (sample):")
        print(agg[outlier_mask][["state", "district", "crop", "season", "year", "area_ha", "yield_t_ha"]].head(10).to_string(index=False))
    agg = agg[~outlier_mask].copy()

    agg["area_ha"] = agg["area_ha"].round(2)
    agg["production_tonnes"] = agg["production_tonnes"].round(2)
    agg["yield_t_ha"] = agg["yield_t_ha"].round(4)
    agg = agg.sort_values(["state", "district", "crop", "season", "year"]).reset_index(drop=True)
    stats["final_yield_rows"] = len(agg)
    return agg, mapping_df, stats


def main() -> None:
    PROC_DIR.mkdir(parents=True, exist_ok=True)
    NASA_DIR.mkdir(parents=True, exist_ok=True)
    SOIL_DIR.mkdir(parents=True, exist_ok=True)

    print("=== Step 1: Load & harmonize DES district crop yield data ===")
    yield_df, mapping_df, clean_stats = build_yield_table()
    print("Cleaning stats:", json.dumps(clean_stats, indent=2))
    print(f"Harmonized districts: {yield_df[['state', 'district']].drop_duplicates().shape[0]}")

    print("\n=== Step 2: Load district polygons & centroids ===")
    geoms = load_district_geometries()
    dist_keys = sorted({(r.state, r.district) for r in yield_df[["state", "district"]].drop_duplicates().itertuples()})
    missing_geom = [k for k in dist_keys if k not in geoms]
    if missing_geom:
        raise RuntimeError(f"Missing GeoJSON polygons for: {missing_geom}")
    print(f"Matched polygons for all {len(dist_keys)} districts.")

    print("\n=== Step 3: Download & parse SoilGrids v2.0 regional GeoTIFFs ===")
    rasters = fetch_soilgrids_rasters()
    soil_df = extract_district_soil(geoms, rasters)
    print(f"Extracted SoilGrids root-zone (0-30 cm) stats for {len(soil_df)} districts.")
    print("Soil missing values:\n", soil_df.isna().sum().to_dict())

    print("\n=== Step 4: Download & cache NASA POWER daily weather (1997-2025) ===")
    nasa_paths: dict[tuple[str, str], Path] = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        futs = {
            pool.submit(fetch_nasa_power_district, k, geoms[k]["lat"], geoms[k]["lon"]): k
            for k in dist_keys
        }
        done = 0
        for fut in concurrent.futures.as_completed(futs):
            k, p = fut.result()
            nasa_paths[k] = p
            done += 1
            if done % 20 == 0 or done == len(dist_keys):
                print(f"  NASA POWER: {done}/{len(dist_keys)} districts cached")

    print("\n=== Step 5: Compute crop-year seasonal weather features ===")
    daily_by_dist = {k: parse_nasa_daily(p) for k, p in nasa_paths.items()}
    years = sorted(yield_df["year"].unique().tolist())
    weather_all_df = compute_seasonal_weather(daily_by_dist, years)
    print(f"Seasonal weather table (all district x crop x season x year): {len(weather_all_df):,} rows")

    print("\n=== Step 6: Merge yield + weather + soil and save outputs ===")
    merged = yield_df.merge(
        weather_all_df,
        on=["state", "district", "crop", "season", "year"],
        how="left",
    ).merge(
        soil_df,
        on=["state", "district"],
        how="left",
    )

    out_main = PROC_DIR / "crop_yield_dataset.csv"
    out_soil = PROC_DIR / "district_metadata.csv"
    out_map = PROC_DIR / "district_mapping.csv"
    out_wx = PROC_DIR / "seasonal_weather_all_years.csv"
    out_stats = PROC_DIR / "dataset_summary.json"

    merged.to_csv(out_main, index=False)
    soil_df.to_csv(out_soil, index=False)
    mapping_df.to_csv(out_map, index=False)
    weather_all_df.to_csv(out_wx, index=False)

    summary = {
        "build_date": dt.date.today().isoformat(),
        "cleaning_stats": clean_stats,
        "rows": int(len(merged)),
        "columns": list(merged.columns),
        "n_columns": int(len(merged.columns)),
        "n_states": int(merged["state"].nunique()),
        "states": sorted(merged["state"].unique().tolist()),
        "n_districts": int(merged[["state", "district"]].drop_duplicates().shape[0]),
        "year_min": int(merged["year"].min()),
        "year_max": int(merged["year"].max()),
        "crop_year_min": str(merged["crop_year"].min()),
        "crop_year_max": str(merged["crop_year"].max()),
        "rows_by_crop": merged["crop"].value_counts().to_dict(),
        "rows_by_season": merged["season"].value_counts().to_dict(),
        "rows_by_state": merged["state"].value_counts().to_dict(),
        "missing_values": {k: int(v) for k, v in merged.isna().sum().items() if v > 0},
        "yield_summary_t_ha": {
            crop: {
                "count": int(len(g)),
                "min": round(float(g["yield_t_ha"].min()), 4),
                "median": round(float(g["yield_t_ha"].median()), 4),
                "mean": round(float(g["yield_t_ha"].mean()), 4),
                "max": round(float(g["yield_t_ha"].max()), 4),
            }
            for crop, g in merged.groupby("crop")
        },
        "cotton_conversion": "170 kg lint bale -> metric tonnes (x 0.170)",
        "cotton_lint_median_t_ha": round(float(merged[merged["crop"] == "Cotton"]["yield_t_ha"].median()), 4),
        "soil_textures": soil_df["soil_texture"].value_counts().to_dict(),
        "weather_missing_rows": int((merged["weather_missing_days"] > 0).sum()),
    }
    out_stats.write_text(json.dumps(summary, indent=2), encoding="utf-8")

    print("\n=== DONE ===")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise
