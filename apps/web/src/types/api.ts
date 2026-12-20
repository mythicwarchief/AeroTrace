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
