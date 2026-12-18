"""OpenAQ v3 API client.

Implements authenticated access to the public OpenAQ v3 REST API
(``https://api.openaq.org/v3``) with pagination, throttling, retry and a
structured error taxonomy.

The API key is read from configuration by the caller and is sent only in the
``X-API-Key`` request header. It is never written to logs, URLs or manifests.
"""

from __future__ import annotations

import random
import time
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Callable, Iterator, Mapping, Sequence
from urllib.parse import urlparse

import httpx

from ..models import format_utc, utc_now

DEFAULT_BASE_URL = "https://api.openaq.org/v3"
USER_AGENT = "AeroTrace/0.1 (+https://github.com/aerotrace)"


class OpenAQError(Exception):
    """Base error for OpenAQ access failures."""

    code = "OPENAQ_ERROR"

    def __init__(self, message: str, *, code: str | None = None, details: Mapping[str, Any] | None = None) -> None:
        super().__init__(message)
        self.message = message
        if code:
            self.code = code
        self.details: dict[str, Any] = dict(details or {})


class OpenAQConfigurationError(OpenAQError):
    code = "OPENAQ_NOT_CONFIGURED"


class OpenAQAuthenticationError(OpenAQError):
    code = "OPENAQ_AUTHENTICATION_FAILED"


class OpenAQNotFoundError(OpenAQError):
    code = "OPENAQ_NOT_FOUND"


class OpenAQRateLimitError(OpenAQError):
    code = "OPENAQ_RATE_LIMITED"


class OpenAQRequestError(OpenAQError):
    code = "OPENAQ_REQUEST_REJECTED"


class OpenAQServerError(OpenAQError):
    code = "OPENAQ_UPSTREAM_ERROR"


class OpenAQResponseError(OpenAQError):
    code = "OPENAQ_INVALID_RESPONSE"


@dataclass(frozen=True)
class PageResult:
    """One page of an OpenAQ collection response."""

    endpoint: str
    query_parameters: dict[str, Any]
    retrieved_at: datetime
    http_status: int
    payload: dict[str, Any]
    results: list[dict[str, Any]]


