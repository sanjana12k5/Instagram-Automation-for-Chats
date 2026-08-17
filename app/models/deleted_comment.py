from datetime import datetime, timezone
from sqlalchemy import Column, String, DateTime
from app.db.database import Base


class DeletedComment(Base):
    """
    SQLAlchemy model for tracking deleted comments.
    Used for out-of-order execution when comment.deleted arrives before comment.created.
    """
    __tablename__ = "deleted_comments"

    comment_id = Column(String, primary_key=True, index=True)
    created_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False
    )
