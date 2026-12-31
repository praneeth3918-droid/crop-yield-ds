# Crop Yield and Irrigation Decision-Support System

An explainable, leak-free sowing-time crop yield forecasting and FAO-56 irrigation decision-support web app covering **82 harmonized districts** across **Telangana, Andhra Pradesh, Maharashtra, and Karnataka** for **Rice, Maize, and Cotton** (`1998–2025`, `11,082` rows, `0` missing values).

## Key Features
- **Leak-free ML forecasting**: Chronological XGBoost model (`model.json`) using strictly prior-year yield lags and sowing-time weather estimates, with per-crop 90% split-conformal prediction intervals.
- **Exact TreeSHAP explainability**: Native XGBoost `pred_contribs=True` contributions (zero `shap` library required at inference), diverging horizontal bar chart, plain-English summary, and non-causation note.
- **FAO-56 water balance**: Penman-Monteith ET₀ (with Hargreaves-Samani fallback), USDA SCS effective rainfall, paddy rice percolation/ponding/AWD handling, and irrigation schedules **strictly independent of predicted yield**.
- **Seasonal rainfall scenarios**: Dry (20th pct), Normal (50th pct), and Wet (80th pct) matched to real historical years, plus optional Custom weather overrides.
- **5-tab dashboard with Light & Dark parity**: Forecast & Irrigation, Explainability, Scenarios, History, and Methodology (`?tab=` URL-synced, `localStorage` theme preference with zero-flash pre-paint script).
- **Supabase Auth & private History**: Email/password sign-in/sign-up with Row-Level Security (`sql/schema.sql`), plus automatic guest mode when Supabase env vars are not set.

## Repository Structure
- `api/index.py` — Lightweight FastAPI serverless backend (`/api/health`, `/api/metrics`, `/api/reference`, `/api/predict`, `/api/scenarios`).
- `backend/` — `build_dataset.py`, `train.py`, `irrigation.py`, `crop_params.json`, `model.json`, `model.joblib`, `model_metrics.json`, `reference_data.json`, `requirements-train.txt`.
- `data/processed/` — Cleaned `crop_yield_dataset.csv` (`11,082 × 39`), `district_metadata.csv`, `district_mapping.csv`, `seasonal_weather_all_years.csv`, `dataset_summary.json`.
- `sql/schema.sql` — Supabase `predictions` table and RLS policies.
- `src/` — React + Vite + Tailwind + Recharts frontend (`13` components, `lib/supabase.js`, `lib/api.js`, `lib/format.js`).
- `tests/test_phase3.py` — Dataset, leakage, FAO-56 worked examples, and FastAPI endpoint tests.
- Docs: [DATA.md](DATA.md) (sources, licences, unit conversions, harmonization) and [DESIGN_DECISIONS.md](DESIGN_DECISIONS.md) (UI tokens and sources).

## Local Setup

### Prerequisites
- Python **3.12** (`py -3.12`)
- Node.js **18+** and `npm`

### 1. Python virtual environment & API dependencies
```powershell
py -3.12 -m venv .venv
.venv\Scripts\python.exe -m pip install -r backend\requirements-train.txt
```

### 2. Frontend dependencies
```powershell
npm install
```

### 3. Run both dev servers
In terminal 1 (FastAPI backend on `http://127.0.0.1:8000`):
```powershell
.venv\Scripts\python.exe -m uvicorn api.index:app --host 127.0.0.1 --port 8000 --reload
```

In terminal 2 (Vite frontend on `http://127.0.0.1:5173`, proxies `/api` to port `8000`):
```powershell
npm run dev
```

*(Optional)* Copy `.env.example` to `.env` and fill in your Supabase URL and anon key to enable login and History locally. Without `.env`, the app runs in guest mode.

## Rebuilding Data & Retraining (Optional)
Pre-built processed data and model artifacts are already included in `data/processed/` and `backend/`. To rebuild from scratch:
```powershell
.venv\Scripts\python.exe backend\build_dataset.py
.venv\Scripts\python.exe backend\train.py
```

If your network intercepts HTTPS (e.g., campus proxy), fetch the NASA POWER and SoilGrids raw files in Google Colab using `colab_download.py`, extract them into `data/raw/`, and then run `build_dataset.py` offline.

## Tests & Production Build
```powershell
.venv\Scripts\python.exe -m pytest tests\test_phase3.py -v
npm run build
```

## API Endpoints
- `GET /api/health` — Model status, version, district count, latest data year (`503` if artifacts missing).
- `GET /api/metrics` — Chronological evaluation metrics, conformal quantiles/coverage, SHAP additivity verification.
- `GET /api/reference` — Lightweight district defaults, valid crop-season combos, irrigation methods/stages.
- `POST /api/predict` — Sowing-time yield forecast, 90% conformal interval, risk tier, TreeSHAP contributions, FAO-56 irrigation plan, and `assumed` / `user-provided` field provenance.
- `POST /api/scenarios` — Evaluates `dry`, `normal`, `wet`, and optional `custom` weather through the same model and FAO-56 engine.

## Supabase Setup
1. Create a new Supabase project.
2. Open **SQL Editor** and run the full contents of [sql/schema.sql](sql/schema.sql). This creates `public.predictions` and enables RLS so authenticated users can only `SELECT`, `INSERT`, and `DELETE` their own rows.
3. Under **Authentication → Providers**, keep **Email** enabled.
4. Copy **Project URL** and **anon public key** (never the `service_role` key) into:
   - Local `.env`: `VITE_SUPABASE_URL` and `VITE_SUPABASE_ANON_KEY`
   - Vercel Project Settings → **Environment Variables**

## Vercel Deployment
1. Push this repository to GitHub (confirm `.env`, `.venv/`, `node_modules/`, `dist/`, and `data/raw/` remain ignored by `.gitignore`).
2. Import the repo in **Vercel**:
   - Framework Preset: **Vite**
   - Build Command: `npm run build`
   - Output Directory: `dist`
   - Python version: pinned automatically via `.python-version` (`3.12`)
3. Add environment variables in Vercel:
   - `VITE_SUPABASE_URL`
   - `VITE_SUPABASE_ANON_KEY`
   - *(Leave `VITE_API_BASE_URL` unset so frontend calls same-origin `/api/*`.)*
4. Deploy. `vercel.json` routes `/api/(.*)` to `api/index.py`, sends all other routes to `index.html`, includes only the 5 compact runtime files from `backend/` (`~2.7 MB`), and excludes raw data, tests, `model.joblib`, and frontend sources.
5. **Runtime dependencies**: Root `requirements.txt` contains only `fastapi`, `pydantic`, `numpy`, and `xgboost-cpu` (training/dev packages stay in `backend/requirements-train.txt`).

## Limitations
- **Cotton yield variance**: Test R² is `0.1556` (still beats historical baseline `0.0375`) because rainfed cotton is heavily affected by unforecasted pests and intra-seasonal dry spells.
- **Conformal coverage drift**: Nominal 90% split-conformal intervals achieved `87.46%` coverage on unseen `2023–2025` rows (Cotton `89.82%`, Maize `87.98%`, Rice `85.29%`).
- **Static soil layer & district granularity**: SoilGrids v2.0 represents polygon-averaged `0–30 cm` properties resampled to `0.05°`; forecasts do not capture field-level hybrids, fertilizer rates, or pest outbreaks.
- **Advisory only**: Always cross-check irrigation plans with local agricultural extension officers, KVKs, and state irrigation advisories.
