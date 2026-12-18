import React from 'react';

export function RiskGauge({ value = 0, label = 'CONGESTION', mode = 'congestion' }) {
  const clamped = Math.max(0, Math.min(100, Number(value) || 0));
  const radius = 58;
  const circumference = 2 * Math.PI * radius;
  const offset = circumference - (clamped / 100) * circumference;

  let stroke = '#10b981';
  let status = 'Low';
  if (clamped >= 75) {
    stroke = '#ef4444';
    status = mode === 'risk' ? 'Critical' : 'High';
  } else if (clamped >= 45) {
    stroke = '#f59e0b';
    status = 'Medium';
  } else if (clamped >= 25) {
    stroke = '#38bdf8';
    status = 'Low';
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 16 }}>
      <div style={{ position: 'relative', width: 156, height: 156 }}>
        <svg width="156" height="156" viewBox="0 0 156 156" style={{ transform: 'rotate(-90deg)' }}>
          <circle
            cx="78"
            cy="78"
            r={radius}
            fill="none"
            stroke="rgba(148, 163, 184, 0.14)"
            strokeWidth="12"
          />
          <circle
            cx="78"
            cy="78"
            r={radius}
            fill="none"
            stroke={stroke}
            strokeWidth="12"
            strokeLinecap="round"
            strokeDasharray={circumference}
            strokeDashoffset={offset}
            style={{ transition: 'stroke-dashoffset 0.55s ease, stroke 0.3s ease' }}
          />
        </svg>
        <div
          style={{
            position: 'absolute',
            inset: 0,
            display: 'flex',
            flexDirection: 'column',
            alignItems: 'center',
            justifyContent: 'center',
          }}
        >
          <span style={{ fontSize: '1.85rem', fontWeight: 800 }}>{Math.round(clamped)}%</span>
          <span style={{ fontSize: '0.68rem', letterSpacing: '0.08em', color: '#94a3b8', fontWeight: 700 }}>
            {label}
          </span>
        </div>
      </div>

      <div style={{ textAlign: 'center' }}>
        <div style={{ fontSize: '0.7rem', color: '#64748b', fontWeight: 700, letterSpacing: '0.08em', marginBottom: 8 }}>
          TRAFFIC STATUS
        </div>
        <div style={{ display: 'flex', gap: 8, justifyContent: 'center' }}>
          {['Low', 'Medium', mode === 'risk' ? 'Critical' : 'High'].map((tier) => {
            const active = status === tier;
            return (
              <span
                key={tier}
                style={{
                  padding: '4px 12px',
                  borderRadius: 999,
                  fontSize: '0.75rem',
                  fontWeight: 700,
                  border: active ? `1px solid ${stroke}` : '1px solid rgba(148,163,184,0.16)',
                  background: active ? `${stroke}22` : 'rgba(15, 23, 42, 0.5)',
                  color: active ? '#f8fafc' : '#64748b',
                }}
              >
                {tier}
              </span>
            );
          })}
        </div>
      </div>
    </div>
  );
}

export function TrafficTrendChart({ data = [] }) {
  const points = data.length
    ? data
    : [
        { hour: '6 AM', congestion: 20 },
        { hour: '9 AM', congestion: 66 },
        { hour: '12 PM', congestion: 42 },
        { hour: '3 PM', congestion: 38 },
        { hour: '6 PM', congestion: 82 },
        { hour: '9 PM', congestion: 31 },
      ];

  const W = 620;
  const H = 220;
  const padL = 44;
  const padR = 20;
  const padT = 18;
  const padB = 34;
  const innerW = W - padL - padR;
  const innerH = H - padT - padB;

  const coords = points.map((p, idx) => {
    const x = padL + (idx / Math.max(1, points.length - 1)) * innerW;
    const y = padT + innerH - (Math.min(100, Math.max(0, p.congestion)) / 100) * innerH;
    return { ...p, x, y };
  });

  const buildSmoothPath = (pts) => {
    if (pts.length < 2) return '';
    let d = `M ${pts[0].x} ${pts[0].y}`;
    for (let i = 0; i < pts.length - 1; i++) {
      const p0 = pts[i];
      const p1 = pts[i + 1];
      const cx = (p0.x + p1.x) / 2;
      d += ` C ${cx} ${p0.y}, ${cx} ${p1.y}, ${p1.x} ${p1.y}`;
    }
    return d;
  };

  const linePath = buildSmoothPath(coords);
  const areaPath = `${linePath} L ${coords[coords.length - 1].x} ${padT + innerH} L ${coords[0].x} ${padT + innerH} Z`;

  return (
    <svg viewBox={`0 0 ${W} ${H}`} style={{ width: '100%', height: 'auto', display: 'block' }}>
      <defs>
        <linearGradient id="trendFill" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor="#38bdf8" stopOpacity="0.34" />
          <stop offset="100%" stopColor="#0ea5e9" stopOpacity="0.01" />
        </linearGradient>
      </defs>

      {[0, 20, 40, 60, 80, 100].map((tick) => {
        const y = padT + innerH - (tick / 100) * innerH;
        return (
          <g key={tick}>
            <line
              x1={padL}
              y1={y}
              x2={W - padR}
              y2={y}
              stroke="rgba(148, 163, 184, 0.12)"
              strokeDasharray="3 4"
            />
            <text x={padL - 8} y={y + 4} textAnchor="end" fontSize="10.5" fill="#64748b">
              {tick}%
            </text>
          </g>
        );
      })}

      <path d={areaPath} fill="url(#trendFill)" />
      <path d={linePath} fill="none" stroke="#38bdf8" strokeWidth="3" strokeLinecap="round" />

      {coords.map((pt) => (
        <g key={pt.hour}>
          <circle cx={pt.x} cy={pt.y} r="4.5" fill="#0b172c" stroke="#38bdf8" strokeWidth="2.5" />
          <text x={pt.x} y={H - 10} textAnchor="middle" fontSize="11" fill="#94a3b8">
            {pt.hour}
          </text>
        </g>
      ))}
    </svg>
  );
}
