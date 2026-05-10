"""
services/erpnext_client.py
Single reusable HTTP client for all ERPNext API interactions.
Every ERPNext call in the project routes through this module.
"""
import httpx
from typing import Any
from backend.config import get_settings


class ERPNextAPIError(Exception):
    """Raised when ERPNext returns an error response."""

    def __init__(self, status_code: int, message: str, raw: str = ""):
        self.status_code = status_code
        self.message = message
        self.raw = raw
        super().__init__(f"ERPNext API Error {status_code}: {message}")


class ERPNextClient:
    """
    Thin wrapper around httpx for ERPNext REST API.
    Handles authentication, base URL composition, and error parsing.
    """

    def __init__(self):
        settings = get_settings()
        self._base_url = settings.erpnext_base_url.rstrip("/")
        self._headers = {
            "Authorization": settings.erpnext_auth_header,
            "Content-Type": "application/json",
            "Accept": "application/json",
        }

    # ------------------------------------------------------------------ #
    # Internal helpers                                                     #
    # ------------------------------------------------------------------ #

    def _url(self, path: str) -> str:
        return f"{self._base_url}/{path.lstrip('/')}"

    def _parse_response(self, response: httpx.Response) -> Any:
        """
        ERPNext does not always return clean JSON on failure.
        This method handles all cases gracefully.
        """
        raw_text = response.text

        if response.status_code == 200:
            try:
                data = response.json()
                # ERPNext wraps results in {"data": ...} or {"message": ...}
                return data.get("data", data.get("message", data))
            except Exception:
                return raw_text

        # Error path — try to extract a human-readable message
        try:
            err_body = response.json()
            # ERPNext error formats vary: {"exc_type": ..., "exception": ...}
            # or {"message": ...} or {"_server_messages": "..."}
            message = (
                err_body.get("exception")
                or err_body.get("message")
                or err_body.get("exc_type")
                or str(err_body)
            )
            # _server_messages is a JSON-encoded string inside JSON
            server_msgs = err_body.get("_server_messages", "")
            if server_msgs:
                import json as _json
                try:
                    msgs = _json.loads(server_msgs)
                    if isinstance(msgs, list) and msgs:
                        inner = _json.loads(msgs[0])
                        message = inner.get("message", message)
                except Exception:
                    pass
        except Exception:
            message = raw_text[:300] if raw_text else "Unknown error"

        raise ERPNextAPIError(
            status_code=response.status_code,
            message=message,
            raw=raw_text[:500],
        )

    # ------------------------------------------------------------------ #
    # Public API methods                                                   #
    # ------------------------------------------------------------------ #

    def get_list(
        self,
        doctype: str,
        filters: list | None = None,
        fields: list | None = None,
        limit: int = 50,
    ) -> list[dict]:
        """Fetch a list of documents of a given DocType."""
        import json
        params: dict[str, Any] = {"limit_page_length": limit}
        if filters:
            params["filters"] = json.dumps(filters)
        if fields:
            params["fields"] = json.dumps(fields)

        with httpx.Client(timeout=30) as client:
            resp = client.get(
                self._url(f"api/resource/{doctype}"),
                headers=self._headers,
                params=params,
            )
        return self._parse_response(resp) or []

    def get_document(self, doctype: str, name: str) -> dict:
        """Fetch a single document by DocType and name."""
        with httpx.Client(timeout=30) as client:
            resp = client.get(
                self._url(f"api/resource/{doctype}/{name}"),
                headers=self._headers,
            )
        return self._parse_response(resp)

    def create_document(self, doctype: str, data: dict) -> dict:
        """Create a new document in ERPNext."""
        payload = {"doctype": doctype, **data}
        with httpx.Client(timeout=30) as client:
            resp = client.post(
                self._url(f"api/resource/{doctype}"),
                headers=self._headers,
                json=payload,
            )
        return self._parse_response(resp)

    def update_document(self, doctype: str, name: str, data: dict) -> dict:
        """Update an existing document in ERPNext."""
        with httpx.Client(timeout=30) as client:
            resp = client.put(
                self._url(f"api/resource/{doctype}/{name}"),
                headers=self._headers,
                json=data,
            )
        return self._parse_response(resp)

    def call_method(self, method: str, payload: dict | None = None) -> Any:
        """Call a whitelisted Frappe/ERPNext server method."""
        with httpx.Client(timeout=30) as client:
            resp = client.post(
                self._url(f"api/method/{method}"),
                headers=self._headers,
                json=payload or {},
            )
        return self._parse_response(resp)


# Singleton instance — import and use directly
erpnext = ERPNextClient()