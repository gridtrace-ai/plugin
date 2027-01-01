"""Lightweight zero-dependency client for the Gridtrace Customer API v1.

Reads `GRIDTRACE_API_KEY` (and optional `GRIDTRACE_API_URL`, default `https://api.gridtrace.ai`)
from the environment, retries HTTP 429 `rate_limit_exceeded` using `Retry-After`, fails fast on
`quota_exceeded`, and supports cursor pagination on `POST /v1/units/search`.
"""
from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Iterator
from typing import Any

DEFAULT_API_URL = "https://api.gridtrace.ai"


class GridtraceError(RuntimeError):
    """HTTP or API error returned by Gridtrace."""

    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(f"HTTP {status} ({code}): {message}")
        self.status = status
        self.code = code
        self.message = message


class GridtraceClient:
    """Minimal REST client using Python's standard library (or an injected transport for tests)."""

    def __init__(
        self,
        api_key: str | None = None,
        base_url: str | None = None,
        *,
        timeout: float = 60.0,
        max_retries: int = 5,
        sleep_fn: Callable[[float], None] = time.sleep,
        transport: Callable[[str, str, dict[str, str], bytes | None], tuple[int, dict[str, str], bytes]] | None = None,
    ) -> None:
        key = (api_key if api_key is not None else os.environ.get("GRIDTRACE_API_KEY", "")).strip()
        if not key:
            raise ValueError("Missing GRIDTRACE_API_KEY environment variable.")
        self.api_key = key
        self.base_url = (base_url or os.environ.get("GRIDTRACE_API_URL") or DEFAULT_API_URL).rstrip("/")
        self.timeout = timeout
        self.max_retries = max_retries
        self._sleep = sleep_fn
        self._transport = transport or self._urllib_transport

    def _urllib_transport(
        self, method: str, url: str, headers: dict[str, str], body: bytes | None
    ) -> tuple[int, dict[str, str], bytes]:
        req = urllib.request.Request(url, data=body, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                hdrs = {k.lower(): v for k, v in resp.headers.items()}
                return resp.status, hdrs, resp.read()
        except urllib.error.HTTPError as exc:
            hdrs = {k.lower(): v for k, v in exc.headers.items()} if exc.headers else {}
            return exc.code, hdrs, exc.read()

    def request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json_body: dict[str, Any] | None = None,
        allow_404: bool = False,
    ) -> dict[str, Any] | None:
        query = ""
        if params:
            clean = {k: ("true" if v is True else "false" if v is False else v)
                     for k, v in params.items() if v is not None}
            if clean:
                query = "?" + urllib.parse.urlencode(clean, doseq=True)
        url = f"{self.base_url}{path}{query}"
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Accept": "application/json",
            "User-Agent": "gridtrace-plugin/2.0.0",
        }
        raw_body: bytes | None = None
        if json_body is not None:
            headers["Content-Type"] = "application/json"
            raw_body = json.dumps(json_body, ensure_ascii=False).encode("utf-8")

        attempts = 0
        while True:
            status, resp_headers, payload = self._transport(method.upper(), url, headers, raw_body)
            parsed: dict[str, Any] = {}
            if payload:
                try:
                    parsed = json.loads(payload.decode("utf-8"))
                except ValueError:
                    parsed = {}
            if 200 <= status < 300:
                return parsed
            if allow_404 and status == 404:
                return None
            err = parsed.get("error") if isinstance(parsed.get("error"), dict) else {}
            code = str(err.get("code") or f"http_{status}")
            msg = str(err.get("message") or f"Request failed with status {status}")
            if status == 429 and code == "rate_limit_exceeded" and attempts < self.max_retries:
                try:
                    wait_s = max(1, int(resp_headers.get("retry-after", "1")))
                except ValueError:
                    wait_s = 1
                self._sleep(wait_s)
                attempts += 1
                continue
            raise GridtraceError(status, code, msg)

    def get(self, path: str, *, allow_404: bool = False, **params: Any) -> dict[str, Any] | None:
        return self.request("GET", path, params=params, allow_404=allow_404)

    def post(self, path: str, body: dict[str, Any], *, allow_404: bool = False) -> dict[str, Any] | None:
        return self.request("POST", path, json_body=body, allow_404=allow_404)

    def iter_units_search(
        self,
        body: dict[str, Any],
        *,
        page_size: int | None = None,
        max_rows: int | None = None,
    ) -> Iterator[dict[str, Any]]:
        """Iterate rows from `POST /v1/units/search` via `meta.next_cursor` (raw) or `offset` (enriched, up to 1,000)."""
        yielded = 0
        cursor: str | None = body.get("cursor")
        offset: int = int(body.get("offset", 0))
        base_page_size = int(page_size if page_size is not None else body.get("limit", 200))
        while True:
            limit = min(max(1, base_page_size), 200)
            if max_rows is not None:
                remaining = max_rows - yielded
                if remaining <= 0:
                    return
                limit = min(limit, remaining)
            req_body = {**body, "limit": limit}
            if cursor:
                req_body["cursor"] = cursor
                req_body.pop("offset", None)
            elif offset:
                if offset >= 1000:
                    return
                req_body["limit"] = min(limit, 1000 - offset)
                req_body["offset"] = offset
            resp = self.post("/v1/units/search", req_body) or {}
            rows = resp.get("data") or []
            for row in rows:
                yield row
                yielded += 1
                if max_rows is not None and yielded >= max_rows:
                    return
            if not rows:
                return
            meta = resp.get("meta") or {}
            cursor = meta.get("next_cursor")
            if cursor:
                continue
            if meta.get("mode") == "enriched":
                offset += len(rows)
                total = int(meta.get("total") or 0)
                if len(rows) < req_body["limit"] or offset >= min(total, 1000):
                    return
                continue
            return
