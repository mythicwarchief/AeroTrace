/** Backend API DTOs (mirrored from services/api/app/schemas + OpenAPI). */

export type IsoUtcString = string;

export interface PaginationInfo {
  limit: number;
  next_cursor: string | null;
  has_more: boolean;
}

export interface ApiErrorBody {
  code: string;
  message: string;
  details?: Record<string, unknown>;
  request_id?: string | null;
}

export interface ApiErrorResponse {
  error: ApiErrorBody;
}

export interface HealthResponse {
  status: "ok";
  service: string;
  version: string;
}

export interface VersionResponse {
  service: string;
  api_version: string;
  contract_version: string;
  version: string;
}

export type FreshnessStatus = "fresh" | "stale" | "unknown" | "not_applicable";
export type CoverageGapReason =
  | "source_missing"
  | "quality_rejected"
  | "not_ingested"
  | "unknown";

export interface CoverageGap {
  start_time: IsoUtcString;
  end_time: IsoUtcString;
  missing_records: number;
  reason: CoverageGapReason;
}

export interface VariableCoverage {
  expected_records: number | null;
  observed_records: number;
  missing_records: number | null;
  completeness: number | null;
}

export interface DataCoverage {
  requested_start: IsoUtcString | null;
  requested_end: IsoUtcString | null;
  available_start: IsoUtcString | null;
  available_end: IsoUtcString | null;
  expected_records: number | null;
  observed_records: number;
  missing_records: number | null;
  completeness: number | null;
  gaps: CoverageGap[];
  variables: Record<string, VariableCoverage>;
}

export interface DataFreshness {
  source_latest_observation_at: IsoUtcString | null;
  last_ingested_at: IsoUtcString | null;
  last_verified_at: IsoUtcString | null;
  freshness_status: FreshnessStatus;
  staleness_seconds: number | null;
  notes: string[];
}

export interface Location {
  latitude: number;
  longitude: number;
}

export interface Station {
  station_id: string;
  name: string;
  region: string;
  source: string;
  provider: string;
  source_station_id: string;
  location: Location;
  variables: string[];
  data_coverage: DataCoverage;
  data_freshness: DataFreshness;
  metadata: Record<string, unknown>;
}

export interface StationListResponse {
  items: Station[];
  pagination: PaginationInfo;
}

export interface SourceCoverageSummary {
  source: string;
  status: "available" | "unavailable";
  store_count: number;
  record_count: number;
  station_count: number;
  available_start: IsoUtcString | null;
  available_end: IsoUtcString | null;
  variables: string[];
  products: string[];
  coverage: DataCoverage | null;
  notes: string[];
}

export interface EnvironmentalCoverageResponse {
  region: string;
  bbox: number[];
  start_time: IsoUtcString | null;
  end_time: IsoUtcString | null;
  generated_at: IsoUtcString;
  sources: Record<string, SourceCoverageSummary>;
  data_coverage: Record<string, DataCoverage>;
  data_freshness: DataFreshness;
  limitations: string[];
}

/* =========================================================
 * AeroTrace Analysis & Investigation API DTOs
 * ========================================================= */

export type UtcTimestamp = string;

export type QualityStatus =
  | "valid" | "missing" | "suspect" | "invalid" | "unverified";

export type ValueNature =
  | "observed" | "reanalysed" | "derived" | "inferred";

export interface TimeWindowDTO {
  start_time: UtcTimestamp;
  end_time: UtcTimestamp;
}

export interface TimeIntervalDTO {
  start_time: UtcTimestamp | null;
  end_time: UtcTimestamp | null;
}

export interface SpatialScopeDTO {
  scope_type: "bounding_box" | "grid_cell" | "station" | "region" | "point";
  west: number | null;
  south: number | null;
  east: number | null;
  north: number | null;
  station_ids: string[];
  grid_cell_ids: string[];
  description: string | null;
}

export interface EvidenceQualityDTO {
  status: QualityStatus;
  flags: string[];
}

export interface StructuredValueDTO {
  field: string;
  value: number | null;
  unit: string | null;
  value_nature: ValueNature;
  computation_method: string;
  computation_version: string;
  time_interval: TimeIntervalDTO | null;
  source_observation_ids: string[];
  source_meteorological_observation_ids: string[];
  source_model_run_ids: string[];
  source_trajectory_ids: string[];
  source_fire_detection_ids: string[];
  source_satellite_product_ids: string[];
  source_metadata_refs: string[];
}

export interface EvidenceProvenanceDTO {
  tool_name: string;
  tool_version: string;
  computed_at: UtcTimestamp;
  ingestion_run_ids: string[];
  processing_version: string;
  source_datasets: string[];
  parameters: Record<string, unknown>;
}

