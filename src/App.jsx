import { useCallback, useEffect, useMemo, useState } from 'react';
import Header from './components/Header';
import Navigation, { TABS } from './components/Navigation';
import AuthModal from './components/AuthModal';
import ForecastForm from './components/ForecastForm';
import KPICards from './components/KPICards';
import IrrigationPlan from './components/IrrigationPlan';
import SHAPChart from './components/SHAPChart';
import ScenarioComparison from './components/ScenarioComparison';
import History from './components/History';
import Methodology from './components/Methodology';
import LoadingState from './components/LoadingState';
import ErrorState from './components/ErrorState';
import { fetchHealth, fetchMetrics, fetchReference, postPredict, postScenarios } from './lib/api';
import { isSupabaseConfigured, savePredictionRecord, signOutUser, supabase } from './lib/supabase';

const VALID_TAB_IDS = new Set(TABS.map((t) => t.id));

function readInitialTab() {
  try {
    const param = new URLSearchParams(window.location.search).get('tab');
    return param && VALID_TAB_IDS.has(param) ? param : 'forecast';
  } catch {
    return 'forecast';
  }
}

export default function App() {
  // Theme (initialized before paint in index.html; synced with localStorage)
  const [theme, setTheme] = useState(() => document.documentElement.dataset.mode || 'light');
  const [activeTab, setActiveTab] = useState(readInitialTab);
  const [authModalOpen, setAuthModalOpen] = useState(false);
  const [user, setUser] = useState(null);

  // API reference & health
  const [apiHealth, setApiHealth] = useState(null);
  const [reference, setReference] = useState(null);
  const [refLoading, setRefLoading] = useState(true);
  const [refError, setRefError] = useState('');

  // Form state
  const [form, setForm] = useState({
    state: 'Telangana',
    district: 'Warangal',
    crop: 'Rice',
    season: 'Kharif',
    growth_stage: 'full_season',
    area_ha: '2.0',
    irrigation_method: 'surface',
    soil_moisture_pct_awc: '50',
  });
  const [overrides, setOverrides] = useState({});
  const [defaults, setDefaults] = useState({ weather: {}, soil: {} });

  // Forecast state
  const [result, setResult] = useState(null);
  const [predicting, setPredicting] = useState(false);
  const [predictError, setPredictError] = useState('');
  const [validationError, setValidationError] = useState('');

  // Save state
  const [saving, setSaving] = useState(false);
  const [saveStatus, setSaveStatus] = useState(null);
  const [historyRefresh, setHistoryRefresh] = useState(0);

  // Scenarios state
  const [scenarioData, setScenarioData] = useState(null);
  const [scenariosLoading, setScenariosLoading] = useState(false);
  const [scenariosError, setScenariosError] = useState('');

  // Metrics state
  const [metrics, setMetrics] = useState(null);
  const [metricsLoading, setMetricsLoading] = useState(false);
  const [metricsError, setMetricsError] = useState('');

  // Sync URL query param on tab switch
  const handleChangeTab = useCallback((tabId) => {
    setActiveTab(tabId);
    try {
      const url = new URL(window.location.href);
      url.searchParams.set('tab', tabId);
      window.history.replaceState({}, '', url.toString());
    } catch {
      // ignore
    }
  }, []);

  // Theme toggle
  const toggleTheme = useCallback(() => {
    setTheme((prev) => {
      const next = prev === 'dark' ? 'light' : 'dark';
      document.documentElement.dataset.mode = next;
      document.documentElement.style.colorScheme = next;
      try {
        localStorage.setItem('dss-theme', next);
      } catch {
        // ignore
      }
      const meta = document.querySelector('meta[name="theme-color"]');
      if (meta) meta.setAttribute('content', next === 'dark' ? '#12100e' : '#f5f1e7');
      return next;
    });
  }, []);

  // Supabase auth listener
  useEffect(() => {
    if (!supabase) return undefined;
    supabase.auth.getSession().then(({ data }) => {
      setUser(data?.session?.user || null);
    });
    const { data: listener } = supabase.auth.onAuthStateChange((_event, session) => {
      setUser(session?.user || null);
    });
    return () => listener?.subscription?.unsubscribe();
  }, []);

  // Load initial health & reference metadata
  const loadReferenceData = useCallback(async () => {
    setRefLoading(true);
    setRefError('');
    try {
      const [h, ref] = await Promise.all([fetchHealth(), fetchReference()]);
      setApiHealth(h);
      setReference(ref);
      // Set initial defaults from a real default prediction call on first load
      const initPred = await postPredict({
        state: 'Telangana',
        district: 'Warangal',
        crop: 'Rice',
        season: 'Kharif',
        area_ha: 2.0,
        irrigation_method: 'surface',
        growth_stage: 'full_season',
        soil_moisture_pct_awc: 50,
      });
      setResult(initPred);
      setDefaults({
        weather: initPred.inputs_used.weather,
        soil: initPred.inputs_used.soil,
      });
    } catch (err) {
      setRefError(err.message || 'Could not reach the backend API. Confirm FastAPI is running on /api.');
    } finally {
      setRefLoading(false);
    }
  }, []);

  useEffect(() => {
    loadReferenceData();
  }, [loadReferenceData]);

  // Lazy-load /api/metrics when visiting Methodology tab
  const loadMetrics = useCallback(async () => {
    setMetricsLoading(true);
    setMetricsError('');
    try {
      const data = await fetchMetrics();
      setMetrics(data);
    } catch (err) {
      setMetricsError(err.message || 'Failed to load model metrics.');
    } finally {
      setMetricsLoading(false);
    }
  }, []);

  useEffect(() => {
    if (activeTab === 'methodology' && !metrics && !metricsLoading) {
      loadMetrics();
    }
  }, [activeTab, metrics, metricsLoading, loadMetrics]);

  // Update base location/crop/season and auto-fill soil defaults
  const handleChangeBase = useCallback(
    (key, value) => {
      setValidationError('');
      setSaveStatus(null);
      setForm((prev) => {
        const next = { ...prev, [key]: value };
        if (key === 'state' && reference) {
          const dists = Object.values(reference.districts)
            .filter((d) => d.state === value)
            .map((d) => d.district)
            .sort();
          if (dists.length && !dists.includes(next.district)) {
            next.district = dists[0];
          }
        }
        return next;
      });
      if (key === 'state' || key === 'district' || key === 'crop' || key === 'season') {
        setOverrides({});
        setScenarioData(null);
      }
    },
    [reference]
  );

  // Sync district soil defaults immediately when location changes
  const activeDistrictInfo = useMemo(() => {
    if (!reference) return null;
    return reference.districts[`${form.state}|${form.district}`] || null;
  }, [reference, form.state, form.district]);

  useEffect(() => {
    if (!activeDistrictInfo) return;
    setDefaults((prev) => ({
      ...prev,
      soil: {
        soil_texture: activeDistrictInfo.soil_texture,
        soil_ph: activeDistrictInfo.soil_ph,
        soil_nitrogen_g_kg: activeDistrictInfo.soil_nitrogen_g_kg,
        soil_awc_mm_m: activeDistrictInfo.soil_awc_mm_m,
      },
    }));
  }, [activeDistrictInfo]);

  const handleChangeOverride = useCallback((key, val) => {
    setValidationError('');
    setSaveStatus(null);
    setOverrides((prev) => {
      if (val === '') {
        const copy = { ...prev };
        delete copy[key];
        return copy;
      }
      return { ...prev, [key]: val };
    });
  }, []);

  const buildPredictPayload = useCallback(() => {
    const area = Number(form.area_ha);
    const moist = Number(form.soil_moisture_pct_awc);
    if (!Number.isFinite(area) || area <= 0 || area > 50000) {
      throw new Error('Farm area must be between 0.05 and 50,000 hectares.');
    }
    if (!Number.isFinite(moist) || moist < 0 || moist > 100) {
      throw new Error('Initial soil moisture must be between 0% and 100% of AWC.');
    }

    const payload = {
      state: form.state,
      district: form.district,
      crop: form.crop,
      season: form.season,
      scenario: Object.keys(overrides).length > 0 ? 'custom' : 'sowing_default',
      growth_stage: form.growth_stage,
      area_ha: area,
      irrigation_method: form.irrigation_method,
      soil_moisture_pct_awc: moist,
    };

    for (const [k, v] of Object.entries(overrides)) {
      if (v === '' || v === undefined || v === null) continue;
      payload[k] = k === 'soil_texture' ? v : Number(v);
    }

    if (
      payload.temp_max_mean_c !== undefined &&
      payload.temp_min_mean_c !== undefined &&
      payload.temp_max_mean_c < payload.temp_min_mean_c
    ) {
      throw new Error('Mean max temperature must be greater than or equal to mean min temperature.');
    }
    return payload;
  }, [form, overrides]);

  const handleSubmitForecast = async (e) => {
    e?.preventDefault();
    setValidationError('');
    setPredictError('');
    setSaveStatus(null);
    let payload;
    try {
      payload = buildPredictPayload();
    } catch (err) {
      setValidationError(err.message);
      return;
    }

    setPredicting(true);
    try {
      const data = await postPredict(payload);
      setResult(data);
      setDefaults({
        weather: data.inputs_used.weather,
        soil: data.inputs_used.soil,
      });
    } catch (err) {
      setPredictError(err.message || 'Forecast request failed.');
    } finally {
      setPredicting(false);
    }
  };

  const handleSaveForecast = async () => {
    if (!result) return;
    if (!isSupabaseConfigured || !user) {
      setAuthModalOpen(true);
      return;
    }
    setSaving(true);
    setSaveStatus(null);
    try {
      const { error } = await savePredictionRecord(user.id, result);
      if (error) throw error;
      setSaveStatus({ type: 'success', text: 'Saved to your History.' });
      setHistoryRefresh((n) => n + 1);
    } catch (err) {
      setSaveStatus({ type: 'error', text: err.message || 'Could not save forecast.' });
    } finally {
      setSaving(false);
    }
  };

  const handleRunScenarios = async (customOpts = {}) => {
    setScenariosLoading(true);
    setScenariosError('');
    try {
      const soilOverrides = {};
      for (const k of ['soil_texture', 'soil_ph', 'soil_nitrogen_g_kg', 'soil_awc_mm_m']) {
        if (overrides[k] !== undefined && overrides[k] !== '') {
          soilOverrides[k] = k === 'soil_texture' ? overrides[k] : Number(overrides[k]);
        }
      }
      const data = await postScenarios({
        state: form.state,
        district: form.district,
        crop: form.crop,
        season: form.season,
        ...soilOverrides,
        growth_stage: form.growth_stage,
        area_ha: Number(form.area_ha) || 1.0,
        irrigation_method: form.irrigation_method,
        soil_moisture_pct_awc: Number(form.soil_moisture_pct_awc) || 50,
        ...customOpts,
      });
      setScenarioData(data);
    } catch (err) {
      setScenariosError(err.message || 'Scenario comparison failed.');
    } finally {
      setScenariosLoading(false);
    }
  };

  const handleSignOut = async () => {
    await signOutUser();
    setUser(null);
  };

  return (
    <div className="min-h-screen flex flex-col" style={{ backgroundColor: 'var(--color-paper)', color: 'var(--color-ink)' }}>
      <Header
        theme={theme}
        onToggleTheme={toggleTheme}
        user={user}
        isSupabaseConfigured={isSupabaseConfigured}
        onOpenAuth={() => setAuthModalOpen(true)}
        onSignOut={handleSignOut}
        apiHealth={apiHealth}
      />

      <Navigation activeTab={activeTab} onChangeTab={handleChangeTab} />

      <main
        id="main-content"
        className="flex-1 w-full max-w-[1360px] mx-auto px-4 sm:px-6 lg:px-8 py-6 space-y-5"
      >
        {!isSupabaseConfigured && activeTab === 'forecast' && (
          <div
            className="px-4 py-2.5 rounded-[6px] text-xs flex flex-wrap items-center justify-between gap-2"
            style={{
              backgroundColor: 'var(--color-paper-2)',
              border: '1px solid var(--color-rule)',
              color: 'var(--color-muted)',
            }}
          >
            <span>
              Running in guest mode (Supabase env vars not configured). Forecasting, SHAP explainability, and scenarios are fully active.
            </span>
          </div>
        )}

        {refLoading ? (
          <LoadingState message="Connecting to forecast API and loading district defaults…" rows={6} />
        ) : refError ? (
          <ErrorState title="Backend API unreachable" message={refError} onRetry={loadReferenceData} retryLabel="Retry connection" />
        ) : (
          <div
            id={`panel-${activeTab}`}
            role="tabpanel"
            aria-labelledby={`tab-${activeTab}`}
            tabIndex={0}
            className="space-y-5 focus:outline-none"
          >
            {activeTab === 'forecast' && reference && (
              <>
                <ForecastForm
                  reference={reference}
                  form={form}
                  overrides={overrides}
                  defaults={defaults}
                  onChangeBase={handleChangeBase}
                  onChangeOverride={handleChangeOverride}
                  onResetOverrides={() => { setOverrides({}); setSaveStatus(null); }}
                  onSubmit={handleSubmitForecast}
                  onSave={handleSaveForecast}
                  submitting={predicting}
                  saving={saving}
                  canSave={Boolean(result)}
                  saveStatus={saveStatus}
                  validationError={validationError}
                />

                {predictError && (
                  <ErrorState title="Forecast failed" message={predictError} onRetry={handleSubmitForecast} />
                )}

                {predicting && (
                  <LoadingState message="Generating sowing-time yield forecast and FAO-56 water balance…" rows={5} />
                )}

                {!predicting && result && (
                  <>
                    <KPICards result={result} />
                    <IrrigationPlan irrigation={result.irrigation} />
                  </>
                )}
              </>
            )}

            {activeTab === 'explainability' && (
              <SHAPChart result={result} onGoForecast={() => handleChangeTab('forecast')} />
            )}

            {activeTab === 'scenarios' && (
              <ScenarioComparison
                form={form}
                scenarioData={scenarioData}
                loading={scenariosLoading}
                error={scenariosError}
                onRunScenarios={handleRunScenarios}
              />
            )}

            {activeTab === 'history' && (
              <History
                user={user}
                isSupabaseConfigured={isSupabaseConfigured}
                onOpenAuth={() => setAuthModalOpen(true)}
                refreshSignal={historyRefresh}
              />
            )}

            {activeTab === 'methodology' && (
              <Methodology
                metrics={metrics}
                loading={metricsLoading}
                error={metricsError}
                onRetry={loadMetrics}
              />
            )}
          </div>
        )}
      </main>

      <footer
        className="mt-8 py-4 text-xs"
        style={{
          borderTop: '1px solid var(--color-rule)',
          backgroundColor: 'var(--color-paper-2)',
          color: 'var(--color-muted)',
        }}
      >
        <div className="max-w-[1360px] mx-auto px-4 sm:px-6 lg:px-8 flex flex-wrap items-center justify-between gap-2">
          <span>Crop Yield and Irrigation Decision-Support System</span>
          <span className="mono-num">
            Data: DES APY (1998–2025), NASA POWER, SoilGrids v2.0 | Model: {apiHealth?.model_version || 'xgb-sowing-v1.0.0'}
          </span>
        </div>
      </footer>

      <AuthModal
        open={authModalOpen}
        onClose={() => setAuthModalOpen(false)}
        isSupabaseConfigured={isSupabaseConfigured}
        onSuccess={(u) => {
          setUser(u);
          setHistoryRefresh((n) => n + 1);
        }}
      />
    </div>
  );
}
