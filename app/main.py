import hmac
import logging
import threading

from fastapi import BackgroundTasks, FastAPI, Header, HTTPException

from app.config import settings
from app.poller import poll_once

logger = logging.getLogger(__name__)
app = FastAPI(title="AI customer support")
_poll_lock = threading.Lock()


def _run_poll() -> None:
    try:
        count = poll_once()
        if count:
            logger.info("Handled %s new messages", count)
    except Exception:
        logger.exception("Poll failed")
    finally:
        _poll_lock.release()


def _verify_poll_secret(x_poll_secret: str | None, authorization: str | None) -> None:
    if not settings.poll_secret:
        raise HTTPException(status_code=503, detail="POLL_SECRET is not configured")
    token = x_poll_secret
    if not token and authorization and authorization.lower().startswith("bearer "):
        token = authorization[7:].strip()
    if not token or not hmac.compare_digest(token, settings.poll_secret):
        raise HTTPException(status_code=401, detail="Unauthorized")


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.post("/poll")
def trigger_poll(
    background_tasks: BackgroundTasks,
    x_poll_secret: str | None = Header(default=None),
    authorization: str | None = Header(default=None),
) -> dict:
    _verify_poll_secret(x_poll_secret, authorization)
    if not _poll_lock.acquire(blocking=False):
        return {"status": "skipped", "reason": "poll already running"}
    try:
        background_tasks.add_task(_run_poll)
    except Exception:
        _poll_lock.release()
        raise
    return {"status": "started"}