"""Polite, bounded HTTP access for public retailer sources."""

from __future__ import annotations

import json
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


USER_AGENT = "GreekSupermarketPricesAPI/0.1 (+https://github.com/spirosrap/greek-supermarket-prices-api)"


class SourceUnavailable(RuntimeError):
    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.status = status


class SourceHTTP:
    def __init__(self, interval: float = 1.0, timeout: float = 20.0):
        if interval < 0.5 or timeout <= 0:
            raise ValueError("A source needs at least 0.5 seconds between requests and a positive timeout")
        self.interval = interval
        self.timeout = timeout
        self.last_request = 0.0

    def get(self, url: str, limit: int = 8_000_000) -> bytes:
        return self._request(url, None, {}, limit)

    def post_json(self, url: str, payload: dict, operation: str, limit: int = 8_000_000) -> dict:
        data = json.dumps(payload, separators=(",", ":")).encode("utf-8")
        raw = self._request(url, data, {
            "Content-Type": "application/json",
            "X-Apollo-Operation-Name": operation,
        }, limit)
        try:
            result = json.loads(raw)
        except (ValueError, UnicodeDecodeError) as exc:
            raise SourceUnavailable("Retailer returned invalid JSON") from exc
        if not isinstance(result, dict):
            raise SourceUnavailable("Retailer returned an unexpected JSON response")
        return result

    def _request(self, url: str, data: bytes | None, headers: dict, limit: int) -> bytes:
        if not url.startswith("https://www.ab.gr/"):
            raise ValueError("Retailer request outside the approved AB origin")
        for attempt in range(3):
            remaining = self.interval - (time.monotonic() - self.last_request)
            if remaining > 0:
                time.sleep(remaining)
            request = Request(url, data=data, headers={"User-Agent": USER_AGENT, **headers})
            self.last_request = time.monotonic()
            try:
                with urlopen(request, timeout=self.timeout) as response:
                    if response.geturl().split("/", 3)[:3] != ["https:", "", "www.ab.gr"]:
                        raise SourceUnavailable("Retailer redirected outside its approved origin")
                    raw = response.read(limit + 1)
                    if len(raw) > limit:
                        raise SourceUnavailable("Retailer response exceeded its size limit")
                    return raw
            except HTTPError as exc:
                retryable = exc.code in (500, 502, 503, 504)
                if not retryable or attempt == 2:
                    exc.close()
                    raise SourceUnavailable(f"Retailer returned HTTP {exc.code}", exc.code) from exc
                retry_after = exc.headers.get("Retry-After", "")
                try:
                    delay = max(float(retry_after), 0.0)
                except ValueError:
                    delay = (2.0, 5.0)[attempt]
                if delay > 30:
                    exc.close()
                    raise SourceUnavailable("Retailer requested a longer cooldown", exc.code) from exc
                exc.close()
                time.sleep(max(delay, self.interval))
            except (TimeoutError, URLError) as exc:
                if attempt == 2:
                    raise SourceUnavailable("Retailer connection failed") from exc
                time.sleep((2.0, 5.0)[attempt])
        raise AssertionError("unreachable")
