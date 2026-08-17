import uuid
from datetime import datetime, timezone
from sqlalchemy import Column, String, Integer, DateTime, UniqueConstraint, ForeignKey
from app.db.database import Base


def generate_dm_record_id() -> str:
    return f"dmrec_{uuid.uuid4().hex[:12]}"


class DM(Base):
    """
    SQLAlchemy model representing a DM dispatch record.
    Database-level UNIQUE constraint on (rule_id, user_id) guarantees that
    the same user never receives a DM for the same rule twice.
    """
    __tablename__ = "dms"

    id = Column(String, primary_key=True, default=generate_dm_record_id)
    rule_id = Column(String, ForeignKey("rules.id"), nullable=False, index=True)
    user_id = Column(String, nullable=False, index=True)
    comment_id = Column(String, nullable=False, index=True)
    dm_id = Column(String, nullable=True, index=True)
    status = Column(String, nullable=False, default="queued", index=True)
    retry_count = Column(Integer, nullable=False, default=0)
    created_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False
    )
    updated_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False
    )

    __table_args__ = (
        UniqueConstraint("rule_id", "user_id", name="uq_rule_user"),
    )
