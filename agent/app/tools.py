"""Client for the dealership mock tools.

The tools are slow (1-3 s) and fail with HTTP 503 ~15% of the time, sometimes
*after* a ticket was saved. Every call is retried with exponential backoff, and
create_ticket always carries an Idempotency-Key so a retry can never create a
second ticket.
"""
import asyncio
import random
import time
from typing import Any, Optional

import httpx

RETRY_STATUS = {429, 500, 502, 503, 504}


class ToolUnavailable(Exception):
    """The tool kept failing after all retries."""


class ToolClient:
    def __init__(self, base_url: str, trace: list, attempts: int = 5, timeout_s: float = 8.0):
        self.base = base_url.rstrip("/")
        self.trace = trace  # shared list of call records, shown in the cockpit
        self.attempts = attempts
        self.timeout = timeout_s

    async def _call(self, method: str, path: str, *, params=None, json=None, headers=None,
                    attempts: Optional[int] = None) -> tuple[int, Any]:
        attempts = attempts or self.attempts
        t0 = time.perf_counter()
        last = "unknown"
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            for i in range(attempts):
                try:
                    r = await client.request(method, self.base + path, params=params, json=json, headers=headers)
                    if r.status_code not in RETRY_STATUS:
                        body = r.json() if r.content else None
                        self._log(path, params or json, r.status_code, i + 1, t0)
                        return r.status_code, body
                    last = f"HTTP {r.status_code}"
                except (httpx.TimeoutException, httpx.TransportError) as e:
                    last = type(e).__name__
                if i < attempts - 1:
                    await asyncio.sleep(min(4.0, 0.4 * 2 ** i) + random.uniform(0, 0.3))
        self._log(path, params or json, last, attempts, t0)
        raise ToolUnavailable(f"{path}: {last} after {attempts} attempts")

    def _log(self, path, args, status, attempts, t0):
        self.trace.append({"tool": path.strip("/"), "args": args, "status": status, "attempts": attempts,
                           "ms": round((time.perf_counter() - t0) * 1000)})

    async def lookup(self, **query) -> Optional[dict]:
        """customer_lookup by phone= or reg_number=. None when not found."""
        status, body = await self._call("GET", "/customer_lookup", params=query)
        return body if status == 200 and isinstance(body, dict) and "customer_id" in body else None

    async def slot(self, date: str, window: str) -> tuple[Optional[dict], Optional[str]]:
        """Returns (slot, None) or (None, reason) e.g. closed_sunday / out_of_range."""
        status, body = await self._call("GET", "/slot_availability", params={"date": date, "window": window})
        if status == 200 and isinstance(body, dict):
            return body, None
        return None, (body or {}).get("reason", f"HTTP {status}") if isinstance(body, dict) else f"HTTP {status}"

    async def create_ticket(self, payload: dict, idempotency_key: str) -> tuple[int, Any]:
        # More attempts here: a lost ticket is worse than a slow one, and the key makes retries safe.
        return await self._call("POST", "/create_ticket", json=payload,
                                headers={"Idempotency-Key": idempotency_key}, attempts=8)
