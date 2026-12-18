"""OpenCV traffic camera simulator & sample traffic asset generator."""

import math
from pathlib import Path
from typing import Dict, List, Tuple

import cv2
import numpy as np

from .risk_engine import Detection

SAMPLES_DIR = Path(__file__).resolve().parent.parent.parent / "data" / "samples"


def _draw_road_backdrop(w: int = 800, h: int = 440, camera_label: str = "CAM-01 MADHYA MARG") -> np.ndarray:
    """Render an asphalt multi-lane highway/junction scene with markings and medians."""
    img = np.zeros((h, w, 3), dtype=np.uint8)
    # Dark urban shoulder
    img[:, :] = (28, 36, 32)
    # Main asphalt deck
    cv2.rectangle(img, (0, 68), (w, h - 68), (44, 48, 54), -1)
    # Subtle asphalt grain
    rng = np.random.default_rng(42)
    noise = rng.integers(-6, 7, (h - 136, w, 1), dtype=np.int16)
    deck = img[68 : h - 68, :, :].astype(np.int16) + noise
    img[68 : h - 68, :, :] = np.clip(deck, 0, 255).astype(np.uint8)

    # Outer edge lines
    cv2.line(img, (0, 76), (w, 76), (220, 224, 230), 2)
    cv2.line(img, (0, h - 76), (w, h - 76), (220, 224, 230), 2)

    # Center double yellow median
    mid_y = h // 2
    cv2.line(img, (0, mid_y - 4), (w, mid_y - 4), (40, 195, 245), 2)
    cv2.line(img, (0, mid_y + 4), (w, mid_y + 4), (40, 195, 245), 2)

    # Dashed lane dividers (2 lanes top westbound, 2 lanes bottom eastbound)
    for lane_y in (148, 292):
        for x in range(10, w, 58):
            cv2.line(img, (x, lane_y), (x + 30, lane_y), (185, 192, 200), 2)

    # Subtle crosswalk / intersection bars near x=560
    for cy in range(86, h - 86, 22):
        if abs(cy - mid_y) > 10:
            cv2.rectangle(img, (545, cy), (578, cy + 11), (130, 136, 145), -1)

    cv2.putText(
        img,
        camera_label,
        (14, h - 18),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.48,
        (148, 163, 184),
        1,
        cv2.LINE_AA,
    )
    return img


