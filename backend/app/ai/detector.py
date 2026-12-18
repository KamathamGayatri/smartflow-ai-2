"""YOLOv8 + OpenCV traffic vision detector and HUD frame annotator."""

import base64
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import cv2
import numpy as np
from ultralytics import YOLO

from .risk_engine import Detection, TrafficRiskEngine

VEHICLE_CLASSES = {
    2: "car",
    3: "motorcycle",
    5: "bus",
    7: "truck",
}

STATUS_COLORS = {
    "NORMAL": (248, 189, 56),       # BGR cyan-blue
    "RISK_WARNING": (0, 179, 255),  # BGR amber
    "ACCIDENT": (68, 68, 239),      # BGR crimson red
    "EMERGENCY": (153, 211, 52),    # BGR emerald green
}


class SmartFlowDetector:
    """Wraps YOLOv8n vehicle detection, emergency heuristics, and risk annotation."""

    def __init__(self, weights_path: Optional[Path] = None) -> None:
        if weights_path is None:
            weights_path = Path(__file__).resolve().parent.parent.parent / "data" / "yolov8n.pt"
        weights_path.parent.mkdir(parents=True, exist_ok=True)
        # Fall back to 'yolov8n.pt' if not yet moved into data/
        model_source = str(weights_path) if weights_path.exists() else "yolov8n.pt"
        self.model = YOLO(model_source)
        self.risk_engine = TrafficRiskEngine()

    def _check_emergency_roi(self, frame: np.ndarray, box: Tuple[int, int, int, int], label: str) -> bool:
        """Detect ambulance / emergency vehicle markers using bright white body + red/blue lightbar pixels."""
        if label not in ("car", "bus", "truck"):
            return False
        h, w = frame.shape[:2]
        x1, y1, x2, y2 = max(0, box[0]), max(0, box[1]), min(w, box[2]), min(h, box[3])
        if x2 - x1 < 20 or y2 - y1 < 20:
            return False
        roi = frame[y1:y2, x1:x2]
        hsv = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV)

        # White chassis ratio
        white_mask = cv2.inRange(hsv, (0, 0, 195), (180, 48, 255))
        white_ratio = float(np.count_nonzero(white_mask)) / max(1, roi.shape[0] * roi.shape[1])

        # Red / blue strobe or cross markings in upper 45% of ROI
        top_hsv = hsv[: max(8, int(roi.shape[0] * 0.45)), :]
        red1 = cv2.inRange(top_hsv, (0, 140, 140), (12, 255, 255))
        red2 = cv2.inRange(top_hsv, (165, 140, 140), (180, 255, 255))
        blue = cv2.inRange(top_hsv, (95, 140, 140), (130, 255, 255))
        emergency_pixels = np.count_nonzero(red1 | red2) + np.count_nonzero(blue)
        emergency_ratio = float(emergency_pixels) / max(1, top_hsv.shape[0] * top_hsv.shape[1])

        return white_ratio > 0.28 and emergency_ratio > 0.045

    def detect_frame(
        self,
        frame: np.ndarray,
        conf_threshold: float = 0.28,
        single_frame: bool = True,
        dt_sec: float = 0.1,
        preset_detections: Optional[List[Detection]] = None,
        forced_collision_hint: bool = False,
    ) -> Tuple[np.ndarray, Dict[str, Any]]:
        """Run detection + risk prediction + HUD annotation on a BGR frame."""
        if preset_detections is not None:
            detections = preset_detections
        else:
            results = self.model.predict(frame, conf=conf_threshold, verbose=False)
            detections = []
            for res in results:
                if res.boxes is None:
                    continue
                for box_obj in res.boxes:
                    cls_id = int(box_obj.cls[0].item())
                    if cls_id not in VEHICLE_CLASSES:
                        continue
                    label = VEHICLE_CLASSES[cls_id]
                    conf = float(box_obj.conf[0].item())
                    x1, y1, x2, y2 = [int(v) for v in box_obj.xyxy[0].tolist()]
                    is_emerg = self._check_emergency_roi(frame, (x1, y1, x2, y2), label)
                    if is_emerg:
                        label = "ambulance"
                    detections.append(
                        Detection(
                            box=(x1, y1, x2, y2),
                            label=label,
                            confidence=conf,
                            is_emergency=is_emerg,
                        )
                    )

        analysis = self.risk_engine.analyze(
            detections,
            dt_sec=dt_sec,
            single_frame=single_frame,
            forced_collision_hint=forced_collision_hint,
        )
        annotated = self.annotate_frame(frame, detections, analysis)
        return annotated, analysis

    def annotate_frame(
        self,
        frame: np.ndarray,
        detections: List[Detection],
        analysis: Dict[str, Any],
    ) -> np.ndarray:
        """Draw bounding boxes, TTC warning lines, accident banners, and emergency tags."""
        out = frame.copy()

        # Draw early-warning TTC trajectories between converging vehicles
        for warn in analysis["early_warnings"]:
            p1, p2 = warn["points"]
            cv2.line(out, tuple(p1), tuple(p2), (0, 179, 255), 2, cv2.LINE_AA)
            mid = ((p1[0] + p2[0]) // 2, (p1[1] + p2[1]) // 2)
            cv2.putText(
                out,
                f"TTC {warn['ttc_sec']}s",
                (mid[0] - 28, mid[1] - 8),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.48,
                (0, 210, 255),
                2,
                cv2.LINE_AA,
            )

        for det in detections:
            x1, y1, x2, y2 = det.box
            color = STATUS_COLORS.get(det.status, STATUS_COLORS["NORMAL"])
            thickness = 3 if det.status in ("ACCIDENT", "EMERGENCY") else 2
            cv2.rectangle(out, (x1, y1), (x2, y2), color, thickness)

            # Corner accents for sleek HUD feel
            cl = min(14, max(6, (x2 - x1) // 5))
            for cx, cy, dx, dy in [
                (x1, y1, cl, cl),
                (x2, y1, -cl, cl),
                (x1, y2, cl, -cl),
                (x2, y2, -cl, -cl),
            ]:
                cv2.line(out, (cx, cy), (cx + dx, cy), color, thickness + 1)
                cv2.line(out, (cx, cy), (cx, cy + dy), color, thickness + 1)

            tag = f"#{det.track_id} {det.label.upper()} {int(det.conf * 100) if hasattr(det, 'conf') else int(det.confidence * 100)}%"
            if det.speed_kmh > 0:
                tag += f" | {int(det.speed_kmh)}km/h"
            if det.status == "EMERGENCY":
                tag = f"PRIORITY # {det.track_id} AMBULANCE"
            elif det.status == "ACCIDENT":
                tag = f"IMPACT #{det.track_id} {det.label.upper()}"

            (tw, th), _ = cv2.getTextSize(tag, cv2.FONT_HERSHEY_SIMPLEX, 0.44, 1)
            ty = max(th + 8, y1)
            cv2.rectangle(out, (x1, ty - th - 8), (x1 + tw + 10, ty), color, -1)
            cv2.putText(
                out,
                tag,
                (x1 + 5, ty - 4),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.44,
                (10, 15, 25),
                1,
                cv2.LINE_AA,
            )

        # Top HUD status bar
        h, w = out.shape[:2]
        overlay = out.copy()
        cv2.rectangle(overlay, (0, 0), (w, 34), (10, 18, 34), -1)
        cv2.addWeighted(overlay, 0.78, out, 0.22, 0, out)

        hud_text = (
            f"SMARTFLOW AI 2.0  |  VEHICLES: {analysis['vehicles_count']}  "
            f"|  RISK: {analysis['risk_score']}% ({analysis['risk_level']})"
        )
        cv2.putText(out, hud_text, (12, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.50, (226, 232, 240), 1, cv2.LINE_AA)

        if analysis["accident_detected"]:
            cv2.rectangle(out, (w - 230, 4), (w - 8, 30), (45, 45, 225), -1)
            cv2.putText(out, "ACCIDENT DETECTED!", (w - 218, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.52, (255, 255, 255), 2, cv2.LINE_AA)
        elif analysis["emergency_detected"]:
            cv2.rectangle(out, (w - 255, 4), (w - 8, 30), (80, 175, 35), -1)
            cv2.putText(out, "AMBULANCE PRIORITY", (w - 243, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.52, (10, 18, 12), 2, cv2.LINE_AA)

        return out

    @staticmethod
    def encode_jpeg_base64(frame: np.ndarray, quality: int = 82) -> str:
        ok, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, quality])
        if not ok:
            return ""
        return "data:image/jpeg;base64," + base64.b64encode(buf.tobytes()).decode("ascii")
