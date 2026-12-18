import React, { useEffect, useState } from 'react';
import { Ambulance, Navigation, RotateCcw, Route, Siren, TrafficCone } from 'lucide-react';
import { api } from '../api/client';
import { RoadNetworkMap } from './RoadNetworkMap';

export function RoutingSignalsTab({ network, onNetworkUpdate }) {
  const [source, setSource] = useState('N1');
  const [destination, setDestination] = useState('N11');
  const [algorithm, setAlgorithm] = useState('astar');
  const [weather, setWeather] = useState('Clear');
  const [hour, setHour] = useState(18);
  const [emergencyMode, setEmergencyMode] = useState(true);
  const [routeResult, setRouteResult] = useState(null);
  const [signals, setSignals] = useState([]);
  const [loading, setLoading] = useState(false);

  const computeRoute = async (autoPreempt = false) => {
    setLoading(true);
    try {
      const res = await api.predictRoute({
        source,
        destination,
        algorithm,
        weather,
        hour,
        emergency_mode: emergencyMode,
        auto_preempt_signals: autoPreempt,
      });
      setRouteResult(res);
      await onNetworkUpdate();
      const sigRes = await api.getSignalsStatus(false);
      setSignals(sigRes.signals || []);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    computeRoute(false);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    const timer = setInterval(async () => {
      try {
        const res = await api.getSignalsStatus(true);
        setSignals(res.signals || []);
      } catch {
        // ignore transient poll error
      }
    }, 1000);
    return () => clearInterval(timer);
  }, []);

  const handleToggleEdge = async (edge) => {
    await api.toggleEdgeIncident(edge.id, !edge.accident_blocked);
    await computeRoute(false);
  };

  const handlePreemptCorridor = async (active) => {
    const path = routeResult?.primary_route?.path || ['N1', 'N2', 'N3', 'N4'];
    await api.preemptSignals(
      path,
      active,
      active ? 'Emergency Vehicle Green Wave Activated' : 'Normal Adaptive Signal Cycle Restored'
    );
    await onNetworkUpdate();
    const sigRes = await api.getSignalsStatus(false);
    setSignals(sigRes.signals || []);
  };

  const primary = routeResult?.primary_route;
  const alt = routeResult?.alternative_route;

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 18 }}>
      {/* Optimizer Control Bar */}
      <div className="card">
        <div className="control-bar">
          <div className="field">
            <label>Origin Node</label>
            <select className="select" value={source} onChange={(e) => setSource(e.target.value)}>
              {(network?.nodes || []).map((n) => (
                <option key={n.id} value={n.id}>
                  {n.name} ({n.id})
                </option>
              ))}
            </select>
          </div>
          <div className="field">
            <label>Destination Node</label>
            <select className="select" value={destination} onChange={(e) => setDestination(e.target.value)}>
              {(network?.nodes || []).map((n) => (
                <option key={n.id} value={n.id}>
                  {n.name} ({n.id})
                </option>
              ))}
            </select>
          </div>
          <div className="field" style={{ maxWidth: 150 }}>
            <label>Algorithm</label>
            <select className="select" value={algorithm} onChange={(e) => setAlgorithm(e.target.value)}>
              <option value="astar">A* Search</option>
              <option value="dijkstra">Dijkstra</option>
            </select>
          </div>
          <div className="field" style={{ maxWidth: 140 }}>
            <label>Weather</label>
            <select className="select" value={weather} onChange={(e) => setWeather(e.target.value)}>
              <option value="Clear">Clear</option>
              <option value="Cloudy">Cloudy</option>
              <option value="Rain">Rain</option>
              <option value="Fog">Fog</option>
              <option value="Storm">Storm</option>
            </select>
          </div>
          <div className="field" style={{ maxWidth: 130 }}>
            <label>Hour ({hour}:00)</label>
            <input
              type="range"
              min="0"
              max="23"
              value={hour}
              onChange={(e) => setHour(Number(e.target.value))}
            />
          </div>
          <div className="field" style={{ maxWidth: 175 }}>
            <label>Emergency Priority</label>
            <button
              type="button"
              className={`btn ${emergencyMode ? 'btn-emergency' : 'btn-ghost'}`}
              onClick={() => setEmergencyMode((v) => !v)}
            >
              <Ambulance size={15} /> {emergencyMode ? 'Priority ON' : 'Standard'}
            </button>
          </div>
          <button
            type="button"
            className="btn btn-primary"
            style={{ height: 42 }}
            onClick={() => computeRoute(emergencyMode)}
            disabled={loading}
          >
            <Route size={16} /> {loading ? 'Computing...' : 'Optimize Route'}
          </button>
        </div>
      </div>

      {/* Interactive Map + Route Breakdown */}
      <div className="grid-12">
        <div className="card col-8">
          <div className="card-header">
            <span className="card-title">
              <Navigation size={15} color="#38bdf8" /> City Road Network & Emergency Corridor Map
            </span>
            <span style={{ fontSize: '0.75rem', color: '#94a3b8' }}>
              Click any road segment to simulate/clear an accident block
            </span>
          </div>
          <RoadNetworkMap
            network={network}
            primaryPath={primary?.path || []}
            alternativePath={alt?.path || []}
            emergencyMode={emergencyMode}
            onToggleEdgeIncident={handleToggleEdge}
          />
        </div>

        <div className="card col-4" style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
          <div className="card-header" style={{ marginBottom: 2 }}>
            <span className="card-title">Route Comparison</span>
            <span className="pill pill-info">{routeResult?.algorithm || 'ASTAR'}</span>
          </div>

          <div className="info-row" style={{ flexDirection: 'column', alignItems: 'flex-start', gap: 6, borderColor: 'rgba(16, 185, 129, 0.35)' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', width: '100%' }}>
              <span className="pill pill-low">Primary Optimal Path</span>
              <span className="mono" style={{ fontWeight: 700, color: '#6ee7b7' }}>
                {primary ? `${primary.estimated_time_min} min` : '—'}
              </span>
            </div>
            <div style={{ fontSize: '0.84rem', fontWeight: 600, lineHeight: 1.45 }}>
              {primary?.path_names?.join(' → ') || '—'}
            </div>
            <div style={{ fontSize: '0.75rem', color: '#94a3b8' }}>
              {primary ? `${primary.total_distance_km} km • Avg Congestion ${primary.avg_congestion_pct}% • Delay +${primary.delay_min} min` : ''}
            </div>
          </div>

          <div className="info-row" style={{ flexDirection: 'column', alignItems: 'flex-start', gap: 6 }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', width: '100%' }}>
              <span className="pill pill-moderate">Alternative Backup</span>
              <span className="mono" style={{ fontWeight: 700, color: '#cbd5e1' }}>
                {alt ? `${alt.estimated_time_min} min` : '—'}
              </span>
            </div>
            <div style={{ fontSize: '0.81rem', color: '#cbd5e1', lineHeight: 1.45 }}>
              {alt?.path_names?.join(' → ') || '—'}
            </div>
            <div style={{ fontSize: '0.74rem', color: '#64748b' }}>
              {alt ? `${alt.total_distance_km} km • Avg Congestion ${alt.avg_congestion_pct}%` : ''}
            </div>
          </div>

          <div style={{ display: 'flex', gap: 10, marginTop: 'auto' }}>
            <button type="button" className="btn btn-emergency" style={{ flex: 1 }} onClick={() => handlePreemptCorridor(true)}>
              <Siren size={15} /> Activate Green Wave
            </button>
            <button type="button" className="btn btn-ghost" onClick={() => handlePreemptCorridor(false)}>
              <RotateCcw size={15} /> Restore
            </button>
          </div>
        </div>
      </div>

      {/* Live 12-Junction Traffic Signal Priority Simulator */}
      <div className="card">
        <div className="card-header">
          <span className="card-title">
            <TrafficCone size={15} color="#10b981" /> Live Traffic Signal Priority Simulator (12 Intersections)
          </span>
          <span style={{ fontSize: '0.76rem', color: '#94a3b8' }}>
            Real-time 1s adaptive countdown • Emergency Green Wave preemption
          </span>
        </div>

        <div className="grid-4">
          {signals.map((sig) => (
            <div key={sig.id} className={`signal-card ${sig.preempted ? 'preempted' : ''}`}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                <span style={{ fontWeight: 700, fontSize: '0.85rem' }}>
                  {sig.id} · {sig.name}
                </span>
                <span className="mono" style={{ fontSize: '0.76rem', color: '#94a3b8' }}>
                  {sig.countdown_sec}s
                </span>
              </div>

              <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.78rem' }}>
                <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}>
                  <span className={`light-dot ${sig.ew_phase === 'GREEN' ? 'light-green' : 'light-red'}`} />
                  E-W: <strong>{sig.ew_phase}</strong>
                </span>
                <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}>
                  <span className={`light-dot ${sig.ns_phase === 'GREEN' ? 'light-green' : 'light-red'}`} />
                  N-S: <strong>{sig.ns_phase}</strong>
                </span>
              </div>

              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', fontSize: '0.72rem', color: '#64748b' }}>
                <span>Queue: {sig.queue_vehicles} veh</span>
                {sig.preempted ? (
                  <span className="pill pill-low">GREEN WAVE</span>
                ) : (
                  <span>Adaptive Cycle</span>
                )}
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