def _draw_vehicle(
    img: np.ndarray,
    x: int,
    y: int,
    w: int,
    h: int,
    color: Tuple[int, int, int],
    direction: int = 1,
    vehicle_type: str = "car",
    flash_tick: int = 0,
    damaged: bool = False,
) -> Tuple[int, int, int, int]:
    """Draw a stylized top-down vehicle and return its bounding box (x1, y1, x2, y2)."""
    x1, y1 = int(x - w // 2), int(y - h // 2)
    x2, y2 = x1 + w, y1 + h
    ih, iw = img.shape[:2]
    if x2 < 0 or x1 >= iw:
        return (max(0, x1), max(0, y1), min(iw - 1, x2), min(ih - 1, y2))

    # Drop shadow
    cv2.rectangle(img, (x1 + 3, y1 + 4), (x2 + 3, y2 + 4), (20, 22, 26), -1)
    # Chassis
    cv2.rectangle(img, (x1, y1), (x2, y2), color, -1)
    cv2.rectangle(img, (x1, y1), (x2, y2), (15, 20, 28), 1)

    # Windshield & rear glass
    if direction >= 0:
        wx1, wx2 = x1 + int(w * 0.56), x1 + int(w * 0.78)
        rx1, rx2 = x1 + int(w * 0.14), x1 + int(w * 0.30)
        head_x, tail_x = x2 - 2, x1 + 2
    else:
        wx1, wx2 = x1 + int(w * 0.22), x1 + int(w * 0.44)
        rx1, rx2 = x1 + int(w * 0.70), x1 + int(w * 0.86)
        head_x, tail_x = x1 + 2, x2 - 2

    cv2.rectangle(img, (wx1, y1 + 4), (wx2, y2 - 4), (38, 52, 72), -1)
    cv2.rectangle(img, (rx1, y1 + 5), (rx2, y2 - 5), (32, 42, 58), -1)

    # Headlights & tail lights
    cv2.circle(img, (head_x, y1 + 6), 3, (225, 248, 255), -1)
    cv2.circle(img, (head_x, y2 - 6), 3, (225, 248, 255), -1)
    cv2.circle(img, (tail_x, y1 + 6), 2, (40, 40, 235), -1)
    cv2.circle(img, (tail_x, y2 - 6), 2, (40, 40, 235), -1)

    if vehicle_type == "ambulance":
        # Red medical cross on roof
        cx, cy = (x1 + x2) // 2, (y1 + y2) // 2
        cv2.line(img, (cx - 7, cy), (cx + 7, cy), (40, 40, 235), 3)
        cv2.line(img, (cx, cy - 7), (cx, cy + 7), (40, 40, 235), 3)
        # Flashing red/blue strobe bar
        strobe_color = (50, 50, 255) if (flash_tick // 2) % 2 == 0 else (255, 140, 30)
        bar_x = cx + (8 if direction >= 0 else -8)
        cv2.rectangle(img, (bar_x - 3, y1 + 3), (bar_x + 3, y2 - 3), strobe_color, -1)

    if damaged:
        cv2.line(img, (x1 + 5, y1 + 5), (x2 - 5, y2 - 5), (50, 90, 255), 2)
        cv2.line(img, (x2 - 5, y1 + 5), (x1 + 5, y2 - 5), (50, 90, 255), 2)

    return (max(0, x1), max(0, y1), min(iw - 1, x2), min(ih - 1, y2))


def generate_live_scene_frame(scenario: str, tick: int) -> Tuple[np.ndarray, List[Detection], bool]:
    """Generate a live traffic frame + vehicle detections for one of 4 operational scenarios."""
    w, h = 800, 440
    label_map = {
        "normal_flow": "CAM-01 MADHYA MARG | NORMAL TRAFFIC FLOW",
        "near_miss_risk": "CAM-02 SECTOR 17 JUNCTION | CONVERGING RISK MONITOR",
        "collision_incident": "CAM-03 TRIBUNE CHOWK FLYOVER | INCIDENT DETECTION",
        "ambulance_corridor": "CAM-04 PGI HOSPITAL CORRIDOR | PRIORITY STREAM",
    }
    frame = _draw_road_backdrop(w, h, label_map.get(scenario, "CAM-01 LIVE FEED"))
    dets: List[Detection] = []
    forced_collision = False

    def add_veh(
        vx: float,
        vy: float,
        vw: int,
        vh: int,
        color: Tuple[int, int, int],
        vtype: str,
        speed_px_s: float,
        direction: int,
        conf: float = 0.91,
        damaged: bool = False,
        track_id: int = 1,
    ):
        box = _draw_vehicle(frame, int(vx), int(vy), vw, vh, color, direction, vtype, tick, damaged)
        if 8 < (box[2] - box[0]) and 8 < (box[3] - box[1]):
            dets.append(
                Detection(
                    box=box,
                    label=vtype,
                    confidence=conf,
                    is_emergency=(vtype == "ambulance"),
                    track_id=track_id,
                    speed_kmh=round(abs(speed_px_s) * 0.42, 1),
                    vx=speed_px_s * direction,
                    vy=0.0,
                )
            )

    t = tick * 0.1  # 10 FPS logical time

    if scenario == "normal_flow":
        specs = [
            ((120 + t * 95) % (w + 120) - 60, 256, 74, 34, (190, 145, 70), "car", 95, 1, 0.93, 1),
            ((430 + t * 105) % (w + 120) - 60, 256, 72, 34, (175, 175, 185), "car", 105, 1, 0.91, 2),
            ((240 + t * 82) % (w + 140) - 70, 328, 108, 40, (95, 130, 175), "truck", 82, 1, 0.89, 3),
            (w - ((90 + t * 98) % (w + 120) - 60), 112, 72, 34, (85, 165, 155), "car", 98, -1, 0.92, 4),
            (w - ((460 + t * 88) % (w + 140) - 70), 184, 112, 40, (195, 160, 60), "bus", 88, -1, 0.90, 5),
        ]
        for x, y, vw, vh, col, vt, spd, dir_, cf, tid in specs:
            add_veh(x, y, vw, vh, col, vt, spd, dir_, cf, False, tid)

    elif scenario == "near_miss_risk":
        # Two eastbound cars in lane 256 closing gap rapidly -> triggers early TTC risk warning
        cycle = tick % 45
        lead_x = 460 + cycle * 2.0
        chase_x = 260 + cycle * 6.2  # Closing fast from behind
        add_veh(lead_x, 256, 74, 34, (180, 185, 195), "car", 55, 1, 0.94, False, 1)
        add_veh(chase_x, 256, 76, 34, (70, 115, 225), "car", 165, 1, 0.92, False, 2)
        # Neighboring traffic
        add_veh((110 + t * 80) % (w + 120) - 60, 328, 104, 38, (110, 135, 165), "truck", 80, 1, 0.88, False, 3)
        add_veh(w - ((150 + t * 92) % (w + 120) - 60), 112, 72, 34, (145, 180, 140), "car", 92, -1, 0.91, False, 4)
        add_veh(w - ((490 + t * 86) % (w + 120) - 60), 184, 74, 34, (195, 145, 95), "car", 86, -1, 0.90, False, 5)

    elif scenario == "collision_incident":
        forced_collision = True
        # Two collided overlapping vehicles stationary near x=430, y=262 with hazard flare
        add_veh(420, 254, 76, 36, (85, 95, 210), "car", 0, 1, 0.95, True, 1)
        add_veh(462, 272, 78, 36, (190, 195, 205), "car", 0, -1, 0.93, True, 2)
        if tick % 4 < 2:
            cv2.circle(frame, (444, 263), 16, (40, 120, 255), 2)
        # Queued traffic behind collision
        add_veh(290, 256, 74, 34, (150, 170, 190), "car", 8, 1, 0.91, False, 3)
        add_veh(175, 256, 104, 40, (95, 125, 165), "truck", 5, 1, 0.89, False, 4)
        # Opposing lane moving slowly past scene
        add_veh(w - ((160 + t * 55) % (w + 120) - 60), 112, 72, 34, (165, 175, 145), "car", 55, -1, 0.90, False, 5)

    elif scenario == "ambulance_corridor":
        # High-priority ambulance moving cleanly in lane 256 while adjacent traffic yields
        amb_x = (80 + t * 145) % (w + 140) - 70
        add_veh(amb_x, 256, 94, 38, (242, 245, 250), "ambulance", 155, 1, 0.96, False, 1)
        add_veh((180 + t * 65) % (w + 120) - 60, 328, 72, 34, (160, 175, 190), "car", 65, 1, 0.91, False, 2)
        add_veh((520 + t * 70) % (w + 120) - 60, 328, 74, 34, (125, 150, 180), "car", 70, 1, 0.89, False, 3)
        add_veh(w - ((120 + t * 88) % (w + 120) - 60), 112, 72, 34, (190, 155, 85), "car", 88, -1, 0.92, False, 4)
        add_veh(w - ((480 + t * 84) % (w + 140) - 70), 184, 108, 40, (115, 155, 130), "bus", 84, -1, 0.90, False, 5)

    return frame, dets, forced_collision


def ensure_sample_assets() -> Dict[str, str]:
    """Create sample test traffic images and a sample MP4 video on disk if missing."""
    SAMPLES_DIR.mkdir(parents=True, exist_ok=True)
    files: Dict[str, str] = {}

    sample_configs = {
        "sample_normal_traffic.jpg": ("normal_flow", 12),
        "sample_collision_risk.jpg": ("near_miss_risk", 34),
        "sample_accident_scene.jpg": ("collision_incident", 8),
        "sample_ambulance_priority.jpg": ("ambulance_corridor", 18),
    }

    for fname, (scenario, tick) in sample_configs.items():
        path = SAMPLES_DIR / fname
        if not path.exists():
            frame, _, _ = generate_live_scene_frame(scenario, tick)
            cv2.imwrite(str(path), frame)
        files[fname] = str(path)

    video_path = SAMPLES_DIR / "sample_traffic_clip.mp4"
    if not video_path.exists():
        fourcc = cv2.VideoWriter_fourcc(*"mp4v")
        writer = cv2.VideoWriter(str(video_path), fourcc, 10.0, (800, 440))
        for i in range(40):
            sc = "near_miss_risk" if i < 20 else "ambulance_corridor"
            frame, _, _ = generate_live_scene_frame(sc, i)
            writer.write(frame)
        writer.release()
    files["sample_traffic_clip.mp4"] = str(video_path)
    return files
