import uuid
from datetime import datetime, timezone
from sqlalchemy import Column, String, Text, DateTime
from app.db.database import Base


def generate_rule_id() -> str:
    return f"rule_{uuid.uuid4().hex[:12]}"


class Rule(Base):
    """
    SQLAlchemy model representing an Instagram auto-response rule.
    Keyword matching is case-insensitive and can match anywhere in the comment text.
    """
    __tablename__ = "rules"

    id = Column(String, primary_key=True, default=generate_rule_id)
    keyword = Column(String, nullable=False, index=True)
    dm_message = Column(Text, nullable=False)
    created_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False
    )
