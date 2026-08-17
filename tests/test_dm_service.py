import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from app.models.rule import Rule
from app.models.dm import DM
from app.services.dm_service import send_dm_to_mock_api


@pytest.mark.asyncio
async def test_send_dm_to_mock_api_success(db_session):
    rule = Rule(keyword="PRICE", dm_message="Price message")
    db_session.add(rule)
    db_session.commit()

    dm = DM(rule_id=rule.id, user_id="usr_send_1", comment_id="cmt_send_1", status="queued")
    db_session.add(dm)
    db_session.commit()

    mock_resp = MagicMock()
    mock_resp.status_code = 202
    mock_resp.json.return_value = {"dm_id": "dm_mock_123", "status": "queued"}
    mock_resp.headers = {"Content-Type": "application/json"}

    with patch("httpx.AsyncClient.post", new_callable=AsyncMock) as mock_post:
        mock_post.return_value = mock_resp
        status_code, data, headers = await send_dm_to_mock_api(dm, rule.dm_message)

        assert status_code == 202
        assert data["dm_id"] == "dm_mock_123"
        assert "Idempotency-Key" in mock_post.call_args.kwargs["headers"]
        assert mock_post.call_args.kwargs["headers"]["Idempotency-Key"] == f"{dm.rule_id}:{dm.user_id}:{dm.comment_id}"
