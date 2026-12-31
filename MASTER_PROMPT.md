# MASTER BUILD PROMPT: Crop Yield and Irrigation Decision-Support System

Act as a senior full-stack, ML and agricultural data engineer. Build a
working, Vercel-deployable web app in this workspace. Don't just plan or
give snippets: implement, run, test and fix.

## 1. Project identity (do not change)
Title: Crop Yield and Irrigation Decision-Support System

Abstract: Farmers and planners struggle to align seasonal irrigation
schedules with erratic rainfall and soil conditions. This project builds
a leak-free machine learning forecasting model integrating weather and
soil features with SHAP explanations to recommend optimal irrigation plans.

Goal: Develop an explainable crop yield and irrigation decision-support
tool delivering calibrated forecasts across seasonal weather scenarios.

## 2. Workflow (stop at each checkpoint and wait for my approval)
Phase 1: Inspect the workspace, AGENTS.md, .references/ and skills.
         Don't overwrite existing work.
Phase 2: Build the dataset. Show row counts, year range, columns, units,
         missing values. CHECKPOINT.
Phase 3: Model, irrigation logic, API, tests. Show metrics and results.
         CHECKPOINT.
Phase 4: Frontend, Supabase, integration.
Phase 5: Testing, deployment, documentation.

## 3. Design rules
- Before frontend code, read .references/ and design skills fully.
- Write DESIGN_DECISIONS.md: fonts, colors, light/dark tokens, surfaces,
  borders, shadows, spacing, components, navigation, forms,
  accessibility, responsive rules, with the source of each.
- Use only those rules. No external templates. Don't edit .references/.
- If references are missing, ask once. If I have none, use a minimal
  neutral theme and record that.

## 4. Stack
- Frontend: React, Vite, Tailwind CSS, JSX, Recharts.
- Backend: Python, FastAPI, Pydantic, NumPy.
- Training: Pandas, scikit-learn, XGBoost, SHAP, Joblib.
- Database/Auth: Supabase PostgreSQL, email/password, supabase-js.
- Deploy: Vercel (static frontend + Python serverless). No Streamlit,
  no Node backend.

## 5. Structure
api/index.py
backend/ build_dataset.py, train.py, irrigation.py, crop_params.json,
  model.joblib, model.json, model_metrics.json, requirements-train.txt
data/ raw/, processed/
sql/schema.sql
src/components/ Header, Navigation, AuthModal, ForecastForm, KPICards,
  IrrigationPlan, SHAPChart, ScenarioComparison, History, Methodology,
  LoadingState, EmptyState, ErrorState
src/lib/supabase.js, App.jsx, main.jsx, index.css
.env.example, .gitignore, index.html, package.json, requirements.txt,
vercel.json, vite.config.js, README.md, DATA.md, DESIGN_DECISIONS.md

## 6. Dataset (none supplied: build from real public sources)
- Scope: districts of Telangana and neighbouring states; rice, maize,
  cotton.
- Yield: district, crop, season, year-wise area and production from
  data.gov.in / DES. ICRISAT District Level Data as fallback.
- Weather: NASA POWER daily data at district centroids.
- Soil: SoilGrids (pH, total nitrogen, texture, water content).
- Handle district splits and renames; document the mapping.
- Record source, licence, units and download date in DATA.md.
- If a download fails, stop and tell me what to fetch manually.
  Never use synthetic data or unverified Kaggle files.

## 7. Model
- Forecast is made at sowing.
- Target: yield (t/ha; convert cotton bales to a documented unit).
- Features: district, crop, season, seasonal weather, soil properties,
  and district yield averages from PREVIOUS years only.
- Never use same-season production or anything derived from the target.
- Split chronologically: train / validation / calibration / test. Fit
  preprocessing on train only.
- Train on observed season weather. For calibration and test, feed
  weather as it would be estimated at sowing (from prior years), so
  intervals include weather uncertainty. Also report observed-weather
  accuracy, labelled as an upper bound.
- Compare XGBoost with a district historical-average baseline. Report
  honestly if it doesn't beat it.
- Conformal intervals from the calibration set. Report MAE, RMSE, R²,
  interval width and test coverage.
- Save model.joblib, plus model.json for lightweight serving.

## 8. Scenarios
Dry / Normal / Wet = 20th / 50th / 80th percentile of past seasonal
rainfall for that district and season, with matching weather from similar
years. Custom lets the user edit values. All use the same model and
irrigation logic.

## 9. Irrigation
- FAO-56 water balance: ET0 (Penman-Monteith, Hargreaves if data is
  missing) x Kc by growth stage, minus effective rainfall, using soil
  moisture, water-holding capacity and irrigation efficiency.
- Output: seasonal requirement (mm and m³/ha), total volume for the
  area, frequency, amount per event, reason, assumptions.
- Keep parameters in crop_params.json with citations. Handle paddy
  percolation and ponding separately for rice.
- Never derive water quantities from predicted yield.
- Show a disclaimer to check local agricultural guidance.

## 10. API
GET /api/health, GET /api/metrics, POST /api/predict,
POST /api/scenarios.
Validate with Pydantic, use proper status codes, load the model once, and
never return fallback or fake predictions.

## 11. UI
Persistent header: logo, title, theme toggle, auth status, user email,
sign out. Five tabs, only the active one rendered:
1. Forecast & Irrigation: district, crop, season; weather (temperature
   avg/max/min, rainfall, humidity, solar, wind); soil (type, pH,
   nitrogen, moisture, water capacity); growth stage, area, irrigation
   method. Auto-fill district defaults and mark values as "assumed" or
   "user-provided". Mark irrigation-only inputs. Show yield, interval,
   effective rainfall (mm), irrigation need, water per hectare, risk
   (with documented rules), and Save to Supabase.
2. Explainability: real SHAP values in a diverging bar chart, plus a
   plain-English summary generated from them. State that SHAP is not
   causation.
3. Scenarios: chart and table of yield, bounds, irrigation, rainfall,
   risk, with a short comparison.
4. History: user's own records with date, crop, scenario, yield,
   irrigation, status, details, refresh, pagination.
5. Methodology: data, preprocessing, leakage controls, XGBoost, SHAP,
   metrics from /api/metrics, pipeline diagram.

Dark and light themes using CSS variables; follow OS on first visit, save
choice in localStorage, no flash. Responsive, keyboard accessible, with
validation, loading, empty, error and success states. No dead buttons.

## 12. Supabase
- predictions table: id uuid, user_id (auth.users), crop_type, scenario,
  input_parameters jsonb, predicted_yield, prediction_lower,
  prediction_upper, irrigation_requirement, status, model_version,
  created_at.
- Enable RLS: users can insert, select and delete only their own rows.
- Frontend uses VITE_SUPABASE_URL and VITE_SUPABASE_ANON_KEY. Never
  expose the service-role key. Never commit .env.
- Without Supabase config, run in guest mode with a clear message.

## 13. Deployment
- vercel.json: /api routes to FastAPI, SPA fallback excludes /api.
- Keep requirements.txt lean: use xgboost-cpu, model.json and native
  pred_contribs for SHAP values. Training packages stay separate.
- Check bundle size and Python version. Include model.json in the
  function bundle.

## 14. Testing and docs
Test leakage (no future data), irrigation calculations against a worked
FAO-56 example, all endpoints, invalid input, missing model, theme,
tabs, mobile layout, auth, RLS with two users, and production build.
Never claim a test passed unless you ran it.
README: setup, exact commands, dataset, training, API, Supabase,
deployment, limitations.

## 15. Final report
Files created, features done, test results, metrics, env variables I
must add, deployment steps, remaining limitations.