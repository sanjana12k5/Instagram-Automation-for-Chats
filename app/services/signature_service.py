import hmac
import hashlib
from app.config import settings


def verify_hmac_signature(raw_body: bytes, signature_header: str | None, secret: str | None = None) -> bool:
    """
    Verifies the HMAC-SHA256 signature of an incoming webhook request.
    
    Header format: `X-PseudoGram-Signature: sha256=<hex>`
    Secret defaults to settings.WEBHOOK_SECRET or settings.API_KEY.
    """
    if not signature_header:
        return False

    secret_key = (secret or settings.WEBHOOK_SECRET or settings.API_KEY).encode("utf-8")
    
    # Strip prefix 'sha256=' if present
    expected_hex = signature_header
    if signature_header.startswith("sha256="):
        expected_hex = signature_header[7:]

    computed_signature = hmac.new(
        secret_key,
        raw_body,
        hashlib.sha256
    ).hexdigest()

    return hmac.compare_digest(computed_signature.lower(), expected_hex.lower())
