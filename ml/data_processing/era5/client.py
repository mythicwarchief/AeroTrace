"""Official Copernicus Climate Data Store (CDS) client for ERA5 retrievals.

The client wraps ``cdsapi`` and never logs or persists API credentials.  It
accepts an injected client object so tests can supply deterministic, synthetic
downloads without live CDS access.
"""

from __future__ import annotations

import hashlib
import os
import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Mapping

from ..models import utc_now

DEFAULT_CDSAPI_URL = "https://cds.climate.copernicus.eu/api"
DEFAULT_ERA5_DATASET = "reanalysis-era5-single-levels"


class ERA5Error(Exception):
    """Base error for ERA5/CDS access failures."""

    code = "ERA5_ERROR"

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


class ERA5ConfigurationError(ERA5Error):
    code = "ERA5_NOT_CONFIGURED"


class ERA5AuthenticationError(ERA5Error):
    code = "ERA5_AUTHENTICATION_FAILED"


class ERA5RequestError(ERA5Error):
    code = "ERA5_REQUEST_REJECTED"


class ERA5RateLimitError(ERA5Error):
    code = "ERA5_RATE_LIMITED"


class ERA5ServerError(ERA5Error):
    code = "ERA5_UPSTREAM_ERROR"


class ERA5ResponseError(ERA5Error):
    code = "ERA5_INVALID_RESPONSE"


class ERA5IncompleteDownloadError(ERA5Error):
    code = "ERA5_INCOMPLETE_DOWNLOAD"


@dataclass(frozen=True)
class CDSConfig:
    url: str
    key: str


def read_cdsapirc(path: Path) -> dict[str, str]:
    """Read the simple ``key: value`` CDS API configuration file."""
    values: dict[str, str] = {}
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return values
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or ":" not in line:
            continue
        key, _, value = line.partition(":")
        key = key.strip()
        value = value.strip()
        if key in {"url", "key", "verify"} and value:
            values[key] = value
    return values


def _clean(value: str | None) -> str | None:
    if isinstance(value, str) and value.strip():
        return value.strip()
    return None


def resolve_cds_config(
    *,
    api_key: str | None = None,
    api_url: str | None = None,
    rc_path: str | Path | None = None,
    env: Mapping[str, str] | None = None,
) -> CDSConfig | None:
    """Resolve CDS URL/key from explicit settings, environment or rc file.

    Precedence: explicit arguments, ``CDSAPI_KEY``/``CDSAPI_URL`` environment
    variables, then the ``CDSAPI_RC`` (or default ``~/.cdsapirc``) file.
    Returns ``None`` when no complete credential pair is available.  Error
    messages never include the key value.
    """
    environment = os.environ if env is None else env
    key = _clean(api_key) or _clean(environment.get("CDSAPI_KEY"))
    url = _clean(api_url) or _clean(environment.get("CDSAPI_URL"))
    rc_candidates: list[Path] = []
    if rc_path:
        rc_candidates.append(Path(rc_path).expanduser())
    else:
        env_rc = _clean(environment.get("CDSAPI_RC"))
        if env_rc:
            rc_candidates.append(Path(env_rc).expanduser())
        rc_candidates.append(Path("~/.cdsapirc").expanduser())
    rc_values: dict[str, str] = {}
    for candidate in rc_candidates:
        if candidate.is_file():
            rc_values = read_cdsapirc(candidate)
            break
    if key is None:
        key = rc_values.get("key")
    if url is None:
        url = rc_values.get("url")
    if key is None:
        return None
    if not url:
        url = DEFAULT_CDSAPI_URL
    return CDSConfig(url=url, key=key)


