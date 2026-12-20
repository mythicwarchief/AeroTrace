import type { ReactNode } from "react";

import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";

interface TimeSeriesWorkspaceProps {
  mode: "demo" | "live";
  observationTrack: ReactNode;
}

const PLANNED_TRACKS = [
  { label: "Wind speed & direction", detail: "No validated meteorological series is loaded in this build." },
  { label: "Boundary-layer / stability", detail: "No validated reanalysis series is loaded in this build." },
  { label: "Other context variables", detail: "Not connected. No values are inferred or simulated." },
];

function PlannedTrack({ label, detail }: { label: string; detail: string }) {
  return (
    <div className="flex min-w-0 items-start justify-between gap-4 rounded-lg border border-border bg-surface-muted/30 px-4 py-3">
      <div className="min-w-0">
        <p className="text-[13px] font-medium text-foreground">{label}</p>
        <p className="mt-1 text-[12px] leading-5 text-foreground-muted">{detail}</p>
      </div>
      <span className="shrink-0 rounded-md border border-missing-border bg-missing-muted px-2 py-0.5 text-[10px] font-medium text-missing">
        Unavailable
      </span>
    </div>
  );
}

export function TimeSeriesWorkspace({ mode, observationTrack }: TimeSeriesWorkspaceProps) {
  return (
    <div className="space-y-5">
      {observationTrack}

      <Card>
        <CardHeader>
          <div>
            <CardTitle>Additional context tracks</CardTitle>
            <CardDescription className="mt-1">
              Planned meteorological tracks. They remain explicitly unavailable until validated data is loaded.
            </CardDescription>
          </div>
        </CardHeader>
        <CardContent className="space-y-3">
          {PLANNED_TRACKS.map((track) => (
            <PlannedTrack key={track.label} label={track.label} detail={track.detail} />
          ))}
          <p className="pt-1 text-[11px] leading-6 text-foreground-subtle">
            {mode === "demo"
              ? "Demo mode shows a synthetic PM2.5 series only. No other series are fabricated."
              : "Live mode does not fabricate series. Only connected, validated endpoints may populate tracks."}
          </p>
        </CardContent>
      </Card>
    </div>
  );
}
