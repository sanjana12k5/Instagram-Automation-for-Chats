from unittest.mock import patch, MagicMock
import pytest
from celery.exceptions import Retry
from app.models.event import Event
from app.models.rule import Rule
from app.models.dm import DM
from app.models.deleted_comment import DeletedComment
from app.workers.celery_worker import (
    process_webhook_event_task,
    send_dm_task,
    reconcile_dm_task,
)


def test_process_webhook_event_task_comment_created(db_session):
    rule = Rule(keyword="PRICE", dm_message="Here is the price list")
    db_session.add(rule)
    db_session.commit()
    rule_id_expected = rule.id

    event = Event(event_id="evt_test_1", event_type="comment.created", comment_id="cmt_t1", processed=False)
    db_session.add(event)
    db_session.commit()

    payload = {
        "event_id": "evt_test_1",
        "event_type": "comment.created",
        "data": {
            "comment_id": "cmt_t1",
            "text": "Please give me the PRICE",
            "from": {"user_id": "usr_t1"}
        }
    }

    with patch("app.workers.celery_worker.SessionLocal", return_value=db_session), \
         patch("app.workers.celery_worker.send_dm_task.delay") as mock_send_delay:
        process_webhook_event_task("evt_test_1", "comment.created", payload)

        updated_event = db_session.query(Event).filter(Event.event_id == "evt_test_1").first()
        assert updated_event.processed is True
        mock_send_delay.assert_called_once()

        dm = db_session.query(DM).filter(DM.user_id == "usr_t1").first()
        assert dm is not None
        assert dm.rule_id == rule_id_expected
        assert dm.status == "queued"


def test_process_webhook_event_task_comment_deleted(db_session):
    event = Event(event_id="evt_test_del", event_type="comment.deleted", comment_id="cmt_del_99", processed=False)
    db_session.add(event)
    db_session.commit()

    payload = {
        "event_id": "evt_test_del",
        "event_type": "comment.deleted",
        "data": {"comment_id": "cmt_del_99"}
    }

    with patch("app.workers.celery_worker.SessionLocal", return_value=db_session):
        process_webhook_event_task("evt_test_del", "comment.deleted", payload)

        updated_event = db_session.query(Event).filter(Event.event_id == "evt_test_del").first()
        assert updated_event.processed is True


def test_send_dm_task_success_202(db_session):
    rule = Rule(keyword="PRICE", dm_message="Price list")
    db_session.add(rule)
    db_session.commit()

    dm = DM(rule_id=rule.id, user_id="usr_202", comment_id="cmt_202", status="queued")
    db_session.add(dm)
    db_session.commit()
    dm_id_internal = dm.id

    with patch("app.workers.celery_worker.SessionLocal", return_value=db_session), \
         patch("app.workers.celery_worker.rate_limiter.acquire", return_value=(True, 0.0)), \
         patch("app.workers.celery_worker.asyncio.run", return_value=(202, {"dm_id": "dm_mock_202"}, {})), \
         patch("app.workers.celery_worker.reconcile_dm_task.apply_async") as mock_reconcile:
        send_dm_task(dm_id_internal)

        updated_dm = db_session.query(DM).filter(DM.id == dm_id_internal).first()
        assert updated_dm.dm_id == "dm_mock_202"
        assert updated_dm.status == "queued"
        mock_reconcile.assert_called_once()


def test_send_dm_task_rate_limited_429(db_session):
    rule = Rule(keyword="PRICE", dm_message="Price list")
    db_session.add(rule)
    db_session.commit()

    dm = DM(rule_id=rule.id, user_id="usr_429", comment_id="cmt_429", status="queued")
    db_session.add(dm)
    db_session.commit()
    dm_id_internal = dm.id

    with patch("app.workers.celery_worker.SessionLocal", return_value=db_session), \
         patch("app.workers.celery_worker.rate_limiter.acquire", return_value=(True, 0.0)), \
         patch("app.workers.celery_worker.asyncio.run", return_value=(429, {"error": "rate_limited"}, {"Retry-After": "30"})), \
         patch.object(send_dm_task, "retry", side_effect=Retry):
        
        with pytest.raises(Retry):
            send_dm_task(dm_id_internal)


def test_send_dm_task_rate_limiter_blocked(db_session):
    rule = Rule(keyword="PRICE", dm_message="Price list")
    db_session.add(rule)
    db_session.commit()

    dm = DM(rule_id=rule.id, user_id="usr_block", comment_id="cmt_block", status="queued")
    db_session.add(dm)
    db_session.commit()
    dm_id_internal = dm.id

    with patch("app.workers.celery_worker.SessionLocal", return_value=db_session), \
         patch("app.workers.celery_worker.rate_limiter.acquire", return_value=(False, 5.0)), \
         patch.object(send_dm_task, "retry", side_effect=Retry):
        
        with pytest.raises(Retry):
            send_dm_task(dm_id_internal)


