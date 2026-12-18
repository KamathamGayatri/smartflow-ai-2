import React, { useEffect, useState } from 'react';
import { CheckCircle2, Download, FileSpreadsheet, Filter, ShieldAlert } from 'lucide-react';
import { api } from '../api/client';

export function AnalyticsLogsTab({ overview, onRefreshOverview }) {
  const [filterType, setFilterType] = useState('ALL');
  const [unackedOnly, setUnackedOnly] = useState(false);
  const [incidents, setIncidents] = useState([]);

  const fetchLogs = async () => {
    const res = await api.getIncidents(filterType, unackedOnly);
    setIncidents(res.items || []);
  };

  useEffect(() => {
    fetchLogs();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [filterType, unackedOnly]);

  const handleAck = async (id) => {
    await api.acknowledgeAlert(id);
    await fetchLogs();
    onRefreshOverview();
  };

  const kpis = overview?.kpis || {};
  const breakdown = overview?.vehicle_distribution || [];
  const signalEvents = overview?.signal_events || [];

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 18 }}>
      {/* Summary Strip */}
      <div className="grid-4">
        <div className="card">
          <div className="kpi-label">Total Logged Events</div>
          <div className="kpi-value">{kpis.total_incidents ?? 0}</div>
          <div className="kpi-sub">Persisted in SQLite database</div>
        </div>
        <div className="card">
          <div className="kpi-label">Accidents Detected</div>
          <div className="kpi-value" style={{ color: '#f87171' }}>{kpis.accidents_detected ?? 0}</div>
          <div className="kpi-sub">Automated impact recognition</div>
        </div>
        <div className="card">
          <div className="kpi-label">Early Risk Warnings</div>
          <div className="kpi-value" style={{ color: '#fbbf24' }}>{kpis.risk_warnings ?? 0}</div>
          <div className="kpi-sub">Low TTC / converging vectors</div>
        </div>
        <div className="card">
          <div className="kpi-label">Emergency Dispatches</div>
          <div className="kpi-value" style={{ color: '#34d399' }}>{kpis.emergency_dispatches ?? 0}</div>
          <div className="kpi-sub">Ambulances prioritized</div>
        </div>
      </div>

      {/* Incident & Early Warning Log Table */}
      <div className="card">
        <div className="card-header" style={{ flexWrap: 'wrap' }}>
          <span className="card-title">
            <ShieldAlert size={15} color="#f59e0b" /> Incident, Risk & Emergency Alert Logs
          </span>
          <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap', alignItems: 'center' }}>
            <Filter size={15} color="#64748b" />
            <select
              className="select"
              style={{ width: 'auto', padding: '7px 12px', fontSize: '0.8rem' }}
              value={filterType}
              onChange={(e) => setFilterType(e.target.value)}
            >
              <option value="ALL">All Event Types</option>
              <option value="ACCIDENT">Accidents Only</option>
              <option value="RISK_WARNING">Risk Warnings Only</option>
              <option value="EMERGENCY_VEHICLE">Emergency Vehicles</option>
            </select>
            <button
              type="button"
              className={`btn ${unackedOnly ? 'btn-primary' : 'btn-ghost'}`}
              style={{ padding: '7px 12px', fontSize: '0.8rem' }}
              onClick={() => setUnackedOnly((v) => !v)}
            >
              Unacknowledged Only
            </button>
            <a
              href="/api/analytics/export"
              download="smartflow_ai_2_incident_report.csv"
              className="btn btn-primary"
              style={{ padding: '7px 14px', fontSize: '0.8rem', textDecoration: 'none' }}
            >
              <Download size={15} /> Export CSV Report
            </a>
          </div>
        </div>

        <div style={{ overflowX: 'auto' }}>
          <table className="data-table">
            <thead>
              <tr>
                <th>Time</th>
                <th>Event Type</th>
                <th>Severity</th>
                <th>Location</th>
                <th>Source</th>
                <th>Risk</th>
                <th>Description</th>
                <th>Action</th>
              </tr>
            </thead>
            <tbody>
              {incidents.map((item) => (
                <tr key={item.id}>
                  <td className="mono" style={{ whiteSpace: 'nowrap', color: '#94a3b8' }}>
                    {item.timestamp.replace('T', ' ')}
                  </td>
                  <td>
                    <span
                      className={`pill ${
                        item.event_type === 'ACCIDENT'
                          ? 'pill-critical'
                          : item.event_type === 'EMERGENCY_VEHICLE'
                          ? 'pill-low'
                          : 'pill-moderate'
                      }`}
                    >
                      {item.event_type}
                    </span>
                  </td>
                  <td>{item.severity}</td>
                  <td style={{ fontWeight: 600 }}>{item.location}</td>
                  <td className="mono" style={{ fontSize: '0.76rem', color: '#94a3b8' }}>
                    {item.source_mode}
                  </td>
                  <td className="mono">{item.risk_score}%</td>
                  <td style={{ maxWidth: 340, color: '#cbd5e1' }}>{item.description}</td>
                  <td>
                    {item.acknowledged ? (
                      <span style={{ display: 'inline-flex', alignItems: 'center', gap: 5, color: '#6ee7b7', fontSize: '0.78rem' }}>
                        <CheckCircle2 size={14} /> Acked
                      </span>
                    ) : (
                      <button
                        type="button"
                        className="btn btn-ghost"
                        style={{ padding: '5px 10px', fontSize: '0.75rem' }}
                        onClick={() => handleAck(item.id)}
                      >
                        Acknowledge
                      </button>
                    )}
                  </td>
                </tr>
              ))}
              {incidents.length === 0 && (
                <tr>
                  <td colSpan={8} style={{ textAlign: 'center', color: '#64748b', padding: 24 }}>
                    No records matching the selected filters.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Bottom Analytics: Vehicle Distribution + Signal Preemption Audit */}
      <div className="grid-2">
        <div className="card">
          <div className="card-header">
            <span className="card-title">
              <FileSpreadsheet size={15} color="#38bdf8" /> Detected Vehicle Classification Mix
            </span>
          </div>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
            {breakdown.map((row) => (
              <div key={row.type} style={{ display: 'flex', flexDirection: 'column', gap: 5 }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.82rem' }}>
                  <span>{row.type}</span>
                  <span className="mono" style={{ color: '#94a3b8' }}>
                    {row.count} ({row.pct}%)
                  </span>
                </div>
                <div style={{ height: 8, borderRadius: 999, background: 'rgba(148,163,184,0.12)', overflow: 'hidden' }}>
                  <div
                    style={{
                      width: `${row.pct}%`,
                      height: '100%',
                      borderRadius: 999,
                      background:
                        row.type === 'Ambulances'
                          ? 'linear-gradient(90deg, #059669, #10b981)'
                          : 'linear-gradient(90deg, #0284c7, #38bdf8)',
                    }}
                  />
                </div>
              </div>
            ))}
          </div>
        </div>

        <div className="card">
          <div className="card-header">
            <span className="card-title">Signal Preemption Audit Trail</span>
          </div>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 9, maxHeight: 240, overflowY: 'auto' }}>
            {signalEvents.map((ev) => (
              <div key={ev.id} className="info-row">
                <div>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                    <span className={`pill ${ev.action === 'PREEMPT_GREEN' ? 'pill-low' : 'pill-info'}`}>
                      {ev.action}
                    </span>
                    <strong style={{ fontSize: '0.82rem' }}>{ev.intersection_name}</strong>
                  </div>
                  <div style={{ fontSize: '0.76rem', color: '#94a3b8', marginTop: 4 }}>{ev.reason}</div>
                </div>
                <span className="mono" style={{ fontSize: '0.72rem', color: '#64748b' }}>
                  {ev.timestamp.slice(11, 19)}
                </span>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
