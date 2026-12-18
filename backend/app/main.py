"""FastAPI entrypoint for SmartFlow AI 2.0."""

from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .ai.scene_generator import ensure_sample_assets
from .database import init_db
from .routers import analytics, routing, signals, vision


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    ensure_sample_assets()
    yield


app = FastAPI(
    title="SmartFlow AI 2.0 API",
    description="AI-Based Accident Risk Prediction, Detection and Emergency Vehicle Prioritization for Intelligent Traffic Management",
    version="2.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(vision.router)
app.include_router(routing.router)
app.include_router(signals.router)
app.include_router(analytics.router)


@app.get("/api/health")
def health() -> dict:
    return {"status": "online", "system": "SmartFlow AI 2.0", "model": "YOLOv8n + RiskEngine"}