def test_send_dm_task_max_retries_exhausted(db_session):
    rule = Rule(keyword="PRICE", dm_message="Price list")
    db_session.add(rule)
    db_session.commit()

    dm = DM(rule_id=rule.id, user_id="usr_max", comment_id="cmt_max", status="queued", retry_count=5)
    db_session.add(dm)
    db_session.commit()
    dm_id_internal = dm.id

    with patch("app.workers.celery_worker.SessionLocal", return_value=db_session), \
         patch("app.workers.celery_worker.rate_limiter.acquire", return_value=(True, 0.0)), \
         patch("app.workers.celery_worker.asyncio.run", return_value=(500, {"error": "server_error"}, {})):
        
        send_dm_task(dm_id_internal)
        updated_dm = db_session.query(DM).filter(DM.id == dm_id_internal).first()
        assert updated_dm.status == "failed"


def test_send_dm_task_400_non_retryable(db_session):
    rule = Rule(keyword="PRICE", dm_message="Price list")
    db_session.add(rule)
    db_session.commit()

    dm = DM(rule_id=rule.id, user_id="usr_400", comment_id="cmt_400", status="queued")
    db_session.add(dm)
    db_session.commit()
    dm_id_internal = dm.id

    with patch("app.workers.celery_worker.SessionLocal", return_value=db_session), \
         patch("app.workers.celery_worker.rate_limiter.acquire", return_value=(True, 0.0)), \
         patch("app.workers.celery_worker.asyncio.run", return_value=(400, {"error": "bad_request"}, {})):
        send_dm_task(dm_id_internal)

        updated_dm = db_session.query(DM).filter(DM.id == dm_id_internal).first()
        assert updated_dm.status == "failed"


def test_send_dm_task_500_retryable(db_session):
    rule = Rule(keyword="PRICE", dm_message="Price list")
    db_session.add(rule)
    db_session.commit()

    dm = DM(rule_id=rule.id, user_id="usr_500", comment_id="cmt_500", status="queued", retry_count=0)
    db_session.add(dm)
    db_session.commit()
    dm_id_internal = dm.id

    with patch("app.workers.celery_worker.SessionLocal", return_value=db_session), \
         patch("app.workers.celery_worker.rate_limiter.acquire", return_value=(True, 0.0)), \
         patch("app.workers.celery_worker.asyncio.run", return_value=(500, {"error": "internal_error"}, {})), \
         patch.object(send_dm_task, "retry", side_effect=Retry):
        
        with pytest.raises(Retry):
            send_dm_task(dm_id_internal)

        updated_dm = db_session.query(DM).filter(DM.id == dm_id_internal).first()
        assert updated_dm.retry_count == 1
        assert updated_dm.status == "queued"


def test_reconcile_dm_task_delivered(db_session):
    rule = Rule(keyword="TEST", dm_message="Msg")
    db_session.add(rule)
    db_session.commit()

    dm = DM(rule_id=rule.id, user_id="usr_rec", comment_id="cmt_rec", dm_id="dm_rec_1", status="queued")
    db_session.add(dm)
    db_session.commit()
    dm_id_internal = dm.id

    with patch("app.workers.celery_worker.SessionLocal", return_value=db_session), \
         patch("app.workers.celery_worker.asyncio.run", return_value=(200, {"status": "delivered"})):
        reconcile_dm_task(dm_id_internal)

        updated_dm = db_session.query(DM).filter(DM.id == dm_id_internal).first()
        assert updated_dm.status == "delivered"


def test_reconcile_dm_task_still_queued(db_session):
    rule = Rule(keyword="TEST", dm_message="Msg")
    db_session.add(rule)
    db_session.commit()

    dm = DM(rule_id=rule.id, user_id="usr_rec_q", comment_id="cmt_rec_q", dm_id="dm_rec_q", status="queued")
    db_session.add(dm)
    db_session.commit()
    dm_id_internal = dm.id

    with patch("app.workers.celery_worker.SessionLocal", return_value=db_session), \
         patch("app.workers.celery_worker.asyncio.run", return_value=(200, {"status": "queued"})), \
         patch("app.workers.celery_worker.reconcile_dm_task.apply_async") as mock_reconcile_async:
        reconcile_dm_task(dm_id_internal)

        mock_reconcile_async.assert_called_once_with(args=[dm_id_internal], countdown=5)


def test_reconcile_dm_task_failed_triggers_retry(db_session):
    rule = Rule(keyword="TEST", dm_message="Msg")
    db_session.add(rule)
    db_session.commit()

    dm = DM(rule_id=rule.id, user_id="usr_rec2", comment_id="cmt_rec2", dm_id="dm_rec_2", status="queued", retry_count=0)
    db_session.add(dm)
    db_session.commit()
    dm_id_internal = dm.id

    with patch("app.workers.celery_worker.SessionLocal", return_value=db_session), \
         patch("app.workers.celery_worker.asyncio.run", return_value=(200, {"status": "failed"})), \
         patch("app.workers.celery_worker.send_dm_task.apply_async") as mock_send_async:
        reconcile_dm_task(dm_id_internal)

        updated_dm = db_session.query(DM).filter(DM.id == dm_id_internal).first()
        assert updated_dm.retry_count == 1
        assert updated_dm.status == "queued"
        mock_send_async.assert_called_once()
