const nfMap = new Map();

export function formatNum(value, decimals = 2) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) {
    return '—';
  }
  if (!nfMap.has(decimals)) {
    nfMap.set(
      decimals,
      new Intl.NumberFormat('en-IN', {
        minimumFractionDigits: decimals,
        maximumFractionDigits: decimals,
      })
    );
  }
  return nfMap.get(decimals).format(Number(value));
}

export function roundToStep(value, step = 0.1) {
  if (value === null || value === undefined || value === '' || Number.isNaN(Number(value))) {
    return '';
  }
  const s = Number(step);
  if (!Number.isFinite(s) || s <= 0) return String(value);
  const rounded = Math.round(Number(value) / s) * s;
  const stepStr = String(s);
  const decimals = stepStr.includes('.') ? stepStr.split('.')[1].length : 0;
  return Number(rounded.toFixed(decimals)).toString();
}

export function formatDateTime(isoString) {
  if (!isoString) return '—';
  try {
    return new Intl.DateTimeFormat('en-IN', {
      dateStyle: 'medium',
      timeStyle: 'short',
    }).format(new Date(isoString));
  } catch {
    return String(isoString);
  }
}

export function getRiskStyles(level) {
  if (level === 'High') {
    return {
      bg: 'var(--color-danger-soft)',
      fg: 'var(--color-danger)',
      border: 'var(--color-danger)',
    };
  }
  if (level === 'Moderate') {
    return {
      bg: 'var(--color-contour-soft)',
      fg: 'var(--color-contour)',
      border: 'var(--color-contour)',
    };
  }
  return {
    bg: 'var(--color-green-soft)',
    fg: 'var(--color-green)',
    border: 'var(--color-green)',
  };
}

export const STAGE_LABELS = {
  full_season: 'Full season',
  initial: 'Initial (sowing / establishment)',
  development: 'Development (vegetative)',
  mid: 'Mid-season (flowering / grain fill)',
  late: 'Late season (maturity)',
};

export const SCENARIO_LABELS = {
  sowing_default: 'Sowing default',
  dry: 'Dry (20th pct)',
  normal: 'Normal (50th pct)',
  wet: 'Wet (80th pct)',
  custom: 'Custom',
};
