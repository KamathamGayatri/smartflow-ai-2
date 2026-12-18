"""City road graph, congestion prediction, and Dijkstra / A* emergency route optimization."""

import heapq
import math
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple


@dataclass
class RoadNode:
    id: str
    name: str
    x: float  # SVG map coordinate 0..800
    y: float  # SVG map coordinate 0..460
    zone: str
    has_signal: bool = True


@dataclass
class RoadEdge:
    id: str
    u: str
    v: str
    road_name: str
    distance_km: float
    base_speed_kmh: float
    congestion: float  # 0.0 to 1.0
    accident_blocked: bool = False


class TrafficNetwork:
    """In-memory intelligent city road network supporting Dijkstra and A* routing."""

    def __init__(self) -> None:
        self.nodes: Dict[str, RoadNode] = {}
        self.edges: List[RoadEdge] = []
        self.adj: Dict[str, List[Tuple[str, RoadEdge]]] = {}
        self.signal_state: Dict[str, Dict[str, Any]] = {}
        self._build_default_network()

    def _build_default_network(self) -> None:
        nodes_data = [
            RoadNode("N1", "Sector 17 Plaza", 90, 120, "Central Business District"),
            RoadNode("N2", "PGI Medical Junction", 260, 85, "Hospital Zone"),
            RoadNode("N3", "Madhya Marg Hub", 440, 105, "Commercial Artery"),
            RoadNode("N4", "IT Park Gateway", 690, 110, "Tech Corridor"),
            RoadNode("N5", "Rose Garden Circle", 155, 235, "Civic Zone"),
            RoadNode("N6", "ISBT Sector 43", 120, 370, "Transit Terminal"),
            RoadNode("N7", "Aroma Crossroads", 335, 225, "Midtown"),
            RoadNode("N8", "Sector 22 Market", 315, 365, "Retail District"),
            RoadNode("N9", "Tribune Chowk", 535, 260, "Highway Interchange"),
            RoadNode("N10", "Industrial Area Ph-1", 525, 390, "Industrial Belt"),
            RoadNode("N11", "GMCH-32 Hospital", 705, 265, "Emergency Care"),
            RoadNode("N12", "Airport Ring Road", 710, 395, "Expressway"),
        ]
        for node in nodes_data:
            self.nodes[node.id] = node
            self.adj[node.id] = []
            self.signal_state[node.id] = {
                "id": node.id,
                "name": node.name,
                "ns_phase": "GREEN" if int(node.id[1:]) % 2 == 1 else "RED",
                "ew_phase": "RED" if int(node.id[1:]) % 2 == 1 else "GREEN",
                "countdown_sec": 18 + (int(node.id[1:]) * 3) % 20,
                "preempted": False,
                "preempt_corridor": None,
                "queue_vehicles": 6 + (int(node.id[1:]) * 4) % 18,
            }

        edges_data = [
            RoadEdge("E1", "N1", "N2", "Jan Marg", 2.4, 50, 0.28),
            RoadEdge("E2", "N2", "N3", "Madhya Marg West", 2.9, 55, 0.42),
            RoadEdge("E3", "N3", "N4", "IT Park Expressway", 3.6, 65, 0.24),
            RoadEdge("E4", "N1", "N5", "Udyog Path", 2.1, 45, 0.35),
            RoadEdge("E5", "N5", "N6", "Dakshin Marg West", 2.5, 50, 0.46),
            RoadEdge("E6", "N5", "N7", "Himalaya Marg", 2.3, 45, 0.52),
            RoadEdge("E7", "N2", "N7", "Vikas Marg", 2.7, 50, 0.31),
            RoadEdge("E8", "N3", "N7", "Sarovar Path", 2.2, 45, 0.64),
            RoadEdge("E9", "N7", "N8", "Sector 22 Avenue", 2.0, 40, 0.71),
            RoadEdge("E10", "N6", "N8", "Vidyut Path", 2.8, 50, 0.38),
            RoadEdge("E11", "N7", "N9", "Purv Marg Link", 3.0, 55, 0.78),
            RoadEdge("E12", "N3", "N9", "Dakshin Bypass", 3.1, 60, 0.33),
            RoadEdge("E13", "N8", "N10", "Dakshin Marg East", 3.2, 55, 0.49),
            RoadEdge("E14", "N9", "N10", "Hallomajra Link", 2.1, 50, 0.58),
            RoadEdge("E15", "N9", "N11", "Medical Rapidway", 2.6, 60, 0.26),
            RoadEdge("E16", "N4", "N11", "East Ring Road", 2.8, 65, 0.19),
            RoadEdge("E17", "N10", "N12", "Airport Highway", 3.0, 70, 0.34),
            RoadEdge("E18", "N11", "N12", "Express Link", 2.4, 65, 0.22),
        ]
        for edge in edges_data:
            self.edges.append(edge)
            self.adj[edge.u].append((edge.v, edge))
            self.adj[edge.v].append((edge.u, edge))

    def _weather_multiplier(self, weather: str) -> float:
        mapping = {
            "Clear": 1.0,
            "Cloudy": 1.06,
            "Rain": 1.28,
            "Fog": 1.38,
            "Storm": 1.52,
        }
        return mapping.get(weather, 1.0)

    def _time_multiplier(self, hour: int) -> float:
        if 8 <= hour <= 10 or 17 <= hour <= 20:
            return 1.34  # Peak rush hours
        if 11 <= hour <= 16:
            return 1.10
        return 0.85

    def _edge_travel_cost(
        self,
        edge: RoadEdge,
        weather_mult: float,
        time_mult: float,
        emergency_mode: bool,
    ) -> float:
        if edge.accident_blocked:
            return 1e6 if not emergency_mode else 450.0  # Emergency avoids blocked segment if any alternative exists

        effective_cong = min(0.95, edge.congestion * time_mult * 0.85)
        if emergency_mode:
            # Signal preemption cuts congestion penalty by 65%
            effective_cong *= 0.35
        speed_factor = max(0.18, 1.0 - effective_cong * 0.78)
        effective_speed = (edge.base_speed_kmh * speed_factor) / weather_mult
        travel_minutes = (edge.distance_km / max(8.0, effective_speed)) * 60.0
        return travel_minutes

    def _heuristic(self, a: str, b: str) -> float:
        na, nb = self.nodes[a], self.nodes[b]
        pixel_dist = math.hypot(na.x - nb.x, na.y - nb.y)
        approx_km = pixel_dist / 90.0
        return (approx_km / 65.0) * 60.0

    def find_optimal_route(
        self,
        source: str,
        destination: str,
        algorithm: str = "astar",
        weather: str = "Clear",
        hour: int = 18,
        emergency_mode: bool = False,
        avoid_edges: Optional[set] = None,
    ) -> Dict[str, Any]:
        """Compute optimal path using A* or Dijkstra with dynamic congestion and weather weights."""
        if source not in self.nodes or destination not in self.nodes:
            raise ValueError("Invalid source or destination node ID.")
        if source == destination:
            return {
                "path": [source],
                "path_names": [self.nodes[source].name],
                "edges": [],
                "total_distance_km": 0.0,
                "estimated_time_min": 0.0,
                "baseline_time_min": 0.0,
                "delay_min": 0.0,
                "avg_congestion_pct": 0.0,
            }

        weather_mult = self._weather_multiplier(weather)
        time_mult = self._time_multiplier(hour)
        avoid_edges = avoid_edges or set()

        dist: Dict[str, float] = {nid: float("inf") for nid in self.nodes}
        prev: Dict[str, Optional[Tuple[str, RoadEdge]]] = {nid: None for nid in self.nodes}
        dist[source] = 0.0
        pq: List[Tuple[float, str]] = [(0.0, source)]

        while pq:
            _, u = heapq.heappop(pq)
            if u == destination:
                break
            for v, edge in self.adj[u]:
                penalty = 35.0 if edge.id in avoid_edges else 0.0
                weight = self._edge_travel_cost(edge, weather_mult, time_mult, emergency_mode) + penalty
                cand = dist[u] + weight
                if cand < dist[v]:
                    dist[v] = cand
                    prev[v] = (u, edge)
                    h = self._heuristic(v, destination) if algorithm.lower() == "astar" else 0.0
                    heapq.heappush(pq, (cand + h, v))

        path_nodes: List[str] = []
        path_edges: List[RoadEdge] = []
        curr: Optional[str] = destination
        while curr is not None:
            path_nodes.append(curr)
            step = prev[curr]
            if step is None:
                break
            path_edges.append(step[1])
            curr = step[0]
        path_nodes.reverse()
        path_edges.reverse()

        total_dist = sum(e.distance_km for e in path_edges)
        baseline_min = sum((e.distance_km / e.base_speed_kmh) * 60.0 for e in path_edges)
        est_min = sum(self._edge_travel_cost(e, weather_mult, time_mult, emergency_mode) for e in path_edges)
        delay_min = max(0.0, est_min - baseline_min)
        avg_cong = (
            (sum(min(1.0, e.congestion * time_mult * 0.85) for e in path_edges) / len(path_edges)) * 100.0
            if path_edges
            else 0.0
        )

        return {
            "path": path_nodes,
            "path_names": [self.nodes[n].name for n in path_nodes],
            "edges": [
                {
                    "id": e.id,
                    "road_name": e.road_name,
                    "from": e.u,
                    "to": e.v,
                    "distance_km": e.distance_km,
                    "congestion_pct": round(min(100.0, e.congestion * time_mult * 85.0), 1),
                    "accident_blocked": e.accident_blocked,
                }
                for e in path_edges
            ],
            "total_distance_km": round(total_dist, 2),
            "estimated_time_min": round(est_min, 1),
            "baseline_time_min": round(baseline_min, 1),
            "delay_min": round(delay_min, 1),
            "avg_congestion_pct": round(avg_cong, 1),
        }

    def set_edge_incident(self, edge_id: str, blocked: bool) -> Optional[RoadEdge]:
        """Mark or clear an accident blockage on a road segment."""
        for edge in self.edges:
            if edge.id == edge_id:
                edge.accident_blocked = blocked
                if blocked:
                    edge.congestion = max(edge.congestion, 0.92)
                return edge
        return None

    def preempt_corridor(self, node_ids: List[str], active: bool = True) -> List[Dict[str, Any]]:
        """Flip traffic signals along a route to Green Wave priority or restore normal cycle."""
        updated = []
        for idx, nid in enumerate(node_ids):
            if nid in self.signal_state:
                sig = self.signal_state[nid]
                if active:
                    sig["preempted"] = True
                    sig["ew_phase"] = "GREEN"
                    sig["ns_phase"] = "RED"
                    sig["countdown_sec"] = 45 - idx * 3
                    sig["preempt_corridor"] = " → ".join(node_ids)
                else:
                    sig["preempted"] = False
                    sig["preempt_corridor"] = None
                    sig["countdown_sec"] = 22
                updated.append(dict(sig))
        return updated

    def tick_signals(self) -> List[Dict[str, Any]]:
        """Advance signal countdowns by 1 second for live simulation."""
        for sig in self.signal_state.values():
            if sig["preempted"]:
                sig["countdown_sec"] = max(10, sig["countdown_sec"] - 1)
                if sig["countdown_sec"] <= 10:
                    sig["countdown_sec"] = 45
            else:
                sig["countdown_sec"] -= 1
                if sig["countdown_sec"] <= 0:
                    sig["ns_phase"], sig["ew_phase"] = sig["ew_phase"], sig["ns_phase"]
                    sig["countdown_sec"] = 24
        return list(self.signal_state.values())

    def snapshot(self) -> Dict[str, Any]:
        """Serialize nodes, edges, and signal states for the frontend map."""
        return {
            "nodes": [
                {
                    "id": n.id,
                    "name": n.name,
                    "x": n.x,
                    "y": n.y,
                    "zone": n.zone,
                    "signal": self.signal_state[n.id],
                }
                for n in self.nodes.values()
            ],
            "edges": [
                {
                    "id": e.id,
                    "u": e.u,
                    "v": e.v,
                    "road_name": e.road_name,
                    "distance_km": e.distance_km,
                    "base_speed_kmh": e.base_speed_kmh,
                    "congestion_pct": round(e.congestion * 100, 1),
                    "accident_blocked": e.accident_blocked,
                }
                for e in self.edges
            ],
        }


network = TrafficNetwork()
