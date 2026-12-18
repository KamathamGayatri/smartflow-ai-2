"""Analytics, KPI aggregation, alert acknowledgment, and CSV report export."""

import csv
import io
from typing import Any, Dict, Optional
from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse

from ..ai.routing import network
from ..database import acknowledge_incident, get_conn, list_incidents, list_signal_events

router = APIRouter(prefix="/api/analytics", tags=["Analytics & Reports"])


@router.get("/overview")
def get_analytics_overview() -> Dict[str, Any]:
    """Aggregate real-time KPIs, incident counts, and smart city traffic metrics."""
    incidents = list_incidents(limit=100)
    total_accidents = sum(1 for i in incidents if i["event_type"] == "ACCIDENT")
    total_warnings = sum(1 for i in incidents if i["event_type"] == "RISK_WARNING")
    total_emergency = sum(1 for i in incidents if i["event_type"] == "EMERGENCY_VEHICLE")
    unacked = sum(1 for i in incidents if i["acknowledged"] == 0)

    avg_cong = round(
        sum(e.congestion * 100.0 for e in network.edges) / max(1, len(network.edges)),
        1,
    )
    active_preemptions = sum(1 for s in network.signal_state.values() if s["preempted"])
    blocked_roads = sum(1 for e in network.edges if e.accident_blocked)

    with get_conn() as conn:
        pred_count = conn.execute("SELECT COUNT(*) FROM route_predictions").fetchone()[0]

    return {
        "kpis": {
            "total_incidents": len(incidents),
            "accidents_detected": total_accidents,
            "risk_warnings": total_warnings,
            "emergency_dispatches": total_emergency,
            "unacknowledged_alerts": unacked,
            "network_congestion_pct": avg_cong,
            "active_green_waves": active_preemptions,
            "blocked_segments": blocked_roads,
            "route_optimizations": pred_count,
        },
        "smart_city_metrics": {
            "average_traffic_flow": "1,420 veh/hr",
            "peak_traffic_hour": "5:30 PM – 7:00 PM",
            "traffic_density": f"{round(avg_cong * 0.68, 1)} veh/km",
            "road_utilization": f"{min(96, round(avg_cong + 18, 1))}%",
        },
        "vehicle_distribution": [
            {"type": "Cars", "count": 64, "pct": 62},
            {"type": "Trucks", "count": 16, "pct": 15},
            {"type": "Buses", "count": 11, "pct": 11},
            {"type": "Motorcycles", "count": 8, "pct": 8},
            {"type": "Ambulances", "count": 4, "pct": 4},
        ],
        "recent_alerts": incidents[:12],
        "signal_events": list_signal_events(limit=10),
    }


@router.get("/incidents")
def get_incidents(
    limit: int = 50,
    event_type: Optional[str] = None,
    unacknowledged_only: bool = False,
) -> Dict[str, Any]:
    """List incident, warning, and emergency detection logs."""
    return {
        "items": list_incidents(
            limit=limit,
            event_type=event_type,
            unacknowledged_only=unacknowledged_only,
        )
    }


@router.post("/alerts/{incident_id}/acknowledge")
def ack_alert(incident_id: int) -> Dict[str, Any]:
    """Acknowledge an incident alert."""
    ok = acknowledge_incident(incident_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Incident log not found.")
    return {"id": incident_id, "acknowledged": True}


@router.get("/export")
def export_incidents_csv() -> StreamingResponse:
    """Download incident and risk logs as a CSV report."""
    rows = list_incidents(limit=500)
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "ID",
            "Timestamp",
            "Event Type",
            "Severity",
            "Location",
            "Source Mode",
            "Risk Score (%)",
            "Confidence",
            "Vehicles Count",
            "Emergency Detected",
            "Acknowledged",
            "Description",
        ]
    )
    for r in rows:
        writer.writerow(
            [
                r["id"],
                r["timestamp"],
                r["event_type"],
                r["severity"],
                r["location"],
                r["source_mode"],
                r["risk_score"],
                r["confidence"],
                r["vehicles_count"],
                "Yes" if r["emergency_detected"] else "No",
                "Yes" if r["acknowledged"] else "No",
                r["description"],
            ]
        )
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=smartflow_ai_2_incident_report.csv"},
    )
