import asyncio
import logging
from celery import Celery
from celery.exceptions import Retry, MaxRetriesExceededError
from app.config import settings
from app.db.database import SessionLocal
from app.models.event import Event
from app.models.rule import Rule
from app.models.dm import DM
from app.models.deleted_comment import DeletedComment
from app.services.dm_service import (
    find_matching_rules,
    check_is_comment_deleted,
    handle_comment_deleted_event,
    create_dm_record,
    send_dm_to_mock_api,
)
from app.services.reconciliation_service import (
    fetch_dm_status_from_mock_api,
    update_dm_reconciled_status,
)
from app.services.retry_service import get_retry_delay, should_retry_status_code
from app.utils.rate_limiter import rate_limiter

logger = logging.getLogger(__name__)

# Initialize Celery app
celery_app = Celery(
    "linkplease_workers",
    broker=settings.REDIS_URL,
    backend=settings.REDIS_URL,
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    broker_connection_retry_on_startup=False,
    broker_transport_options={
        "max_retries": 1,
        "interval_start": 0,
        "interval_step": 0,
        "socket_timeout": 1.0,
    },
)


@celery_app.task(name="process_webhook_event", bind=True, max_retries=3)
def process_webhook_event_task(self, event_id: str, event_type: str, payload: dict):
    """
    Background worker task to process a webhook event asynchronously.
    """
    db = SessionLocal()
    try:
        event_record = db.query(Event).filter(Event.event_id == event_id).first()
        if not event_record:
            logger.warning(f"Event {event_id} not found in DB during async processing.")
            return

        if event_type == "comment.deleted":
            data = payload.get("data", {})
            comment_id = data.get("comment_id")
            if comment_id:
                handle_comment_deleted_event(comment_id, db)
            event_record.processed = True
            db.commit()
            return

        if event_type == "comment.created":
            data = payload.get("data", {})
            comment_id = data.get("comment_id")
            text = data.get("text", "")
            user_info = data.get("from", {})
            user_id = user_info.get("user_id")

            if not comment_id or not user_id:
                logger.warning(f"Event {event_id} missing comment_id or user_id.")
                event_record.processed = True
                db.commit()
                return

            # Check if comment was already deleted (out-of-order deletion)
            if check_is_comment_deleted(comment_id, db):
                logger.info(f"Skipping DM for comment {comment_id} as it was marked deleted.")
                event_record.processed = True
                db.commit()
                return

            matching_rules = find_matching_rules(text, db)
            for rule in matching_rules:
                dm_record, is_duplicate = create_dm_record(rule.id, user_id, comment_id, db)
                if is_duplicate:
                    logger.info(f"Duplicate DM blocked for rule {rule.id} and user {user_id}.")
                else:
                    # Enqueue sending DM task
                    send_dm_task.delay(dm_record.id)

            event_record.processed = True
            db.commit()

    except Exception as exc:
        db.rollback()
        logger.error(f"Error processing webhook event {event_id}: {exc}")
        raise self.retry(exc=exc, countdown=2)
    finally:
        db.close()


