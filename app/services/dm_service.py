import logging
from typing import List, Optional
import httpx
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from app.config import settings
from app.models.rule import Rule
from app.models.dm import DM
from app.models.event import Event
from app.models.deleted_comment import DeletedComment
from app.models.duplicate_log import DuplicateLog
from app.utils.rate_limiter import rate_limiter

logger = logging.getLogger(__name__)


def find_matching_rules(comment_text: str, db: Session) -> List[Rule]:
    """
    Finds all rules where the keyword matches case-insensitively anywhere inside comment_text.
    """
    if not comment_text:
        return []
    
    all_rules = db.query(Rule).all()
    matching_rules = []
    comment_lower = comment_text.lower()
    
    for rule in all_rules:
        if rule.keyword and rule.keyword.lower() in comment_lower:
            matching_rules.append(rule)
            
    return matching_rules


def check_is_comment_deleted(comment_id: str, db: Session) -> bool:
    """Checks if a comment has already been marked as deleted."""
    if not comment_id:
        return False
    return db.query(DeletedComment).filter(DeletedComment.comment_id == comment_id).first() is not None


def handle_comment_deleted_event(comment_id: str, db: Session) -> None:
    """
    Handles a comment.deleted event.
    Stores the deleted comment_id to handle out-of-order execution,
    and cancels any pending queued DM for this comment_id.
    """
    if not comment_id:
        return

    # Record in deleted_comments table if not present
    existing = db.query(DeletedComment).filter(DeletedComment.comment_id == comment_id).first()
    if not existing:
        deleted_rec = DeletedComment(comment_id=comment_id)
        db.add(deleted_rec)
        db.commit()

    # Cancel any queued DMs for this comment_id
    queued_dms = db.query(DM).filter(DM.comment_id == comment_id, DM.status == "queued").all()
    for dm_rec in queued_dms:
        dm_rec.status = "failed"  # Cancelled due to comment deletion
        logger.info(f"Cancelled DM record {dm_rec.id} because comment {comment_id} was deleted.")
    
    if queued_dms:
        db.commit()


def create_dm_record(rule_id: str, user_id: str, comment_id: str, db: Session) -> tuple[Optional[DM], bool]:
    """
    Attempts to create a new DM database record for (rule_id, user_id).
    Returns (dm_record, is_duplicate).
    If a record for (rule_id, user_id) already exists, records duplicate log and returns (existing_record, True).
    """
    # First check existing record
    existing_dm = db.query(DM).filter(DM.rule_id == rule_id, DM.user_id == user_id).first()
    if existing_dm:
        logger.info(f"Duplicate DM detected for rule {rule_id} and user {user_id}.")
        dup_log = DuplicateLog(duplicate_type="duplicate_dm", reference_id=f"{rule_id}:{user_id}")
        db.add(dup_log)
        db.commit()
        return existing_dm, True

    try:
        new_dm = DM(
            rule_id=rule_id,
            user_id=user_id,
            comment_id=comment_id,
            status="queued",
            retry_count=0
        )
        db.add(new_dm)
        db.commit()
        db.refresh(new_dm)
        return new_dm, False
    except IntegrityError:
        db.rollback()
        dup_log = DuplicateLog(duplicate_type="duplicate_dm", reference_id=f"{rule_id}:{user_id}")
        db.add(dup_log)
        db.commit()
        existing_dm = db.query(DM).filter(DM.rule_id == rule_id, DM.user_id == user_id).first()
        return existing_dm, True


async def send_dm_to_mock_api(dm_record: DM, rule_message: str, client: Optional[httpx.AsyncClient] = None) -> tuple[int, dict, dict]:
    """
    Sends DM request to mock PseudoGram API POST /v1/dm/send.
    Returns (status_code, response_data, headers).
    Includes Idempotency-Key: rule_id:user_id:comment_id
    """
    url = f"{settings.MOCK_API_BASE_URL.rstrip('/')}/v1/dm/send"
    headers = {
        "X-API-Key": settings.API_KEY,
        "Idempotency-Key": f"{dm_record.rule_id}:{dm_record.user_id}:{dm_record.comment_id}",
        "Content-Type": "application/json",
    }
    payload = {
        "recipient_user_id": dm_record.user_id,
        "message": rule_message,
        "comment_id": dm_record.comment_id,
    }

    should_close = False
    if client is None:
        client = httpx.AsyncClient(timeout=10.0)
        should_close = True

    try:
        response = await client.post(url, json=payload, headers=headers)
        try:
            res_json = response.json()
        except Exception:
            res_json = {"text": response.text}
            
        return response.status_code, res_json, dict(response.headers)
    except httpx.RequestError as exc:
        logger.error(f"HTTP request error sending DM for {dm_record.id}: {exc}")
        return 500, {"error": "request_failed", "detail": str(exc)}, {}
    finally:
        if should_close:
            await client.aclose()
