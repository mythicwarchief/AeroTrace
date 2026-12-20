"""Investigation request and job schemas."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field, field_validator

from ml.data_processing.models import (
    InvestigationJob,
    InvestigationJobError,
    InvestigationStatus,
)

__all__ = [
    "InvestigationCreate",
    "InvestigationJob",
    "InvestigationJobError",
    "InvestigationScopeRequest",
    "InvestigationStatus",
]


class InvestigationScopeRequest(BaseModel):
    """Optional investigation scope supplied with a creation request."""

    model_config = ConfigDict(extra="forbid")

    region: str | None = None
    include_meteorology: bool = True
    include_transport: bool = True
    include_fire_evidence: bool = True
    include_satellite_evidence: bool = False


class InvestigationCreate(BaseModel):
    """Request body for ``POST /api/v1/investigations``.

    The backend loads the persisted ``AnalysisResult`` and its linked
    ``InvestigationDataset``; it never reruns ingestion or deterministic
    analysis for an investigation request.
    """

    model_config = ConfigDict(extra="forbid")

    analysis_id: str = Field(min_length=1, max_length=256)
    episode_id: str = Field(min_length=1, max_length=256)
    investigation_scope: InvestigationScopeRequest | None = None

    @field_validator("analysis_id", "episode_id")
    @classmethod
    def _clean_identifier(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("must be a non-empty identifier")
        return cleaned
