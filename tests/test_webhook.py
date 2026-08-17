import json
from unittest.mock import patch


def test_webhook_unauthorized_missing_signature(client):
    payload = {"event_id": "evt_100", "event_type": "comment.created"}
    response = client.post("/webhook", json=payload)
    assert response.status_code == 401


def test_webhook_invalid_json(client, make_signature):
    body = b"invalid json content"
    sig = make_signature(body)
    response = client.post(
        "/webhook",
        content=body,
        headers={"X-PseudoGram-Signature": sig, "Content-Type": "application/json"}
    )
    assert response.status_code == 400


def test_webhook_missing_event_id(client, make_signature):
    payload = {"event_type": "comment.created"}
    raw_body = json.dumps(payload).encode("utf-8")
    sig = make_signature(raw_body)

    response = client.post(
        "/webhook",
        content=raw_body,
        headers={"X-PseudoGram-Signature": sig, "Content-Type": "application/json"}
    )
    assert response.status_code == 400


def test_webhook_success_fast_200(client, make_signature):
    payload = {
        "event_id": "evt_101",
        "event_type": "comment.created",
        "sent_at": "2026-08-10T09:14:22.481Z",
        "data": {
            "comment_id": "cmt_001",
            "post_id": "post_001",
            "text": "PRICE please",
            "from": {"user_id": "usr_001", "username": "user1"}
        }
    }
    raw_body = json.dumps(payload).encode("utf-8")
    sig = make_signature(raw_body)

    with patch("app.api.webhook.process_webhook_event_task.apply_async") as mock_apply:
        response = client.post(
            "/webhook",
            content=raw_body,
            headers={"X-PseudoGram-Signature": sig, "Content-Type": "application/json"}
        )
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "accepted"
        assert data["event_id"] == "evt_101"
        mock_apply.assert_called_once()


def test_webhook_duplicate_event_blocked(client, make_signature):
    payload = {
        "event_id": "evt_duplicate_1",
        "event_type": "comment.created",
        "data": {"comment_id": "cmt_002", "text": "PRICE", "from": {"user_id": "usr_002"}}
    }
    raw_body = json.dumps(payload).encode("utf-8")
    sig = make_signature(raw_body)

    with patch("app.api.webhook.process_webhook_event_task.apply_async"):
        # First call -> accepted
        res1 = client.post("/webhook", content=raw_body, headers={"X-PseudoGram-Signature": sig, "Content-Type": "application/json"})
        assert res1.status_code == 200
        assert res1.json()["status"] == "accepted"

        # Second call with same event_id -> duplicate ignored
        res2 = client.post("/webhook", content=raw_body, headers={"X-PseudoGram-Signature": sig, "Content-Type": "application/json"})
        assert res2.status_code == 200
        assert res2.json()["status"] == "duplicate_ignored"
