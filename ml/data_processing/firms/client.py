"""NASA FIRMS Area API client.

Uses the official area CSV endpoint documented at
``https://firms.modaps.eosdis.nasa.gov/api/area/``:

``GET /api/area/csv/[MAP_KEY]/[SOURCE]/[west,south,east,north]/[DAY_RANGE][/DATE]``

The MAP_KEY is sent only in the request path and is redacted from all response
metadata, errors and persisted manifests.  FIRMS restricts ``DAY_RANGE`` to
1..5 days per request; the ingestion layer chunks longer windows.
"""

from __future__ import annotations

import hashlib
import random
import time
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Callable, Mapping
from urllib.parse import quote, urlparse

import httpx

from ..models import format_utc, utc_now
from ..spatial import BoundingBox

DEFAULT_FIRMS_BASE_URL = "https://firms.modaps.eosdis.nasa.gov/api"
USER_AGENT = "AeroTrace/0.1 (+https://github.com/aerotrace)"
MAX_FIRMS_DAY_RANGE = 5

# Source identifiers accepted by the official FIRMS Area API (as of API v4.3.1).
FIRMS_PRODUCT_METADATA: dict[str, dict[str, str]] = {
    "LANDSAT_NRT": {
        "satellite": "LANDSAT 8/9",
        "instrument": "OLI/TIRS",
        "processing": "near_real_time",
        "coverage_note": "US/Canada only",
    },
    "MODIS_NRT": {
        "satellite": "Aqua/Terra",
        "instrument": "MODIS",
        "processing": "near_real_time",
        "coverage_note": "global; NRT/RT/URT availability varies by date",
    },
    "MODIS_SP": {
        "satellite": "Aqua/Terra",
        "instrument": "MODIS",
        "processing": "standard_processing",
        "coverage_note": "global standard processing; historical coverage",
    },
    "VIIRS_NOAA20_NRT": {
        "satellite": "NOAA-20",
        "instrument": "VIIRS",
        "processing": "near_real_time",
        "coverage_note": "NRT/RT/URT availability varies by date",
    },
    "VIIRS_NOAA20_SP": {
        "satellite": "NOAA-20",
        "instrument": "VIIRS",
        "processing": "standard_processing",
        "coverage_note": "standard processing; historical coverage",
    },
    "VIIRS_NOAA21_NRT": {
        "satellite": "NOAA-21",
        "instrument": "VIIRS",
        "processing": "near_real_time",
        "coverage_note": "NRT/RT/URT availability varies by date",
    },
    "VIIRS_NOAA21_SP": {
        "satellite": "NOAA-21",
        "instrument": "VIIRS",
        "processing": "standard_processing",
        "coverage_note": "standard processing; historical coverage",
    },
    "VIIRS_SNPP_NRT": {
        "satellite": "Suomi NPP",
        "instrument": "VIIRS",
        "processing": "near_real_time",
        "coverage_note": "NRT/RT/URT availability varies by date",
    },
    "VIIRS_SNPP_SP": {
        "satellite": "Suomi NPP",
        "instrument": "VIIRS",
        "processing": "standard_processing",
        "coverage_note": "standard processing; historical coverage",
    },
}
SUPPORTED_FIRMS_PRODUCTS: tuple[str, ...] = tuple(FIRMS_PRODUCT_METADATA.keys())
DEFAULT_FIRMS_PRODUCTS: tuple[str, ...] = ("VIIRS_SNPP_NRT", "MODIS_NRT")