class OpenAQClient:
    """Minimal, defensive client for the OpenAQ v3 API."""

    def __init__(
        self,
        api_key: str | None,
        *,
        base_url: str = DEFAULT_BASE_URL,
        timeout_seconds: float = 30.0,
        max_retries: int = 3,
        backoff_base_seconds: float = 1.0,
        max_backoff_seconds: float = 30.0,
        min_interval_seconds: float = 1.0,
        max_rate_limit_wait_seconds: float = 65.0,
        transport: httpx.BaseTransport | None = None,
        sleep: Callable[[float], None] = time.sleep,
        monotonic: Callable[[], float] = time.monotonic,
    ) -> None:
        if not api_key or not api_key.strip():
            raise OpenAQConfigurationError(
                "OPENAQ_API_KEY is not configured; set it in the environment or .env before calling OpenAQ.",
                details={"required_environment_variable": "OPENAQ_API_KEY"},
            )
        parsed = urlparse(base_url)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise OpenAQConfigurationError(f"Invalid OpenAQ base URL: {base_url!r}")

        self._api_key = api_key.strip()
        self.base_url = base_url.rstrip("/")
        self.timeout_seconds = timeout_seconds
        self.max_retries = max(1, int(max_retries))
        self.backoff_base_seconds = backoff_base_seconds
        self.max_backoff_seconds = max_backoff_seconds
        self.min_interval_seconds = max(0.0, min_interval_seconds)
        self.max_rate_limit_wait_seconds = max_rate_limit_wait_seconds
        self._sleep = sleep
        self._monotonic = monotonic
        self._next_request_at = 0.0
        self._client = httpx.Client(
            timeout=httpx.Timeout(timeout_seconds),
            transport=transport,
            headers={
                "X-API-Key": self._api_key,
                "Accept": "application/json",
                "User-Agent": USER_AGENT,
            },
        )

    # -- lifecycle ---------------------------------------------------------
    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> "OpenAQClient":
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.close()

    # -- request plumbing --------------------------------------------------
    def _throttle(self) -> None:
        now = self._monotonic()
        if self._next_request_at > now:
            self._sleep(self._next_request_at - now)
        self._next_request_at = self._monotonic() + self.min_interval_seconds

    def _backoff_delay(self, attempt: int) -> float:
        delay = self.backoff_base_seconds * (2 ** (attempt - 1))
        delay += random.uniform(0.0, self.backoff_base_seconds * 0.25)
        return min(delay, self.max_backoff_seconds)

    @staticmethod
    def _retry_after_seconds(response: httpx.Response) -> float | None:
        header = response.headers.get("retry-after")
        if not header:
            return None
        try:
            return max(float(header), 0.0)
        except ValueError:
            return None

    @staticmethod
    def _rate_limit_reset_seconds(response: httpx.Response) -> float | None:
        remaining = response.headers.get("x-ratelimit-remaining")
        reset = response.headers.get("x-ratelimit-reset")
        if remaining is None or reset is None:
            return None
        try:
            if int(remaining) > 0:
                return None
            value = float(reset)
        except ValueError:
            return None
        if value > 1_000_000_000:  # epoch timestamp rather than a delta
            value = max(value - time.time(), 0.0)
        return max(value, 0.0)

    @staticmethod
    def _body_excerpt(response: httpx.Response, limit: int = 300) -> str:
        try:
            text = response.text
        except Exception:  # pragma: no cover - defensive
            return ""
        text = " ".join(text.split())
        return text[:limit]

    def _request(self, path: str, params: Mapping[str, Any]) -> tuple[dict[str, Any], int]:
        url = f"{self.base_url}{path}"
        last_error: OpenAQError | None = None

        for attempt in range(1, self.max_retries + 1):
            self._throttle()
            try:
                response = self._client.get(url, params=dict(params))
            except httpx.TimeoutException as exc:
                last_error = OpenAQServerError(
                    f"OpenAQ request timed out after {self.timeout_seconds:g}s.",
                    details={"endpoint": url, "attempt": attempt, "error": type(exc).__name__},
                )
            except httpx.HTTPError as exc:
                last_error = OpenAQServerError(
                    f"OpenAQ request failed: {type(exc).__name__}.",
                    details={"endpoint": url, "attempt": attempt},
                )
            else:
                status = response.status_code
                if status == 200:
                    try:
                        payload = response.json()
                    except ValueError as exc:
                        raise OpenAQResponseError(
                            "OpenAQ returned a response that is not valid JSON.",
                            details={"endpoint": url, "status": status},
                        ) from exc
                    if not isinstance(payload, dict):
                        raise OpenAQResponseError(
                            "OpenAQ returned an unexpected JSON document.",
                            details={"endpoint": url, "status": status},
                        )
                    return payload, status

                if status in (401, 403):
                    raise OpenAQAuthenticationError(
                        "OpenAQ rejected the API key. Verify OPENAQ_API_KEY is valid and active.",
                        details={"endpoint": url, "status": status},
                    )
                if status == 404:
                    raise OpenAQNotFoundError(
                        "OpenAQ resource was not found.",
                        details={"endpoint": url, "status": status},
                    )
                if status == 429:
                    wait = self._retry_after_seconds(response) or self._rate_limit_reset_seconds(response)
                    if wait is None:
                        wait = self._backoff_delay(attempt)
                    if wait > self.max_rate_limit_wait_seconds:
                        raise OpenAQRateLimitError(
                            "OpenAQ rate limit reached and the reset window is longer than the configured maximum wait.",
                            details={
                                "endpoint": url,
                                "status": status,
                                "retry_after_seconds": wait,
                            },
                        )
                    last_error = OpenAQRateLimitError(
                        "OpenAQ rate limit reached.",
                        details={"endpoint": url, "status": status, "retry_after_seconds": wait},
                    )
                    if attempt < self.max_retries:
                        self._sleep(wait)
                        continue
                    raise last_error
                if status >= 500:
                    last_error = OpenAQServerError(
                        f"OpenAQ returned HTTP {status}.",
                        details={"endpoint": url, "status": status, "attempt": attempt},
                    )
                else:
                    raise OpenAQRequestError(
                        f"OpenAQ rejected the request (HTTP {status}).",
                        details={
                            "endpoint": url,
                            "status": status,
                            "body_excerpt": self._body_excerpt(response),
                        },
                    )

            if attempt < self.max_retries:
                self._sleep(self._backoff_delay(attempt))

        if last_error is not None:
            raise last_error
        raise OpenAQServerError("OpenAQ request failed after retries.")  # pragma: no cover

    @staticmethod
    def _extract_results(payload: Mapping[str, Any], endpoint: str) -> list[dict[str, Any]]:
        results = payload.get("results")
        if not isinstance(results, list):
            raise OpenAQResponseError(
                "OpenAQ response does not contain a 'results' list.",
                details={"endpoint": endpoint},
            )
        return [item for item in results if isinstance(item, dict)]

    def _iter_pages(
        self,
        path: str,
        base_params: Mapping[str, Any],
        *,
        limit: int,
        max_pages: int,
        start_page: int = 1,
    ) -> Iterator[PageResult]:
        if max_pages < 1:
            return
        previous_ids: Sequence[Any] | None = None
        for page in range(start_page, start_page + max_pages):
            params = {**base_params, "limit": limit, "page": page}
            payload, status = self._request(path, params)
            endpoint = f"{self.base_url}{path}"
            results = self._extract_results(payload, endpoint)
            yield PageResult(
                endpoint=endpoint,
                query_parameters=params,
                retrieved_at=utc_now(),
                http_status=status,
                payload=payload,
                results=results,
            )
            page_ids = [item.get("id") for item in results]
            if len(results) < limit:
                return
            if previous_ids is not None and page_ids == previous_ids:
                # Guard against servers that ignore the page parameter.
                return
            previous_ids = page_ids

    # -- public API --------------------------------------------------------
    def iter_locations(
        self,
        *,
        coordinates: tuple[float, float] | None = None,
        radius_m: int | None = None,
        limit: int = 100,
        max_pages: int = 5,
    ) -> Iterator[PageResult]:
        """Iterate OpenAQ monitoring locations."""
        base_params: dict[str, Any] = {}
        if coordinates is not None:
            latitude, longitude = coordinates
            base_params["coordinates"] = f"{latitude:.5f},{longitude:.5f}"
        if radius_m is not None:
            base_params["radius"] = int(radius_m)
        yield from self._iter_pages("/locations", base_params, limit=limit, max_pages=max_pages)

    def get_location(self, location_id: str) -> PageResult:
        """Fetch one location detail record.

        OpenAQ v3 location detail responses embed a ``sensors`` array.  The
        discovery pipeline prefers that array over the separate
        ``/locations/{id}/sensors`` collection endpoint, which is retained only
        as a fallback.
        """
        location_path = _numeric_id(location_id, "location_id")
        endpoint = f"{self.base_url}/locations/{location_path}"
        payload, status = self._request(f"/locations/{location_path}", {})
        return PageResult(
            endpoint=endpoint,
            query_parameters={},
            retrieved_at=utc_now(),
            http_status=status,
            payload=payload,
            results=self._extract_results(payload, endpoint),
        )

    def iter_sensors(
        self,
        location_id: str,
        *,
        limit: int = 100,
        max_pages: int = 10,
    ) -> Iterator[PageResult]:
        """Iterate the sensors belonging to one monitoring location."""
        location_path = _numeric_id(location_id, "location_id")
        yield from self._iter_pages(
            f"/locations/{location_path}/sensors", {}, limit=limit, max_pages=max_pages
        )

    def iter_hours(
        self,
        sensor_id: str,
        *,
        datetime_from: datetime,
        datetime_to: datetime,
        limit: int = 1000,
        max_pages: int = 20,
    ) -> Iterator[PageResult]:
        """Iterate hourly aggregate values for one sensor.

        The OpenAQ v3 ``/sensors/{id}/hours`` resource returns hourly means
        with a ``period`` describing the aggregation interval.  It is distinct
        from the raw ``/sensors/{id}/measurements`` resource.
        """
        sensor_path = _numeric_id(sensor_id, "sensor_id")
        base_params = {
            "datetime_from": format_utc(datetime_from),
            "datetime_to": format_utc(datetime_to),
        }
        yield from self._iter_pages(
            f"/sensors/{sensor_path}/hours",
            base_params,
            limit=limit,
            max_pages=max_pages,
        )

    def iter_measurements(
        self,
        sensor_id: str,
        *,
        datetime_from: datetime,
        datetime_to: datetime,
        limit: int = 1000,
        max_pages: int = 20,
    ) -> Iterator[PageResult]:
        """Iterate historical measurements for one sensor."""
        sensor_path = _numeric_id(sensor_id, "sensor_id")
        base_params = {
            "datetime_from": format_utc(datetime_from),
            "datetime_to": format_utc(datetime_to),
        }
        yield from self._iter_pages(
            f"/sensors/{sensor_path}/measurements",
            base_params,
            limit=limit,
            max_pages=max_pages,
        )


def _numeric_id(value: str, field_name: str) -> str:
    """Validate an OpenAQ identifier before inserting it into a URL path."""
    text = str(value).strip()
    if not text.isdigit():
        raise OpenAQRequestError(
            f"Invalid OpenAQ {field_name}: {value!r}.",
            details={"field": field_name},
        )
    return text
