from app.models.rule import Rule
from app.models.dm import DM
from app.services.dm_service import create_dm_record


def test_prevent_duplicate_dm_same_rule_and_user(db_session):
    rule = Rule(keyword="PRICE", dm_message="Price message")
    db_session.add(rule)
    db_session.commit()

    # First DM creation for user_1 and rule.id -> returns new record
    dm1, is_dup1 = create_dm_record(rule.id, "usr_999", "cmt_100", db_session)
    assert is_dup1 is False
    assert dm1.rule_id == rule.id
    assert dm1.user_id == "usr_999"

    # Second DM creation attempt for same rule.id and user_1 -> returns duplicate True
    dm2, is_dup2 = create_dm_record(rule.id, "usr_999", "cmt_101", db_session)
    assert is_dup2 is True
    assert dm2.id == dm1.id

    # Verify only 1 DM record exists in database for user_999
    dm_count = db_session.query(DM).filter(DM.rule_id == rule.id, DM.user_id == "usr_999").count()
    assert dm_count == 1
