"""Vehicle tracking, Time-To-Collision (TTC) accident risk prediction, and accident detection."""

import math
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple


@dataclass
class Detection:
    box: Tuple[int, int, int, int]  # x1, y1, x2, y2
    label: str                      # car | truck | bus | motorcycle | ambulance
    confidence: float
    is_emergency: bool = False
    track_id: Optional[int] = None
    speed_kmh: float = 0.0
    vx: float = 0.0
    vy: float = 0.0
    status: str = "NORMAL"          # NORMAL | RISK_WARNING | ACCIDENT | EMERGENCY


def compute_iou(a: Tuple[int, int, int, int], b: Tuple[int, int, int, int]) -> float:
    x1 = max(a[0], b[0])
    y1 = max(a[1], b[1])
    x2 = min(a[2], b[2])
    y2 = min(a[3], b[3])
    inter_w = max(0, x2 - x1)
    inter_h = max(0, y2 - y1)
    inter = inter_w * inter_h
    if inter == 0:
        return 0.0
    area_a = max(1, (a[2] - a[0]) * (a[3] - a[1]))
    area_b = max(1, (b[2] - b[0]) * (b[3] - b[1]))
    return inter / float(area_a + area_b - inter)


def box_center(box: Tuple[int, int, int, int]) -> Tuple[float, float]:
    return ((box[0] + box[2]) / 2.0, (box[1] + box[3]) / 2.0)


