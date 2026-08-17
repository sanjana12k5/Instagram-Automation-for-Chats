from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from typing import List

from app.db.database import get_db
from app.models.rule import Rule

router = APIRouter(prefix="", tags=["Rules"])


class RuleCreateRequest(BaseModel):
    keyword: str = Field(..., description="Keyword to match in comments (case-insensitive)")
    dm_message: str = Field(..., description="Message content to DM when keyword matches")


class RuleResponse(BaseModel):
    rule_id: str
    keyword: str
    dm_message: str


@router.post("/rules", response_model=RuleResponse, status_code=status.HTTP_201_CREATED)
def create_rule(payload: RuleCreateRequest, db: Session = Depends(get_db)):
    """
    Creates a new auto-response rule.
    Stores the rule in PostgreSQL. Keyword matching is case-insensitive.
    """
    if not payload.keyword.strip() or not payload.dm_message.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Keyword and dm_message must not be empty."
        )

    rule = Rule(
        keyword=payload.keyword.strip(),
        dm_message=payload.dm_message.strip()
    )
    db.add(rule)
    db.commit()
    db.refresh(rule)

    return RuleResponse(
        rule_id=rule.id,
        keyword=rule.keyword,
        dm_message=rule.dm_message
    )


@router.get("/rules", response_model=List[RuleResponse])
def list_rules(db: Session = Depends(get_db)):
    """Lists all configured rules."""
    rules = db.query(Rule).all()
    return [
        RuleResponse(
            rule_id=rule.id,
            keyword=rule.keyword,
            dm_message=rule.dm_message
        )
        for rule in rules
    ]
