"""Official Python client for the Smarfle API (https://www.smarfle.com/docs/api)."""

from ._client import DEFAULT_BASE_URL, Smarfle, SmarfleError
from ._version import __version__
from .webhooks import sign_webhook_body, verify_webhook_signature

__all__ = [
    "Smarfle",
    "SmarfleError",
    "DEFAULT_BASE_URL",
    "verify_webhook_signature",
    "sign_webhook_body",
    "__version__",
]
