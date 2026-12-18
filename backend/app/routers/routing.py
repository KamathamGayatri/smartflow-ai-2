"""Routing & congestion prediction API endpoints (Dijkstra & A* + Emergency Priority)."""

from typing import Any, Dict, List
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from ..ai.routing import network
from ..database import list_route_predictions, log_route_prediction, log_signal_event

router = APIRouter(prefix="/api/routing", tags=["Route Optimization"])


class RouteRequest(BaseModel):
    source: str = "N1"
    destination: str = "N4"
    algorithm: str = "astar"  # astar | dijkstra
    weather: str = "Clear"    # Clear | Cloudy | Rain | Fog | Storm
    hour: int = 18
    emergency_mode: bool = False
    auto_preempt_signals: bool = False


class EdgeIncidentRequest(BaseModel):
    edge_id: str
    blocked: bool


@router.get("/network")
def get_network() -> Dict[str, Any]:
    """Return full road network topology, live congestion levels, and signal states."""
    return network.snapshot()


@router.post("/predict")
def predict_and_optimize(req: RouteRequest) -> Dict[str, Any]:
    """Predict congestion, compute optimal & alternative routes, and optionally trigger Green Wave."""
    try:
        primary = network.find_optimal_route(
            source=req.source,
            destination=req.destination,
            algorithm=req.algorithm,
            weather=req.weather,
            hour=req.hour,
            emergency_mode=req.emergency_mode,
        )
        # Compute alternative path by penalizing middle edge of primary path
        avoid = {primary["edges"][len(primary["edges"]) // 2]["id"]} if len(primary["edges"]) >= 2 else set()
        alternative = network.find_optimal_route(
            source=req.source,
            destination=req.destination,
            algorithm=req.algorithm,
            weather=req.weather,
            hour=req.hour,
            emergency_mode=req.emergency_mode,
            avoid_edges=avoid,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    preempted_signals: List[Dict[str, Any]] = []
    if req.emergency_mode and req.auto_preempt_signals and len(primary["path"]) > 1:
        preempted_signals = network.preempt_corridor(primary["path"], active=True)
        for nid in primary["path"]:
            log_signal_event(
                nid,
                network.nodes[nid].name,
                "PREEMPT_GREEN",
                " → ".join(primary["path"]),
                f"Emergency route dispatch from {network.nodes[req.source].name} to {network.nodes[req.destination].name}",
            )

    # Hourly trend forecast curve modulated by weather
    weather_boost = {"Clear": 0, "Cloudy": 4, "Rain": 14, "Fog": 18, "Storm": 24}.get(req.weather, 0)
    hourly_trend = [
        {"hour": "6 AM", "congestion": min(98, 20 + weather_boost // 2)},
        {"hour": "9 AM", "congestion": min(98, 66 + weather_boost)},
        {"hour": "12 PM", "congestion": min(98, 42 + weather_boost // 2)},
        {"hour": "3 PM", "congestion": min(98, 38 + weather_boost // 2)},
        {"hour": "6 PM", "congestion": min(98, 82 + weather_boost)},
        {"hour": "9 PM", "congestion": min(98, 31 + weather_boost // 3)},
    ]

    log_route_prediction(
        source_node=req.source,
        destination_node=req.destination,
        algorithm=req.algorithm.upper(),
        emergency_mode=req.emergency_mode,
        congestion_pct=primary["avg_congestion_pct"],
        estimated_delay_min=primary["delay_min"],
        weather=req.weather,
        path=primary["path"],
    )

    cong = primary["avg_congestion_pct"]
    traffic_status = "High" if cong >= 65 else ("Medium" if cong >= 35 else "Low")

    return {
        "algorithm": req.algorithm.upper(),
        "emergency_mode": req.emergency_mode,
        "weather": req.weather,
        "traffic_status": traffic_status,
        "primary_route": primary,
        "alternative_route": alternative,
        "preempted_signals": preempted_signals,
        "hourly_trend": hourly_trend,
        "recommendation": (
            f"PRIORITY CORRIDOR ACTIVE: {' → '.join(primary['path_names'])} "
            f"(ETA {primary['estimated_time_min']} min, signals cleared)"
            if req.emergency_mode
            else f"Optimal path via {' → '.join(primary['path_names'])} saves "
            f"{max(0.5, round(alternative['estimated_time_min'] - primary['estimated_time_min'], 1))} min."
        ),
    }


@router.post("/edge-incident")
def toggle_edge_incident(req: EdgeIncidentRequest) -> Dict[str, Any]:
    """Simulate or clear an accident blockage on a road segment."""
    edge = network.set_edge_incident(req.edge_id, req.blocked)
    if edge is None:
        raise HTTPException(status_code=404, detail="Road edge not found.")
    return {"edge_id": edge.id, "road_name": edge.road_name, "accident_blocked": edge.accident_blocked}


@router.get("/history")
def route_history() -> Dict[str, Any]:
    """Return recent route predictions."""
    return {"items": list_route_predictions(limit=15)}