@celery_app.task(name="send_dm_task", bind=True, max_retries=10)
def send_dm_task(self, dm_record_id: str):
    """
    Celery task to send a DM via mock API with rate limiting and exponential backoff retry.
    """
    db = SessionLocal()
    try:
        dm_record = db.query(DM).filter(DM.id == dm_record_id).first()
        if not dm_record:
            logger.warning(f"DM record {dm_record_id} not found.")
            return

        if dm_record.status not in ("queued", "retrying"):
            logger.info(f"DM record {dm_record_id} status is '{dm_record.status}', skipping send.")
            return

        # Check comment deletion
        if check_is_comment_deleted(dm_record.comment_id, db):
            dm_record.status = "failed"
            db.commit()
            logger.info(f"DM record {dm_record_id} marked failed due to comment deletion.")
            return

        # Check rate limiter
        allowed, wait_time = rate_limiter.acquire()
        if not allowed:
            logger.info(f"Rate limit reached, retrying send_dm_task for {dm_record_id} in {wait_time:.1f}s")
            raise self.retry(countdown=int(wait_time) + 1)

        rule = db.query(Rule).filter(Rule.id == dm_record.rule_id).first()
        if not rule:
            logger.error(f"Rule {dm_record.rule_id} not found for DM {dm_record_id}.")
            dm_record.status = "failed"
            db.commit()
            return

        # Execute async HTTP call synchronously within Celery worker thread
        status_code, response_data, headers = asyncio.run(
            send_dm_to_mock_api(dm_record, rule.dm_message)
        )

        if status_code == 202:
            dm_id = response_data.get("dm_id")
            dm_record.dm_id = dm_id
            dm_record.status = "queued"
            db.commit()
            logger.info(f"DM {dm_record_id} accepted with dm_id {dm_id}. Scheduling reconciliation in 10s.")
            reconcile_dm_task.apply_async(args=[dm_record.id], countdown=10)

        elif status_code == 429:
            retry_after = int(headers.get("Retry-After", 60))
            rate_limiter.record_retry_after(retry_after)
            logger.warning(f"Rate limited (429) on DM {dm_record_id}. Retry-After: {retry_after}s.")
            raise self.retry(countdown=retry_after)

        elif should_retry_status_code(status_code):
            dm_record.retry_count += 1
            delay = get_retry_delay(dm_record.retry_count - 1)
            if delay is not None:
                dm_record.status = "queued"
                db.commit()
                logger.warning(f"HTTP {status_code} on DM {dm_record_id}. Retrying attempt #{dm_record.retry_count} in {delay}s.")
                raise self.retry(countdown=delay)
            else:
                dm_record.status = "failed"
                db.commit()
                logger.error(f"Max retries exhausted for DM {dm_record_id}. Marked as failed.")

        else:
            # Non-retryable error (e.g. 400 Bad Request)
            dm_record.status = "failed"
            db.commit()
            logger.error(f"Non-retryable error {status_code} for DM {dm_record_id}: {response_data}")

    except MaxRetriesExceededError:
        dm_record = db.query(DM).filter(DM.id == dm_record_id).first()
        if dm_record:
            dm_record.status = "failed"
            db.commit()
    except Exception as exc:
        if isinstance(exc, Retry):
            raise exc
        logger.error(f"Unexpected exception in send_dm_task for {dm_record_id}: {exc}")
        dm_record = db.query(DM).filter(DM.id == dm_record_id).first()
        if dm_record:
            dm_record.retry_count += 1
            delay = get_retry_delay(dm_record.retry_count - 1)
            if delay is not None:
                db.commit()
                raise self.retry(exc=exc, countdown=delay)
            else:
                dm_record.status = "failed"
                db.commit()
    finally:
        db.close()


@celery_app.task(name="reconcile_dm_task", bind=True, max_retries=10)
def reconcile_dm_task(self, dm_record_id: str):
    """
    Celery task to poll GET /v1/dm/{dm_id} after 10s and update DM status.
    If mock status is 'failed', triggers automatic retry if remaining retries exist.
    """
    db = SessionLocal()
    try:
        dm_record = db.query(DM).filter(DM.id == dm_record_id).first()
        if not dm_record or not dm_record.dm_id:
            logger.warning(f"Reconciliation skipped for {dm_record_id}: record or dm_id missing.")
            return

        status_code, response_data = asyncio.run(
            fetch_dm_status_from_mock_api(dm_record.dm_id)
        )

        if status_code == 200:
            mock_status = response_data.get("status")
            logger.info(f"Reconciliation status for DM {dm_record.dm_id}: {mock_status}")

            if mock_status == "delivered":
                dm_record.status = "delivered"
                db.commit()
                logger.info(f"DM {dm_record_id} delivered successfully.")

            elif mock_status == "failed":
                dm_record.retry_count += 1
                delay = get_retry_delay(dm_record.retry_count - 1)
                if delay is not None:
                    dm_record.status = "queued"
                    dm_record.dm_id = None  # Reset dm_id for resend
                    db.commit()
                    logger.warning(f"Reconciliation reported 'failed'. Retrying send_dm_task in {delay}s.")
                    send_dm_task.apply_async(args=[dm_record.id], countdown=delay)
                else:
                    dm_record.status = "failed"
                    db.commit()
                    logger.error(f"Reconciliation reported 'failed' and max retries reached for DM {dm_record_id}.")

            elif mock_status == "queued":
                # Still queued on mock server, schedule another reconciliation check in 5 seconds
                logger.info(f"DM {dm_record.dm_id} still queued on mock server. Checking again in 5s.")
                reconcile_dm_task.apply_async(args=[dm_record.id], countdown=5)
        else:
            logger.warning(f"Reconciliation HTTP {status_code} for DM {dm_record_id}. Retrying check in 5s.")
            reconcile_dm_task.apply_async(args=[dm_record.id], countdown=5)

    except Exception as exc:
        logger.error(f"Error in reconcile_dm_task for {dm_record_id}: {exc}")
    finally:
        db.close()
