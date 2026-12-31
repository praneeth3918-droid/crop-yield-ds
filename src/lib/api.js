const API_BASE = (import.meta.env.VITE_API_BASE_URL || '').replace(/\/$/, '');

async function requestJson(path, options = {}) {
  const url = `${API_BASE}${path}`;
  const res = await fetch(url, {
    headers: {
      'Content-Type': 'application/json',
      ...(options.headers || {}),
    },
    ...options,
  });

  let body = null;
  try {
    body = await res.json();
  } catch {
    body = null;
  }

  if (!res.ok) {
    const detail =
      (body && typeof body.detail === 'string' && body.detail) ||
      (body && Array.isArray(body.detail) && body.detail.map((d) => d.msg).join('; ')) ||
      `Request failed with status ${res.status}`;
    const err = new Error(detail);
    err.status = res.status;
    throw err;
  }
  return body;
}

export function fetchHealth() {
  return requestJson('/api/health');
}

export function fetchReference() {
  return requestJson('/api/reference');
}

export function fetchMetrics() {
  return requestJson('/api/metrics');
}

export function postPredict(payload) {
  return requestJson('/api/predict', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function postScenarios(payload) {
  return requestJson('/api/scenarios', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}
