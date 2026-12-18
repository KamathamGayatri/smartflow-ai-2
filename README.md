# SmartFlow AI 2.0
AI-Based Accident Risk Prediction, Detection and Emergency Vehicle Prioritization for Intelligent Traffic Management.

## Architecture
- **Backend**: Python, FastAPI, OpenCV, YOLOv8 (`ultralytics`), SQLite (`backend/data/smartflow.db`)
- **Frontend**: React 18, Vite, Lucide Icons (`http://localhost:4173`)

## Quick Start
1. **Start Backend** (Terminal 1):
   ```powershell
   cd backend
   uvicorn app.main:app --host 127.0.0.1 --port 8010 --reload
   ```
2. **Start Frontend** (Terminal 2):
   ```powershell
   cd frontend
   npm run dev
   ```
3. Open `http://localhost:4173` in your browser.
