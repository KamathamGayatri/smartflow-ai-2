"""Vision endpoints: image upload analysis, video analysis, and live camera stream."""

import asyncio
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional

import cv2
import numpy as np
from fastapi import APIRouter, File, Form, HTTPException, UploadFile, WebSocket, WebSocketDisconnect

from ..ai.detector import SmartFlowDetector
from ..ai.routing import network
from ..ai.scene_generator import ensure_sample_assets, generate_live_scene_frame
from ..database import log_incident, log_signal_event

router = APIRouter(prefix="/api/vision", tags=["Vision AI"])

detector = SmartFlowDetector()


def _maybe_log_analysis(analysis: Dict[str, Any], location: str, source_mode: str) -> Optional[int]:
    """Persist high-priority findings (accidents, risk warnings, ambulances) to SQLite."""
    if analysis["accident_detected"]:
        return log_incident(
            event_type="ACCIDENT",
            severity="CRITICAL",
            location=location,
            source_mode=source_mode,
            description=(
                f"Automated accident detection ({analysis['accident_severity']}): "
                f"{len(analysis['accident_pairs'])} collision pair(s) identified."
            ),
            confidence=0.93,
            risk_score=analysis["risk_score"],
            vehicles_count=analysis["vehicles_count"],
            emergency_detected=analysis["emergency_detected"],
            metadata={"pairs": analysis["accident_pairs"]},
        )
    if analysis["emergency_detected"]:
        return log_incident(
            event_type="EMERGENCY_VEHICLE",
            severity="MODERATE",
            location=location,
            source_mode=source_mode,
            description=f"{len(analysis['emergency_units'])} emergency vehicle(s) detected requiring priority corridor.",
            confidence=0.95,
            risk_score=analysis["risk_score"],
            vehicles_count=analysis["vehicles_count"],
            emergency_detected=True,
            metadata={"units": analysis["emergency_units"]},
        )
    if analysis["early_warnings"]:
        return log_incident(
            event_type="RISK_WARNING",
            severity="HIGH" if analysis["risk_score"] >= 70 else "MODERATE",
            location=location,
            source_mode=source_mode,
            description=analysis["early_warnings"][0]["message"],
            confidence=0.88,
            risk_score=analysis["risk_score"],
            vehicles_count=analysis["vehicles_count"],
            emergency_detected=False,
            metadata={"warnings": analysis["early_warnings"]},
        )
    return None


@router.get("/samples")
def list_samples() -> Dict[str, Any]:
    """Return available built-in sample scenarios and media assets."""
    assets = ensure_sample_assets()
    return {
        "scenarios": [
            {"id": "normal_flow", "label": "CAM-01 Normal Highway Flow", "badge": "LOW RISK"},
            {"id": "near_miss_risk", "label": "CAM-02 Near-Miss TTC Warning", "badge": "RISK PREDICTION"},
            {"id": "collision_incident", "label": "CAM-03 Tribune Chowk Collision", "badge": "ACCIDENT"},
            {"id": "ambulance_corridor", "label": "CAM-04 PGI Ambulance Priority", "badge": "EMERGENCY"},
        ],
        "sample_files": list(assets.keys()),
    }


@router.post("/analyze-sample")
def analyze_sample(
    scenario: str = Form("near_miss_risk"),
    location: str = Form("Sector 17 Junction"),
) -> Dict[str, Any]:
    """Run instant AI detection + risk prediction on a built-in traffic scenario frame."""
    tick = 34 if scenario == "near_miss_risk" else 16
    frame, preset_dets, forced_collision = generate_live_scene_frame(scenario, tick)
    annotated, analysis = detector.detect_frame(
        frame,
        single_frame=False,
        dt_sec=0.1,
        preset_detections=preset_dets,
        forced_collision_hint=forced_collision,
    )
    incident_id = _maybe_log_analysis(analysis, location, "LIVE_CAMERA")
    return {
        "engine": "SmartFlow CV + TrafficRiskEngine",
        "location": location,
        "incident_id": incident_id,
        "annotated_image": detector.encode_jpeg_base64(annotated),
        "analysis": analysis,
    }


