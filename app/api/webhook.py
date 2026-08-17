import logging
import threading
from fastapi import APIRouter, Request, HTTPException, Depends, status
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from app.db.database import get_db
from app.models.event import Event
from app.models.duplicate_log import DuplicateLog
from app.services.signature_service import verify_hmac_signature
from app.workers.celery_worker import process_webhook_event_task

logger = logging.getLogger(__name__)

router = APIRouter(prefix="", tags=["Webhook"])


@router.post("/webhook", status_code=status.HTTP_200_OK)
async def handle_webhook(request: Request, db: Session = Depends(get_db)):
    """
    Receives incoming comment events from PseudoGram mock API.
    Verifies HMAC signature, checks for duplicate event_id, persists event to Postgres,
    pushes async task to Celery worker, and immediately returns HTTP 200 in <50ms.
    """
    # 1. Read raw body for HMAC verification
    raw_body = await request.body()
    signature_header = request.headers.get("X-PseudoGram-Signature")

    # Verify signature
    if not verify_hmac_signature(raw_body, signature_header):
        logger.warning(f"Webhook signature verification failed. Signature: {signature_header}")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing HMAC signature"
        )

    # 2. Parse payload
    try:
        payload = await request.json()
    except Exception as e:
        logger.error(f"Failed to parse webhook JSON body: {e}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid JSON payload"
        )

    event_id = payload.get("event_id")
    event_type = payload.get("event_type", "unknown")
    data = payload.get("data", {})
    comment_id = data.get("comment_id")

    if not event_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Missing event_id in payload"
        )

    # 3. Duplicate event check against PostgreSQL
    existing_event = db.query(Event).filter(Event.event_id == event_id).first()
    if existing_event:
        logger.info(f"Duplicate event_id received: {event_id}. Logging duplicate and returning 200.")
        dup_log = DuplicateLog(duplicate_type="duplicate_event", reference_id=event_id)
        db.add(dup_log)
        db.commit()
        return {
            "status": "duplicate_ignored",
            "event_id": event_id,
            "message": "Event already received and processed."
        }

    # Store event in Postgres
    event_record = Event(
        event_id=event_id,
        event_type=event_type,
        comment_id=comment_id,
        processed=False
    )
    try:
        db.add(event_record)
        db.commit()
    except IntegrityError:
        db.rollback()
        dup_log = DuplicateLog(duplicate_type="duplicate_event", reference_id=event_id)
        db.add(dup_log)
        db.commit()
        return {
            "status": "duplicate_ignored",
            "event_id": event_id,
            "message": "Event already received."
        }

    # 4. Push task to Celery for background processing (completely non-blocking <5ms response)
    def _enqueue_async():
        try:
            process_webhook_event_task.apply_async(
                args=[event_id, event_type, payload],
                retry=False,
                expires=300
            )
        except Exception as exc:
            logger.warning(f"Could not enqueue Celery task: {exc}")

    threading.Thread(target=_enqueue_async, daemon=True).start()

    return {
        "status": "accepted",
        "event_id": event_id,
        "message": "Webhook received and queued for processing."
    }
