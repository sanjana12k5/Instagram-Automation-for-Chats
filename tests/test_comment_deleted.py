from app.models.rule import Rule
from app.models.dm import DM
from app.models.deleted_comment import DeletedComment
from app.services.dm_service import check_is_comment_deleted, handle_comment_deleted_event


def test_comment_deleted_handling(db_session):
    rule = Rule(keyword="PRICE", dm_message="Message")
    db_session.add(rule)
    db_session.commit()

    dm = DM(rule_id=rule.id, user_id="usr_555", comment_id="cmt_del_1", status="queued")
    db_session.add(dm)
    db_session.commit()

    assert check_is_comment_deleted("cmt_del_1", db_session) is False

    # Receive comment.deleted event
    handle_comment_deleted_event("cmt_del_1", db_session)

    assert check_is_comment_deleted("cmt_del_1", db_session) is True

    # Verify queued DM for that comment_id was cancelled (status updated to failed)
    db_session.refresh(dm)
    assert dm.status == "failed"
