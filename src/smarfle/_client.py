"""Smarfle REST API v1 client. Spec: https://www.smarfle.com/api/v1/openapi.json"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Dict, Iterator, List, Optional

from ._version import __version__

DEFAULT_BASE_URL = "https://www.smarfle.com/api/v1"

JSON = Dict[str, Any]


class SmarfleError(Exception):
    """Raised for every failed call.

    status       HTTP status (0 when Smarfle could not be reached)
    code         unauthorized, forbidden, plan_required, account_inactive, not_found,
                 invalid_request, conflict, rate_limited, server_error or network_error
    existing_id  on a 409 conflict, the id of the record that already exists
    retry_after  seconds to wait, from the Retry-After header on a 429
    """

    def __init__(
        self,
        status: int,
        code: str,
        message: str,
        existing_id: Optional[str] = None,
        retry_after: Optional[int] = None,
    ) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message
        self.existing_id = existing_id
        self.retry_after = retry_after

    def __repr__(self) -> str:
        return f"SmarfleError(status={self.status}, code={self.code!r}, message={self.message!r})"


def _clean(params: Optional[Dict[str, Any]]) -> Dict[str, str]:
    out: Dict[str, str] = {}
    for k, v in (params or {}).items():
        if v is None or v == "":
            continue
        if isinstance(v, bool):
            out[k] = "true" if v else "false"
        else:
            out[k] = str(v)
    return out


class _Resource:
    def __init__(self, client: "Smarfle") -> None:
        self._c = client


class _Account(_Resource):
    def get(self) -> JSON:
        """The business and key this API key belongs to."""
        return self._c._request("GET", "/me")


class _Customers(_Resource):
    def list(self, **params: Any) -> JSON:
        """One page. Filters: limit, cursor, created_since, updated_since, email, phone, status, q."""
        return self._c._request("GET", "/customers", params)

    def list_all(self, **params: Any) -> Iterator[JSON]:
        """Every match, following next_cursor page after page."""
        return self._c._paginate("/customers", params)

    def get(self, customer_id: str) -> JSON:
        return self._c._request("GET", f"/customers/{_quote(customer_id)}")

    def create(self, **fields: Any) -> JSON:
        """first_name is required. Optional: last_name, company_name, email, phone, status, notes,
        address_street, address_unit, address_city, address_state, address_zip."""
        return self._c._request("POST", "/customers", body=fields)

    def update(self, customer_id: str, **fields: Any) -> JSON:
        return self._c._request("PATCH", f"/customers/{_quote(customer_id)}", body=fields)


class _Jobs(_Resource):
    def list(self, **params: Any) -> JSON:
        """One page. Filters: limit, cursor, created_since, updated_since, status, customer_id,
        scheduled_from, scheduled_to (YYYY-MM-DD)."""
        return self._c._request("GET", "/jobs", params)

    def list_all(self, **params: Any) -> Iterator[JSON]:
        return self._c._paginate("/jobs", params)

    def get(self, job_id: str) -> JSON:
        return self._c._request("GET", f"/jobs/{_quote(job_id)}")

    def request(self, **fields: Any) -> JSON:
        """Creates a job with status "requested", like an online booking. The office schedules it
        in Smarfle; the API never messages the customer. customer_id and title are required.
        Optional: description, service_id, preferred_date (YYYY-MM-DD), preferred_time (HH:MM),
        reference, address_street, address_unit, address_city, address_state, address_zip."""
        return self._c._request("POST", "/jobs", body=fields)


class _Invoices(_Resource):
    def list(self, **params: Any) -> JSON:
        """One page. Filters: limit, cursor, created_since, updated_since, status, customer_id, job_id."""
        return self._c._request("GET", "/invoices", params)

    def list_all(self, **params: Any) -> Iterator[JSON]:
        return self._c._paginate("/invoices", params)

    def get(self, invoice_id: str) -> JSON:
        return self._c._request("GET", f"/invoices/{_quote(invoice_id)}")


class _Services(_Resource):
    def list(self, **params: Any) -> JSON:
        """One page. Filters: limit, cursor, created_since, updated_since, active."""
        return self._c._request("GET", "/services", params)

    def list_all(self, **params: Any) -> Iterator[JSON]:
        return self._c._paginate("/services", params)


class _Webhooks(_Resource):
    def list(self) -> JSON:
        return self._c._request("GET", "/webhooks")

    def create(self, url: str, events: List[str], description: Optional[str] = None) -> JSON:
        """The answer includes the signing secret once. Store it to verify deliveries."""
        body: JSON = {"url": url, "events": events}
        if description:
            body["description"] = description
        return self._c._request("POST", "/webhooks", body=body)

    def delete(self, webhook_id: str) -> JSON:
        return self._c._request("DELETE", f"/webhooks/{_quote(webhook_id)}")


def _quote(v: str) -> str:
    return urllib.parse.quote(str(v), safe="")


class Smarfle:
    """Client for the Smarfle API.

    >>> smarfle = Smarfle(api_key="smk_...")   # or set SMARFLE_API_KEY
    >>> smarfle.account.get()["business"]["name"]
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        base_url: str = DEFAULT_BASE_URL,
        timeout: float = 30.0,
    ) -> None:
        key = api_key or os.environ.get("SMARFLE_API_KEY")
        if not key:
            raise ValueError(
                "Missing Smarfle API key. Pass api_key or set SMARFLE_API_KEY. "
                "Create one in Smarfle: Company Settings, Integrations, API."
            )
        self._api_key = key
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout
        self.account = _Account(self)
        self.customers = _Customers(self)
        self.jobs = _Jobs(self)
        self.invoices = _Invoices(self)
        self.services = _Services(self)
        self.webhooks = _Webhooks(self)

    def _paginate(self, path: str, params: Optional[Dict[str, Any]]) -> Iterator[JSON]:
        query = dict(params or {})
        query.pop("cursor", None)
        cursor: Optional[str] = None
        while True:
            if cursor:
                query["cursor"] = cursor
            page = self._request("GET", path, query)
            for item in page.get("data", []):
                yield item
            cursor = page.get("next_cursor") if page.get("has_more") else None
            if not cursor:
                return

    def _request(
        self,
        method: str,
        path: str,
        params: Optional[Dict[str, Any]] = None,
        body: Optional[JSON] = None,
    ) -> JSON:
        url = self._base_url + path
        q = _clean(params)
        if q:
            url += "?" + urllib.parse.urlencode(q)
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Accept": "application/json",
            "User-Agent": f"smarfle-python/{__version__}",
        }
        data = None
        if body is not None:
            data = json.dumps({k: v for k, v in body.items() if v is not None}).encode("utf-8")
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=self._timeout) as resp:
                raw = resp.read()
                return json.loads(raw) if raw else {}
        except urllib.error.HTTPError as e:
            raw = e.read()
            err: JSON = {}
            try:
                err = (json.loads(raw) or {}).get("error") or {}
            except (ValueError, AttributeError):
                err = {}
            retry = e.headers.get("Retry-After") if e.headers else None
            raise SmarfleError(
                e.code,
                err.get("code") or ("server_error" if e.code >= 500 else "invalid_request"),
                err.get("message") or f"Smarfle answered {e.code}",
                err.get("existing_id"),
                int(retry) if retry and retry.isdigit() else None,
            ) from None
        except urllib.error.URLError as e:
            raise SmarfleError(0, "network_error", f"Could not reach Smarfle: {e.reason}") from None
