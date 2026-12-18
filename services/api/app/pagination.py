"""Opaque cursor pagination helpers."""

from __future__ import annotations

import base64
import json
from typing import Any, Mapping, Sequence

from .errors import InvalidCursor


def encode_cursor(payload: Mapping[str, Any]) -> str:
    """Encode a cursor payload as an opaque URL-safe string."""
    raw = json.dumps(dict(payload), separators=(",", ":"), sort_keys=True).encode("utf-8")
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def decode_cursor(cursor: str, required_keys: Sequence[str]) -> dict[str, Any]:
    """Decode and validate an opaque cursor, raising ``INVALID_CURSOR`` on failure."""
    if not cursor or not cursor.strip():
        raise InvalidCursor("Pagination cursor is empty.")
    padded = cursor.strip() + "=" * (-len(cursor.strip()) % 4)
    try:
        payload = json.loads(base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8"))
    except Exception as exc:  # noqa: BLE001 - all decode failures map to one error
        raise InvalidCursor("Pagination cursor is malformed or expired.") from exc
    if not isinstance(payload, dict):
        raise InvalidCursor("Pagination cursor is malformed or expired.")
    missing = [key for key in required_keys if key not in payload]
    if missing:
        raise InvalidCursor(
            "Pagination cursor is not valid for this endpoint.",
            details={"missing_keys": missing},
        )
    return payload
