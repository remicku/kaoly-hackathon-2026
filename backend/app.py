"""FastAPI app: the /api routes plus the React build (frontend/dist), in a single container."""
import asyncio
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, Request
from fastapi.exception_handlers import http_exception_handler
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from backend import config, state
from backend.agent.callbacks import router as callbacks_router
from backend.agent.vapi import router as vapi_router
from backend.agent.voice import router as voice_router
from backend.agent.whatsapp import router as whatsapp_router
from backend.api import cockpit, relances
from backend.api.agent import router as agent_router
from backend.api.brief import router as brief_router
from backend.api.clients import router as clients_router
from backend.api.compliance import router as compliance_router
from backend.api.planning import router as planning_router
from backend.api.invoices import router as invoices_router
from backend.api.quotes import router as quotes_router
from backend.engine.data import get_data
from backend.models import OutboxMessage
from backend import outbox as outbox_module

DIST = Path(__file__).parent.parent / "frontend" / "dist"



@asynccontextmanager
async def lifespan(_: FastAPI):
    await asyncio.to_thread(get_data)  # load the CSVs once at startup, not on the first visitor's request
    state.load()  # call-backs, sent messages, quotes… kept on the volume between deployments (STATE_DIR)
    await asyncio.to_thread(cockpit.warm)  # morning queues (invoices, collection, renewals)
    lots = asyncio.create_task(relances.boucle())  # payment reminders go out on their own, in batches
    sauvegarde = asyncio.create_task(state.autosave())
    yield
    lots.cancel()
    sauvegarde.cancel()
    state.save(force=True)


async def _activite(request: Request) -> None:
    """Une requête faite par la page de l'app dans un navigateur (pas un robot, un webhook ou le health check) :
    quelqu'un l'utilise, les messages automatiques peuvent partir (backend/api/relances.py)."""
    if request.headers.get("sec-fetch-site") == "same-origin":
        relances.signaler_activite()


app = FastAPI(title="Brévane 2.0", lifespan=lifespan, dependencies=[Depends(_activite)])


@app.get("/api/health")
def health() -> dict:
    return {"ok": True, "today": config.TODAY.isoformat()}


@app.get("/api/outbox", response_model=list[OutboxMessage])
def outbox() -> list[OutboxMessage]:
    return list(reversed(outbox_module.OUTBOX))


# Routers from backend/api/*.py: one line each, anywhere in this file (the front fallback below
# is a 404 handler, so it never shadows a route, whatever the order).
app.include_router(agent_router)
app.include_router(quotes_router)
app.include_router(invoices_router)
app.include_router(brief_router)
app.include_router(clients_router)
app.include_router(planning_router)
app.include_router(compliance_router)
app.include_router(whatsapp_router)
app.include_router(cockpit.router)
app.include_router(relances.router)
app.include_router(callbacks_router)
app.include_router(voice_router)
app.include_router(vapi_router)


# ------------------------------------------------------------------ front (React build)
if (DIST / "assets").is_dir():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")


@app.exception_handler(StarletteHTTPException)
async def front_fallback(request: Request, exc: StarletteHTTPException):
    """No route matched a GET outside /api: serve a file of the build, or index.html (front routes)."""
    path = request.url.path
    no_route = "endpoint" not in request.scope  # a matched route puts its endpoint in the scope
    if exc.status_code == 404 and request.method == "GET" and no_route and not path.startswith(("/api/", "/assets/")):
        file = (DIST / path.lstrip("/")).resolve()
        if file.is_file() and DIST.resolve() in file.parents:
            return FileResponse(file)
        if (DIST / "index.html").is_file():
            return FileResponse(DIST / "index.html")
    return await http_exception_handler(request, exc)
