"""Application FastAPI (version minimale posée par A en attendant B1 : health + routeurs)."""
from fastapi import FastAPI

from backend import config
from backend.api.agent import router as agent_router

app = FastAPI(title="Brévane 2.0")


@app.get("/api/health")
async def health() -> dict:
    return {"ok": True, "today": config.TODAY.isoformat()}


app.include_router(agent_router)
