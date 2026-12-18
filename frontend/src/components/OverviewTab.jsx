import React, { useEffect, useRef, useState } from 'react';
import {
  Activity,
  AlertTriangle,
  Ambulance,
  ArrowRight,
  Car,
  Clock,
  CloudSun,
  Navigation,
  Radio,
  ShieldAlert,
  Siren,
  Sparkles,
  Zap,
} from 'lucide-react';
import { api } from '../api/client';
import { RiskGauge, TrafficTrendChart } from './Charts';

export function OverviewTab({ overview, network, onRefreshOverview, onNavigate }) {
  const [source, setSource] = useState('N1');
  const [destination, setDestination] = useState('N4');
  const [weather, setWeather] = useState('Clear');
  const [emergencyMode, setEmergencyMode] = useState(false);
  const [prediction, setPrediction] = useState(null);
  const [predicting, setPredicting] = useState(false);

  const [liveScenario, setLiveScenario] = useState('near_miss_risk');
  const [liveData, setLiveData] = useState(null);
  const wsRef = useRef(null);

  useEffect(() => {
    let active = true;
    const ws = api.createLiveSocket(liveScenario);
    wsRef.current = ws;

    ws.onmessage = (evt) => {
      if (!active) return;
      try {
        setLiveData(JSON.parse(evt.data));
      } catch {
        // ignore malformed frame
      }
    };

    return () => {
      active = false;
      if (ws.readyState === WebSocket.OPEN || ws.readyState === WebSocket.CONNECTING) {
        ws.close();
      }
    };
  }, [liveScenario]);

  const runQuickPrediction = async () => {
    setPredicting(true);
    try {
      const res = await api.predictRoute({
        source,
        destination,
        algorithm: 'astar',
        weather,
        hour: 18,
        emergency_mode: emergencyMode,
        auto_preempt_signals: emergencyMode,
      });
      setPrediction(res);
      onRefreshOverview();
    } finally {
      setPredicting(false);
    }
  };

  useEffect(() => {
    runQuickPrediction();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const kpis = overview?.kpis || {};
  const liveAnalysis = liveData?.analysis;
  const primary = prediction?.primary_route;
  const cityMetrics = overview?.smart_city_metrics || {};

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 18 }}>
      {/* Route & Priority Quick Control Bar */}
      <div className="card">
        <div className="control-bar">
          <div className="field">
            <label>Source Location</label>
            <select className="select" value={source} onChange={(e) => setSource(e.target.value)}>
              {(network?.nodes || []).map((n) => (
                <option key={n.id} value={n.id}>
                  {n.name} ({n.id})
                </option>
              ))}
            </select>
          </div>

          <div className="field">
            <label>Destination Location</label>
            <select className="select" value={destination} onChange={(e) => setDestination(e.target.value)}>
              {(network?.nodes || []).map((n) => (
                <option key={n.id} value={n.id}>
                  {n.name} ({n.id})
                </option>
              ))}
            </select>
          </div>

          <div className="field" style={{ maxWidth: 165 }}>
            <label>Weather Condition</label>
            <select className="select" value={weather} onChange={(e) => setWeather(e.target.value)}>
              <option value="Clear">Clear</option>
              <option value="Cloudy">Cloudy</option>
              <option value="Rain">Rain</option>
              <option value="Fog">Fog</option>
              <option value="Storm">Storm</option>
            </select>
          </div>

          <div className="field" style={{ maxWidth: 210 }}>
            <label>Dispatch Mode</label>
            <button
              type="button"
              className={`btn ${emergencyMode ? 'btn-emergency' : 'btn-ghost'}`}
              style={{ width: '100%', justifyContent: 'space-between' }}
              onClick={() => setEmergencyMode((v) => !v)}
            >
              <span style={{ display: 'inline-flex', alignItems: 'center', gap: 7 }}>
                <Siren size={16} />
                {emergencyMode ? 'Ambulance Priority' : 'Standard Traffic'}
              </span>
              <span className="pill pill-info">{emergencyMode ? 'ON' : 'OFF'}</span>
            </button>
          </div>

          <button
            type="button"
            className={`btn ${emergencyMode ? 'btn-emergency' : 'btn-primary'}`}
            onClick={runQuickPrediction}
            disabled={predicting}
            style={{ height: 42, minWidth: 175 }}
          >
            <Zap size={16} />
            {predicting ? 'Optimizing...' : emergencyMode ? 'Dispatch Priority' : 'Predict & Optimize'}
          </button>
        </div>
      </div>

      {/* Top 4 KPI Cards */}
      <div className="grid-4">
        <div className="card kpi-card">
          <div>
            <div className="kpi-label">Vehicles Detected</div>
            <div className="kpi-value">{liveAnalysis ? liveAnalysis.vehicles_count : '—'}</div>
            <div className="kpi-sub">Live AI vision tracking</div>
          </div>
          <div className="kpi-icon icon-blue">
            <Car size={20} />
          </div>
        </div>

        <div className="card kpi-card">
          <div>
            <div className="kpi-label">Accident Risk Index</div>
            <div className="kpi-value" style={{ color: (liveAnalysis?.risk_score || 0) >= 70 ? '#fbbf24' : '#f1f5f9' }}>
              {liveAnalysis ? `${liveAnalysis.risk_score}%` : '—'}
            </div>
            <div className="kpi-sub">
              {liveAnalysis?.accident_detected
                ? 'CRITICAL: Collision detected'
                : `Status: ${liveAnalysis?.risk_level || 'Monitoring'}`}
            </div>
          </div>
          <div className="kpi-icon icon-amber">
            <ShieldAlert size={20} />
          </div>
        </div>

        <div className="card kpi-card">
          <div>
            <div className="kpi-label">Estimated Delay</div>
            <div className="kpi-value">{primary ? `${primary.delay_min} min` : '—'}</div>
            <div className="kpi-sub">
              {primary ? `ETA ${primary.estimated_time_min} min (${primary.total_distance_km} km)` : 'On suggested route'}
            </div>
          </div>
          <div className="kpi-icon icon-rose">
            <Clock size={20} />
          </div>
        </div>

        <div className="card kpi-card">
          <div>
            <div className="kpi-label">Emergency & Signal Priority</div>
            <div className="kpi-value">{kpis.active_green_waves ?? 0} Nodes</div>
            <div className="kpi-sub">
              {liveAnalysis?.emergency_detected
                ? 'Ambulance active in live feed'
                : `${kpis.unacknowledged_alerts ?? 0} pending incident alerts`}
            </div>
          </div>
          <div className="kpi-icon icon-emerald">
            <Ambulance size={20} />
          </div>
        </div>
      </div>

      {/* Live Camera + Congestion Gauge + Traffic Trend */}
      <div className="grid-12">
        <div className="card col-5" style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
          <div className="card-header" style={{ marginBottom: 4 }}>
            <span className="card-title">
              <Radio size={15} color="#38bdf8" /> Live AI Camera Monitor
            </span>
            <select
              className="select"
              style={{ width: 'auto', padding: '5px 10px', fontSize: '0.78rem' }}
              value={liveScenario}
              onChange={(e) => setLiveScenario(e.target.value)}
            >
              <option value="normal_flow">CAM-01 Normal Flow</option>
              <option value="near_miss_risk">CAM-02 Collision Risk Warning</option>
              <option value="collision_incident">CAM-03 Accident Detected</option>
              <option value="ambulance_corridor">CAM-04 Ambulance Priority</option>
            </select>
          </div>

          <div className="vision-frame-wrap">
            {liveData?.frame ? (
              <img src={liveData.frame} alt="Live AI Traffic Feed" />
            ) : (
              <div style={{ color: '#64748b', fontSize: '0.85rem' }}>Connecting live YOLOv8 + Risk stream...</div>
            )}
          </div>

          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8 }}>
            <div style={{ fontSize: '0.78rem', color: '#94a3b8' }}>
              {liveAnalysis?.accident_detected ? (
                <span style={{ color: '#fca5a5', fontWeight: 700 }}>
                  Collision Detected ({liveAnalysis.accident_severity}) — Alert Logged
                </span>
              ) : liveAnalysis?.emergency_detected ? (
                <span style={{ color: '#6ee7b7', fontWeight: 700 }}>
                  Ambulance Identified — Green Wave Ready
                </span>
              ) : liveAnalysis?.early_warnings?.length ? (
                <span style={{ color: '#fcd34d', fontWeight: 600 }}>
                  {liveAnalysis.early_warnings[0].message}
                </span>
              ) : (
                'Vehicle trajectories & TTC spacing nominal.'
              )}
            </div>
            <button type="button" className="btn btn-ghost" style={{ padding: '6px 12px', fontSize: '0.76rem' }} onClick={() => onNavigate('vision')}>
              Open Vision Lab <ArrowRight size={14} />
            </button>
          </div>
        </div>

        <div className="card col-3" style={{ display: 'flex', flexDirection: 'column', justifyContent: 'space-between' }}>
          <div className="card-header">
            <span className="card-title">Congestion Level</span>
            <span className="pill pill-info">{weather}</span>
          </div>
          <RiskGauge
            value={primary ? primary.avg_congestion_pct : kpis.network_congestion_pct || 0}
            label="CONGESTION"
          />
          <div style={{ fontSize: '0.76rem', color: '#64748b', textAlign: 'center', marginTop: 8 }}>
            Live AI Risk Score: <strong style={{ color: '#e2e8f0' }}>{liveAnalysis?.risk_score ?? 0}%</strong>
          </div>
        </div>

        <div className="card col-4">
          <div className="card-header">
            <span className="card-title">Traffic Trend Analysis</span>
            <span style={{ fontSize: '0.74rem', color: '#38bdf8', fontWeight: 600 }}>24H Forecast</span>
          </div>
          <TrafficTrendChart data={prediction?.hourly_trend || []} />
        </div>
      </div>

      {/* AI Recommendation + Route Information + Live Alerts */}
      <div className="grid-12">
        <div className="card col-4" style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
          <div className="card-header" style={{ marginBottom: 4 }}>
            <span className="card-title">
              <Sparkles size={15} color="#38bdf8" /> AI Recommendation
            </span>
          </div>
          <div className="info-row" style={{ flexDirection: 'column', alignItems: 'flex-start', gap: 4 }}>
            <span style={{ fontSize: '0.72rem', color: '#64748b', fontWeight: 700 }}>SUGGESTED CORRIDOR</span>
            <span style={{ fontSize: '0.86rem', color: '#e2e8f0', lineHeight: 1.45 }}>
              {prediction?.recommendation || 'Run prediction to compute optimal route.'}
            </span>
          </div>
          <div className="info-row">
            <div>
              <div style={{ fontSize: '0.72rem', color: '#64748b', fontWeight: 700 }}>EXPECTED DELAY</div>
              <div style={{ fontSize: '0.92rem', fontWeight: 700, marginTop: 2 }}>
                {primary ? `${primary.delay_min} min (vs ${primary.baseline_time_min} min free-flow)` : '—'}
              </div>
            </div>
            <Clock size={18} color="#f59e0b" />
          </div>
          <div className="info-row">
            <div>
              <div style={{ fontSize: '0.72rem', color: '#64748b', fontWeight: 700 }}>WEATHER IMPACT</div>
              <div style={{ fontSize: '0.92rem', fontWeight: 700, marginTop: 2 }}>{weather} Conditions</div>
            </div>
            <CloudSun size={18} color="#38bdf8" />
          </div>
        </div>

        <div className="card col-4" style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
          <div className="card-header" style={{ marginBottom: 4 }}>
            <span className="card-title">
              <Navigation size={15} color="#10b981" /> Route Information
            </span>
            <button type="button" className="btn btn-ghost" style={{ padding: '4px 10px', fontSize: '0.74rem' }} onClick={() => onNavigate('routing')}>
              Map View
            </button>
          </div>
          <div className="info-row">
            <div>
              <div style={{ fontSize: '0.72rem', color: '#64748b', fontWeight: 700 }}>SOURCE</div>
              <div style={{ fontSize: '0.92rem', fontWeight: 600 }}>{primary?.path_names?.[0] || '—'}</div>
            </div>
          </div>
          <div className="info-row">
            <div>
              <div style={{ fontSize: '0.72rem', color: '#64748b', fontWeight: 700 }}>DESTINATION</div>
              <div style={{ fontSize: '0.92rem', fontWeight: 600 }}>
                {primary?.path_names?.[primary.path_names.length - 1] || '—'}
              </div>
            </div>
          </div>
          <div className="info-row" style={{ borderColor: 'rgba(56, 189, 248, 0.28)' }}>
            <div>
              <div style={{ fontSize: '0.72rem', color: '#38bdf8', fontWeight: 700 }}>RECOMMENDED PATH (A*)</div>
              <div style={{ fontSize: '0.84rem', fontWeight: 600, marginTop: 3 }}>
                {primary?.path_names?.join(' → ') || '—'}
              </div>
            </div>
          </div>
        </div>

        <div className="card col-4" style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
          <div className="card-header" style={{ marginBottom: 4 }}>
            <span className="card-title">
              <AlertTriangle size={15} color="#f59e0b" /> Recent Early Warnings & Alerts
            </span>
            <button type="button" className="btn btn-ghost" style={{ padding: '4px 10px', fontSize: '0.74rem' }} onClick={() => onNavigate('analytics')}>
              View All
            </button>
          </div>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 8, maxHeight: 205, overflowY: 'auto' }}>
            {(overview?.recent_alerts || []).slice(0, 4).map((alert) => (
              <div key={alert.id} className="info-row" style={{ padding: '9px 12px' }}>
                <div style={{ minWidth: 0 }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 3 }}>
                    <span
                      className={`pill ${
                        alert.event_type === 'ACCIDENT'
                          ? 'pill-critical'
                          : alert.event_type === 'EMERGENCY_VEHICLE'
                          ? 'pill-low'
                          : 'pill-moderate'
                      }`}
                    >
                      {alert.event_type.replace('_', ' ')}
                    </span>
                    <span style={{ fontSize: '0.72rem', color: '#64748b' }} className="mono">
                      {alert.timestamp.slice(11, 19)}
                    </span>
                  </div>
                  <div style={{ fontSize: '0.8rem', color: '#cbd5e1', whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>
                    {alert.location} — {alert.description}
                  </div>
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* Smart City Analytics Strip */}
      <div className="card">
        <div className="card-header">
          <span className="card-title">
            <Activity size={15} color="#38bdf8" /> Smart City Analytics
          </span>
          <span style={{ fontSize: '0.76rem', color: '#64748b' }}>Real-time network telemetry</span>
        </div>
        <div className="grid-4">
          <div className="info-row">
            <div>
              <div style={{ fontSize: '0.72rem', color: '#64748b', fontWeight: 700 }}>AVERAGE TRAFFIC</div>
              <div style={{ fontSize: '1.05rem', fontWeight: 700, marginTop: 3 }}>
                {cityMetrics.average_traffic_flow || '1,420 veh/hr'}
              </div>
            </div>
          </div>
          <div className="info-row">
            <div>
              <div style={{ fontSize: '0.72rem', color: '#64748b', fontWeight: 700 }}>PEAK TRAFFIC HOUR</div>
              <div style={{ fontSize: '1.05rem', fontWeight: 700, marginTop: 3 }}>
                {cityMetrics.peak_traffic_hour || '5:30 PM – 7:00 PM'}
              </div>
            </div>
          </div>
          <div className="info-row">
            <div>
              <div style={{ fontSize: '0.72rem', color: '#64748b', fontWeight: 700 }}>TRAFFIC DENSITY</div>
              <div style={{ fontSize: '1.05rem', fontWeight: 700, marginTop: 3 }}>
                {cityMetrics.traffic_density || '31.4 veh/km'}
              </div>
            </div>
          </div>
          <div className="info-row">
            <div>
              <div style={{ fontSize: '0.72rem', color: '#64748b', fontWeight: 700 }}>ROAD UTILIZATION</div>
              <div style={{ fontSize: '1.05rem', fontWeight: 700, marginTop: 3 }}>
                {cityMetrics.road_utilization || '64.2%'}
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
