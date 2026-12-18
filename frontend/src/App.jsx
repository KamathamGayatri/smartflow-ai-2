import React, { useEffect, useState } from 'react';
import {
  Activity,
  Camera,
  FileBarChart2,
  LayoutDashboard,
  Route,
  Shield,
} from 'lucide-react';
import { api } from './api/client';
import { OverviewTab } from './components/OverviewTab';
import { VisionLabTab } from './components/VisionLabTab';
import { RoutingSignalsTab } from './components/RoutingSignalsTab';
import { AnalyticsLogsTab } from './components/AnalyticsLogsTab';

const TABS = [
  { id: 'overview', label: 'Command Overview', icon: LayoutDashboard },
  { id: 'vision', label: 'AI Vision & Risk Lab', icon: Camera },
  { id: 'routing', label: 'Emergency Route & Signals', icon: Route },
  { id: 'analytics', label: 'Analytics & Logs', icon: FileBarChart2 },
];

export default function App() {
  const [activeTab, setActiveTab] = useState('overview');
  const [online, setOnline] = useState(false);
  const [overview, setOverview] = useState(null);
  const [network, setNetwork] = useState(null);

  const loadOverview = async () => {
    try {
      const data = await api.getAnalyticsOverview();
      setOverview(data);
    } catch {
      // handled by health indicator
    }
  };

  const loadNetwork = async () => {
    try {
      const data = await api.getNetwork();
      setNetwork(data);
    } catch {
      // ignore
    }
  };

  useEffect(() => {
    api
      .health()
      .then(() => setOnline(true))
      .catch(() => setOnline(false));
    loadOverview();
    loadNetwork();

    const interval = setInterval(loadOverview, 8000);
    return () => clearInterval(interval);
  }, []);

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="brand">
          <div className="brand-icon">
            <Shield size={22} />
          </div>
          <div>
            <div className="brand-title">
              <span className="accent">SmartFlow AI</span> Dashboard
              <span className="version-pill">v2.0</span>
            </div>
            <div className="brand-sub">
              Accident Risk Prediction, Detection & Emergency Vehicle Prioritization
            </div>
          </div>
        </div>

        <nav className="nav-tabs" aria-label="Dashboard Navigation">
          {TABS.map((tab) => {
            const Icon = tab.icon;
            return (
              <button
                key={tab.id}
                type="button"
                className={`nav-tab ${activeTab === tab.id ? 'active' : ''}`}
                onClick={() => setActiveTab(tab.id)}
              >
                <Icon size={16} />
                {tab.label}
              </button>
            );
          })}
        </nav>

        <div className="status-badge">
          <span className="status-dot" style={{ background: online ? '#10b981' : '#ef4444' }} />
          {online ? 'YOLOv8 + FastAPI Online' : 'Connecting Backend...'}
        </div>
      </header>

      <main className="main-content">
        {activeTab === 'overview' && (
          <OverviewTab
            overview={overview}
            network={network}
            onRefreshOverview={loadOverview}
            onNavigate={setActiveTab}
          />
        )}
        {activeTab === 'vision' && <VisionLabTab onAlertLogged={loadOverview} />}
        {activeTab === 'routing' && (
          <RoutingSignalsTab network={network} onNetworkUpdate={loadNetwork} />
        )}
        {activeTab === 'analytics' && (
          <AnalyticsLogsTab overview={overview} onRefreshOverview={loadOverview} />
        )}
      </main>
    </div>
  );
}
