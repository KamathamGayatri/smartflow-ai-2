"""Traffic signal priority simulation endpoints."""

from typing import Any, Dict, List
from fastapi import APIRouter
from pydantic import BaseModel

from ..ai.routing import network
from ..database import list_signal_events, log_signal_event

router = APIRouter(prefix="/api/signals", tags=["Traffic Signal Priority"])


class PreemptRequest(BaseModel):
    node_ids: List[str]
    active: bool = True
    reason: str = "Manual Emergency Corridor Preemption"


@router.get("/status")
def get_signals_status(tick: bool = True) -> Dict[str, Any]:
    """Return live phase & countdown of all traffic intersections."""
    signals = network.tick_signals() if tick else list(network.signal_state.values())
    active_preemptions = sum(1 for s in signals if s["preempted"])
    return {
        "signals": signals,
        "active_preemptions": active_preemptions,
        "events": list_signal_events(limit=20),
    }


@router.post("/preempt")
def preempt_signals(req: PreemptRequest) -> Dict[str, Any]:
    """Activate or clear Green Wave preemption for a list of intersections."""
    updated = network.preempt_corridor(req.node_ids, active=req.active)
    corridor = " → ".join(req.node_ids)
    action = "PREEMPT_GREEN" if req.active else "RESTORE_CYCLE"
    for item in updated:
        log_signal_event(
            item["id"],
            item["name"],
            action,
            corridor,
            req.reason,
        )
    return {"updated": updated, "action": action, "corridor": corridor}
