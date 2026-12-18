"""SQLite persistence layer for SmartFlow AI 2.0 logs, alerts, routes, and signals."""

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional

DB_PATH = Path(__file__).resolve().parent.parent / "data" / "smartflow.db"


@contextmanager
def get_conn():
    """Yield a SQLite connection with row dictionary access."""
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db() -> None:
    """Create tables if missing and seed initial telemetry records if empty."""
    with get_conn() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS incident_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT NOT NULL,
                event_type TEXT NOT NULL,          -- ACCIDENT | RISK_WARNING | EMERGENCY_VEHICLE
                severity TEXT NOT NULL,            -- LOW | MODERATE | HIGH | CRITICAL
                location TEXT NOT NULL,
                source_mode TEXT NOT NULL,         -- LIVE_CAMERA | IMAGE_UPLOAD | VIDEO_UPLOAD
                description TEXT NOT NULL,
                confidence REAL NOT NULL,
                risk_score REAL NOT NULL,
                vehicles_count INTEGER NOT NULL DEFAULT 0,
                emergency_detected INTEGER NOT NULL DEFAULT 0,
                acknowledged INTEGER NOT NULL DEFAULT 0,
                metadata_json TEXT
            );

            CREATE TABLE IF NOT EXISTS route_predictions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT NOT NULL,
                source_node TEXT NOT NULL,
                destination_node TEXT NOT NULL,
                algorithm TEXT NOT NULL,
                emergency_mode INTEGER NOT NULL DEFAULT 0,
                congestion_pct REAL NOT NULL,
                estimated_delay_min REAL NOT NULL,
                weather TEXT NOT NULL,
                recommended_path_json TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS signal_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT NOT NULL,
                intersection_id TEXT NOT NULL,
                intersection_name TEXT NOT NULL,
                action TEXT NOT NULL,              -- PREEMPT_GREEN | RESTORE_CYCLE
                corridor TEXT NOT NULL,
                reason TEXT NOT NULL
            );
            """
        )

        count = conn.execute("SELECT COUNT(*) FROM incident_logs").fetchone()[0]
        if count == 0:
            _seed_initial_data(conn)


def _seed_initial_data(conn: sqlite3.Connection) -> None:
    """Populate realistic baseline logs so analytics and logs are immediately meaningful."""
    now = datetime.now()
    seed_incidents = [
        (
            (now - timedelta(minutes=42)).isoformat(timespec="seconds"),
            "RISK_WARNING",
            "HIGH",
            "Sector 17 Plaza -> Madhya Marg",
            "LIVE_CAMERA",
            "Rapid deceleration and low Time-To-Collision (1.4s) detected between two sedans in Lane 2.",
            0.89,
            78.4,
            14,
            0,
            1,
            json.dumps({"ttc_sec": 1.4, "lane": 2}),
        ),
        (
            (now - timedelta(minutes=27)).isoformat(timespec="seconds"),
            "EMERGENCY_VEHICLE",
            "MODERATE",
            "PGI Hospital Corridor -> Sector 14",
            "LIVE_CAMERA",
            "Ambulance detected with active lightbar; Green Wave corridor requested across 3 junctions.",
            0.94,
            41.0,
            19,
            1,
            1,
            json.dumps({"unit_type": "Ambulance", "priority": "P1"}),
        ),
        (
            (now - timedelta(minutes=11)).isoformat(timespec="seconds"),
            "ACCIDENT",
            "CRITICAL",
            "Tribune Chowk Flyover",
            "VIDEO_UPLOAD",
            "Multi-vehicle collision anomaly: overlapping stationary bounding boxes with zero velocity > 4s.",
            0.92,
            96.5,
            11,
            0,
            0,
            json.dumps({"severity_class": "SEVERE", "blocked_lanes": [1, 2]}),
        ),
    ]
    conn.executemany(
        """
        INSERT INTO incident_logs (
            timestamp, event_type, severity, location, source_mode,
            description, confidence, risk_score, vehicles_count,
            emergency_detected, acknowledged, metadata_json
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        seed_incidents,
    )

    seed_signals = [
        (
            (now - timedelta(minutes=26)).isoformat(timespec="seconds"),
            "N2",
            "PGI Medical Junction",
            "PREEMPT_GREEN",
            "E-W Corridor",
            "Ambulance priority detection triggered automatic Green Wave",
        ),
        (
            (now - timedelta(minutes=24)).isoformat(timespec="seconds"),
            "N2",
            "PGI Medical Junction",
            "RESTORE_CYCLE",
            "E-W Corridor",
            "Emergency unit cleared intersection; normal adaptive timing restored",
        ),
    ]
    conn.executemany(
        """
        INSERT INTO signal_events (
            timestamp, intersection_id, intersection_name, action, corridor, reason
        ) VALUES (?, ?, ?, ?, ?, ?)
        """,
        seed_signals,
    )