def cds_credentials_available(
    *,
    api_key: str | None = None,
    api_url: str | None = None,
    rc_path: str | Path | None = None,
) -> bool:
    return resolve_cds_config(api_key=api_key, api_url=api_url, rc_path=rc_path) is not None


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _classify_exception(exc: Exception) -> ERA5Error:
    """Classify a ``cdsapi``/transport exception without leaking credentials."""
    response = getattr(exc, "response", None)
    status = getattr(response, "status_code", None)
    if status is None:
        status = getattr(exc, "status_code", None)
    text = " ".join(str(exc).split())
    lowered = text.lower()
    if not isinstance(status, int):
        match = re.search(r"\b([45]\d\d)\b", text)
        if match:
            status = int(match.group(1))
    details: dict[str, Any] = {"upstream_error_type": type(exc).__name__}
    if isinstance(status, int):
        details["status"] = status
    if ("licence" in lowered or "license" in lowered) and (
        status in (401, 403) or status is None or (isinstance(status, int) and 400 <= status < 500)
    ):
        return ERA5RequestError(
            "CDS requested dataset licence acceptance before retrieval. Accept the licence "
            "in the CDS web interface or accept the request terms.",
            details=details,
        )
    if status in (401, 403) or "unauthorized" in lowered or "authentication" in lowered:
        return ERA5AuthenticationError(
            "CDS rejected the configured credentials. Verify CDSAPI_KEY or ~/.cdsapirc.",
            details=details,
        )
    if status == 429 or "rate limit" in lowered or "too many requests" in lowered:
        return ERA5RateLimitError("CDS rate limit reached.", details=details)
    if status is not None and 400 <= int(status) < 500:
        return ERA5RequestError(
            "CDS rejected the retrieval request. Check dataset, variables, area and dates.",
            details=details,
        )
    if isinstance(status, int) and status >= 500:
        return ERA5ServerError("CDS returned an upstream server error.", details=details)
    if "missing/incomplete configuration" in lowered or "configuration" in lowered:
        return ERA5ConfigurationError(
            "CDS API credentials are not configured; set CDSAPI_KEY/CDSAPI_URL or ~/.cdsapirc.",
            details=details,
        )
    if "timeout" in lowered or "timed out" in lowered:
        return ERA5ServerError("CDS retrieval timed out.", details=details)
    return ERA5ServerError(
        "CDS retrieval failed before a complete download could be obtained.",
        details=details,
    )


class ERA5Client:
    """Thin defensive wrapper around the official ``cdsapi`` client."""

    def __init__(
        self,
        *,
        api_key: str | None = None,
        api_url: str | None = None,
        rc_path: str | Path | None = None,
        timeout_seconds: float = 120.0,
        max_retries: int = 5,
        client: Any | None = None,
        quiet: bool = True,
    ) -> None:
        self.dataset = DEFAULT_ERA5_DATASET
        self.timeout_seconds = float(timeout_seconds)
        self.max_retries = max(1, int(max_retries))
        self._owns_client = client is None
        if client is not None:
            self._client = client
            self._config: CDSConfig | None = None
            return

        config = resolve_cds_config(api_key=api_key, api_url=api_url, rc_path=rc_path)
        if config is None:
            raise ERA5ConfigurationError(
                "CDS API credentials are not configured; set CDSAPI_KEY and CDSAPI_URL "
                "in .env/environment or configure ~/.cdsapirc.",
                details={
                    "required_environment_variables": ["CDSAPI_KEY"],
                    "optional_environment_variable": "CDSAPI_URL",
                    "rc_path": str(rc_path) if rc_path else "~/.cdsapirc",
                },
            )
        self._config = config
        try:
            import cdsapi
        except ImportError as exc:  # pragma: no cover - dependency installed in runtime
            raise ERA5ConfigurationError(
                "The official cdsapi package is not installed; install requirements.txt.",
                details={"required_package": "cdsapi"},
            ) from exc

        try:
            self._client = cdsapi.Client(
                url=config.url,
                key=config.key,
                quiet=quiet,
                progress=False,
                timeout=self.timeout_seconds,
                retry_max=self.max_retries,
                wait_until_complete=True,
            )
        except Exception as exc:  # noqa: BLE001 - map into structured errors
            raise _classify_exception(exc) from exc

    @property
    def dataset_name(self) -> str:
        return self.dataset

    def retrieve(
        self,
        request: Mapping[str, Any],
        target: Path,
        *,
        dataset: str | None = None,
    ) -> dict[str, Any]:
        """Retrieve one dataset request to ``target`` and validate the file."""
        dataset_name = dataset or self.dataset
        target = Path(target)
        target.parent.mkdir(parents=True, exist_ok=True)
        retrieved_at = utc_now()
        try:
            self._client.retrieve(dataset_name, dict(request), str(target))
        except ERA5Error:
            raise
        except Exception as exc:  # noqa: BLE001 - classify upstream errors
            if target.exists() and target.stat().st_size == 0:
                target.unlink(missing_ok=True)
            raise _classify_exception(exc) from exc

        if not target.exists() or target.stat().st_size == 0:
            raise ERA5IncompleteDownloadError(
                "CDS reported completion but the downloaded file is missing or empty.",
                details={"target": target.name, "dataset": dataset_name},
            )

        return {
            "dataset": dataset_name,
            "request": dict(request),
            "retrieved_at": retrieved_at,
            "bytes": target.stat().st_size,
            "sha256": _sha256_file(target),
        }

    def close(self) -> None:
        # cdsapi does not expose a persistent connection requiring closure.
        return None

    def __enter__(self) -> "ERA5Client":
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.close()
