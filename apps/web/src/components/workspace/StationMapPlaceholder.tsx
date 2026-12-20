import { MapPin, Radio } from "lucide-react";

import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import type { StationMapPoint, StationQuality } from "@/types/investigation";
import { cn } from "@/lib/utils";

interface StationMapPlaceholderProps {
  stations: StationMapPoint[];
}

const QUALITY_CONFIG: Record<
  StationQuality,
  { label: string; className: string; dotClassName: string }
> = {
  valid: {
    label: "Valid",
    className: "border-observation-border bg-observation-muted text-observation-foreground",
    dotClassName: "bg-observation",
  },
  suspect: {
    label: "Suspect",
    className: "border-suspect-border bg-suspect-muted text-suspect-foreground",
    dotClassName: "bg-suspect",
  },
  missing: {
    label: "Missing",
    className: "border-missing-border bg-missing-muted text-missing",
    dotClassName: "bg-missing",
  },
};

function formatTimestamp(value?: string): string {
  if (!value) return "No observation timestamp";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "Invalid timestamp";
  return date.toISOString().replace(".000Z", "Z");
}

export function MapPlaceholderSurface({
  label = "Map integration pending",
  note = "Reserved for verified station locations and episode context when spatial evidence is available.",
  className,
}: {
  label?: string;
  note?: string;
  className?: string;
}) {
  return (
    <div
      className={cn(
        "relative flex min-h-[320px] items-center justify-center overflow-hidden rounded-lg border border-border bg-[linear-gradient(180deg,var(--app-map-panel)_0%,var(--app-map-panel-soft)_100%)]",
        className,
      )}
      role="img"
      aria-label="Neutral map placeholder. No spatial pollution data rendered."
    >
      <div
        className="pointer-events-none absolute inset-0"
        style={{
          backgroundImage:
            "linear-gradient(to right, var(--app-map-grid-line) 1px, transparent 1px), linear-gradient(to bottom, var(--app-map-grid-line) 1px, transparent 1px)",
          backgroundSize: "56px 56px",
        }}
        aria-hidden="true"
      />
      <div className="pointer-events-none absolute inset-x-10 top-10 h-px bg-[var(--app-map-border)]" aria-hidden="true" />
      <div className="pointer-events-none absolute bottom-12 left-16 h-24 w-24 rounded-full border border-[var(--app-map-border)]/80" aria-hidden="true" />
      <div className="relative z-10 mx-6 max-w-sm rounded-lg border border-border bg-panel/95 px-5 py-4 text-center shadow-[0_1px_2px_var(--app-shadow-card)]">
        <div className="mx-auto mb-3 flex size-9 items-center justify-center rounded-full border border-border bg-surface-muted text-foreground-muted">
          <MapPin className="size-4" aria-hidden="true" />
        </div>
        <p className="text-[14px] font-medium text-foreground">{label}</p>
        <p className="mt-1.5 text-[12px] leading-6 text-foreground-muted">{note}</p>
        <p className="mt-3 text-[11px] leading-5 text-foreground-subtle">
          No interpolated pollution surface, plume, or trajectory is shown.
        </p>
      </div>
    </div>
  );
}

export function StationSnapshotList({
  stations,
  label = "Station snapshot",
  description = "Demo metadata for layout context.",
}: {
  stations: StationMapPoint[];
  label?: string;
  description?: string;
}) {
  return (
    <div className="min-w-0">
      <div className="mb-3 flex items-start justify-between gap-3">
        <div>
          <p className="text-[11px] font-semibold uppercase tracking-[0.14em] text-foreground-subtle">{label}</p>
          <p className="mt-1 text-[12px] leading-5 text-foreground-muted">{description}</p>
        </div>
        <p className="shrink-0 font-mono text-[11px] text-foreground-subtle">{stations.length} stations</p>
      </div>
      <ul className="space-y-2" aria-label="Station metadata list">
        {stations.map((station) => {
          const quality = QUALITY_CONFIG[station.quality];
          return (
            <li
              key={station.stationId}
              className="rounded-lg border border-border bg-panel px-3.5 py-3 transition-colors duration-150 hover:border-border-strong"
            >
              <div className="flex items-start justify-between gap-3">
                <div className="min-w-0">
                  <div className="flex items-center gap-2">
                    <Radio
                      className={cn(
                        "size-3.5 shrink-0",
                        station.quality === "missing" ? "text-missing" : "text-foreground-subtle",
                      )}
                      aria-hidden="true"
                    />
                    <p className="truncate text-[13px] font-medium text-foreground">{station.name}</p>
                  </div>
                  <p className="mt-1.5 font-mono text-[11px] text-foreground-muted">
                    {station.latitude.toFixed(4)}, {station.longitude.toFixed(4)}
                  </p>
                  <p className="mt-1 font-mono text-[11px] text-foreground-subtle">
                    {formatTimestamp(station.latestObservationAt)}
                  </p>
                </div>
                <div className="shrink-0 text-right">
                  <p className="font-mono text-[16px] font-semibold tracking-[-0.01em] text-foreground">
                    {station.latestPm25 === null ? "—" : station.latestPm25}
                  </p>
                  <p className="text-[10px] uppercase tracking-[0.08em] text-foreground-subtle">
                    {station.latestPm25 === null ? "No value" : "µg/m³ PM2.5"}
                  </p>
                  <div className="mt-2 flex justify-end">
                    <span className={cn("inline-flex items-center gap-1.5 rounded-md border px-2 py-0.5 text-[10px] font-medium", quality.className)}>
                      <span className={cn("size-1.5 rounded-full", quality.dotClassName)} aria-hidden="true" />
                      {quality.label}
                    </span>
                  </div>
                </div>
              </div>
            </li>
          );
        })}
      </ul>
    </div>
  );
}

export function StationMapPlaceholder({ stations }: StationMapPlaceholderProps) {
  return (
    <Card className="min-w-0">
      <CardHeader>
        <div>
          <CardTitle>Geographic context</CardTitle>
          <CardDescription className="mt-1">
            Neutral map placeholder. No spatial concentration or plume claims are rendered.
          </CardDescription>
        </div>
      </CardHeader>
      <CardContent>
        <div className="grid gap-5 xl:grid-cols-[minmax(0,1.25fr)_minmax(0,0.9fr)]">
          <MapPlaceholderSurface />
          <StationSnapshotList stations={stations} />
        </div>
      </CardContent>
    </Card>
  );
}