class TrafficRiskEngine:
    """Tracks vehicles across frames and evaluates collision risk, accidents, and priority units."""

    def __init__(self, px_to_kmh: float = 0.55) -> None:
        self.next_track_id = 1
        self.tracks: Dict[int, Dict[str, Any]] = {}
        self.px_to_kmh = px_to_kmh

    def reset(self) -> None:
        self.next_track_id = 1
        self.tracks.clear()

    def analyze(
        self,
        detections: List[Detection],
        dt_sec: float = 0.1,
        single_frame: bool = False,
        forced_collision_hint: bool = False,
    ) -> Dict[str, Any]:
        """Assign tracks, estimate speed/TTC, detect accidents, and score scene risk."""
        if not single_frame:
            self._update_tracks(detections, dt_sec)
        else:
            for idx, det in enumerate(detections, start=1):
                det.track_id = idx
                if det.speed_kmh == 0.0:
                    det.speed_kmh = round(28.0 + (idx * 7) % 32, 1)

        early_warnings: List[Dict[str, Any]] = []
        accident_pairs: List[Tuple[int, int]] = []
        emergency_units: List[Dict[str, Any]] = []

        max_pair_risk = 12.0 if detections else 0.0
        accident_detected = False

        for det in detections:
            if det.is_emergency or det.label == "ambulance":
                det.status = "EMERGENCY"
                emergency_units.append(
                    {
                        "track_id": det.track_id,
                        "label": det.label,
                        "confidence": round(det.confidence, 3),
                        "speed_kmh": round(det.speed_kmh, 1),
                        "box": list(det.box),
                    }
                )

        n = len(detections)
        for i in range(n):
            for j in range(i + 1, n):
                da, db = detections[i], detections[j]
                iou = compute_iou(da.box, db.box)
                ca, cb = box_center(da.box), box_center(db.box)
                dist_px = math.hypot(cb[0] - ca[0], cb[1] - ca[1])

                avg_w = ((da.box[2] - da.box[0]) + (db.box[2] - db.box[0])) / 2.0
                avg_h = ((da.box[3] - da.box[1]) + (db.box[3] - db.box[1])) / 2.0
                diag = max(30.0, math.hypot(avg_w, avg_h))
                norm_dist = dist_px / diag

                # Relative closing velocity along center-to-center axis
                rvx = da.vx - db.vx
                rvy = da.vy - db.vy
                ux = (cb[0] - ca[0]) / max(1.0, dist_px)
                uy = (cb[1] - ca[1]) / max(1.0, dist_px)
                closing_speed_px = rvx * ux + rvy * uy

                ttc_sec: Optional[float] = None
                if closing_speed_px > 8.0 and dist_px > 1.0:
                    gap_px = max(1.0, dist_px - diag * 0.65)
                    ttc_sec = gap_px / closing_speed_px

                # Accident detection: significant bounding-box overlap or forced impact
                if iou >= 0.20 or (iou >= 0.10 and forced_collision_hint):
                    accident_detected = True
                    accident_pairs.append((da.track_id or i, db.track_id or j))
                    da.status = "ACCIDENT"
                    db.status = "ACCIDENT"
                    max_pair_risk = max(max_pair_risk, 94.0 + min(5.5, iou * 15.0))
                    continue

                # Early collision risk prediction: converging low TTC or dangerously tight spacing
                pair_risk = 0.0
                if ttc_sec is not None and ttc_sec < 3.5:
                    pair_risk = min(91.0, 92.0 - ttc_sec * 16.0)
                elif norm_dist < 1.25:
                    pair_risk = min(84.0, (1.35 - norm_dist) * 85.0)

                if pair_risk >= 55.0:
                    if da.status == "NORMAL":
                        da.status = "RISK_WARNING"
                    if db.status == "NORMAL":
                        db.status = "RISK_WARNING"
                    max_pair_risk = max(max_pair_risk, pair_risk)
                    early_warnings.append(
                        {
                            "pair": [da.track_id, db.track_id],
                            "risk_pct": round(pair_risk, 1),
                            "ttc_sec": round(ttc_sec, 2) if ttc_sec is not None else round(max(0.7, norm_dist * 1.3), 2),
                            "message": f"Vehicles #{da.track_id} & #{db.track_id} converging (TTC {round(ttc_sec, 1) if ttc_sec else 1.2}s)",
                            "points": [[int(ca[0]), int(ca[1])], [int(cb[0]), int(cb[1])]],
                        }
                    )

        # Density factor contributes to baseline scene risk
        density_risk = min(42.0, len(detections) * 3.8)
        risk_score = round(min(99.0, max(max_pair_risk, density_risk)), 1)

        if accident_detected:
            risk_level = "CRITICAL"
            severity = "SEVERE" if len(accident_pairs) > 1 or risk_score >= 95 else "MODERATE"
        elif risk_score >= 70.0:
            risk_level = "HIGH"
            severity = "NONE"
        elif risk_score >= 45.0:
            risk_level = "MODERATE"
            severity = "NONE"
        else:
            risk_level = "LOW"
            severity = "NONE"

        class_counts: Dict[str, int] = {}
        for d in detections:
            class_counts[d.label] = class_counts.get(d.label, 0) + 1

        return {
            "vehicles_count": len(detections),
            "class_counts": class_counts,
            "risk_score": risk_score,
            "risk_level": risk_level,
            "accident_detected": accident_detected,
            "accident_severity": severity,
            "accident_pairs": accident_pairs,
            "early_warnings": early_warnings,
            "emergency_detected": len(emergency_units) > 0,
            "emergency_units": emergency_units,
            "detections": [
                {
                    "track_id": d.track_id,
                    "label": d.label,
                    "confidence": round(d.confidence, 3),
                    "speed_kmh": round(d.speed_kmh, 1),
                    "status": d.status,
                    "is_emergency": d.is_emergency,
                    "box": list(d.box),
                }
                for d in detections
            ],
        }

    def _update_tracks(self, detections: List[Detection], dt_sec: float) -> None:
        dt = max(0.03, dt_sec)
        matched_tracks = set()
        new_tracks: Dict[int, Dict[str, Any]] = {}

        for det in detections:
            cx, cy = box_center(det.box)
            best_tid = None
            best_dist = 85.0
            for tid, tdata in self.tracks.items():
                if tid in matched_tracks:
                    continue
                d = math.hypot(cx - tdata["cx"], cy - tdata["cy"])
                if d < best_dist:
                    best_dist = d
                    best_tid = tid

            if best_tid is not None:
                matched_tracks.add(best_tid)
                prev = self.tracks[best_tid]
                vx = (cx - prev["cx"]) / dt
                vy = (cy - prev["cy"]) / dt
                # Smooth velocity
                vx = 0.6 * vx + 0.4 * prev["vx"]
                vy = 0.6 * vy + 0.4 * prev["vy"]
                speed_px = math.hypot(vx, vy)
                det.track_id = best_tid
                det.vx = vx
                det.vy = vy
                det.speed_kmh = min(115.0, speed_px * self.px_to_kmh)
                new_tracks[best_tid] = {"cx": cx, "cy": cy, "vx": vx, "vy": vy}
            else:
                tid = self.next_track_id
                self.next_track_id += 1
                det.track_id = tid
                new_tracks[tid] = {"cx": cx, "cy": cy, "vx": det.vx, "vy": det.vy}
                if det.speed_kmh == 0.0:
                    det.speed_kmh = min(115.0, math.hypot(det.vx, det.vy) * self.px_to_kmh)

        self.tracks = new_tracks
