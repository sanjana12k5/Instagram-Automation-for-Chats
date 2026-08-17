import logging
from typing import Optional
import httpx
from sqlalchemy.orm import Session

from app.config import settings
from app.models.dm import DM

logger = logging.getLogger(__name__)


async def fetch_dm_status_from_mock_api(dm_id: str, client: Optional[httpx.AsyncClient] = None) -> tuple[int, dict]:
    """
    Calls GET /v1/dm/{dm_id} on mock API to check terminal status.
    Reads do NOT count against the rate limit.
    """
    url = f"{settings.MOCK_API_BASE_URL.rstrip('/')}/v1/dm/{dm_id}"
    headers = {
        "X-API-Key": settings.API_KEY,
    }

    should_close = False
    if client is None:
        client = httpx.AsyncClient(timeout=10.0)
        should_close = True

    try:
        response = await client.get(url, headers=headers)
        try:
            res_json = response.json()
        except Exception:
            res_json = {"text": response.text}
        return response.status_code, res_json
    except httpx.RequestError as exc:
        logger.error(f"Error fetching DM status for {dm_id}: {exc}")
        return 500, {"error": "request_failed", "detail": str(exc)}
    finally:
        if should_close:
            await client.aclose()


def update_dm_reconciled_status(dm_record: DM, mock_status: str, db: Session) -> str:
    """
    Updates the DM record status based on reconciliation result.
    Status can be 'delivered', 'failed', or 'queued'.
    Returns updated status.
    """
    if mock_status == "delivered":
        dm_record.status = "delivered"
        logger.info(f"DM {dm_record.id} (dm_id: {dm_record.dm_id}) confirmed delivered.")
    elif mock_status == "failed":
        # Will require retry if retries remaining
        logger.warning(f"DM {dm_record.id} (dm_id: {dm_record.dm_id}) reconciliation returned failed.")
    elif mock_status == "queued":
        dm_record.status = "queued"
        logger.info(f"DM {dm_record.id} (dm_id: {dm_record.dm_id}) still queued.")

    db.commit()
    db.refresh(dm_record)
    return dm_record.status
