import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { BarChart3, Info } from 'lucide-react';
import { formatNum } from '../lib/format';
import EmptyState from './EmptyState';

function CustomTooltip({ active, payload }) {
  if (!active || !payload?.length) return null;
  const row = payload[0].payload;
  const sign = row.shap_value >= 0 ? '+' : '';
  return (
    <div
      className="p-2.5 text-xs rounded-[6px] space-y-0.5"
      style={{
        backgroundColor: 'var(--color-paper-2)',
        border: '1px solid var(--color-rule-strong)',
        color: 'var(--color-ink)',
      }}
    >
      <p className="font-semibold">{row.label}</p>
      <p className="mono-num" style={{ color: 'var(--color-muted)' }}>Input: {row.value}</p>
      <p className="mono-num">
        SHAP shift: <strong>{sign}{formatNum(row.shap_value, 4)} t/ha</strong>
      </p>
    </div>
  );
}

export default function SHAPChart({ result, onGoForecast }) {
  if (!result?.explainability) {
    return (
      <EmptyState
        icon={BarChart3}
        title="No forecast to explain yet"
        description="Run a forecast on the Forecast & Irrigation tab to inspect exact TreeSHAP feature contributions."
        actionLabel="Go to Forecast"
        onAction={onGoForecast}
      />
    );
  }

  const ex = result.explainability;
  const top = ex.contributions.slice(0, 12);
  const maxAbs = Math.max(0.05, ...top.map((d) => Math.abs(d.shap_value)));
  const rawStep = (maxAbs * 1.05) / 2;
  const mag = Math.pow(10, Math.floor(Math.log10(rawStep)));
  const norm = rawStep / mag;
  const tickMult = norm <= 1 ? 1 : norm <= 2 ? 2 : norm <= 2.5 ? 2.5 : norm <= 5 ? 5 : 10;
  const tickStep = tickMult * mag;
  const axisBound = Number((tickStep * 2).toFixed(6));
  const xTicks = [-2, -1, 0, 1, 2].map((i) => Number((i * tickStep).toFixed(6)));
  const tickDecimals = tickStep < 0.01 ? 3 : 2;

  return (
    <div className="space-y-5">
      <section className="surface-card overflow-hidden">
        <div
          className="px-5 py-3.5 flex flex-wrap items-center justify-between gap-2"
          style={{
            backgroundColor: 'var(--color-paper-3)',
            borderBottom: '1px solid var(--color-rule)',
          }}
        >
          <div>
            <h2 className="text-[16px] font-semibold">
              SHAP feature contributions ({result.location.district}, {result.crop}, {result.season})
            </h2>
            <p className="text-xs mt-0.5" style={{ color: 'var(--color-muted)' }}>
              {ex.method}, baseline <span className="mono-num">{formatNum(ex.base_value_t_ha, 3)} t/ha</span> to prediction{' '}
              <span className="mono-num">{formatNum(result.prediction.yield_t_ha, 3)} t/ha</span>
            </p>
          </div>
          <div className="flex items-center gap-4 text-xs">
            <span className="inline-flex items-center gap-1.5">
              <span className="w-3 h-3 rounded-[2px]" style={{ backgroundColor: 'var(--color-green)' }} aria-hidden="true" />
              Raises forecast
            </span>
            <span className="inline-flex items-center gap-1.5">
              <span className="w-3 h-3 rounded-[2px]" style={{ backgroundColor: 'var(--color-danger)' }} aria-hidden="true" />
              Lowers forecast
            </span>
          </div>
        </div>

        <div className="p-5 space-y-5">
          <div className="w-full h-[400px]" aria-label="Diverging horizontal bar chart of SHAP feature contributions">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart
                data={top}
                layout="vertical"
                margin={{ top: 8, right: 24, left: 16, bottom: 8 }}
              >
                <CartesianGrid horizontal={false} stroke="var(--color-rule)" />
                <XAxis
                  type="number"
                  domain={[-axisBound, axisBound]}
                  ticks={xTicks}
                  tickFormatter={(v) => {
                    const num = Number(v);
                    if (Math.abs(num) < 1e-9) return '0';
                    return `${num > 0 ? '+' : ''}${num.toFixed(tickDecimals)}`;
                  }}
                  axisLine={{ stroke: 'var(--color-rule-strong)' }}
                  tickLine={false}
                />
                <YAxis
                  type="category"
                  dataKey="label"
                  width={185}
                  tick={{ fill: 'var(--color-ink-2)', fontSize: 12, fontFamily: 'var(--font-body)' }}
                  axisLine={false}
                  tickLine={false}
                />
                <ReferenceLine x={0} stroke="var(--color-ink-2)" strokeWidth={1} />
                <Tooltip content={<CustomTooltip />} cursor={{ fill: 'var(--color-paper-3)', opacity: 0.6 }} />
                <Bar dataKey="shap_value" maxBarSize={22} isAnimationActive={false}>
                  {top.map((entry) => (
                    <Cell
                      key={entry.feature}
                      fill={entry.shap_value >= 0 ? 'var(--color-green)' : 'var(--color-danger)'}
                      radius={[2, 2, 2, 2]}
                    />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>

          <p className="text-sm leading-relaxed max-w-[78ch]" style={{ color: 'var(--color-ink-2)' }}>
            {ex.summary}
          </p>

          <div
            className="p-3 rounded-[6px] flex items-start gap-2.5 text-xs"
            style={{
              backgroundColor: 'var(--color-paper-3)',
              border: '1px solid var(--color-rule)',
              color: 'var(--color-ink-2)',
            }}
          >
            <Info size={15} strokeWidth={1.75} aria-hidden="true" className="mt-0.5 shrink-0" style={{ color: 'var(--color-muted)' }} />
            <p>{ex.disclaimer}</p>
          </div>
        </div>
      </section>

      <section className="surface-card overflow-hidden">
        <div
          className="px-5 py-3"
          style={{
            backgroundColor: 'var(--color-paper-3)',
            borderBottom: '1px solid var(--color-rule)',
          }}
        >
          <h3 className="text-sm font-semibold">All feature contributions ({ex.contributions.length})</h3>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-sm border-collapse">
            <thead>
              <tr style={{ borderBottom: '1px solid var(--color-rule-strong)', backgroundColor: 'var(--color-paper-2)' }}>
                <th className="py-2.5 px-4 text-left text-[13px] font-medium" style={{ color: 'var(--color-muted)' }}>Feature</th>
                <th className="py-2.5 px-4 text-right text-[13px] font-medium" style={{ color: 'var(--color-muted)' }}>Input value</th>
                <th className="py-2.5 px-4 text-right text-[13px] font-medium" style={{ color: 'var(--color-muted)' }}>SHAP contribution (t/ha)</th>
              </tr>
            </thead>
            <tbody>
              {ex.contributions.map((c) => {
                const pos = c.shap_value >= 0;
                return (
                  <tr key={c.feature} style={{ borderBottom: '1px solid var(--color-rule)' }}>
                    <td className="py-2 px-4 text-[13px]" style={{ color: 'var(--color-ink)' }}>{c.label}</td>
                    <td className="py-2 px-4 text-right mono-num text-[13px]" style={{ color: 'var(--color-ink-2)' }}>{String(c.value)}</td>
                    <td className="py-2 px-4 text-right mono-num text-[13px]" style={{ color: pos ? 'var(--color-green)' : 'var(--color-danger)' }}>
                      {pos ? '+' : ''}{formatNum(c.shap_value, 4)}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
