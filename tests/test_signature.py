from app.services.signature_service import verify_hmac_signature
import hmac
import hashlib


def test_verify_signature_valid():
    secret = "my_secret_key"
    body = b'{"event_id": "evt_123"}'
    computed_hex = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    
    # Header with sha256= prefix
    header = f"sha256={computed_hex}"
    assert verify_hmac_signature(body, header, secret) is True

    # Raw hex header
    assert verify_hmac_signature(body, computed_hex, secret) is True


def test_verify_signature_invalid():
    secret = "my_secret_key"
    body = b'{"event_id": "evt_123"}'
    
    assert verify_hmac_signature(body, "sha256=invalid_hash", secret) is False
    assert verify_hmac_signature(body, None, secret) is False
