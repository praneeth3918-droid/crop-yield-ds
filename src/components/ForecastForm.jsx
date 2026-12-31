import { RotateCcw, Save, Send } from 'lucide-react';
import { STAGE_LABELS, roundToStep } from '../lib/format';

function ProvenanceTag({ isEdited }) {
  return (
    <span
      className="inline-flex items-center px-1.5 py-0.5 rounded-[4px] text-[11px] font-medium"
      style={{
        backgroundColor: isEdited ? 'var(--color-green-soft)' : 'var(--color-paper-3)',
        color: isEdited ? 'var(--color-green)' : 'var(--color-muted)',
        border: `1px solid ${isEdited ? 'var(--color-green)' : 'var(--color-rule)'}`,
      }}
    >
      {isEdited ? 'User-provided' : 'Assumed'}
    </span>
  );
}

const WEATHER_FIELDS = [
  { key: 'temp_mean_c', label: 'Mean temp (°C)', min: -5, max: 50, step: 0.1 },
  { key: 'temp_max_mean_c', label: 'Mean max temp (°C)', min: -5, max: 55, step: 0.1 },
  { key: 'temp_min_mean_c', label: 'Mean min temp (°C)', min: -10, max: 45, step: 0.1 },
  { key: 'rainfall_mm', label: 'Seasonal rain (mm)', min: 0, max: 8000, step: 1 },
  { key: 'humidity_mean_pct', label: 'Humidity (%)', min: 0, max: 100, step: 0.5 },
  { key: 'solar_mean_mj_m2_day', label: 'Solar (MJ/m²/d)', min: 0, max: 40, step: 0.1 },
  { key: 'wind_mean_ms', label: 'Wind speed (m/s)', min: 0, max: 30, step: 0.1 },
  { key: 'pre_sowing_rain_30d_mm', label: 'Pre-sowing 30d rain (mm)', min: 0, max: 2000, step: 1 },
];

const SOIL_NUM_FIELDS = [
  { key: 'soil_ph', label: 'Soil pH', min: 3, max: 10.5, step: 0.05 },
  { key: 'soil_nitrogen_g_kg', label: 'Total N (g/kg)', min: 0, max: 20, step: 0.05 },
  { key: 'soil_awc_mm_m', label: 'Water capacity (mm/m)', min: 10, max: 400, step: 1 },
];

const TEXTURE_OPTIONS = [
  'Clay',
  'Clay Loam',
  'Sandy Clay Loam',
  'Loam',
  'Silty Clay Loam',
  'Sandy Loam',
  'Silt Loam',
];

