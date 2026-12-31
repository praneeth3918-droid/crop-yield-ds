import { AlertCircle, CheckCircle2, CloudRain, Droplets, ShieldAlert, TrendingUp } from 'lucide-react';
import { formatNum, getRiskStyles } from '../lib/format';

function RiskIcon({ level }) {
  if (level === 'High') return <ShieldAlert size={15} strokeWidth={1.75} aria-hidden="true" />;
  if (level === 'Moderate') return <AlertCircle size={15} strokeWidth={1.75} aria-hidden="true" />;
  return <CheckCircle2 size={15} strokeWidth={1.75} aria-hidden="true" />;
}

export default function KPICards({ result }) {
  const pred = result.prediction;
  const irr = result.irrigation;
  const risk = result.risk;
  const riskStyle = getRiskStyles(risk.level);

  const tiles = [
    {
      label: 'Forecast yield (sowing)',
      value: `${formatNum(pred.yield_t_ha, 2)}`,
      unit: 't/ha',
      note: `90% interval: ${formatNum(pred.lower_t_ha, 2)}–${formatNum(pred.upper_t_ha, 2)} t/ha`,
      icon: TrendingUp,
      accentColor: 'var(--color-green)',
    },
    {
      label: 'Effective rainfall',
      value: `${formatNum(irr.effective_rainfall_mm, 0)}`,
      unit: 'mm',
      note: `Out of ${formatNum(result.inputs_used?.weather?.rainfall_mm, 0)} mm seasonal rain`,
      icon: CloudRain,
      accentColor: 'var(--color-water)',
    },
    {
      label: 'Irrigation need (gross)',
      value: `${formatNum(irr.gross_requirement_mm, 0)}`,
      unit: 'mm',
      note: `Net ${formatNum(irr.net_requirement_mm, 0)} mm at ${Math.round(irr.efficiency * 100)}% eff.`,
      icon: Droplets,
      accentColor: 'var(--color-water)',
    },
    {
      label: 'Water per hectare',
      value: `${formatNum(irr.gross_m3_per_ha, 0)}`,
      unit: 'm³/ha',
      note: `Total for ${formatNum(irr.area_ha, 2)} ha: ${formatNum(irr.total_volume_m3, 0)} m³`,
      icon: Droplets,
      accentColor: 'var(--color-contour)',
    },
  ];

  return (
    <section aria-label="Forecast summary indicators" className="space-y-3">
      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-5 gap-3">
        {tiles.map((tile) => {
          const Icon = tile.icon;
          return (
            <div key={tile.label} className="surface-card p-4 flex flex-col justify-between gap-2 min-w-0">
              <div className="flex items-center justify-between gap-2">
                <span className="text-[13px] font-medium truncate" style={{ color: 'var(--color-muted)' }}>
                  {tile.label}
                </span>
                <Icon size={15} strokeWidth={1.75} aria-hidden="true" style={{ color: tile.accentColor }} className="shrink-0" />
              </div>
              <div className="flex items-baseline gap-1.5 min-w-0">
                <span className="mono-num text-[26px] font-medium leading-tight tracking-[-0.02em]" style={{ color: 'var(--color-ink)' }}>
                  {tile.value}
                </span>
                <span className="mono-num text-[13px]" style={{ color: 'var(--color-muted)' }}>
                  {tile.unit}
                </span>
              </div>
              <p className="text-xs leading-snug" style={{ color: 'var(--color-muted)' }}>
                {tile.note}
              </p>
            </div>
          );
        })}

        <div
          className="surface-card p-4 flex flex-col justify-between gap-2 min-w-0"
          style={{
            backgroundColor: riskStyle.bg,
            borderColor: riskStyle.border,
          }}
        >
          <div className="flex items-center justify-between gap-2">
            <span className="text-[13px] font-medium" style={{ color: riskStyle.fg }}>
              Risk level
            </span>
            <span style={{ color: riskStyle.fg }}>
              <RiskIcon level={risk.level} />
            </span>
          </div>
          <div className="text-[24px] font-semibold leading-tight" style={{ color: riskStyle.fg, fontFamily: 'var(--font-display)' }}>
            {risk.level}
          </div>
          <p className="text-xs leading-snug" style={{ color: 'var(--color-ink)' }}>
            {risk.reasons?.[0] || 'Within normal seasonal thresholds.'}
          </p>
        </div>
      </div>

      <details className="surface-card px-4 py-2.5 text-xs">
        <summary className="cursor-pointer font-medium select-none" style={{ color: 'var(--color-ink-2)' }}>
          Risk classification rules and comparison baseline
        </summary>
        <div className="mt-2.5 pt-2.5 space-y-1.5" style={{ borderTop: '1px solid var(--color-rule)', color: 'var(--color-muted)' }}>
          <p>
            District historical average ({result.location.district}, {result.crop}, {result.season}):{' '}
            <strong className="mono-num" style={{ color: 'var(--color-ink)' }}>
              {formatNum(pred.historical_avg_yield_t_ha, 2)} t/ha
            </strong>{' '}
            (prior 3-year avg:{' '}
            <strong className="mono-num" style={{ color: 'var(--color-ink)' }}>
              {formatNum(pred.prev_3yr_avg_yield_t_ha, 2)} t/ha
            </strong>
            ).
          </p>
          <ul className="list-disc pl-5 space-y-1">
            {(risk.rules || []).map((rule) => (
              <li key={rule}>{rule}</li>
            ))}
          </ul>
        </div>
      </details>
    </section>
  );
}
