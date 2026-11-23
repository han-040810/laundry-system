const API_BASE = '/api';

async function apiRequest(path, options = {}) {
  const response = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers: { 'Content-Type': 'application/json', ...(options.headers || {}) }
  });
  const data = response.status === 204 ? null : await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.detail || data.message || `請求失敗（${response.status}）`);
  return data;
}

const api = {
  machines: () => apiRequest('/machines'),
  start: (id, bed, duration) => apiRequest(`/machines/${encodeURIComponent(id)}/start`, { method: 'POST', body: JSON.stringify({ bed_no: bed, duration_minutes: duration }) }),
  release: (id, token) => apiRequest(`/machines/${encodeURIComponent(id)}/release`, { method: 'POST', headers: { 'X-Operation-Token': token } }),
  fastForward: (id, token) => apiRequest(`/machines/${encodeURIComponent(id)}/fast-forward`, { method: 'POST', headers: { 'X-Operation-Token': token } }),
  joinQueue: (id, bed) => apiRequest('/queues', { method: 'POST', body: JSON.stringify({ machine_id: id, bed_no: bed }) }),
  cancelQueue: (id, token) => apiRequest(`/queues/${id}`, { method: 'DELETE', headers: { 'X-Operation-Token': token } }),
  events: (after) => apiRequest(`/machines/events?after=${after}`)
};