export interface EvidenceRecordDTO {
  evidence_id: string;
  evidence_type: string;
  source: string;
  description: string;
  timestamp_start: UtcTimestamp;
  timestamp_end: UtcTimestamp;
  geographic_scope: SpatialScopeDTO;
  observation_ids: string[];
  meteorological_observation_ids: string[];
  trajectory_ids: string[];
  fire_detection_ids: string[];
  satellite_product_ids: string[];
  model_run_ids: string[];
  structured_values: StructuredValueDTO[];
  interpretation: string;
  quality: EvidenceQualityDTO;
  limitations: string[];
  claim_ids: string[];
  provenance: EvidenceProvenanceDTO;
}

export interface AnalysisMetricDTO {
  metric_id: string;
  metric_name: string;
  value: number | string | boolean | null;
  unit: string | null;
  time_window: TimeWindowDTO;
  spatial_scope: SpatialScopeDTO;
  input_references: string[];
  calculation_method: string;
  method_version: string;
  missing_data_limitations: string[];
  provenance: EvidenceProvenanceDTO;
  evidence_id: string;
  series: TimeSeriesPointDTO[];
  details: Record<string, unknown>;
}

export interface DetectedEpisodeDTO {
  episode_id: string;
  pollutant: string;
  start_time: UtcTimestamp;
  end_time: UtcTimestamp;
  duration_hours: number;
  threshold_value: number;
  threshold_unit: string;
  minimum_affected_stations: number;
  affected_station_ids: string[];
  observation_ids: string[];
  peak_hourly_station_count: number;
  peak_hourly_mean_ugm3: number | null;
  severity: null;
  evidence_id: string;
}

export interface HypothesisEvidenceSummaryDTO {
  hypothesis_id: string;
  name: string;
  outcome: "supported" | "partially_supported" | "unsupported" | "inconclusive";
  confidence: null;
  supporting_evidence_ids: string[];
  contradictory_evidence_ids: string[];
  context_evidence_ids: string[];
  missing_evidence: string[];
  rationale: string;
  limitations: string[];
}

export interface BoundingBoxDTO {
  west: number;
  south: number;
  east: number;
  north: number;
}

export interface AnalysisResultDTO {
  analysis_id: string;
  dataset_id: string;
  region: string;
  bbox: BoundingBoxDTO;
  start_time: UtcTimestamp;
  end_time: UtcTimestamp;
  generated_at: UtcTimestamp;
  analysis_version: string;
  source_references: string[];
  metrics: AnalysisMetricDTO[];
  episodes: DetectedEpisodeDTO[];
  evidence: EvidenceRecordDTO[];
  hypothesis_evidence_summaries: HypothesisEvidenceSummaryDTO[];
  data_coverage: Record<string, DataCoverage>;
  data_freshness: DataFreshness;
  limitations: string[];
  provenance: EvidenceProvenanceDTO;
}

export type AnalysisRunSummaryDTO = Pick<AnalysisResultDTO,
  "analysis_id" | "dataset_id" | "region" | "bbox" | "start_time" | "end_time" |
  "generated_at" | "analysis_version" | "source_references" | "limitations" |
  "data_coverage" | "data_freshness"
> & { metric_count: number; episode_count: number; evidence_count: number };

export interface AnalysisRunListResponseDTO {
  items: AnalysisRunSummaryDTO[];
  pagination: PaginationInfo;
}

export interface AnalysisConfigRequestDTO {
  pm25_episode_threshold_ugm3?: number;
  min_affected_stations?: number;
  low_wind_threshold_ms?: number;
  shallow_boundary_layer_threshold_m?: number;
  fire_proximity_radius_km?: number;
}

export interface AnalysisRunCreateDTO {
  start_time: UtcTimestamp;
  end_time: UtcTimestamp;
  region?: string;
  bbox?: [number, number, number, number];
  sources: Array<"openaq" | "era5" | "firms">;
  config?: AnalysisConfigRequestDTO;
}

export interface InvestigationScopeRequestDTO {
  region?: string;
  include_meteorology: boolean;
  include_transport: boolean;
  include_fire_evidence: boolean;
  include_satellite_evidence: boolean;
}

export interface InvestigationCreateDTO {
  analysis_id: string;
  episode_id: string;
  investigation_scope?: InvestigationScopeRequestDTO;
}

export interface InvestigationJobDTO {
  investigation_id: string;
  analysis_id: string;
  dataset_id: string;
  episode_id: string;
  status: "queued" | "running" | "completed" | "failed";
  created_at: UtcTimestamp;
  updated_at: UtcTimestamp;
  started_at: UtcTimestamp | null;
  completed_at: UtcTimestamp | null;
  investigation_scope: Record<string, unknown> | null;
  error: InvestigationJobErrorDTO | null;
}


export interface TimeSeriesPointDTO {
  timestamp: UtcTimestamp;
  value: number | null;
  input_references: string[];
}

export interface InvestigationJobErrorDTO {
  code: string;
  message: string;
  details: Record<string, unknown>;
  request_id: string | null;
}
