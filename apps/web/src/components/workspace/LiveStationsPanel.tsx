import { Database, MapPin, Radio, RefreshCw } from "lucide-react";

import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState, ErrorState } from "@/components/ui/states";
import { Skeleton } from "@/components/ui/skeleton";
import type { Station, StationListResponse } from "@/types/api";
import {
  describeCoverage,
  formatFreshnessStatus,
  formatUtc,
  freshnessTone,
  stationCoordinateLabel,
  stationVariablesLabel,
} from "@/lib/mappers";
import { cn } from "@/lib/utils";

interface Props {
  stations: StationListResponse | null;
  loading: boolean;
  error: string | null;
  onRetry: () => void;
  embedded?: boolean;
}

function toneClasses(tone: "good" | "warn" | "neutral"): string {
  if (tone === "good") return "border-observation-border bg-observation-muted text-observation-foreground";
  if (tone === "warn") return "border-suspect-border bg-suspect-muted text-suspect-foreground";
  return "border-missing-border bg-missing-muted text-missing";
}

function StationRow({ station }: { station: Station }) {
  const freshness = station.data_freshness;
  return (
    <li className="rounded-lg border border-border bg-panel px-4 py-3 transition-colors duration-150 hover:border-border-strong">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="flex items-center gap-2">
            <Radio className="size-3.5 shrink-0 text-foreground-subtle" aria-hidden="true" />
            <p className="truncate text-[13px] font-medium text-foreground">{station.name}</p>
          </div>
          <p className="mt-1 font-mono text-[10px] text-foreground-subtle">{station.station_id}</p>
          <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-[11px] text-foreground-muted">
            <span className="inline-flex items-center gap-1.5">
              <MapPin className="size-3 text-foreground-subtle" aria-hidden="true" />
              <span className="font-mono">{stationCoordinateLabel(station)}</span>
            </span>
            <span><span className="text-foreground-subtle">Source:</span> {station.source || "Unavailable"}</span>
          </div>
        </div>
        <span className={cn("shrink-0 rounded-md border px-2 py-0.5 text-[10px] font-medium", toneClasses(freshnessTone(freshness.freshness_status)))}>
          {formatFreshnessStatus(freshness.freshness_status)}
        </span>
      </div>
      <div className="mt-3 grid gap-2 border-t border-border pt-3 text-[11px] text-foreground-muted sm:grid-cols-2">
        <p><span className="text-foreground-subtle">Variables: </span>{stationVariablesLabel(station)}</p>
        <p><span className="text-foreground-subtle">Latest: </span><span className="font-mono">{formatUtc(freshness.source_latest_observation_at)}</span></p>
      </div>
      <p className="mt-2 text-[11px] leading-5 text-foreground-subtle">{describeCoverage(station.data_coverage)}</p>
    </li>
  );
}

export function LiveStationsPanel({ stations, loading, error, onRetry, embedded = false }: Props) {
  const Container = embedded ? "div" : Card;
  const content = (
    <div>
      {loading ? (
        <div className="space-y-3" aria-label="Loading stations">
          <Skeleton className="h-16 w-full" />
          <Skeleton className="h-16 w-full" />
          <Skeleton className="h-16 w-full" />
        </div>
      ) : error ? (
        <ErrorState
          title="Stations unavailable"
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
      ) : !stations ? (
        <EmptyState title="No station response" description="The API did not return station metadata." />
      ) : stations.items.length === 0 ? (
        <EmptyState
          title="No stations registered"
          description="The live API returned an empty station list for this scope. This is not demo data; it reflects the current backend state."
        />
      ) : (
        <div className="space-y-3">
          <div className="flex items-center justify-between gap-3 text-[11px] text-foreground-muted">
            <span className="inline-flex items-center gap-2">
              <Database className="size-3.5 text-foreground-subtle" aria-hidden="true" />
              {stations.items.length} station{stations.items.length === 1 ? "" : "s"} returned
            </span>
            {stations.pagination.has_more ? (
              <span className="rounded-md border border-border bg-surface-muted px-2 py-0.5 text-foreground-subtle">More available</span>
            ) : null}
          </div>
          <ul className="space-y-3">
            {stations.items.map((station) => (
              <StationRow key={station.station_id} station={station} />
            ))}
          </ul>
        </div>
      )}
    </div>
  );

  if (embedded) return content;

  return (
    <Container className="min-w-0">
      <CardHeader>
        <div>
          <CardTitle>Live stations</CardTitle>
          <CardDescription className="mt-1">Registered station metadata from the API.</CardDescription>
        </div>
        <button
          type="button"
          onClick={onRetry}
          className="press-feedback inline-flex min-h-9 items-center gap-2 rounded-md border border-border bg-panel px-3 py-2 text-[12px] font-medium text-foreground-muted transition-colors duration-150 hover:bg-surface-muted hover:text-foreground"
          aria-label="Refresh stations"
        >
          <RefreshCw className={cn("size-3.5", loading && "animate-spin")} aria-hidden="true" />
          Refresh
        </button>
      </CardHeader>
      <CardContent>{content}</CardContent>
    </Container>
  );
}
