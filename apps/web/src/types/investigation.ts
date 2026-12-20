export type InvestigationWorkflowStatus =
  | "queued"
  | "running"
  | "completed"
  | "failed"

/** Hypothesis outcome is separate from investigation workflow status (API contract v1.1). */
export type HypothesisOutcome =
  | "supported"
  | "partially_supported"
  | "unsupported"
  | "inconclusive"

export type EvidenceBasis = "observation" | "model_output" | "derived" | "interpretation" | "missing"
export type StationQuality = "valid" | "suspect" | "missing"

/** Four explicit relationship states. Relationship is never inferred from a global label. */
export type EvidenceRelationship = "supporting" | "contradictory" | "contextual" | "missing"
export type EvidenceQualityStatus = StationQuality | "available" | "partial"

export interface EvidenceItem {
  id: string
  title: string
  summary: string
  sourceLabel: string
  timestampUtc?: string
  /** Distinguishes observed/modelled/interpreted context in the UI. */
  basis: EvidenceBasis
  geographicScope: string
  /** null means no value was supplied; it must never be rendered as zero. */
  measurement: string | null
  /** Unit context, retained even when no value is attached. */
  unit?: string
  quality: EvidenceQualityStatus
  provenance: string
  limitations: string
  /** One explicit relationship per candidate hypothesis, keyed by hypothesis id. */
  relationships: Record<string, EvidenceRelationship>
}

export interface InvestigationHypothesis {
  id: string
  name: string
  outcome: HypothesisOutcome
  /** Human-readable rationale. No numerical confidence or evidence-strength score is asserted. */
  rationale: string
}

export interface InvestigationSummary {
  investigationId: string
  episodeId: string
  region: string
  pollutant: string
  windowLabel: string
  workflowStatus: InvestigationWorkflowStatus
  /** Human-readable status note; no automatic progress percentage. */
  statusNote: string
  hypotheses: InvestigationHypothesis[]
  evidence: EvidenceItem[]
}

export interface TimeSeriesPoint {
  timestamp: string
  pm25: number | null
}

export interface TimeSeriesMeta {
  pollutant: "PM2.5";
  unit: "ug/m3";
  title: string;
  subtitle: string;
  /** Clarifies what the series represents (station/aggregation). */
  scopeLabel: string;
  /** Human-readable sampling cadence derived from data or metadata. */
  cadenceLabel: string;
  referenceLabel: string;
  referenceValue: number;
  referenceNote: string;
}

export interface StationMapPoint {
  stationId: string
  name: string
  latitude: number
  longitude: number
  latestPm25: number | null
  quality: StationQuality
  latestObservationAt?: string
}