class FIRMSError(Exception):
    """Base error for NASA FIRMS API failures."""

    code = "FIRMS_ERROR"

    def __init__(
        self,
        message: str,
        *,
        code: str | None = None,
        details: Mapping[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        if code:
            self.code = code
        self.details: dict[str, Any] = dict(details or {})


class FIRMSConfigurationError(FIRMSError):
    code = "FIRMS_NOT_CONFIGURED"


class FIRMSAuthenticationError(FIRMSError):
    code = "FIRMS_AUTHENTICATION_FAILED"


class FIRMSRequestError(FIRMSError):
    code = "FIRMS_REQUEST_REJECTED"


class FIRMSRateLimitError(FIRMSError):
    code = "FIRMS_RATE_LIMITED"


class FIRMSServerError(FIRMSError):
    code = "FIRMS_UPSTREAM_ERROR"


class FIRMSResponseError(FIRMSError):
    code = "FIRMS_INVALID_RESPONSE"


@dataclass(frozen=True)
class FIRMSResponse:
    """Verbatim text response from a FIRMS CSV endpoint."""

    endpoint: str  # Redacted endpoint safe to persist/log.
    request_parameters: dict[str, Any]
    retrieved_at: datetime
    http_status: int
    content_type: str | None
    text: str
    sha256: str
    empty_marker: bool = False


def validate_firms_product(product: str) -> str:
    cleaned = str(product).strip().upper()
    if cleaned not in FIRMS_PRODUCT_METADATA:
        raise FIRMSRequestError(
            f"Unsupported NASA FIRMS product: {product!r}.",
            code="FIRMS_UNKNOWN_PRODUCT",
            details={"supported_products": list(SUPPORTED_FIRMS_PRODUCTS)},
        )
    return cleaned


class FIRMSClient:
    """Defensive HTTP client for the official NASA FIRMS Area API."""

    def __init__(
        self,
        map_key: str | None,
        *,
        base_url: str = DEFAULT_FIRMS_BASE_URL,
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
        if not map_key or not map_key.strip():
            raise FIRMSConfigurationError(
                "FIRMS_MAP_KEY is not configured; set it in the environment or .env before calling FIRMS.",
                details={"required_environment_variable": "FIRMS_MAP_KEY"},
            )
        parsed = urlparse(base_url)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise FIRMSConfigurationError(f"Invalid NASA FIRMS base URL: {base_url!r}")

        self._map_key = map_key.strip()
        self.base_url = base_url.rstrip("/")
        self.timeout_seconds = float(timeout_seconds)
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
                "Accept": "text/csv, text/plain;q=0.9, */*;q=0.5",
                "User-Agent": USER_AGENT,
            },
        )

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> "FIRMSClient":
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.close()

    def redact(self, text: str) -> str:
        """Remove the map key from arbitrary text before persisting/logging."""
        if not text:
            return text
        redacted = text.replace(self._map_key, "[REDACTED_MAP_KEY]")
        encoded = quote(self._map_key, safe="")
        if encoded != self._map_key:
            redacted = redacted.replace(encoded, "[REDACTED_MAP_KEY]")
        return redacted

    def _redacted_url(self, path: str) -> str:
        return self.redact(f"{self.base_url}{path}")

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

    def _safe_excerpt(self, response: httpx.Response, limit: int = 200) -> str:
        try:
            text = response.text
        except Exception:  # pragma: no cover - defensive
            return ""
        text = self.redact(" ".join(text.split()))
        return text[:limit]

    @staticmethod
    def _looks_like_header(text: str) -> bool:
        stripped = text.lstrip("\ufeff \t\r\n")
        if not stripped:
            return False
        first_line = stripped.splitlines()[0].lower()
        return "latitude" in first_line and "longitude" in first_line

    def _request_csv(
        self,
        path: str,
        *,
        request_parameters: Mapping[str, Any],
        require_detection_header: bool = True,
    ) -> FIRMSResponse:
        url = f"{self.base_url}{path}"
        redacted_endpoint = self._redacted_url(path)
        last_error: FIRMSError | None = None

        for attempt in range(1, self.max_retries + 1):
            self._throttle()
            try:
                response = self._client.get(url)
            except httpx.TimeoutException as exc:
                last_error = FIRMSServerError(
                    f"NASA FIRMS request timed out after {self.timeout_seconds:g}s.",
                    details={"endpoint": redacted_endpoint, "attempt": attempt, "error": type(exc).__name__},
                )
            except httpx.HTTPError as exc:
                last_error = FIRMSServerError(
                    f"NASA FIRMS request failed: {type(exc).__name__}.",
                    details={"endpoint": redacted_endpoint, "attempt": attempt},
                )
            else:
                status = response.status_code
                if status == 200:
                    try:
                        text = response.text
                    except Exception as exc:  # pragma: no cover - defensive
                        raise FIRMSResponseError(
                            "NASA FIRMS response could not be decoded as text.",
                            details={"endpoint": redacted_endpoint, "status": status},
                        ) from exc
                    stripped = text.lstrip("\ufeff \t\r\n")
                    lowered = stripped.lower()
                    empty_marker = False
                    if self._looks_like_header(text):
                        pass
                    elif not stripped or lowered.startswith(("no data", "no fire", "no result")):
                        empty_marker = True
                    elif not require_detection_header and "," in stripped.splitlines()[0]:
                        # Data availability and similar FIRMS CSV endpoints use
                        # different column names; accept any CSV header row.
                        pass
                    elif "map_key" in lowered or "map key" in lowered or "invalid key" in lowered:
                        raise FIRMSAuthenticationError(
                            "NASA FIRMS rejected the MAP_KEY. Verify FIRMS_MAP_KEY is valid and active.",
                            details={"endpoint": redacted_endpoint, "status": status},
                        )
                    elif "limit" in lowered and ("exceed" in lowered or "transaction" in lowered):
                        raise FIRMSRateLimitError(
                            "NASA FIRMS transaction rate limit reached.",
                            details={"endpoint": redacted_endpoint, "status": status},
                        )
                    elif lowered.startswith("invalid"):
                        raise FIRMSRequestError(
                            "NASA FIRMS rejected the request parameters.",
                            details={
                                "endpoint": redacted_endpoint,
                                "status": status,
                                "body_excerpt": self._safe_excerpt(response),
                            },
                        )
                    else:
                        raise FIRMSResponseError(
                            "NASA FIRMS returned an unexpected response instead of CSV detections.",
                            details={
                                "endpoint": redacted_endpoint,
                                "status": status,
                                "content_type": response.headers.get("content-type"),
                                "body_length": len(text),
                            },
                        )
                    body_bytes = response.content
                    return FIRMSResponse(
                        endpoint=redacted_endpoint,
                        request_parameters=dict(request_parameters),
                        retrieved_at=utc_now(),
                        http_status=status,
                        content_type=response.headers.get("content-type"),
                        text=text,
                        sha256=hashlib.sha256(body_bytes).hexdigest(),
                        empty_marker=empty_marker,
                    )

                if status in (401, 403):
                    raise FIRMSAuthenticationError(
                        "NASA FIRMS rejected the MAP_KEY. Verify FIRMS_MAP_KEY is valid and active.",
                        details={"endpoint": redacted_endpoint, "status": status},
                    )
                if status == 400:
                    excerpt = self._safe_excerpt(response)
                    lowered = excerpt.lower()
                    if "map_key" in lowered or "map key" in lowered or "invalid key" in lowered:
                        raise FIRMSAuthenticationError(
                            "NASA FIRMS rejected the MAP_KEY. Verify FIRMS_MAP_KEY is valid and active.",
                            details={
                                "endpoint": redacted_endpoint,
                                "status": status,
                                "body_excerpt": excerpt,
                            },
                        )
                    if "limit" in lowered and "exceed" in lowered:
                        raise FIRMSRateLimitError(
                            "NASA FIRMS transaction rate limit reached.",
                            details={"endpoint": redacted_endpoint, "status": status},
                        )
                    raise FIRMSRequestError(
                        "NASA FIRMS rejected the request parameters.",
                        details={
                            "endpoint": redacted_endpoint,
                            "status": status,
                            "body_excerpt": excerpt,
                        },
                    )
                if status == 429:
                    wait = self._retry_after_seconds(response) or self._backoff_delay(attempt)
                    if wait > self.max_rate_limit_wait_seconds:
                        raise FIRMSRateLimitError(
                            "NASA FIRMS rate limit reached and the retry wait exceeds the configured maximum.",
                            details={
                                "endpoint": redacted_endpoint,
                                "status": status,
                                "retry_after_seconds": wait,
                            },
                        )
                    last_error = FIRMSRateLimitError(
                        "NASA FIRMS rate limit reached.",
                        details={
                            "endpoint": redacted_endpoint,
                            "status": status,
                            "retry_after_seconds": wait,
                        },
                    )
                    if attempt < self.max_retries:
                        self._sleep(wait)
                        continue
                    raise last_error
                if status >= 500:
                    last_error = FIRMSServerError(
                        f"NASA FIRMS returned HTTP {status}.",
                        details={"endpoint": redacted_endpoint, "status": status, "attempt": attempt},
                    )
                else:
                    raise FIRMSRequestError(
                        f"NASA FIRMS rejected the request (HTTP {status}).",
                        details={
                            "endpoint": redacted_endpoint,
                            "status": status,
                            "body_excerpt": self._safe_excerpt(response),
                        },
                    )

            if attempt < self.max_retries:
                self._sleep(self._backoff_delay(attempt))

        if last_error is not None:
            raise last_error
        raise FIRMSServerError("NASA FIRMS request failed after retries.")  # pragma: no cover

    def fetch_area_csv(
        self,
        *,
        product: str,
        bbox: BoundingBox,
        day_range: int,
        date: str | None = None,
    ) -> FIRMSResponse:
        """Retrieve one FIRMS Area API CSV response (1..5 days)."""
        resolved_product = validate_firms_product(product)
        if not isinstance(day_range, int) or not 1 <= day_range <= MAX_FIRMS_DAY_RANGE:
            raise FIRMSRequestError(
                f"FIRMS Area API day_range must be between 1 and {MAX_FIRMS_DAY_RANGE}.",
                details={"day_range": day_range, "maximum": MAX_FIRMS_DAY_RANGE},
            )
        if date is not None:
            try:
                datetime.strptime(date, "%Y-%m-%d")
            except ValueError as exc:
                raise FIRMSRequestError(
                    "FIRMS area date must be formatted YYYY-MM-DD.",
                    details={"date": date},
                ) from exc
        area = bbox.as_firms_area()
        key = quote(self._map_key, safe="")
        path = f"/area/csv/{key}/{resolved_product}/{area}/{day_range}"
        if date is not None:
            path += f"/{date}"
        params: dict[str, Any] = {
            "source": resolved_product,
            "area_coordinates": area,
            "day_range": day_range,
            "date": date,
        }
        return self._request_csv(path, request_parameters=params)

    def fetch_data_availability(self, sensor: str = "ALL") -> FIRMSResponse:
        """Retrieve the FIRMS data availability CSV for a sensor product."""
        sensor_value = str(sensor).strip().upper()
        if sensor_value != "ALL":
            sensor_value = validate_firms_product(sensor_value)
        key = quote(self._map_key, safe="")
        path = f"/data_availability/csv/{key}/{sensor_value}"
        return self._request_csv(
            path,
            request_parameters={"sensor": sensor_value},
            require_detection_header=False,
        )
