import hmac
import secrets
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, FastAPI, Header, HTTPException
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from app import db, poller
from app.ai.classifier import kb_reference
from app.config import settings

app = FastAPI(title="AI customer support")
security = HTTPBasic(auto_error=False)


def require_login(credentials: HTTPBasicCredentials | None = Depends(security)) -> None:
    valid = (
        credentials is not None
        and settings.dashboard_password != ""
        and secrets.compare_digest(credentials.username.encode(), settings.dashboard_username.encode())
        and secrets.compare_digest(credentials.password.encode(), settings.dashboard_password.encode())
    )
    if not valid:
        raise HTTPException(status_code=401, detail="Wrong username or password")


def require_poll_secret(
    x_poll_secret: str | None = Header(default=None),
    authorization: str | None = Header(default=None),
) -> None:
    if not settings.poll_secret:
        raise HTTPException(status_code=503, detail="POLL_SECRET is not configured")
    token = x_poll_secret
    if not token and authorization and authorization.lower().startswith("bearer "):
        token = authorization[7:].strip()
    if not token or not hmac.compare_digest(token, settings.poll_secret):
        raise HTTPException(status_code=401, detail="Unauthorized")


class EntryUpdate(BaseModel):
    title: str
    content: str


api = APIRouter(prefix="/api", dependencies=[Depends(require_login)])


@api.get("/login")
def login() -> dict:
    return {"ok": True}


@api.get("/events")
def events() -> list[dict]:
    return db.list_events()


@api.get("/tickets")
def tickets() -> list[dict]:
    return db.list_tickets()


@api.get("/tickets/{ticket_id}/messages")
def ticket_messages(ticket_id: int) -> list[dict]:
    return db.list_messages(ticket_id)


@api.get("/knowledge-base")
def knowledge_base() -> list[dict]:
    return db.list_knowledge_base()


@api.put("/knowledge-base/{entry_id}")
def update_entry(entry_id: int, update: EntryUpdate) -> dict:
    entry = db.update_knowledge_base_entry(entry_id, update.title, update.content)
    if entry is None:
        raise HTTPException(status_code=404, detail="Entry not found")
    kb_reference.cache_clear()
    return entry


@api.post("/poll")
def poll() -> dict:
    count = poller.poll_once_locked()
    return {"messages": count or 0}


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.post("/poll", dependencies=[Depends(require_poll_secret)])
def trigger_poll(background_tasks: BackgroundTasks) -> dict:
    if not poller.schedule_poll(background_tasks.add_task):
        return {"status": "skipped", "reason": "poll already running"}
    return {"status": "started"}


app.include_router(api)

# The built dashboard. Mounted last, so the API routes above take precedence.
dashboard = Path(__file__).resolve().parent.parent / "dashboard" / "dist"
if dashboard.exists():
    app.mount("/", StaticFiles(directory=dashboard, html=True), name="dashboard")
