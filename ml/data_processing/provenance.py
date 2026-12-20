"""Provenance helpers: run identifiers, raw-response capture and manifests."""

from __future__ import annotations

import hashlib
import json
import secrets
from datetime import datetime
from pathlib import Path
from typing import Any, Mapping

from .models import format_utc, utc_now
from .storage import DataPaths, write_json_atomic


def new_run_id(prefix: str = "ingest") -> str:
    """Generate a sortable, unique ingestion run identifier."""
    stamp = utc_now().strftime("%Y%m%dT%H%M%SZ")
    return f"{prefix}_{stamp}_{secrets.token_hex(4)}"


def new_job_id() -> str:
    """Generate a unique ingestion job identifier."""
    stamp = utc_now().strftime("%Y%m%dT%H%M%SZ")
    return f"job_{stamp}_{secrets.token_hex(4)}"


def new_investigation_id() -> str:
    """Generate a unique investigation identifier in the agent namespace."""
    stamp = utc_now().strftime("%Y%m%dT%H%M%SZ")
    return f"inv_{stamp}_{secrets.token_hex(4)}"


def sha256_json(payload: Any) -> str:
    """Return the SHA-256 of a canonical JSON encoding of ``payload``."""
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def write_raw_response(
    paths: DataPaths,
    *,
    relative_path: Path,
    source: str,
    endpoint: str,
    query_parameters: Mapping[str, Any],
    retrieved_at: datetime,
    http_status: int,
    payload: Any,
) -> dict[str, Any]:
    """Persist a verbatim API payload with its retrieval metadata.

    The response body is stored unmodified; retrieval metadata is kept in a
    separate ``retrieval`` block so raw data stays auditable.
    """
    absolute_path = paths.raw_dir / relative_path
    retrieval = {
        "source": source,
        "endpoint": endpoint,
        "query_parameters": dict(query_parameters),
        "retrieved_at": format_utc(retrieved_at),
        "http_status": http_status,
        "response_sha256": sha256_json(payload),
    }
    write_json_atomic(absolute_path, {"retrieval": retrieval, "body": payload})
    return {
        "path": paths.relative(absolute_path),
        "endpoint": endpoint,
        "query_parameters": dict(query_parameters),
        "retrieved_at": format_utc(retrieved_at),
        "http_status": http_status,
        "sha256": retrieval["response_sha256"],
    }
