from app.models.rule import Rule
from app.models.dm import DM
from app.models.duplicate_log import DuplicateLog


def test_get_stats_accurate_counts(client, db_session):
    rule = Rule(keyword="PRICE", dm_message="Message")
    db_session.add(rule)
    db_session.commit()

    # Add DMs with different statuses
    dm1 = DM(rule_id=rule.id, user_id="usr_1", comment_id="c1", status="delivered")
    dm2 = DM(rule_id=rule.id, user_id="usr_2", comment_id="c2", status="delivered")
    dm3 = DM(rule_id=rule.id, user_id="usr_3", comment_id="c3", status="failed")
    dm4 = DM(rule_id=rule.id, user_id="usr_4", comment_id="c4", status="queued")
    db_session.add_all([dm1, dm2, dm3, dm4])

    # Add duplicate logs
    dup1 = DuplicateLog(duplicate_type="duplicate_event", reference_id="evt_1")
    dup2 = DuplicateLog(duplicate_type="duplicate_dm", reference_id="rule:usr_1")
    db_session.add_all([dup1, dup2])

    db_session.commit()

    response = client.get("/stats")
    assert response.status_code == 200
    data = response.json()

    assert data["sent"] == 2
    assert data["failed"] == 1
    assert data["queued"] == 1
    assert data["duplicates_blocked"] == 2
