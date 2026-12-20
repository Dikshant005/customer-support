import logging
import threading
import time
from collections.abc import Callable

from app.config import settings
from app.gmail import Gmail
from app.pipeline import handle_message

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
logger = logging.getLogger("poller")


_poll_lock = threading.Lock()


def poll_once() -> int:
    gmail = Gmail()
    message_ids = gmail.list_new_message_ids()
    for message_id in message_ids:
        try:
            handle_message(gmail, message_id)
        except Exception:
            # One bad email must not stop the loop.
            logger.exception("Failed to process %s", message_id)
    return len(message_ids)


def schedule_poll(schedule: Callable[[Callable[[], None]], None]) -> bool:
    """Schedule a background poll via callback if idle; return False if already running."""
    if not _poll_lock.acquire(blocking=False):
        return False
    try:
        schedule(run_poll_background)
    except Exception:
        _poll_lock.release()
        raise
    return True


def run_poll_background() -> None:
    """Run one poll cycle and release the lock when done."""
    try:
        count = poll_once()
        if count:
            logger.info("Handled %s new messages", count)
    except Exception:
        logger.exception("Poll failed")
    finally:
        _poll_lock.release()


def poll_once_locked() -> int | None:
    """Run poll_once() if idle; return None when another poll is already running."""
    if not _poll_lock.acquire(blocking=False):
        return None
    try:
        return poll_once()
    finally:
        _poll_lock.release()


def main() -> None:
    logger.info("Polling every %s seconds", settings.poll_interval_seconds)
    while True:
        try:
            count = poll_once()
            if count:
                logger.info("Handled %s new messages", count)
        except Exception:
            logger.exception("Poll failed")
        time.sleep(settings.poll_interval_seconds)


if __name__ == "__main__":
    main()