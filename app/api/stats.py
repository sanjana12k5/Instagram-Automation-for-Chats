from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.models.dm import DM
from app.models.duplicate_log import DuplicateLog

router = APIRouter(prefix="", tags=["Statistics"])


class StatsResponse(BaseModel):
    sent: int
    failed: int
    queued: int
    duplicates_blocked: int


@router.get("/stats", response_model=StatsResponse)
def get_stats(db: Session = Depends(get_db)):
    """
    Returns live statistics computed directly from PostgreSQL database values.
    
    - sent: DMs confirmed as delivered by the mock API
    - failed: DMs that failed permanently after all retry attempts or were cancelled
    - queued: DMs waiting to send or waiting on a retry/reconciliation
    - duplicates_blocked: Total duplicate events and duplicate DM attempts prevented
    """
    sent_count = db.query(DM).filter(DM.status == "delivered").count()
    failed_count = db.query(DM).filter(DM.status == "failed").count()
    queued_count = db.query(DM).filter(DM.status == "queued").count()
    duplicates_count = db.query(DuplicateLog).count()

    return StatsResponse(
        sent=sent_count,
        failed=failed_count,
        queued=queued_count,
        duplicates_blocked=duplicates_count
    )
