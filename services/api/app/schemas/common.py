"""Shared response envelope schemas."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict


class PaginationInfo(BaseModel):
    model_config = ConfigDict(extra="forbid")

    limit: int
    next_cursor: str | None = None
    has_more: bool