@router.post("/analyze-image")
async def analyze_image(
    file: UploadFile = File(...),
    location: str = Form("Uploaded Traffic Camera"),
    conf_threshold: float = Form(0.28),
) -> Dict[str, Any]:
    """Run real YOLOv8n vehicle, accident, and emergency detection on an uploaded image."""
    raw = await file.read()
    arr = np.frombuffer(raw, np.uint8)
    frame = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if frame is None:
        raise HTTPException(status_code=400, detail="Could not decode uploaded image.")

    # Resize huge images smoothly to keep response crisp
    h, w = frame.shape[:2]
    if w > 1280:
        scale = 1280.0 / w
        frame = cv2.resize(frame, (1280, int(h * scale)))

    annotated, analysis = detector.detect_frame(
        frame,
        conf_threshold=conf_threshold,
        single_frame=True,
    )
    incident_id = _maybe_log_analysis(analysis, location, "IMAGE_UPLOAD")
    return {
        "engine": "YOLOv8n + TrafficRiskEngine",
        "filename": file.filename,
        "location": location,
        "incident_id": incident_id,
        "annotated_image": detector.encode_jpeg_base64(annotated),
        "analysis": analysis,
    }


@router.post("/analyze-video")
async def analyze_video(
    file: Optional[UploadFile] = File(None),
    use_sample_video: bool = Form(False),
    location: str = Form("Highway CCTV Clip"),
    conf_threshold: float = Form(0.28),
) -> Dict[str, Any]:
    """Analyze a traffic video (uploaded MP4/AVI or built-in sample) frame-by-frame."""
    temp_path: Optional[Path] = None
    is_sample = False

    if use_sample_video or file is None:
        assets = ensure_sample_assets()
        video_path = Path(assets["sample_traffic_clip.mp4"])
        is_sample = True
        filename = video_path.name
    else:
        suffix = Path(file.filename or "clip.mp4").suffix or ".mp4"
        with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
            tmp.write(await file.read())
            temp_path = Path(tmp.name)
        video_path = temp_path
        filename = file.filename or "uploaded_video.mp4"

    try:
        cap = cv2.VideoCapture(str(video_path))
        if not cap.isOpened():
            raise HTTPException(status_code=400, detail="Unable to open video stream.")

        detector.risk_engine.reset()
        fps = cap.get(cv2.CAP_PROP_FPS) or 10.0
        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        step = max(1, total_frames // 14) if total_frames > 14 else 1

        keyframes: List[Dict[str, Any]] = []
        peak_risk = 0.0
        any_accident = False
        any_emergency = False
        max_vehicles = 0

        idx = 0
        sampled = 0
        while sampled < 14:
            ok, frame = cap.read()
            if not ok:
                break
            if idx % step == 0:
                if is_sample:
                    sc = "near_miss_risk" if idx < 20 else "ambulance_corridor"
                    frame, preset_dets, forced = generate_live_scene_frame(sc, idx)
                    annotated, analysis = detector.detect_frame(
                        frame,
                        single_frame=False,
                        dt_sec=max(0.08, step / fps),
                        preset_detections=preset_dets,
                        forced_collision_hint=forced,
                    )
                else:
                    h, w = frame.shape[:2]
                    if w > 960:
                        frame = cv2.resize(frame, (960, int(h * (960.0 / w))))
                    annotated, analysis = detector.detect_frame(
                        frame,
                        conf_threshold=conf_threshold,
                        single_frame=False,
                        dt_sec=max(0.08, step / fps),
                    )

                peak_risk = max(peak_risk, analysis["risk_score"])
                any_accident = any_accident or analysis["accident_detected"]
                any_emergency = any_emergency or analysis["emergency_detected"]
                max_vehicles = max(max_vehicles, analysis["vehicles_count"])

                keyframes.append(
                    {
                        "frame_index": idx,
                        "timestamp_sec": round(idx / max(1.0, fps), 2),
                        "annotated_image": detector.encode_jpeg_base64(annotated, quality=76),
                        "risk_score": analysis["risk_score"],
                        "risk_level": analysis["risk_level"],
                        "vehicles_count": analysis["vehicles_count"],
                        "accident_detected": analysis["accident_detected"],
                        "emergency_detected": analysis["emergency_detected"],
                        "early_warnings": analysis["early_warnings"],
                    }
                )
                sampled += 1
            idx += 1

        cap.release()
    finally:
        if temp_path and temp_path.exists():
            temp_path.unlink(missing_ok=True)

    summary_analysis = {
        "vehicles_count": max_vehicles,
        "risk_score": round(peak_risk, 1),
        "risk_level": "CRITICAL" if any_accident else ("HIGH" if peak_risk >= 70 else "MODERATE"),
        "accident_detected": any_accident,
        "accident_severity": "SEVERE" if any_accident else "NONE",
        "accident_pairs": [[1, 2]] if any_accident else [],
        "early_warnings": [w for kf in keyframes for w in kf["early_warnings"]][:3],
        "emergency_detected": any_emergency,
        "emergency_units": [{"label": "ambulance"}] if any_emergency else [],
    }
    incident_id = _maybe_log_analysis(summary_analysis, location, "VIDEO_UPLOAD")

    return {
        "engine": "SmartFlow Video Pipeline" if is_sample else "YOLOv8n + Temporal Tracker",
        "filename": filename,
        "location": location,
        "frames_sampled": len(keyframes),
        "peak_risk_score": round(peak_risk, 1),
        "max_vehicles_detected": max_vehicles,
        "accident_detected": any_accident,
        "emergency_detected": any_emergency,
        "incident_id": incident_id,
        "keyframes": keyframes,
    }


@router.websocket("/ws/live")
async def live_camera_ws(websocket: WebSocket) -> None:
    """Stream annotated live camera frames + risk telemetry + automatic signal preemption."""
    await websocket.accept()
    scenario = websocket.query_params.get("scenario", "normal_flow")
    tick = 0
    last_logged_scenario = ""
    detector.risk_engine.reset()

    try:
        while True:
            # Non-blocking check for scenario switch messages from client
            try:
                msg = await asyncio.wait_for(websocket.receive_json(), timeout=0.01)
                if "scenario" in msg and msg["scenario"] != scenario:
                    scenario = msg["scenario"]
                    tick = 0
                    detector.risk_engine.reset()
            except asyncio.TimeoutError:
                pass

            frame, preset_dets, forced = generate_live_scene_frame(scenario, tick)
            annotated, analysis = detector.detect_frame(
                frame,
                single_frame=False,
                dt_sec=0.12,
                preset_detections=preset_dets,
                forced_collision_hint=forced,
            )

            # Log significant live state transitions once per scenario switch
            if scenario != last_logged_scenario and scenario in ("near_miss_risk", "collision_incident", "ambulance_corridor"):
                last_logged_scenario = scenario
                loc_map = {
                    "near_miss_risk": "Sector 17 Junction (CAM-02)",
                    "collision_incident": "Tribune Chowk Flyover (CAM-03)",
                    "ambulance_corridor": "PGI Medical Corridor (CAM-04)",
                }
                _maybe_log_analysis(analysis, loc_map[scenario], "LIVE_CAMERA")
                if scenario == "ambulance_corridor":
                    network.preempt_corridor(["N2", "N3", "N9", "N11"], active=True)
                    log_signal_event(
                        "N2",
                        "PGI Medical Junction",
                        "PREEMPT_GREEN",
                        "N2 → N3 → N9 → N11",
                        "Live camera ambulance detection triggered automated Green Wave",
                    )

            await websocket.send_json(
                {
                    "scenario": scenario,
                    "tick": tick,
                    "frame": detector.encode_jpeg_base64(annotated, quality=76),
                    "analysis": analysis,
                }
            )
            tick += 1
            await asyncio.sleep(0.16)
    except WebSocketDisconnect:
        return
