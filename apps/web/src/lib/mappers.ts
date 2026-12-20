import type {
  CoverageGap,
  DataCoverage,
  DataFreshness,
  EnvironmentalCoverageResponse,
  SourceCoverageSummary,
  Station,
} from "@/types/api";

export function formatUtc(iso: string | null | undefined): string {
  if (!iso) return "Unavailable";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "Invalid timestamp";
  return date.toISOString().replace(".000Z", "Z");
}

export function formatUtcRange(start: string | null | undefined, end: string | null | undefined): string {
  if (!start && !end) return "Unavailable";
  return `${formatUtc(start)} to ${formatUtc(end)}`;
}

export function formatNumber(
  value: number | null | undefined,
  options: { maximumFractionDigits?: number; minimumFractionDigits?: number } = {},
): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "Unavailable";
  return new Intl.NumberFormat("en-US", {
    maximumFractionDigits: options.maximumFractionDigits ?? 2,
    minimumFractionDigits: options.minimumFractionDigits ?? 0,
  }).format(value);
}

export function formatCompleteness(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "Unavailable";
  return `${(value * 100).toFixed(1)}%`;
}

export function formatCount(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "Unavailable";
  return String(value);
}

export function formatFreshnessStatus(status: DataFreshness["freshness_status"]): string {
  switch (status) {
    case "fresh":
      return "Fresh";
    case "stale":
      return "Stale";
    case "unknown":
      return "Unknown";
    case "not_applicable":
      return "Not applicable";
    default:
      return "Unknown";
  }
}

export function freshnessTone(status: DataFreshness["freshness_status"]): "neutral" | "good" | "warn" {
  if (status === "fresh") return "good";
  if (status === "stale") return "warn";
  return "neutral";
}

export function formatGapReason(reason: CoverageGap["reason"]): string {
  switch (reason) {
    case "source_missing":
      return "Source missing";
    case "quality_rejected":
      return "Quality rejected";
    case "not_ingested":
      return "Not ingested";
    case "unknown":
      return "Unknown";
    default:
      return "Unknown";
  }
}

export function sourceStatusLabel(summary: SourceCoverageSummary | undefined): string {
  if (!summary) return "Unavailable";
  return summary.status === "available" ? "Available" : "Unavailable";
}

export function sourceStatusTone(summary: SourceCoverageSummary | undefined): "good" | "warn" | "neutral" {
  if (!summary) return "neutral";
  return summary.status === "available" ? "good" : "warn";
}

export function describeCoverage(coverage: DataCoverage | null | undefined): string {
  if (!coverage) return "No coverage window requested.";
  const hasWindow = Boolean(coverage.requested_start || coverage.requested_end);
  const hasExpected = coverage.expected_records !== null && coverage.expected_records !== undefined;
  const observed = formatCount(coverage.observed_records);
  const availableRange = formatUtcRange(coverage.available_start, coverage.available_end);

  if (!hasWindow && !hasExpected) {
    const parts = [`Observed ${observed} record(s).`];
    if (availableRange !== "Unavailable") {
      parts.push(`Available range: ${availableRange}.`);
    } else {
      parts.push("Available range: unavailable.");
    }
    parts.push("No requested coverage window was provided, so expected records and completeness are not applicable.");
    return parts.join(" ");
  }

  const expected = formatCount(coverage.expected_records);
  const completeness = formatCompleteness(coverage.completeness);
  return `Observed ${observed} / expected ${expected} records (completeness: ${completeness}).`;
}

export function hasCoverageWindow(coverage: DataCoverage | null | undefined): boolean {
  return Boolean(coverage && (coverage.requested_start || coverage.requested_end || coverage.expected_records !== null));
}

export function stationCoordinateLabel(station: Station): string {
  const lat = station.location?.latitude;
  const lon = station.location?.longitude;
  if (!Number.isFinite(lat) || !Number.isFinite(lon)) return "Coordinates unavailable";
  return `${lat.toFixed(4)}, ${lon.toFixed(4)}`;
}

export function stationVariablesLabel(station: Station): string {
  if (!station.variables || station.variables.length === 0) return "No variables reported";
  return station.variables.join(", ");
}

export interface SourceDisplayRow {
  key: "openaq" | "era5" | "firms";
  label: string;
  description: string;
  summary: SourceCoverageSummary | undefined;
}

export function getSourceRows(
  coverage: EnvironmentalCoverageResponse | null,
): SourceDisplayRow[] {
  const sources = coverage?.sources ?? {};
  return [
    {
      key: "openaq",
      label: "OpenAQ",
      description: "Ground-station observations (as ingested).",
      summary: sources.openaq,
    },
    {
      key: "era5",
      label: "ERA5",
      description: "Reanalysis model output; not direct station observation.",
      summary: sources.era5,
    },
    {
      key: "firms",
      label: "NASA FIRMS",
      description: "Satellite thermal anomaly detections; not PM2.5 causation evidence.",
      summary: sources.firms,
    },
  ];
}
