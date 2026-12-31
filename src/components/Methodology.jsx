import { ArrowRight } from 'lucide-react';
import { formatNum } from '../lib/format';
import ErrorState from './ErrorState';
import LoadingState from './LoadingState';

const PIPELINE_STEPS = [
  { title: '1. Public Data', detail: 'MoA&FW DES APY (1998–2025), NASA POWER daily weather, SoilGrids v2.0 (0–30 cm)' },
  { title: '2. Harmonization', detail: '82 parent districts, cotton lint ×0.170 t/bale, true crop-year weather windows' },
  { title: '3. Leak-Free Split', detail: 'Chronological train / val / cal / test; prior-year lags and weather estimates' },
  { title: '4. XGBoost + Conformal', detail: 'Per-crop 90% split-conformal intervals calibrated on sowing-time errors' },
  { title: '5. SHAP + FAO-56', detail: 'Native pred_contribs TreeSHAP + independent Penman-Monteith water balance' },
];

export default function Methodology({ metrics, loading, error, onRetry }) {
  if (loading) return <LoadingState message="Loading model metrics from /api/metrics…" rows={6} />;
  if (error) return <ErrorState title="Could not load methodology metrics" message={error} onRetry={onRetry} />;
  if (!metrics) return null;

  const t = metrics.test;
  const conf = metrics.conformal;
  const splits = metrics.splits;

  return (
    <div className="space-y-5">
      {/* Pipeline diagram */}
      <section className="surface-card overflow-hidden">
        <div className="px-5 py-3.5" style={{ backgroundColor: 'var(--color-paper-3)', borderBottom: '1px solid var(--color-rule)' }}>
          <h2 className="text-[16px] font-semibold">End-to-end modeling pipeline</h2>
          <p className="text-xs mt-0.5 mono-num" style={{ color: 'var(--color-muted)' }}>
            Model version {metrics.model_version} (trained {metrics.trained_at})
          </p>
        </div>
        <div className="p-5">
          <div className="grid grid-cols-1 md:grid-cols-5 gap-3">
            {PIPELINE_STEPS.map((step, idx) => (
              <div key={step.title} className="relative flex items-stretch gap-2">
                <div className="surface-inset p-3.5 flex-1 space-y-1">
                  <h3 className="text-[13px] font-semibold" style={{ color: 'var(--color-ink)' }}>
                    {step.title}
                  </h3>
                  <p className="text-xs leading-snug" style={{ color: 'var(--color-muted)' }}>
                    {step.detail}
                  </p>
                </div>
                {idx < PIPELINE_STEPS.length - 1 && (
                  <div className="hidden md:flex items-center shrink-0" style={{ color: 'var(--color-muted)' }}>
                    <ArrowRight size={15} strokeWidth={1.75} aria-hidden="true" />
                  </div>
                )}
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* Key metrics from /api/metrics */}
      <section className="surface-card overflow-hidden">
        <div className="px-5 py-3.5" style={{ backgroundColor: 'var(--color-paper-3)', borderBottom: '1px solid var(--color-rule)' }}>
          <h2 className="text-[16px] font-semibold">Test evaluation metrics ({splits.test.years}, n = {t.xgb_sowing_primary.n})</h2>
          <p className="text-xs mt-0.5" style={{ color: 'var(--color-muted)' }}>
            Primary evaluation uses sowing-time prior-year weather averages. Observed-weather score is labelled as an upper bound.
          </p>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-sm border-collapse">
            <thead>
              <tr style={{ borderBottom: '1px solid var(--color-rule-strong)', backgroundColor: 'var(--color-paper-2)' }}>
                <th className="py-2.5 px-4 text-left text-[13px] font-medium" style={{ color: 'var(--color-muted)' }}>Model / scope</th>
                <th className="py-2.5 px-4 text-right text-[13px] font-medium" style={{ color: 'var(--color-muted)' }}>Rows</th>
                <th className="py-2.5 px-4 text-right text-[13px] font-medium" style={{ color: 'var(--color-muted)' }}>MAE (t/ha)</th>
                <th className="py-2.5 px-4 text-right text-[13px] font-medium" style={{ color: 'var(--color-muted)' }}>RMSE (t/ha)</th>
                <th className="py-2.5 px-4 text-right text-[13px] font-medium" style={{ color: 'var(--color-muted)' }}>R²</th>
                <th className="py-2.5 px-4 text-left text-[13px] font-medium" style={{ color: 'var(--color-muted)' }}>Beats baseline?</th>
              </tr>
            </thead>
            <tbody>
              <tr style={{ borderBottom: '1px solid var(--color-rule)', backgroundColor: 'var(--color-green-soft)' }}>
                <td className="py-2.5 px-4 font-semibold">Overall XGBoost (sowing-time primary)</td>
                <td className="py-2.5 px-4 text-right mono-num">{t.xgb_sowing_primary.n}</td>
                <td className="py-2.5 px-4 text-right mono-num font-medium">{formatNum(t.xgb_sowing_primary.mae, 4)}</td>
                <td className="py-2.5 px-4 text-right mono-num font-medium">{formatNum(t.xgb_sowing_primary.rmse, 4)}</td>
                <td className="py-2.5 px-4 text-right mono-num font-medium">{formatNum(t.xgb_sowing_primary.r2, 4)}</td>
                <td className="py-2.5 px-4 text-xs font-semibold" style={{ color: 'var(--color-green)' }}>
                  {t.beats_baseline_rmse && t.beats_baseline_mae ? 'Yes (MAE, RMSE, R²)' : 'No'}
                </td>
              </tr>
              <tr style={{ borderBottom: '1px solid var(--color-rule)' }}>
                <td className="py-2.5 px-4">Overall XGBoost (observed weather upper bound)</td>
                <td className="py-2.5 px-4 text-right mono-num">{t.xgb_observed_upper_bound.n}</td>
                <td className="py-2.5 px-4 text-right mono-num">{formatNum(t.xgb_observed_upper_bound.mae, 4)}</td>
                <td className="py-2.5 px-4 text-right mono-num">{formatNum(t.xgb_observed_upper_bound.rmse, 4)}</td>
                <td className="py-2.5 px-4 text-right mono-num">{formatNum(t.xgb_observed_upper_bound.r2, 4)}</td>
                <td className="py-2.5 px-4 text-xs" style={{ color: 'var(--color-muted)' }}>Upper bound</td>
              </tr>
              <tr style={{ borderBottom: '1px solid var(--color-rule-strong)' }}>
                <td className="py-2.5 px-4">Overall District Historical Average (baseline)</td>
                <td className="py-2.5 px-4 text-right mono-num">{t.baseline_hist_avg.n}</td>
                <td className="py-2.5 px-4 text-right mono-num">{formatNum(t.baseline_hist_avg.mae, 4)}</td>
                <td className="py-2.5 px-4 text-right mono-num">{formatNum(t.baseline_hist_avg.rmse, 4)}</td>
                <td className="py-2.5 px-4 text-right mono-num">{formatNum(t.baseline_hist_avg.r2, 4)}</td>
                <td className="py-2.5 px-4 text-xs" style={{ color: 'var(--color-muted)' }}>Reference</td>
              </tr>
              {Object.entries(t.by_crop || {}).map(([crop, cm]) => (
                <tr key={crop} style={{ borderBottom: '1px solid var(--color-rule)' }}>
                  <td className="py-2.5 px-4 font-medium">{crop} (sowing-time vs baseline RMSE {formatNum(cm.baseline_hist_avg.rmse, 4)})</td>
                  <td className="py-2.5 px-4 text-right mono-num">{cm.xgb_sowing.n}</td>
                  <td className="py-2.5 px-4 text-right mono-num">{formatNum(cm.xgb_sowing.mae, 4)}</td>
                  <td className="py-2.5 px-4 text-right mono-num">{formatNum(cm.xgb_sowing.rmse, 4)}</td>
                  <td className="py-2.5 px-4 text-right mono-num">{formatNum(cm.xgb_sowing.r2, 4)}</td>
                  <td className="py-2.5 px-4 text-xs font-medium" style={{ color: cm.beats_baseline_rmse ? 'var(--color-green)' : 'var(--color-danger)' }}>
                    {cm.beats_baseline_rmse ? 'Yes' : 'No'}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      {/* Conformal coverage + Splits */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <section className="surface-card overflow-hidden">
          <div className="px-5 py-3" style={{ backgroundColor: 'var(--color-paper-3)', borderBottom: '1px solid var(--color-rule)' }}>
            <h3 className="text-sm font-semibold">Per-crop 90% split-conformal intervals (test set)</h3>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-sm border-collapse">
              <thead>
                <tr style={{ borderBottom: '1px solid var(--color-rule-strong)', backgroundColor: 'var(--color-paper-2)' }}>
                  <th className="py-2 px-4 text-left text-[13px] font-medium" style={{ color: 'var(--color-muted)' }}>Crop</th>
                  <th className="py-2 px-4 text-right text-[13px] font-medium" style={{ color: 'var(--color-muted)' }}>Half-width q90</th>
                  <th className="py-2 px-4 text-right text-[13px] font-medium" style={{ color: 'var(--color-muted)' }}>Mean width</th>
                  <th className="py-2 px-4 text-right text-[13px] font-medium" style={{ color: 'var(--color-muted)' }}>Coverage</th>
                </tr>
              </thead>
              <tbody>
                <tr style={{ borderBottom: '1px solid var(--color-rule-strong)' }}>
                  <td className="py-2 px-4 font-semibold">Overall</td>
                  <td className="py-2 px-4 text-right mono-num">±{formatNum(conf.global_q_90, 4)}*</td>
                  <td className="py-2 px-4 text-right mono-num">{formatNum(conf.overall_mean_width_t_ha, 4)}</td>
                  <td className="py-2 px-4 text-right mono-num font-semibold">{formatNum(conf.overall_coverage * 100, 2)}%</td>
                </tr>
                {Object.entries(conf.by_crop || {}).map(([crop, info]) => (
                  <tr key={crop} style={{ borderBottom: '1px solid var(--color-rule)' }}>
                    <td className="py-2 px-4">{crop}</td>
                    <td className="py-2 px-4 text-right mono-num">±{formatNum(info.q_90, 4)}</td>
                    <td className="py-2 px-4 text-right mono-num">{formatNum(info.mean_width_t_ha, 4)}</td>
                    <td className="py-2 px-4 text-right mono-num">{formatNum(info.coverage * 100, 2)}%</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="px-4 py-2.5 text-xs" style={{ color: 'var(--color-muted)' }}>
            *Per-crop quantiles are used in production so Cotton intervals remain appropriately scaled alongside Maize and Rice.
          </p>
        </section>

        <section className="surface-card overflow-hidden">
          <div className="px-5 py-3" style={{ backgroundColor: 'var(--color-paper-3)', borderBottom: '1px solid var(--color-rule)' }}>
            <h3 className="text-sm font-semibold">Chronological splits & leakage controls</h3>
          </div>
          <div className="p-5 space-y-3 text-sm" style={{ color: 'var(--color-ink-2)' }}>
            <table className="w-full text-xs border-collapse" style={{ borderTop: '1px solid var(--color-rule)' }}>
              <tbody>
                {Object.entries(splits).map(([name, info]) => (
                  <tr key={name} style={{ borderBottom: '1px solid var(--color-rule)' }}>
                    <td className="py-2 capitalize font-medium" style={{ color: 'var(--color-ink)' }}>{name}</td>
                    <td className="py-2 mono-num">{info.years}</td>
                    <td className="py-2 text-right mono-num">{info.rows} rows</td>
                  </tr>
                ))}
              </tbody>
            </table>
            <ul className="list-disc pl-5 space-y-1.5 text-xs leading-relaxed">
              <li>Zero same-season area, production, or target-derived features are passed to the model.</li>
              <li>Prior-year district yield lags use strictly <code className="mono-num">year &lt; target_year</code>.</li>
              <li>Calibration and test evaluate with sowing-time weather (prior-year mean only), capturing forecast weather uncertainty.</li>
              <li>SHAP uses XGBoost native <code className="mono-num">pred_contribs</code> (max additivity error: <code className="mono-num">{metrics.shap_verification.max_additivity_error}</code> t/ha).</li>
              <li>FAO-56 irrigation calculations never take predicted yield as an input.</li>
            </ul>
          </div>
        </section>
      </div>
    </div>
  );
}
