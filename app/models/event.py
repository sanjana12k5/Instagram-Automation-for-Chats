from datetime import datetime, timezone
from sqlalchemy import Column, String, Boolean, DateTime
from app.db.database import Base


class Event(Base):
    """
    SQLAlchemy model for storing all incoming webhook events for duplicate event detection
    and live statistics tracking.
    """
    __tablename__ = "events"

    event_id = Column(String, primary_key=True, index=True)
    event_type = Column(String, nullable=False, index=True)
    comment_id = Column(String, nullable=True, index=True)
    processed = Column(Boolean, default=False, nullable=False)
    is_duplicate = Column(Boolean, default=False, nullable=False, index=True)
    created_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False
    )
