import logging
import time
from concurrent.futures import ThreadPoolExecutor

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.services.document_processor import process_document_version

logger = logging.getLogger(__name__)

_executor = ThreadPoolExecutor(max_workers=get_settings().WORKER_CONCURRENCY)
QUEUE_KEY = "auditflow:extraction_queue"


def _run_job_sync(version_id: str) -> None:
    db = SessionLocal()
    try:
        process_document_version(db, version_id)
    finally:
        db.close()


def enqueue_extraction_job(version_id: str, synchronous: bool = False) -> None:
    """Enqueue document extraction via Redis if configured, else in-process worker."""
    if synchronous:
        _run_job_sync(version_id)
        return

    settings = get_settings()
    if settings.REDIS_URL:
        try:
            import redis

            client = redis.from_url(settings.REDIS_URL, socket_connect_timeout=1)
            client.rpush(QUEUE_KEY, version_id)
            return
        except Exception as exc:
            logger.warning("Redis unavailable (%s), running in local threadpool.", exc)

    _executor.submit(_run_job_sync, version_id)


def run_worker_loop() -> None:
    """Standalone worker process consuming Redis queue."""
    settings = get_settings()
    if not settings.REDIS_URL:
        logger.error("REDIS_URL is not set; standalone worker requires Redis.")
        return

    import redis

    client = redis.from_url(settings.REDIS_URL)
    logger.info("AuditFlow AI worker started, listening on %s", QUEUE_KEY)
    while True:
        try:
            item = client.blpop(QUEUE_KEY, timeout=5)
            if item:
                _, raw_id = item
                version_id = raw_id.decode("utf-8") if isinstance(raw_id, bytes) else str(raw_id)
                logger.info("Processing DocumentVersion %s", version_id)
                _run_job_sync(version_id)
        except Exception as exc:
            logger.exception("Worker loop error: %s", exc)
            time.sleep(2)


if __name__ == "__main__":
    run_worker_loop()
