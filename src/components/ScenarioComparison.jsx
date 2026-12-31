import { useState } from 'react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  ErrorBar,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { CloudRain, Play } from 'lucide-react';
import { formatNum, getRiskStyles } from '../lib/format';
import EmptyState from './EmptyState';
import ErrorState from './ErrorState';
import LoadingState from './LoadingState';

function ScenarioTooltip({ active, payload, label, unit }) {
  if (!active || !payload?.length) return null;
  return (
    <div
      className="p-2.5 text-xs rounded-[6px] space-y-1"
      style={{
        backgroundColor: 'var(--color-paper-2)',
        border: '1px solid var(--color-rule-strong)',
        color: 'var(--color-ink)',
      }}
    >
      <p className="font-semibold">{label}</p>
      {payload.map((entry) => (
        <p key={entry.dataKey} className="mono-num flex items-center gap-2">
          <span className="w-2.5 h-2.5 rounded-[2px] shrink-0" style={{ backgroundColor: entry.color }} aria-hidden="true" />
          <span>{entry.name}:</span>
          <strong>{formatNum(entry.value, unit === 't/ha' ? 2 : 0)} {unit}</strong>
        </p>
      ))}
    </div>
  );
}

export default function ScenarioComparison({
  form,
  scenarioData,
  loading,
  error,
  onRunScenarios,
}) {
  const [includeCustom, setIncludeCustom] = useState(false);
  const [customRain, setCustomRain] = useState('550');
  const [customTemp, setCustomTemp] = useState('28.5');
  const [customHumidity, setCustomHumidity] = useState('68');

  const triggerRun = (e) => {
    e?.preventDefault();
    const customPayload = includeCustom
      ? {
          include_custom: true,
          custom_weather: {
            rainfall_mm: Number(customRain),
            temp_mean_c: Number(customTemp),
            humidity_mean_pct: Number(customHumidity),
          },
        }
      : { include_custom: false };
    onRunScenarios(customPayload);
  };

  const chartRows = (scenarioData?.scenarios || []).map((s) => ({
    label: s.label,
    yield_t_ha: s.yield_t_ha,
    errorRange: [
      Math.max(0, s.yield_t_ha - s.lower_t_ha),
      Math.max(0, s.upper_t_ha - s.yield_t_ha),
    ],
    rainfall_mm: s.rainfall_mm,
    effective_rainfall_mm: s.effective_rainfall_mm,
    irrigation_gross_mm: s.irrigation_gross_mm,
  }));

  return (
    <div className="space-y-5">
      <form onSubmit={triggerRun} className="surface-card overflow-hidden">
        <div
          className="px-5 py-3.5 flex flex-wrap items-center justify-between gap-3"
          style={{
            backgroundColor: 'var(--color-paper-3)',
            borderBottom: '1px solid var(--color-rule)',
          }}
        >
          <div>
            <h2 className="text-[16px] font-semibold">
              Seasonal rainfall scenarios ({form.district}, {form.crop}, {form.season})
            </h2>
            <p className="text-xs mt-0.5" style={{ color: 'var(--color-muted)' }}>
              Dry (20th pct), Normal (50th pct), and Wet (80th pct) matched to real historical years.
            </p>
          </div>
          <button type="submit" className="btn btn-primary" disabled={loading}>
            <Play size={14} strokeWidth={1.75} aria-hidden="true" />
            {loading ? 'Comparing…' : 'Compare Scenarios'}
          </button>
        </div>

        <div className="px-5 py-3.5 flex flex-wrap items-end gap-4">
          <label className="inline-flex items-center gap-2 text-sm cursor-pointer select-none min-h-[38px]">
            <input
              type="checkbox"
              checked={includeCustom}
              onChange={(e) => setIncludeCustom(e.target.checked)}
              className="w-4 h-4 accent-[var(--color-accent)]"
            />
            <span>Include custom weather scenario</span>
          </label>

          {includeCustom && (
            <div className="flex flex-wrap items-end gap-3">
              <div className="space-y-1">
                <label htmlFor="sc-rain" className="block text-xs font-medium" style={{ color: 'var(--color-muted)' }}>
                  Custom rainfall (mm)
                </label>
                <input
                  id="sc-rain"
                  type="number"
                  min="0"
                  max="8000"
                  step="10"
                  value={customRain}
                  onChange={(e) => setCustomRain(e.target.value)}
                  className="h-9 w-36 px-2.5 text-sm mono-num"
                />
              </div>
              <div className="space-y-1">
                <label htmlFor="sc-temp" className="block text-xs font-medium" style={{ color: 'var(--color-muted)' }}>
                  Mean temp (°C)
                </label>
                <input
                  id="sc-temp"
                  type="number"
                  min="5"
                  max="48"
                  step="0.5"
                  value={customTemp}
                  onChange={(e) => setCustomTemp(e.target.value)}
                  className="h-9 w-28 px-2.5 text-sm mono-num"
                />
              </div>
              <div className="space-y-1">
                <label htmlFor="sc-rh" className="block text-xs font-medium" style={{ color: 'var(--color-muted)' }}>
                  Humidity (%)
                </label>
                <input
                  id="sc-rh"
                  type="number"
                  min="5"
                  max="100"
                  step="1"
                  value={customHumidity}
                  onChange={(e) => setCustomHumidity(e.target.value)}
                  className="h-9 w-28 px-2.5 text-sm mono-num"
                />
              </div>
            </div>
          )}
        </div>
      </form>

      {error && <ErrorState title="Could not load scenarios" message={error} onRetry={triggerRun} />}
      {loading && <LoadingState message="Computing Dry, Normal, and Wet scenarios…" rows={5} />}

      {!loading && !error && !scenarioData && (
        <EmptyState
          icon={CloudRain}
          title="No scenario comparison run yet"
          description="Click Compare Scenarios to evaluate yield, conformal intervals, and FAO-56 water needs across historical rainfall percentiles."
          actionLabel="Compare Scenarios"
          onAction={triggerRun}
        />
      )}

      {!loading && !error && scenarioData && (
        <div className="space-y-5">
          <p className="surface-card p-4 text-sm leading-relaxed" style={{ color: 'var(--color-ink-2)' }}>
            {scenarioData.comparison_summary}
          </p>

          {/* Two single-axis charts side by side (no dual Y-axis per data-viz.md) */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
            <section className="surface-card p-5 space-y-3">
              <div>
                <h3 className="text-[15px] font-semibold">Forecast yield with 90% interval (t/ha)</h3>
                <p className="text-xs" style={{ color: 'var(--color-muted)' }}>
                  Error bars show per-crop split-conformal bounds. Baseline starts at 0.
                </p>
              </div>
              <div className="w-full h-[290px]" aria-label="Bar chart of forecast yield across rainfall scenarios">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={chartRows} margin={{ top: 16, right: 16, left: 0, bottom: 8 }}>
                    <CartesianGrid vertical={false} stroke="var(--color-rule)" />
                    <XAxis dataKey="label" tick={{ fill: 'var(--color-ink-2)', fontSize: 12, fontFamily: 'var(--font-body)' }} axisLine={{ stroke: 'var(--color-rule-strong)' }} tickLine={false} />
                    <YAxis domain={[0, 'auto']} axisLine={false} tickLine={false} />
                    <Tooltip content={<ScenarioTooltip unit="t/ha" />} cursor={{ fill: 'var(--color-paper-3)', opacity: 0.6 }} />
                    <Bar dataKey="yield_t_ha" name="Forecast yield" fill="var(--color-green)" maxBarSize={44} radius={[2, 2, 0, 0]} isAnimationActive={false}>
                      <ErrorBar dataKey="errorRange" width={6} strokeWidth={1.5} stroke="var(--color-ink)" />
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </section>

            <section className="surface-card p-5 space-y-3">
              <div>
                <h3 className="text-[15px] font-semibold">Rainfall vs gross irrigation need (mm)</h3>
                <p className="text-xs" style={{ color: 'var(--color-muted)' }}>
                  Effective rainfall (USDA SCS) compared against gross FAO-56 irrigation volume.
                </p>
              </div>
              <div className="w-full h-[290px]" aria-label="Bar chart comparing effective rainfall and gross irrigation need">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={chartRows} margin={{ top: 16, right: 16, left: 0, bottom: 8 }}>
                    <CartesianGrid vertical={false} stroke="var(--color-rule)" />
                    <XAxis dataKey="label" tick={{ fill: 'var(--color-ink-2)', fontSize: 12, fontFamily: 'var(--font-body)' }} axisLine={{ stroke: 'var(--color-rule-strong)' }} tickLine={false} />
                    <YAxis domain={[0, 'auto']} axisLine={false} tickLine={false} />
                    <Tooltip content={<ScenarioTooltip unit="mm" />} cursor={{ fill: 'var(--color-paper-3)', opacity: 0.6 }} />
                    <Legend wrapperStyle={{ fontSize: 12, fontFamily: 'var(--font-body)' }} />
                    <Bar dataKey="effective_rainfall_mm" name="Effective rain" fill="var(--color-water)" maxBarSize={32} radius={[2, 2, 0, 0]} isAnimationActive={false} />
                    <Bar dataKey="irrigation_gross_mm" name="Gross irrigation" fill="var(--color-contour)" maxBarSize={32} radius={[2, 2, 0, 0]} isAnimationActive={false} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </section>
          </div>

          {/* Comparison table */}
          <section className="surface-card overflow-hidden">
            <div className="px-5 py-3" style={{ backgroundColor: 'var(--color-paper-3)', borderBottom: '1px solid var(--color-rule)' }}>
              <h3 className="text-sm font-semibold">Scenario comparison table</h3>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-sm border-collapse">
                <thead>
                  <tr style={{ borderBottom: '1px solid var(--color-rule-strong)', backgroundColor: 'var(--color-paper-2)' }}>
                    <th className="py-2.5 px-4 text-left text-[13px] font-medium" style={{ color: 'var(--color-muted)' }}>Scenario</th>
                    <th className="py-2.5 px-4 text-right text-[13px] font-medium" style={{ color: 'var(--color-muted)' }}>Matched year</th>
                    <th className="py-2.5 px-4 text-right text-[13px] font-medium" style={{ color: 'var(--color-muted)' }}>Yield (t/ha)</th>
                    <th className="py-2.5 px-4 text-right text-[13px] font-medium" style={{ color: 'var(--color-muted)' }}>90% bounds (t/ha)</th>
                    <th className="py-2.5 px-4 text-right text-[13px] font-medium" style={{ color: 'var(--color-muted)' }}>Rainfall (mm)</th>
                    <th className="py-2.5 px-4 text-right text-[13px] font-medium" style={{ color: 'var(--color-muted)' }}>Gross irr. (mm)</th>
                    <th className="py-2.5 px-4 text-right text-[13px] font-medium" style={{ color: 'var(--color-muted)' }}>Total vol. (m³)</th>
                    <th className="py-2.5 px-4 text-left text-[13px] font-medium" style={{ color: 'var(--color-muted)' }}>Risk</th>
                  </tr>
                </thead>
                <tbody>
                  {scenarioData.scenarios.map((s) => {
                    const rs = getRiskStyles(s.risk_level);
                    return (
                      <tr key={s.scenario} style={{ borderBottom: '1px solid var(--color-rule)' }}>
                        <td className="py-2.5 px-4 font-medium" style={{ color: 'var(--color-ink)' }}>{s.label}</td>
                        <td className="py-2.5 px-4 text-right mono-num" style={{ color: 'var(--color-muted)' }}>{s.matched_year || 'Custom'}</td>
                        <td className="py-2.5 px-4 text-right mono-num font-medium" style={{ color: 'var(--color-ink)' }}>{formatNum(s.yield_t_ha, 2)}</td>
                        <td className="py-2.5 px-4 text-right mono-num" style={{ color: 'var(--color-ink-2)' }}>{formatNum(s.lower_t_ha, 2)} to {formatNum(s.upper_t_ha, 2)}</td>
                        <td className="py-2.5 px-4 text-right mono-num">{formatNum(s.rainfall_mm, 0)}</td>
                        <td className="py-2.5 px-4 text-right mono-num">{formatNum(s.irrigation_gross_mm, 0)}</td>
                        <td className="py-2.5 px-4 text-right mono-num">{formatNum(s.total_volume_m3, 0)}</td>
                        <td className="py-2.5 px-4">
                          <span
                            className="inline-flex px-2 py-0.5 text-xs font-medium rounded-[6px]"
                            style={{ backgroundColor: rs.bg, color: rs.fg, border: `1px solid ${rs.border}` }}
                          >
                            {s.risk_level}
                          </span>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </section>
        </div>
      )}
    </div>
  );
}