export default function ForecastForm({
  reference,
  form,
  overrides,
  defaults,
  onChangeBase,
  onChangeOverride,
  onResetOverrides,
  onSubmit,
  onSave,
  submitting,
  saving,
  canSave,
  saveStatus,
  validationError,
}) {
  const states = [...new Set(Object.values(reference.districts).map((d) => d.state))].sort();
  const districtsInState = Object.values(reference.districts)
    .filter((d) => d.state === form.state)
    .map((d) => d.district)
    .sort();

  const comboMap = reference.available_combos[`${form.state}|${form.district}`] || {};
  const availableCrops = ['Rice', 'Maize', 'Cotton'].filter((c) => Object.keys(comboMap).includes(c));
  const cropsList = availableCrops.length ? availableCrops : ['Rice', 'Maize', 'Cotton'];
  const seasonsList = ['Kharif', 'Rabi', 'Summer'];
  const methods = reference.irrigation_methods || {};

  const overrideCount = Object.keys(overrides).length;

  return (
    <form onSubmit={onSubmit} className="surface-card overflow-hidden" noValidate>
      <div
        className="px-5 py-3.5 flex flex-wrap items-center justify-between gap-2"
        style={{
          backgroundColor: 'var(--color-paper-3)',
          borderBottom: '1px solid var(--color-rule)',
        }}
      >
        <div>
          <h2 className="text-[16px] font-semibold">Forecast inputs</h2>
          <p className="text-xs mt-0.5" style={{ color: 'var(--color-muted)' }}>
            District climate and SoilGrids defaults auto-fill automatically. Edit any field to test custom conditions.
          </p>
        </div>
        {overrideCount > 0 && (
          <button type="button" className="btn min-h-[34px] text-xs" onClick={onResetOverrides}>
            <RotateCcw size={13} strokeWidth={1.75} aria-hidden="true" />
            Reset {overrideCount} edit{overrideCount === 1 ? '' : 's'}
          </button>
        )}
      </div>

      <div className="p-5 space-y-6">
        {/* Location, Crop & Season */}
        <fieldset className="space-y-3">
          <legend className="text-sm font-semibold mb-2">Location, crop, and season</legend>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3.5">
            <div className="space-y-1">
              <label htmlFor="fld-state" className="block text-[13px] font-medium" style={{ color: 'var(--color-ink-2)' }}>
                State
              </label>
              <select
                id="fld-state"
                name="state"
                className="w-full h-10 px-3 text-sm"
                value={form.state}
                onChange={(e) => onChangeBase('state', e.target.value)}
              >
                {states.map((s) => (
                  <option key={s} value={s}>{s}</option>
                ))}
              </select>
            </div>

            <div className="space-y-1">
              <label htmlFor="fld-district" className="block text-[13px] font-medium" style={{ color: 'var(--color-ink-2)' }}>
                District
              </label>
              <select
                id="fld-district"
                name="district"
                className="w-full h-10 px-3 text-sm"
                value={form.district}
                onChange={(e) => onChangeBase('district', e.target.value)}
              >
                {districtsInState.map((d) => (
                  <option key={d} value={d}>{d}</option>
                ))}
              </select>
            </div>

            <div className="space-y-1">
              <label htmlFor="fld-crop" className="block text-[13px] font-medium" style={{ color: 'var(--color-ink-2)' }}>
                Crop
              </label>
              <select
                id="fld-crop"
                name="crop"
                className="w-full h-10 px-3 text-sm"
                value={form.crop}
                onChange={(e) => onChangeBase('crop', e.target.value)}
              >
                {cropsList.map((c) => (
                  <option key={c} value={c}>{c}</option>
                ))}
              </select>
            </div>

            <div className="space-y-1">
              <label htmlFor="fld-season" className="block text-[13px] font-medium" style={{ color: 'var(--color-ink-2)' }}>
                Season
              </label>
              <select
                id="fld-season"
                name="season"
                className="w-full h-10 px-3 text-sm"
                value={form.season}
                onChange={(e) => onChangeBase('season', e.target.value)}
              >
                {seasonsList.map((s) => (
                  <option key={s} value={s}>{s}</option>
                ))}
              </select>
            </div>
          </div>
        </fieldset>

        {/* Weather & Soil (with assumed/user-provided markers) */}
        <div className="pt-5 space-y-5" style={{ borderTop: '1px solid var(--color-rule)' }}>
          <fieldset className="space-y-3">
            <div className="flex flex-wrap items-baseline justify-between gap-2">
              <legend className="text-sm font-semibold">Seasonal weather inputs</legend>
              <span className="text-xs" style={{ color: 'var(--color-muted)' }}>
                Leave blank or unchanged to use district sowing-time historical averages
              </span>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3.5">
              {WEATHER_FIELDS.map((f) => {
                const isEdited = overrides[f.key] !== undefined && overrides[f.key] !== '';
                const val = isEdited
                  ? overrides[f.key]
                  : roundToStep(defaults?.weather?.[f.key], f.step);
                return (
                  <div key={f.key} className="space-y-1">
                    <div className="flex items-center justify-between gap-1">
                      <label htmlFor={`fld-${f.key}`} className="text-[13px] font-medium truncate" style={{ color: 'var(--color-ink-2)' }}>
                        {f.label}
                      </label>
                      <ProvenanceTag isEdited={isEdited} />
                    </div>
                    <input
                      id={`fld-${f.key}`}
                      name={f.key}
                      type="number"
                      step={f.step}
                      min={f.min}
                      max={f.max}
                      autoComplete="off"
                      value={val}
                      onChange={(e) => onChangeOverride(f.key, e.target.value)}
                      className="w-full h-10 px-3 text-sm mono-num"
                    />
                  </div>
                );
              })}
            </div>
          </fieldset>

          <fieldset className="space-y-3">
            <legend className="text-sm font-semibold">Soil properties (0–30 cm root zone)</legend>
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3.5">
              <div className="space-y-1">
                <div className="flex items-center justify-between gap-1">
                  <label htmlFor="fld-soil_texture" className="text-[13px] font-medium" style={{ color: 'var(--color-ink-2)' }}>
                    Soil texture
                  </label>
                  <ProvenanceTag isEdited={overrides.soil_texture !== undefined} />
                </div>
                <select
                  id="fld-soil_texture"
                  name="soil_texture"
                  className="w-full h-10 px-3 text-sm"
                  value={overrides.soil_texture ?? defaults?.soil?.soil_texture ?? 'Clay Loam'}
                  onChange={(e) => onChangeOverride('soil_texture', e.target.value)}
                >
                  {TEXTURE_OPTIONS.map((tx) => (
                    <option key={tx} value={tx}>{tx}</option>
                  ))}
                </select>
              </div>
              {SOIL_NUM_FIELDS.map((f) => {
                const isEdited = overrides[f.key] !== undefined && overrides[f.key] !== '';
                const val = isEdited
                  ? overrides[f.key]
                  : roundToStep(defaults?.soil?.[f.key], f.step);
                return (
                  <div key={f.key} className="space-y-1">
                    <div className="flex items-center justify-between gap-1">
                      <label htmlFor={`fld-${f.key}`} className="text-[13px] font-medium truncate" style={{ color: 'var(--color-ink-2)' }}>
                        {f.label}
                      </label>
                      <ProvenanceTag isEdited={isEdited} />
                    </div>
                    <input
                      id={`fld-${f.key}`}
                      name={f.key}
                      type="number"
                      step={f.step}
                      min={f.min}
                      max={f.max}
                      autoComplete="off"
                      value={val}
                      onChange={(e) => onChangeOverride(f.key, e.target.value)}
                      className="w-full h-10 px-3 text-sm mono-num"
                    />
                  </div>
                );
              })}
            </div>
          </fieldset>
        </div>

        {/* Irrigation-only inputs */}
        <fieldset className="pt-5 space-y-3" style={{ borderTop: '1px solid var(--color-rule)' }}>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <legend className="text-sm font-semibold">Irrigation planning inputs</legend>
            <span
              className="px-2 py-0.5 rounded-[4px] text-[11px] font-medium"
              style={{
                backgroundColor: 'var(--color-water-soft)',
                color: 'var(--color-water)',
                border: '1px solid var(--color-water)',
              }}
            >
              Irrigation only (does not affect yield forecast)
            </span>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3.5">
            <div className="space-y-1">
              <label htmlFor="fld-stage" className="block text-[13px] font-medium" style={{ color: 'var(--color-ink-2)' }}>
                Growth stage
              </label>
              <select
                id="fld-stage"
                name="growth_stage"
                className="w-full h-10 px-3 text-sm"
                value={form.growth_stage}
                onChange={(e) => onChangeBase('growth_stage', e.target.value)}
              >
                {(reference.growth_stages || ['full_season', 'initial', 'development', 'mid', 'late']).map((st) => (
                  <option key={st} value={st}>{STAGE_LABELS[st] || st}</option>
                ))}
              </select>
            </div>

            <div className="space-y-1">
              <label htmlFor="fld-area" className="block text-[13px] font-medium" style={{ color: 'var(--color-ink-2)' }}>
                Farm area (ha)
              </label>
              <input
                id="fld-area"
                name="area_ha"
                type="number"
                step="0.1"
                min="0.05"
                max="50000"
                autoComplete="off"
                className="w-full h-10 px-3 text-sm mono-num"
                value={form.area_ha}
                onChange={(e) => onChangeBase('area_ha', e.target.value)}
              />
            </div>

            <div className="space-y-1">
              <label htmlFor="fld-method" className="block text-[13px] font-medium" style={{ color: 'var(--color-ink-2)' }}>
                Irrigation method
              </label>
              <select
                id="fld-method"
                name="irrigation_method"
                className="w-full h-10 px-3 text-sm"
                value={form.irrigation_method}
                onChange={(e) => onChangeBase('irrigation_method', e.target.value)}
              >
                {Object.entries(methods).map(([k, m]) => (
                  <option key={k} value={k}>
                    {m.label} ({Math.round(m.efficiency * 100)}%)
                  </option>
                ))}
              </select>
            </div>

            <div className="space-y-1">
              <label htmlFor="fld-soil-moist" className="block text-[13px] font-medium" style={{ color: 'var(--color-ink-2)' }}>
                Soil moisture (% AWC)
              </label>
              <input
                id="fld-soil-moist"
                name="soil_moisture_pct_awc"
                type="number"
                step="5"
                min="0"
                max="100"
                autoComplete="off"
                className="w-full h-10 px-3 text-sm mono-num"
                value={form.soil_moisture_pct_awc}
                onChange={(e) => onChangeBase('soil_moisture_pct_awc', e.target.value)}
              />
            </div>
          </div>
        </fieldset>

        {validationError && (
          <p
            role="alert"
            className="text-sm p-3 rounded-[6px]"
            style={{
              backgroundColor: 'var(--color-danger-soft)',
              border: '1px solid var(--color-danger)',
              color: 'var(--color-danger)',
            }}
          >
            {validationError}
          </p>
        )}

        <div className="flex flex-wrap items-center justify-between gap-3 pt-4" style={{ borderTop: '1px solid var(--color-rule)' }}>
          <div className="flex flex-wrap items-center gap-2.5">
            <button type="submit" className="btn btn-primary" disabled={submitting}>
              <Send size={15} strokeWidth={1.75} aria-hidden="true" />
              {submitting ? 'Running forecast…' : 'Run Forecast'}
            </button>
            {canSave && (
              <button type="button" className="btn" onClick={onSave} disabled={saving || submitting}>
                <Save size={15} strokeWidth={1.75} aria-hidden="true" />
                {saving ? 'Saving…' : 'Save Forecast'}
              </button>
            )}
          </div>
          {saveStatus && (
            <p
              role="status"
              aria-live="polite"
              className="text-xs font-medium"
              style={{
                color: saveStatus.type === 'error' ? 'var(--color-danger)' : 'var(--color-green)',
              }}
            >
              {saveStatus.text}
            </p>
          )}
        </div>
      </div>
    </form>
  );
}
