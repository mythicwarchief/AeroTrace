import { AlertTriangle, Database, Info, RefreshCw } from "lucide-react";

import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState, ErrorState } from "@/components/ui/states";
import { Skeleton } from "@/components/ui/skeleton";
import type { EnvironmentalCoverageResponse } from "@/types/api";
import {
  describeCoverage,
  formatCount,
  formatFreshnessStatus,
  formatUtc,
  formatUtcRange,
  freshnessTone,
  getSourceRows,
  hasCoverageWindow,
  sourceStatusLabel,
  sourceStatusTone,
} from "@/lib/mappers";
import { cn } from "@/lib/utils";

interface Props {
  coverage: EnvironmentalCoverageResponse | null;
  loading: boolean;
  error: string | null;
  onRetry: () => void;
  apiOrigin: string;
  embedded?: boolean;
}

function toneClasses(tone: "good" | "warn" | "neutral"): string {
  if (tone === "good") return "border-observation-border bg-observation-muted text-observation-foreground";
  if (tone === "warn") return "border-suspect-border bg-suspect-muted text-suspect-foreground";
  return "border-missing-border bg-missing-muted text-missing";
}

export function LiveCoveragePanel({ coverage, loading, error, onRetry, apiOrigin, embedded = false }: Props) {
  const Container = embedded ? "div" : Card;
  const content = (
    <div className={cn(embedded ? "space-y-4" : "", !embedded && "px-5 py-4")}>
      {loading ? (
        <div className="space-y-3" aria-label="Loading coverage">
          <Skeleton className="h-4 w-48" />
          <Skeleton className="h-20 w-full" />
          <Skeleton className="h-20 w-full" />
        </div>
      ) : error ? (
        <ErrorState
          title="Coverage unavailable"
          description={error}
          action={
            <button
              type="button"
              onClick={onRetry}
              className="press-feedback inline-flex min-h-9 items-center gap-2 rounded-md border border-border bg-panel px-3 py-2 text-[12px] font-medium text-foreground transition-colors duration-150 hover:bg-surface-muted"
            >
              <RefreshCw className="size-3.5" aria-hidden="true" />
              Retry
            </button>
          }
        />
      ) : !coverage ? (
        <EmptyState
          title="No coverage data"
          description="The API did not return an environmental coverage payload."
        />
      ) : (
        <div className="space-y-5">
          <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
            <div>
              <p className="text-[11px] font-semibold uppercase tracking-[0.12em] text-foreground-subtle">Scope</p>
              <p className="mt-1 text-[14px] font-medium text-foreground">{coverage.region}</p>
              <p className="mt-1 font-mono text-[11px] text-foreground-muted">
                BBox: [{coverage.bbox.map((n) => n.toFixed(4)).join(", ")}]
              </p>
            </div>
            <div className="rounded-md border border-border bg-surface-muted/30 px-3 py-2 sm:text-right">
              <p className="text-[10px] font-semibold uppercase tracking-[0.12em] text-foreground-subtle">Generated</p>
              <p className="mt-1 font-mono text-[11px] text-foreground-muted">{formatUtc(coverage.generated_at)}</p>
            </div>
          </div>

          <div className="grid gap-3 sm:grid-cols-2">
            <div className="rounded-lg border border-border bg-panel px-4 py-3">
              <p className="text-[10px] font-semibold uppercase tracking-[0.12em] text-foreground-subtle">Requested window</p>
              <p className="mt-2 text-[12px] leading-6 text-foreground-muted">
                {formatUtcRange(coverage.start_time, coverage.end_time)}
              </p>
            </div>
            <div className="rounded-lg border border-border bg-panel px-4 py-3">
              <p className="text-[10px] font-semibold uppercase tracking-[0.12em] text-foreground-subtle">Freshness</p>
              <div className="mt-2">
                <span className={cn("inline-flex rounded-md border px-2 py-0.5 text-[11px] font-medium", toneClasses(freshnessTone(coverage.data_freshness.freshness_status)))}>
                  {formatFreshnessStatus(coverage.data_freshness.freshness_status)}
                </span>
              </div>
              <p className="mt-2 font-mono text-[11px] text-foreground-subtle">
                Latest: {formatUtc(coverage.data_freshness.source_latest_observation_at)}
              </p>
            </div>
          </div>

          <div>
            <p className="text-[11px] font-semibold uppercase tracking-[0.12em] text-foreground-subtle">Sources</p>
            <ul className="mt-3 space-y-3">
              {getSourceRows(coverage).map((row) => {
                const summary = row.summary;
                const status = sourceStatusLabel(summary);
                const tone = sourceStatusTone(summary);
                return (
                  <li key={row.key} className="rounded-lg border border-border bg-panel px-4 py-3">
                    <div className="flex flex-wrap items-start justify-between gap-3">
                      <div className="min-w-0">
                        <div className="flex items-center gap-2">
                          <span className={cn("size-2 rounded-full", tone === "good" ? "bg-observation" : "bg-missing")} aria-hidden="true" />
                          <p className="text-[13px] font-medium text-foreground">{row.label}</p>
                          <span className={cn("rounded-md border px-1.5 py-0.5 text-[10px] font-medium", toneClasses(tone))}>{status}</span>
                        </div>
                        <p className="mt-1 text-[12px] leading-5 text-foreground-muted">{row.description}</p>
                      </div>
                      <div className="text-right">
                        <p className="font-mono text-[12px] text-foreground-muted">{formatCount(summary?.record_count)} records</p>
                        <p className="mt-1 font-mono text-[11px] text-foreground-subtle">{formatCount(summary?.station_count)} stations</p>
                      </div>
                    </div>
                    <div className="mt-3 grid gap-2 text-[11px] text-foreground-muted sm:grid-cols-2">
                      <p><span className="text-foreground-subtle">Available: </span><span className="font-mono">{formatUtcRange(summary?.available_start, summary?.available_end)}</span></p>
                      <p><span className="text-foreground-subtle">Variables: </span>{summary?.variables?.length ? summary.variables.join(", ") : "Unavailable"}</p>
                    </div>
                    {summary?.notes?.length ? (
                      <div className="mt-3 flex items-start gap-2 rounded-md bg-surface-muted/40 px-3 py-2 text-[11px] leading-5 text-foreground-muted">
                        <Info className="mt-0.5 size-3.5 shrink-0 text-foreground-subtle" aria-hidden="true" />
                        <p>{summary.notes.join(" ")}</p>
                      </div>
                    ) : null}
                  </li>
                );
              })}
            </ul>
          </div>

          <div className="rounded-lg border border-border bg-surface-muted/30 px-4 py-3">
            <div className="flex items-center gap-2">
              <Database className="size-3.5 text-foreground-subtle" aria-hidden="true" />
              <p className="text-[11px] font-semibold uppercase tracking-[0.12em] text-foreground-subtle">Coverage detail</p>
            </div>
            {Object.keys(coverage.data_coverage).length === 0 ? (
              <p className="mt-2 text-[12px] leading-6 text-foreground-muted">No per-variable coverage was reported.</p>
            ) : (
              <div className="mt-2 space-y-2">
                {Object.entries(coverage.data_coverage).map(([name, cov]) => (
                  <div key={name} className="text-[12px] leading-6 text-foreground-muted">
                    <span className="font-medium text-foreground">{name}: </span>
                    {describeCoverage(cov)}
                    {!hasCoverageWindow(cov) ? <span className="text-foreground-subtle"> No requested window; completeness not computed.</span> : null}
                  </div>
                ))}
              </div>
            )}
          </div>

          {coverage.limitations?.length ? (
            <div className="rounded-lg border border-suspect-border bg-suspect-muted/30 px-4 py-3">
              <div className="flex items-center gap-2">
                <AlertTriangle className="size-3.5 text-suspect" aria-hidden="true" />
                <p className="text-[11px] font-semibold uppercase tracking-[0.12em] text-suspect-foreground">Limitations</p>
              </div>
              <ul className="mt-2 space-y-1 text-[12px] leading-6 text-foreground-muted">
                {coverage.limitations.map((item, i) => (
                  <li key={`${i}-${item}`}>{item}</li>
                ))}
              </ul>
            </div>
          ) : null}

          {!embedded ? (
            <p className="font-mono text-[10px] text-foreground-subtle">Source: {apiOrigin}/api/v1/environmental/coverage</p>
          ) : null}
        </div>
      )}
    </div>
  );

  if (embedded) return content;

  return (
    <Container className="min-w-0">
      <CardHeader>
        <div>
          <CardTitle>Live coverage</CardTitle>
          <CardDescription className="mt-1">Source availability, freshness, and coverage metadata from the API.</CardDescription>
        </div>
        <button
          type="button"
          onClick={onRetry}
          className="press-feedback inline-flex min-h-9 items-center gap-2 rounded-md border border-border bg-panel px-3 py-2 text-[12px] font-medium text-foreground-muted transition-colors duration-150 hover:bg-surface-muted hover:text-foreground"
          aria-label="Refresh coverage"
        >
          <RefreshCw className={cn("size-3.5", loading && "animate-spin")} aria-hidden="true" />
          Refresh
        </button>
      </CardHeader>
      <CardContent>{content}</CardContent>
    </Container>
  );
}
