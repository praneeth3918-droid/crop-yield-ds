import { AlertCircle, CalendarClock, Droplets } from 'lucide-react';
import { formatNum, STAGE_LABELS } from '../lib/format';

export default function IrrigationPlan({ irrigation }) {
  if (!irrigation) return null;
  const isPaddy = irrigation.crop === 'Rice';

  const summaryRows = [
    ['ET0 calculation method', irrigation.et0_method],
    ['Reference ET0 (daily / window)', `${formatNum(irrigation.et0_mm_day, 2)} mm/day (${formatNum(irrigation.et0_season_mm, 1)} mm total)`],
    ['Crop ETc demand', `${formatNum(irrigation.etc_mm, 1)} mm`],
    ...(isPaddy
      ? [
          ['Land prep / puddling', `${formatNum(irrigation.land_prep_mm, 1)} mm`],
          ['Standing ponding depth', `${formatNum(irrigation.ponding_mm, 1)} mm`],
          ['Deep percolation loss', `${formatNum(irrigation.percolation_loss_mm, 1)} mm`],
        ]
      : []),
    ['Effective rainfall (USDA SCS)', `− ${formatNum(irrigation.effective_rainfall_mm, 1)} mm`],
    ['Initial soil moisture credit', `− ${formatNum(irrigation.soil_moisture_credit_mm, 1)} mm`],
    ['Net irrigation requirement', `${formatNum(irrigation.net_requirement_mm, 1)} mm (${formatNum(irrigation.net_m3_per_ha, 0)} m³/ha)`],
    ['Gross requirement', `${formatNum(irrigation.gross_requirement_mm, 1)} mm (${formatNum(irrigation.gross_m3_per_ha, 0)} m³/ha)`],
    ['Total volume for farm area', `${formatNum(irrigation.total_volume_m3, 0)} m³ for ${formatNum(irrigation.area_ha, 2)} ha`],
    ['Application efficiency', `${Math.round(irrigation.efficiency * 100)}% (${irrigation.irrigation_method_label})`],
    ['Soil storage (TAW / RAW)', `${formatNum(irrigation.taw_mm, 0)} mm / ${formatNum(irrigation.raw_mm, 0)} mm`],
  ];

  return (
    <section className="surface-card overflow-hidden" aria-labelledby="irrigation-plan-heading">
      <div
        className="px-5 py-3.5 flex flex-wrap items-center justify-between gap-2"
        style={{
          backgroundColor: 'var(--color-paper-3)',
          borderBottom: '1px solid var(--color-rule)',
        }}
      >
        <div className="flex items-center gap-2">
          <Droplets size={17} strokeWidth={1.75} aria-hidden="true" style={{ color: 'var(--color-water)' }} />
          <h2 id="irrigation-plan-heading" className="text-[16px] font-semibold">
            FAO-56 Irrigation Plan ({STAGE_LABELS[irrigation.growth_stage] || irrigation.growth_stage})
          </h2>
        </div>
        <span
          className="px-2.5 py-1 text-xs font-medium rounded-[6px]"
          style={{
            backgroundColor: 'var(--color-water-soft)',
            color: 'var(--color-water)',
            border: '1px solid var(--color-water)',
          }}
        >
          Independent of predicted yield
        </span>
      </div>

      <div className="p-5 space-y-5">
        {/* Schedule summary strip */}
        <div
          className="grid grid-cols-1 sm:grid-cols-3 gap-4 pb-5"
          style={{ borderBottom: '1px solid var(--color-rule)' }}
        >
          <div className="space-y-1">
            <span className="text-xs font-medium flex items-center gap-1.5" style={{ color: 'var(--color-muted)' }}>
              <CalendarClock size={14} strokeWidth={1.75} aria-hidden="true" />
              Recommended schedule
            </span>
            <p className="mono-num text-xl font-medium" style={{ color: 'var(--color-ink)' }}>
              {irrigation.frequency_days ? `Every ${irrigation.frequency_days} days` : 'Rainfed sufficient'}
            </p>
            <p className="text-xs" style={{ color: 'var(--color-muted)' }}>
              {irrigation.events_count > 0
                ? `${irrigation.events_count} events over ${irrigation.active_days} days`
                : 'Monitor for dry spells'}
            </p>
          </div>
          <div className="space-y-1">
            <span className="text-xs font-medium" style={{ color: 'var(--color-muted)' }}>
              Amount per event (gross)
            </span>
            <p className="mono-num text-xl font-medium" style={{ color: 'var(--color-ink)' }}>
              {formatNum(irrigation.gross_per_event_mm, 1)} mm
            </p>
            <p className="text-xs mono-num" style={{ color: 'var(--color-muted)' }}>
              {formatNum(irrigation.volume_per_event_m3, 0)} m³ per event
            </p>
          </div>
          <div className="space-y-1">
            <span className="text-xs font-medium" style={{ color: 'var(--color-muted)' }}>
              Seasonal total volume
            </span>
            <p className="mono-num text-xl font-medium" style={{ color: 'var(--color-ink)' }}>
              {formatNum(irrigation.total_volume_m3, 0)} m³
            </p>
            <p className="text-xs mono-num" style={{ color: 'var(--color-muted)' }}>
              {formatNum(irrigation.gross_m3_per_ha, 0)} m³/ha × {formatNum(irrigation.area_ha, 2)} ha
            </p>
          </div>
        </div>

        {/* Plain-English rationale */}
        <p className="text-sm leading-relaxed max-w-[78ch]" style={{ color: 'var(--color-ink-2)' }}>
          {irrigation.reason}
        </p>

        {/* Water balance table + growth stage breakdown side-by-side */}
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          <div className="overflow-x-auto">
            <h3 className="text-sm font-semibold mb-2.5">Water balance ledger</h3>
            <table className="w-full text-sm border-collapse" style={{ borderTop: '1px solid var(--color-rule-strong)' }}>
              <tbody>
                {summaryRows.map(([k, v]) => (
                  <tr key={k} style={{ borderBottom: '1px solid var(--color-rule)' }}>
                    <td className="py-2 pr-3 text-[13px]" style={{ color: 'var(--color-muted)' }}>
                      {k}
                    </td>
                    <td className="py-2 text-right mono-num text-[13px]" style={{ color: 'var(--color-ink)' }}>
                      {v}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="overflow-x-auto">
            <h3 className="text-sm font-semibold mb-2.5">Crop coefficient (Kc) by active stage</h3>
            <table className="w-full text-sm border-collapse" style={{ borderTop: '1px solid var(--color-rule-strong)' }}>
              <thead>
                <tr style={{ borderBottom: '1px solid var(--color-rule-strong)', backgroundColor: 'var(--color-paper-3)' }}>
                  <th className="py-2 px-2.5 text-left text-[13px] font-medium" style={{ color: 'var(--color-ink-2)' }}>Stage</th>
                  <th className="py-2 px-2.5 text-right text-[13px] font-medium" style={{ color: 'var(--color-ink-2)' }}>Days</th>
                  <th className="py-2 px-2.5 text-right text-[13px] font-medium" style={{ color: 'var(--color-ink-2)' }}>Kc</th>
                  <th className="py-2 px-2.5 text-right text-[13px] font-medium" style={{ color: 'var(--color-ink-2)' }}>ETc (mm)</th>
                </tr>
              </thead>
              <tbody>
                {(irrigation.stage_breakdown || []).map((st) => (
                  <tr key={st.stage} style={{ borderBottom: '1px solid var(--color-rule)' }}>
                    <td className="py-2 px-2.5 capitalize text-[13px]" style={{ color: 'var(--color-ink)' }}>{st.stage}</td>
                    <td className="py-2 px-2.5 text-right mono-num text-[13px]">{formatNum(st.days, 1)}</td>
                    <td className="py-2 px-2.5 text-right mono-num text-[13px]">{formatNum(st.kc, 2)}</td>
                    <td className="py-2 px-2.5 text-right mono-num text-[13px]">{formatNum(st.etc_mm, 1)}</td>
                  </tr>
                ))}
              </tbody>
            </table>

            <div className="mt-4 space-y-1.5 text-xs" style={{ color: 'var(--color-muted)' }}>
              <p className="font-medium" style={{ color: 'var(--color-ink-2)' }}>Assumptions</p>
              <ul className="list-disc pl-4 space-y-1">
                {(irrigation.assumptions || []).map((a) => (
                  <li key={a}>{a}</li>
                ))}
              </ul>
            </div>
          </div>
        </div>

        {/* Local guidance disclaimer */}
        <div
          className="p-3 rounded-[6px] flex items-start gap-2.5 text-xs"
          style={{
            backgroundColor: 'var(--color-contour-soft)',
            border: '1px solid var(--color-contour)',
            color: 'var(--color-ink)',
          }}
        >
          <AlertCircle size={15} strokeWidth={1.75} aria-hidden="true" className="mt-0.5 shrink-0" style={{ color: 'var(--color-contour)' }} />
          <p>{irrigation.disclaimer}</p>
        </div>
      </div>
    </section>
  );
}
