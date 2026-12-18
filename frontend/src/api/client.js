/** HTTP & WebSocket API client for SmartFlow AI 2.0 FastAPI backend. */

async function request(url, options = {}) {
  const res = await fetch(url, options);
  if (!res.ok) {
    let msg = `Request failed (${res.status})`;
    try {
      const err = await res.json();
      msg = err.detail || msg;
    } catch {
      // ignore parse failure
    }
    throw new Error(msg);
  }
  return res.json();
}

export const api = {
  health: () => request('/api/health'),
  getAnalyticsOverview: () => request('/api/analytics/overview'),
  getIncidents: (eventType = 'ALL', unacknowledgedOnly = false) =>
    request(
      `/api/analytics/incidents?event_type=${encodeURIComponent(eventType)}&unacknowledged_only=${unacknowledgedOnly}`
    ),
  acknowledgeAlert: (id) =>
    request(`/api/analytics/alerts/${id}/acknowledge`, { method: 'POST' }),

  getNetwork: () => request('/api/routing/network'),
  predictRoute: (payload) =>
    request('/api/routing/predict', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  toggleEdgeIncident: (edgeId, blocked) =>
    request('/api/routing/edge-incident', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ edge_id: edgeId, blocked }),
    }),

  getSignalsStatus: (tick = true) => request(`/api/signals/status?tick=${tick}`),
  preemptSignals: (nodeIds, active = true, reason = 'Emergency Corridor Priority') =>
    request('/api/signals/preempt', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ node_ids: nodeIds, active, reason }),
    }),

  getVisionSamples: () => request('/api/vision/samples'),
  analyzeSample: (scenario, location) => {
    const fd = new FormData();
    fd.append('scenario', scenario);
    fd.append('location', location);
    return request('/api/vision/analyze-sample', { method: 'POST', body: fd });
  },
  analyzeImage: (file, location, confThreshold = 0.28) => {
    const fd = new FormData();
    fd.append('file', file);
    fd.append('location', location);
    fd.append('conf_threshold', String(confThreshold));
    return request('/api/vision/analyze-image', { method: 'POST', body: fd });
  },
  analyzeVideo: ({ file = null, useSampleVideo = false, location = 'Highway CCTV', confThreshold = 0.28 }) => {
    const fd = new FormData();
    if (file) fd.append('file', file);
    fd.append('use_sample_video', String(useSampleVideo));
    fd.append('location', location);
    fd.append('conf_threshold', String(confThreshold));
    return request('/api/vision/analyze-video', { method: 'POST', body: fd });
  },
  createLiveSocket: (scenario = 'normal_flow') => {
    const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
    return new WebSocket(`${proto}//${window.location.host}/api/vision/ws/live?scenario=${encodeURIComponent(scenario)}`);
  },
};
