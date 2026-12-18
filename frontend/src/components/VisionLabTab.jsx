import React, { useEffect, useState } from 'react';
import {
  AlertOctagon,
  Ambulance,
  Camera,
  Film,
  Image as ImageIcon,
  Play,
  ShieldCheck,
  Upload,
} from 'lucide-react';
import { api } from '../api/client';
import { RiskGauge } from './Charts';

export function VisionLabTab({ onAlertLogged }) {
  const [mode, setMode] = useState('live'); // live | image | video
  const [scenario, setScenario] = useState('near_miss_risk');
  const [livePayload, setLivePayload] = useState(null);

  const [location, setLocation] = useState('Sector 17 Plaza (CAM-02)');
  const [confThreshold, setConfThreshold] = useState(0.28);
  const [imageResult, setImageResult] = useState(null);
  const [videoResult, setVideoResult] = useState(null);
  const [activeKeyframe, setActiveKeyframe] = useState(0);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    if (mode !== 'live') return undefined;
    let active = true;
    const ws = api.createLiveSocket(scenario);
    ws.onmessage = (evt) => {
      if (!active) return;
      try {
        setLivePayload(JSON.parse(evt.data));
      } catch {
        // ignore
      }
    };
    return () => {
      active = false;
      if (ws.readyState === WebSocket.OPEN || ws.readyState === WebSocket.CONNECTING) {
        ws.close();
      }
    };
  }, [mode, scenario]);

  const handleAnalyzeSample = async (sc) => {
    setError('');
    setLoading(true);
    try {
      const res = await api.analyzeSample(sc, location);
      setImageResult(res);
      onAlertLogged();
    } catch (e) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  };

  const handleImageUpload = async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setError('');
    setLoading(true);
    try {
      const res = await api.analyzeImage(file, location, confThreshold);
      setImageResult(res);
      onAlertLogged();
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  const handleVideoUpload = async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setError('');
    setLoading(true);
    try {
      const res = await api.analyzeVideo({ file, useSampleVideo: false, location, confThreshold });
      setVideoResult(res);
      setActiveKeyframe(0);
      onAlertLogged();
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  const handleSampleVideo = async () => {
    setError('');
    setLoading(true);
    try {
      const res = await api.analyzeVideo({ useSampleVideo: true, location, confThreshold });
      setVideoResult(res);
      setActiveKeyframe(0);
      onAlertLogged();
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  const activeAnalysis =
    mode === 'live'
      ? livePayload?.analysis
      : mode === 'image'
      ? imageResult?.analysis
      : videoResult?.keyframes?.[activeKeyframe];

  const activeImageSrc =
    mode === 'live'
      ? livePayload?.frame
      : mode === 'image'
      ? imageResult?.annotated_image
      : videoResult?.keyframes?.[activeKeyframe]?.annotated_image;

  const detectionsList =
    mode === 'live'
      ? livePayload?.analysis?.detections || []
      : mode === 'image'
      ? imageResult?.analysis?.detections || []
      : [];

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 18 }}>
      {/* Input Layer Switcher */}
      <div className="card">
        <div className="card-header" style={{ flexWrap: 'wrap' }}>
          <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
            <button
              type="button"
              className={`btn ${mode === 'live' ? 'btn-primary' : 'btn-ghost'}`}
              onClick={() => setMode('live')}
            >
              <Camera size={16} /> Live Traffic Camera
            </button>
            <button
              type="button"
              className={`btn ${mode === 'image' ? 'btn-primary' : 'btn-ghost'}`}
              onClick={() => setMode('image')}
            >
              <ImageIcon size={16} /> Traffic Image (YOLOv8)
            </button>
            <button
              type="button"
              className={`btn ${mode === 'video' ? 'btn-primary' : 'btn-ghost'}`}
              onClick={() => setMode('video')}
            >
              <Film size={16} /> Traffic Video Analysis
            </button>
          </div>

          <div style={{ display: 'flex', gap: 10, alignItems: 'center', flexWrap: 'wrap' }}>
            <input
              className="input"
              style={{ width: 220, padding: '8px 12px' }}
              value={location}
              onChange={(e) => setLocation(e.target.value)}
              placeholder="Camera / Junction Name"
            />
            {mode !== 'live' && (
              <label style={{ fontSize: '0.78rem', color: '#94a3b8', display: 'flex', alignItems: 'center', gap: 6 }}>
                Conf:
                <input
                  type="range"
                  min="0.15"
                  max="0.75"
                  step="0.05"
                  value={confThreshold}
                  onChange={(e) => setConfThreshold(Number(e.target.value))}
                />
                <span className="mono">{Math.round(confThreshold * 100)}%</span>
              </label>
            )}
          </div>
        </div>

        {/* Mode-specific controls */}
        {mode === 'live' && (
          <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap' }}>
            {[
              { id: 'normal_flow', label: 'CAM-01 Normal Flow' },
              { id: 'near_miss_risk', label: 'CAM-02 Near-Miss Risk Prediction' },
              { id: 'collision_incident', label: 'CAM-03 Accident Detection' },
              { id: 'ambulance_corridor', label: 'CAM-04 Ambulance Priority' },
            ].map((sc) => (
              <button
                key={sc.id}
                type="button"
                className={`btn ${scenario === sc.id ? 'btn-primary' : 'btn-ghost'}`}
                onClick={() => setScenario(sc.id)}
              >
                {sc.label}
              </button>
            ))}
          </div>
        )}

        {mode === 'image' && (
          <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap', alignItems: 'center' }}>
            <label className="btn btn-primary" style={{ cursor: 'pointer' }}>
              <Upload size={16} />
              {loading ? 'Running YOLOv8n...' : 'Upload Traffic Photo'}
              <input type="file" accept="image/*" hidden onChange={handleImageUpload} />
            </label>
            <button type="button" className="btn btn-ghost" onClick={() => handleAnalyzeSample('near_miss_risk')} disabled={loading}>
              Test Risk Warning Sample
            </button>
            <button type="button" className="btn btn-ghost" onClick={() => handleAnalyzeSample('collision_incident')} disabled={loading}>
              Test Accident Sample
            </button>
            <button type="button" className="btn btn-ghost" onClick={() => handleAnalyzeSample('ambulance_corridor')} disabled={loading}>
              Test Ambulance Sample
            </button>
          </div>
        )}

        {mode === 'video' && (
          <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap', alignItems: 'center' }}>
            <label className="btn btn-primary" style={{ cursor: 'pointer' }}>
              <Upload size={16} />
              {loading ? 'Processing Frames...' : 'Upload Traffic Video (MP4/AVI)'}
              <input type="file" accept="video/*" hidden onChange={handleVideoUpload} />
            </label>
            <button type="button" className="btn btn-ghost" onClick={handleSampleVideo} disabled={loading}>
              <Play size={16} /> Analyze Built-In Sample Video
            </button>
          </div>
        )}

        {error && (
          <div style={{ marginTop: 12, color: '#fca5a5', fontSize: '0.84rem', fontWeight: 600 }}>
            Error: {error}
          </div>
        )}
      </div>

      {/* Main Vision Display + Risk Sidebar */}
      <div className="grid-12">
        <div className="card col-8" style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
          <div className="card-header" style={{ marginBottom: 2 }}>
            <span className="card-title">AI Annotated Detection Feed</span>
            <span className="pill pill-info">
              {mode === 'live'
                ? 'Live WebSocket Stream'
                : mode === 'image'
                ? imageResult?.engine || 'YOLOv8n Ready'
                : videoResult?.engine || 'Temporal Tracker Ready'}
            </span>
          </div>

          <div className="vision-frame-wrap">
            {activeImageSrc ? (
              <img src={activeImageSrc} alt="Annotated AI Output" />
            ) : (
              <div style={{ color: '#64748b', textAlign: 'center', padding: 24 }}>
                {mode === 'image'
                  ? 'Upload any dashcam/CCTV photo or click a sample button above to run YOLOv8 + RiskEngine.'
                  : 'Upload an MP4/AVI traffic clip or click "Analyze Built-In Sample Video".'}
              </div>
            )}
          </div>

          {/* Video Timeline Scrubber */}
          {mode === 'video' && videoResult?.keyframes?.length > 0 && (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.78rem', color: '#94a3b8' }}>
                <span>
                  Keyframe {activeKeyframe + 1} / {videoResult.keyframes.length} (t ={' '}
                  {videoResult.keyframes[activeKeyframe]?.timestamp_sec}s)
                </span>
                <span>
                  Peak Risk: <strong>{videoResult.peak_risk_score}%</strong> | Max Vehicles:{' '}
                  <strong>{videoResult.max_vehicles_detected}</strong>
                </span>
              </div>
              <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
                {videoResult.keyframes.map((kf, idx) => (
                  <button
                    key={kf.frame_index}
                    type="button"
                    className={`btn ${idx === activeKeyframe ? 'btn-primary' : 'btn-ghost'}`}
                    style={{ padding: '5px 10px', fontSize: '0.74rem' }}
                    onClick={() => setActiveKeyframe(idx)}
                  >
                    {kf.timestamp_sec}s ({kf.risk_score}%)
                  </button>
                ))}
              </div>
            </div>
          )}
        </div>

        <div className="card col-4" style={{ display: 'flex', flexDirection: 'column', justifyContent: 'space-between', gap: 14 }}>
          <div className="card-header" style={{ marginBottom: 0 }}>
            <span className="card-title">Collision Risk Assessment</span>
            <span
              className={`pill ${
                activeAnalysis?.accident_detected
                  ? 'pill-critical'
                  : (activeAnalysis?.risk_score || 0) >= 65
                  ? 'pill-high'
                  : 'pill-low'
              }`}
            >
              {activeAnalysis?.risk_level || 'IDLE'}
            </span>
          </div>

          <RiskGauge value={activeAnalysis?.risk_score || 0} label="RISK SCORE" mode="risk" />

          <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
            <div className="info-row">
              <span style={{ fontSize: '0.82rem', color: '#94a3b8' }}>Accident Status</span>
              {activeAnalysis?.accident_detected ? (
                <span className="pill pill-critical">
                  <AlertOctagon size={13} /> DETECTED
                </span>
              ) : (
                <span className="pill pill-low">
                  <ShieldCheck size={13} /> CLEAR
                </span>
              )}
            </div>

            <div className="info-row">
              <span style={{ fontSize: '0.82rem', color: '#94a3b8' }}>Emergency Vehicle</span>
              {activeAnalysis?.emergency_detected ? (
                <span className="pill pill-low">
                  <Ambulance size={13} /> AMBULANCE PRIORITY
                </span>
              ) : (
                <span style={{ fontSize: '0.82rem', color: '#64748b' }}>None in frame</span>
              )}
            </div>

            {activeAnalysis?.early_warnings?.length > 0 && (
              <div className="info-row" style={{ borderColor: 'rgba(245, 158, 11, 0.35)' }}>
                <span style={{ fontSize: '0.79rem', color: '#fcd34d' }}>
                  {activeAnalysis.early_warnings[0].message}
                </span>
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Per-Vehicle Telemetry Table */}
      {detectionsList.length > 0 && (
        <div className="card">
          <div className="card-header">
            <span className="card-title">Detected Vehicle Telemetry</span>
            <span style={{ fontSize: '0.78rem', color: '#94a3b8' }}>{detectionsList.length} objects tracked</span>
          </div>
          <div style={{ overflowX: 'auto' }}>
            <table className="data-table">
              <thead>
                <tr>
                  <th>Track ID</th>
                  <th>Vehicle Class</th>
                  <th>Confidence</th>
                  <th>Est. Speed</th>
                  <th>Safety Status</th>
                  <th>Bounding Box</th>
                </tr>
              </thead>
              <tbody>
                {detectionsList.map((d) => (
                  <tr key={`${d.track_id}-${d.box.join(',')}`}>
                    <td className="mono">#{d.track_id}</td>
                    <td style={{ fontWeight: 600, textTransform: 'capitalize' }}>{d.label}</td>
                    <td className="mono">{Math.round(d.confidence * 100)}%</td>
                    <td className="mono">{d.speed_kmh} km/h</td>
                    <td>
                      <span
                        className={`pill ${
                          d.status === 'ACCIDENT'
                            ? 'pill-critical'
                            : d.status === 'RISK_WARNING'
                            ? 'pill-moderate'
                            : d.status === 'EMERGENCY'
                            ? 'pill-low'
                            : 'pill-info'
                        }`}
                      >
                        {d.status}
                      </span>
                    </td>
                    <td className="mono" style={{ color: '#64748b' }}>
                      [{d.box.join(', ')}]
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}
