"""End-to-end API tests for SmartFlow AI 2.0 FastAPI backend."""

from pathlib import Path
from fastapi.testclient import TestClient

from app.main import app
from app.database import init_db
from app.ai.scene_generator import ensure_sample_assets


init_db()
ensure_sample_assets()
client = TestClient(app)


def test_health():
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json()["status"] == "online"


def test_routing_and_emergency_preemption():
    r = client.post(
        "/api/routing/predict",
        json={
            "source": "N1",
            "destination": "N11",
            "algorithm": "astar",
            "weather": "Rain",
            "hour": 18,
            "emergency_mode": True,
            "auto_preempt_signals": True,
        },
    )
    assert r.status_code == 200
    data = r.json()
    assert data["primary_route"]["path"][0] == "N1"
    assert data["primary_route"]["path"][-1] == "N11"
    assert len(data["preempted_signals"]) > 0

    sig_res = client.get("/api/signals/status?tick=false")
    assert sig_res.status_code == 200
    assert sig_res.json()["active_preemptions"] > 0


def test_vision_sample_and_image_upload():
    r1 = client.post(
        "/api/vision/analyze-sample",
        data={"scenario": "collision_incident", "location": "Tribune Chowk"},
    )
    assert r1.status_code == 200
    assert r1.json()["analysis"]["accident_detected"] is True
    assert r1.json()["annotated_image"].startswith("data:image/jpeg;base64,")

    sample_img = Path(__file__).resolve().parent.parent / "data" / "samples" / "sample_normal_traffic.jpg"
    with sample_img.open("rb") as f:
        r2 = client.post(
            "/api/vision/analyze-image",
            files={"file": ("sample_normal_traffic.jpg", f, "image/jpeg")},
            data={"location": "Test Upload", "conf_threshold": "0.25"},
        )
    assert r2.status_code == 200
    assert r2.json()["engine"] == "YOLOv8n + TrafficRiskEngine"


def test_vision_sample_video():
    r = client.post(
        "/api/vision/analyze-video",
        data={"use_sample_video": "true", "location": "Highway Clip"},
    )
    assert r.status_code == 200
    data = r.json()
    assert data["frames_sampled"] > 0
    assert data["emergency_detected"] is True


def test_analytics_and_csv_export():
    r = client.get("/api/analytics/overview")
    assert r.status_code == 200
    assert "kpis" in r.json()

    csv_r = client.get("/api/analytics/export")
    assert csv_r.status_code == 200
    assert "Event Type" in csv_r.text