def log_incident(
    event_type: str,
    severity: str,
    location: str,
    source_mode: str,
    description: str,
    confidence: float,
    risk_score: float,
    vehicles_count: int,
    emergency_detected: bool,
    metadata: Optional[Dict[str, Any]] = None,
) -> int:
    """Insert an incident, risk warning, or emergency detection record."""
    with get_conn() as conn:
        cur = conn.execute(
            """
            INSERT INTO incident_logs (
                timestamp, event_type, severity, location, source_mode,
                description, confidence, risk_score, vehicles_count,
                emergency_detected, acknowledged, metadata_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?)
            """,
            (
                datetime.now().isoformat(timespec="seconds"),
                event_type,
                severity,
                location,
                source_mode,
                description,
                round(float(confidence), 3),
                round(float(risk_score), 1),
                int(vehicles_count),
                1 if emergency_detected else 0,
                json.dumps(metadata or {}),
            ),
        )
        return int(cur.lastrowid)


def list_incidents(
    limit: int = 50,
    event_type: Optional[str] = None,
    unacknowledged_only: bool = False,
) -> List[Dict[str, Any]]:
    """Fetch recent incident logs with optional filters."""
    clauses = []
    params: List[Any] = []
    if event_type and event_type != "ALL":
        clauses.append("event_type = ?")
        params.append(event_type)
    if unacknowledged_only:
        clauses.append("acknowledged = 0")

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    params.append(limit)

    with get_conn() as conn:
        rows = conn.execute(
            f"SELECT * FROM incident_logs {where_sql} ORDER BY id DESC LIMIT ?",
            params,
        ).fetchall()
    return [dict(r) for r in rows]


def acknowledge_incident(incident_id: int) -> bool:
    """Mark an incident alert as acknowledged."""
    with get_conn() as conn:
        cur = conn.execute(
            "UPDATE incident_logs SET acknowledged = 1 WHERE id = ?",
            (incident_id,),
        )
        return cur.rowcount > 0


def log_route_prediction(
    source_node: str,
    destination_node: str,
    algorithm: str,
    emergency_mode: bool,
    congestion_pct: float,
    estimated_delay_min: float,
    weather: str,
    path: List[str],
) -> int:
    """Store a route optimization query."""
    with get_conn() as conn:
        cur = conn.execute(
            """
            INSERT INTO route_predictions (
                timestamp, source_node, destination_node, algorithm,
                emergency_mode, congestion_pct, estimated_delay_min,
                weather, recommended_path_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                datetime.now().isoformat(timespec="seconds"),
                source_node,
                destination_node,
                algorithm,
                1 if emergency_mode else 0,
                round(float(congestion_pct), 1),
                round(float(estimated_delay_min), 1),
                weather,
                json.dumps(path),
            ),
        )
        return int(cur.lastrowid)


def log_signal_event(
    intersection_id: str,
    intersection_name: str,
    action: str,
    corridor: str,
    reason: str,
) -> int:
    """Record a signal preemption or restoration action."""
    with get_conn() as conn:
        cur = conn.execute(
            """
            INSERT INTO signal_events (
                timestamp, intersection_id, intersection_name, action, corridor, reason
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                datetime.now().isoformat(timespec="seconds"),
                intersection_id,
                intersection_name,
                action,
                corridor,
                reason,
            ),
        )
        return int(cur.lastrowid)


def list_signal_events(limit: int = 30) -> List[Dict[str, Any]]:
    """Return recent traffic signal preemption audit logs."""
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM signal_events ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()
    return [dict(r) for r in rows]


def list_route_predictions(limit: int = 20) -> List[Dict[str, Any]]:
    """Return recent route optimization predictions."""
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM route_predictions ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()
    return [dict(r) for r in rows]
