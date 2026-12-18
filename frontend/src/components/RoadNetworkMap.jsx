import React from 'react';

export function RoadNetworkMap({
  network,
  primaryPath = [],
  alternativePath = [],
  emergencyMode = false,
  onToggleEdgeIncident,
}) {
  if (!network) {
    return (
      <div style={{ padding: 40, textAlign: 'center', color: '#64748b' }}>
        Loading city road network topology...
      </div>
    );
  }

  const nodeMap = Object.fromEntries((network.nodes || []).map((n) => [n.id, n]));

  const isEdgeInPath = (edge, path) => {
    for (let i = 0; i < path.length - 1; i++) {
      const a = path[i];
      const b = path[i + 1];
      if ((edge.u === a && edge.v === b) || (edge.u === b && edge.v === a)) {
        return true;
      }
    }
    return false;
  };

  return (
    <div style={{ position: 'relative' }}>
      <svg
        viewBox="0 0 800 460"
        style={{
          width: '100%',
          height: 'auto',
          borderRadius: 12,
          background: 'radial-gradient(circle at 50% 45%, #0c1b36, #060e1c)',
          border: '1px solid rgba(56, 189, 248, 0.14)',
        }}
      >
        <defs>
          <pattern id="mapGrid" width="40" height="40" patternUnits="userSpaceOnUse">
            <path d="M 40 0 L 0 0 0 40" fill="none" stroke="rgba(148, 163, 184, 0.06)" strokeWidth="1" />
          </pattern>
        </defs>
        <rect width="800" height="460" fill="url(#mapGrid)" />

        {/* Road Edges */}
        {(network.edges || []).map((edge) => {
          const nu = nodeMap[edge.u];
          const nv = nodeMap[edge.v];
          if (!nu || !nv) return null;

          const inPrimary = isEdgeInPath(edge, primaryPath);
          const inAlt = !inPrimary && isEdgeInPath(edge, alternativePath);

          let baseStroke = '#334155';
          if (edge.accident_blocked) baseStroke = '#ef4444';
          else if (edge.congestion_pct >= 65) baseStroke = '#f97316';
          else if (edge.congestion_pct >= 40) baseStroke = '#eab308';
          else baseStroke = '#1e3a5f';

          const mx = (nu.x + nv.x) / 2;
          const my = (nu.y + nv.y) / 2;

          return (
            <g
              key={edge.id}
              style={{ cursor: onToggleEdgeIncident ? 'pointer' : 'default' }}
              onClick={() => onToggleEdgeIncident && onToggleEdgeIncident(edge)}
            >
              <line
                x1={nu.x}
                y1={nu.y}
                x2={nv.x}
                y2={nv.y}
                stroke={baseStroke}
                strokeWidth={edge.accident_blocked ? 5 : 4}
                strokeDasharray={edge.accident_blocked ? '6 5' : undefined}
                opacity={0.75}
              />

              {inAlt && (
                <line
                  x1={nu.x}
                  y1={nu.y}
                  x2={nv.x}
                  y2={nv.y}
                  stroke="#64748b"
                  strokeWidth="4"
                  strokeDasharray="7 5"
                />
              )}

              {inPrimary && (
                <line
                  x1={nu.x}
                  y1={nu.y}
                  x2={nv.x}
                  y2={nv.y}
                  stroke={emergencyMode ? '#10b981' : '#38bdf8'}
                  strokeWidth="6.5"
                  strokeLinecap="round"
                />
              )}

              {/* Congestion % badge at midpoint */}
              <rect
                x={mx - 18}
                y={my - 9}
                width="36"
                height="18"
                rx="6"
                fill={edge.accident_blocked ? '#7f1d1d' : '#091428'}
                stroke={edge.accident_blocked ? '#ef4444' : 'rgba(148, 163, 184, 0.25)'}
                strokeWidth="1"
              />
              <text
                x={mx}
                y={my + 3.5}
                textAnchor="middle"
                fontSize="9.5"
                fontWeight="700"
                fill={edge.accident_blocked ? '#fecaca' : '#cbd5e1'}
              >
                {edge.accident_blocked ? 'BLK' : `${Math.round(edge.congestion_pct)}%`}
              </text>
            </g>
          );
        })}

        {/* Intersection Nodes */}
        {(network.nodes || []).map((node) => {
          const isStart = primaryPath[0] === node.id;
          const isEnd = primaryPath.length > 1 && primaryPath[primaryPath.length - 1] === node.id;
          const inRoute = primaryPath.includes(node.id);
          const preempted = node.signal?.preempted;

          let fill = '#0f213d';
          let ring = '#38bdf8';
          if (preempted) {
            fill = '#064e3b';
            ring = '#10b981';
          } else if (isStart) {
            fill = '#0284c7';
            ring = '#7dd3fc';
          } else if (isEnd) {
            fill = '#059669';
            ring = '#6ee7b7';
          } else if (!inRoute) {
            ring = 'rgba(148, 163, 184, 0.45)';
          }

          return (
            <g key={node.id}>
              {preempted && (
                <circle
                  cx={node.x}
                  cy={node.y}
                  r="20"
                  fill="none"
                  stroke="#10b981"
                  strokeWidth="2"
                  opacity="0.55"
                />
              )}
              <circle cx={node.x} cy={node.y} r="13" fill={fill} stroke={ring} strokeWidth="2.5" />
              <text x={node.x} y={node.y + 3.5} textAnchor="middle" fontSize="9.5" fontWeight="800" fill="#f8fafc">
                {node.id}
              </text>
              <text
                x={node.x}
                y={node.y + 26}
                textAnchor="middle"
                fontSize="10.5"
                fontWeight="600"
                fill="#cbd5e1"
              >
                {node.name}
              </text>
            </g>
          );
        })}
      </svg>

      <div
        style={{
          display: 'flex',
          flexWrap: 'wrap',
          gap: 14,
          marginTop: 10,
          fontSize: '0.75rem',
          color: '#94a3b8',
          alignItems: 'center',
        }}
      >
        <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}>
          <span style={{ width: 14, height: 4, background: emergencyMode ? '#10b981' : '#38bdf8', borderRadius: 4 }} />
          {emergencyMode ? 'Emergency Green-Wave Corridor' : 'Optimal Route'}
        </span>
        <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}>
          <span style={{ width: 14, height: 4, background: '#f97316', borderRadius: 4 }} />
          Heavy Congestion (65%+)
        </span>
        <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}>
          <span style={{ width: 14, height: 4, background: '#ef4444', borderRadius: 4 }} />
          Accident Blocked (click segment to toggle)
        </span>
      </div>
    </div>
  );
}
