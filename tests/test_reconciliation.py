import pytest
from unittest.mock import patch, MagicMock, AsyncMock
from app.models.rule import Rule
from app.models.dm import DM
from app.services.reconciliation_service import fetch_dm_status_from_mock_api, update_dm_reconciled_status


@pytest.mark.asyncio
async def test_fetch_dm_status_mock():
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {
        "dm_id": "dm_7c1f0a",
        "status": "delivered",
        "recipient_user_id": "usr_3b91fe"
    }

    with patch("httpx.AsyncClient.get", new_callable=AsyncMock) as mock_get:
        mock_get.return_value = mock_resp

        status_code, data = await fetch_dm_status_from_mock_api("dm_7c1f0a")
        assert status_code == 200
        assert data["status"] == "delivered"


def test_update_dm_reconciled_status(db_session):
    rule = Rule(keyword="TEST", dm_message="Test message")
    db_session.add(rule)
    db_session.commit()

    dm = DM(rule_id=rule.id, user_id="usr_111", comment_id="cmt_111", dm_id="dm_111", status="queued")
    db_session.add(dm)
    db_session.commit()

    # Update to delivered
    updated_status = update_dm_reconciled_status(dm, "delivered", db_session)
    assert updated_status == "delivered"
    assert dm.status == "delivered"
