import uuid
from datetime import datetime, timezone
from sqlalchemy import Column, String, DateTime
from app.db.database import Base


def generate_duplicate_id() -> str:
    return f"dup_{uuid.uuid4().hex[:12]}"


class DuplicateLog(Base):
    """
    SQLAlchemy model to store every blocked duplicate (duplicate event or duplicate DM attempt).
    Used to calculate GET /stats duplicates_blocked accurately from database queries.
    """
    __tablename__ = "duplicate_logs"

    id = Column(String, primary_key=True, default=generate_duplicate_id)
    duplicate_type = Column(String, nullable=False, index=True)  # 'duplicate_event' or 'duplicate_dm'
    reference_id = Column(String, nullable=True, index=True)      # event_id or rule_id:user_id
    created_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False
    )
