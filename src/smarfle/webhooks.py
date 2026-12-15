"""Webhook signature check.

Every delivery is a POST with
  X-Webhook-Signature: hex HMAC-SHA256 of the raw request body, keyed with the webhook's secret
  X-Webhook-Timestamp: ISO 8601 send time
Pass the raw body bytes exactly as received, before parsing the JSON.
"""

from __future__ import annotations

import hashlib
import hmac
from typing import Optional, Union


def sign_webhook_body(raw_body: Union[bytes, str], secret: str) -> str:
    """Hex HMAC-SHA256 of the body with your webhook secret."""
    body = raw_body.encode("utf-8") if isinstance(raw_body, str) else raw_body
    return hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()


def verify_webhook_signature(raw_body: Union[bytes, str], signature: Optional[str], secret: str) -> bool:
    """True when the X-Webhook-Signature header matches the raw body and your secret."""
    if not signature or not secret:
        return False
    expected = sign_webhook_body(raw_body, secret)
    return hmac.compare_digest(expected, signature.strip().lower())
