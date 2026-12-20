import { useState } from "react";
import { CalendarClock, MapPinned, Radio, Wind } from "lucide-react";

import { SectionCard, FieldRow } from "@/components/ui/page-primitives";
import { EmptyState } from "@/components/ui/states";
import { InvestigationMap, type MapLayerState } from "@/components/workspace/InvestigationMap";
import { TimeSeriesWorkspace } from "@/components/workspace/TimeSeriesWorkspace";
import { LiveCoveragePanel } from "@/components/workspace/LiveCoveragePanel";
import { LiveStationsPanel } from "@/components/workspace/LiveStationsPanel";
import { formatUtcRange } from "@/lib/mappers";
import type { EnvironmentalCoverageResponse, StationListResponse } from "@/types/api";
import type { InvestigationSummary, StationMapPoint, TimeSeriesMeta, TimeSeriesPoint } from "@/types/investigation";
import { AtmosphericChart } from "@/components/workspace/AtmosphericChart";
import { InvestigationWorkflowPlanner } from "@/components/workspace/InvestigationWorkflowPlanner";
import type { LiveInvestigationController } from "@/lib/use-live-investigation";

export function InvestigationPage({
  mode,
  investigation,
  stationsDemo,
  series,
  seriesMeta,
  coverage,
  stationsLive,
  coverageLoading,
  stationsLoading,
  coverageError,
  stationsError,
  onRetry,
  apiOrigin,
  controller,
}: {
  mode: "demo" | "live";
  investigation: InvestigationSummary | null;
  stationsDemo: StationMapPoint[];
  series: TimeSeriesPoint[];
  seriesMeta: TimeSeriesMeta;
  coverage: EnvironmentalCoverageResponse | null;
  stationsLive: StationListResponse | null;
  coverageLoading: boolean;
  stationsLoading: boolean;
  coverageError: string | null;
  stationsError: string | null;
  onRetry: () => void;
  apiOrigin: string;
  controller?: LiveInvestigationController;
}) {
  const isDemo = mode === "demo" && investigation;
  const [selectedStationId, setSelectedStationId] = useState<string | null>(
    stationsDemo[0]?.stationId ?? null,
  );
  const [layers, setLayers] = useState<MapLayerState>({
    stations: true,
    wind: Boolean(isDemo),
    fires: Boolean(isDemo),
    boundary: true,
    concentration: Boolean(isDemo),
  });

  const selectedAnalysis = controller?.analysisRequest.analysis;
  const liveRegion = selectedAnalysis?.region ?? coverage?.region ?? "Unavailable";
  const windowLabel = isDemo ? investigation.windowLabel : formatUtcRange(
    selectedAnalysis?.start_time ?? coverage?.start_time ?? null,
    selectedAnalysis?.end_time ?? coverage?.end_time ?? null);

  return (
    <div className="flex flex-col gap-5">
      {/* Atmospheric investigation header */}
      <div className="atmo-hero relative overflow-hidden rounded-2xl border border-[var(--app-hero-border)] px-6 py-6 shadow-[0_14px_40px_var(--app-shadow-strong)]">
        <div className="pointer-events-none absolute -right-10 -top-10 size-48 rounded-full bg-[var(--app-hero-glow-teal)] blur-2xl" aria-hidden="true" />
        <div className="pointer-events-none absolute bottom-0 right-20 size-32 rounded-full bg-[var(--app-hero-glow-blue)] blur-2xl" aria-hidden="true" />
        <div className="relative flex flex-col gap-5 xl:flex-row xl:items-end xl:justify-between">
          <div className="min-w-0">
            <p className="inline-flex items-center gap-2 rounded-full border border-[var(--app-hero-glass)] bg-[var(--app-hero-glass)] px-3 py-1 text-[10px] font-semibold uppercase tracking-[0.16em] text-[var(--app-hero-label)]">
              <Wind className="size-3.5" aria-hidden="true" />
              Atmospheric investigation workspace
            </p>
            <h2 className="mt-3 text-[28px] font-semibold tracking-[-0.02em] text-[var(--app-hero-text)] sm:text-[32px]">
              {isDemo ? "Delhi-NCR PM2.5 episode investigation" : "Live environmental investigation"}
            </h2>
            <p className="mt-2 max-w-3xl text-[13px] leading-6 text-[var(--app-hero-muted)]">
              {isDemo
                ? "Spatial and temporal evidence view for a synthetic demo episode. Use it to inspect station context, concentration patterns, and evidence relationships without implying real-time conditions."
                : "Geographic and metadata context from configured live sources. Spatial overlays appear only when backed by real API data."}
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <HeroChip icon={<MapPinned className="size-3.5" />} label="Region" value={isDemo ? investigation.region : liveRegion} />
            <HeroChip icon={<Radio className="size-3.5" />} label="Pollutant" value={isDemo ? investigation.pollutant : "PM2.5"} />
            <HeroChip icon={<CalendarClock className="size-3.5" />} label="Window (UTC)" value={windowLabel} mono />
            <HeroChip icon={<span className={isDemo ? "size-2 rounded-full bg-[var(--app-accent-bright)]" : "size-2 rounded-full bg-[var(--app-sidebar-status-warning)]"} aria-hidden="true" />} label="Mode" value={isDemo ? "Demo (synthetic)" : "Live (API metadata)"} />
          </div>
        </div>
      </div>

      {/* Main spatial workspace: map dominant */}
      <div className="grid gap-5 xl:grid-cols-[minmax(0,1.75fr)_minmax(340px,0.85fr)]">
        <div className="min-w-0">
          <div className="mb-3 flex items-end justify-between gap-4">
            <div>
              <p className="text-[11px] font-semibold uppercase tracking-[0.16em] text-accent-brand">Spatial analysis</p>
              <h3 className="mt-1 text-[18px] font-semibold tracking-[-0.01em] text-foreground">Geographic context & monitoring network</h3>
              <p className="mt-1 text-[12px] leading-5 text-foreground-muted">
                Interactive basemap with station markers. {isDemo ? "Demo overlays are synthetic and labeled." : "Live mode shows only real station coordinates from the API."}
              </p>
            </div>
          </div>
          <InvestigationMap
            mode={mode}
            demoStations={stationsDemo}
            liveStations={stationsLive}
            selectedStationId={selectedStationId}
            onSelectStation={setSelectedStationId}
            layers={layers}
            onLayersChange={setLayers}
          />
        </div>

        <div className="flex min-w-0 flex-col gap-4">
          <SectionCard
            title="Station details"
            description={isDemo ? "Selected station from the demo fixture (synthetic values)." : "Station metadata from the live API."}
            contentClassName="px-4 py-4"
          >
            {isDemo ? (
              <DemoStationFocus stations={stationsDemo} selectedStationId={selectedStationId} onSelect={setSelectedStationId} />
            ) : (
              <LiveStationsPanel
                stations={stationsLive}
                loading={stationsLoading}
                error={stationsError}
                onRetry={onRetry}
                embedded
              />
            )}
          </SectionCard>

          <SectionCard title="Environmental context" description="Scope and data-handling notes." contentClassName="px-4 py-3">
            <dl className="space-y-0">
              <FieldRow label="Mode" value={isDemo ? "Demo (static fixture)" : "Live (API metadata)"} />
              <FieldRow label="Region" value={isDemo ? investigation.region : liveRegion} />
              <FieldRow label="Pollutant" value={isDemo ? investigation.pollutant : "PM2.5"} />
              <FieldRow label="Window (UTC)" value={windowLabel} mono />
              <FieldRow label="Map basemap" value="OpenStreetMap (real geography)" />
              <FieldRow label="Overlays" value={isDemo ? "Synthetic demo layers (labeled)" : "Only real API coordinates; no fabricated overlays"} />
            </dl>
            <p className="mt-3 text-[11px] leading-5 text-foreground-muted">
              {isDemo
                ? "Demo map values are synthetic examples for visualization/layout review. They are not real observations or measured fire/wind data."
                : "Live mode does not fabricate stations, wind vectors, hotspots, or concentration surfaces."}
            </p>
          </SectionCard>
        </div>
      </div>

      {/* Workflow (live) - visually coherent but secondary to map */}
      {!isDemo && controller ? <InvestigationWorkflowPlanner controller={controller} /> : null}

      {/* Atmospheric analytics */}
      <div>
        <div className="mb-3 flex items-end justify-between gap-4">
          <div>
            <p className="text-[11px] font-semibold uppercase tracking-[0.16em] text-accent-brand">Atmospheric analytics</p>
            <h3 className="mt-1 text-[18px] font-semibold tracking-[-0.01em] text-foreground">Observations, trends, and source context</h3>
            <p className="mt-1 text-[12px] leading-5 text-foreground-muted">Charts show only values supported by loaded data. Missing values remain gaps.</p>
          </div>
        </div>
        <div className="grid gap-5 xl:grid-cols-[minmax(0,1.55fr)_minmax(0,1fr)]">
          <SectionCard
            title="PM2.5 observation time series"
            description={isDemo ? "Observed PM2.5 from the demo fixture. Missing values are gaps; reference line is context only." : "No validated observation time-series endpoint is connected in live mode."}
            contentClassName="px-5 py-5"
          >
            {isDemo ? (
              <AtmosphericChart data={series} meta={seriesMeta} embedded />
            ) : (
              <TimeSeriesWorkspace
                mode="live"
                observationTrack={
                  <EmptyState
                    title="No live time series loaded"
                    description="This frontend has not connected live observation series; coverage and station metadata are shown separately. Observation series are not fabricated."
                    className="py-8"
                  />
                }
              />
            )}
          </SectionCard>

          <SectionCard
            title="Source coverage & context"
            description={isDemo ? "Coverage context for the demo case. FIRMS is shown as unavailable/unknown (not requested)." : "Coverage and freshness reported by the live API."}
            contentClassName="px-5 py-4"
          >
            {isDemo ? (
              <DemoCoverageSummary investigation={investigation} />
            ) : (
              <LiveCoveragePanel
                coverage={coverage}
                loading={coverageLoading}
                error={coverageError}
                onRetry={onRetry}
                apiOrigin={apiOrigin}
                embedded
              />
            )}
          </SectionCard>
        </div>
      </div>

      {isDemo ? (
        <SectionCard
          title="Meteorological / context tracks"
          description="Planned tracks remain explicit when not backed by validated loaded data."
        >
          <TimeSeriesWorkspace
            mode="demo"
            observationTrack={
              <div className="rounded-lg border border-[var(--app-map-border)] bg-[linear-gradient(180deg,var(--app-chart-panel-from),var(--app-chart-panel-to))] px-4 py-3 text-[12px] leading-6 text-foreground-muted">
                <span className="font-medium text-foreground">PM2.5 series shown above.</span> Wind and boundary-layer tracks are not loaded as real measurements in this demo fixture; the map shows labeled synthetic wind vectors only for spatial-context layout.
              </div>
            }
          />
        </SectionCard>
      ) : null}
    </div>
  );
}

function DemoStationFocus({ stations, selectedStationId, onSelect }: { stations: StationMapPoint[]; selectedStationId: string | null; onSelect: (id: string) => void }) {
  return (
    <div className="space-y-3">
      <p className="text-[11px] text-foreground-muted">Select a station to focus details. Values are synthetic demo data.</p>
      <ul className="space-y-2" aria-label="Demo stations">
        {stations.map((s) => {
          const active = s.stationId === selectedStationId;
          return (
            <li key={s.stationId}>
              <button
                type="button"
                onClick={() => onSelect(s.stationId)}
                className={"press-feedback flex w-full items-start justify-between gap-3 rounded-lg border px-3 py-2.5 text-left transition-all duration-150 " + (active ? "border-accent-brand-border bg-accent-brand-muted shadow-[inset_3px_0_0_var(--app-accent-brand)]" : "border-border bg-panel hover:border-border-strong hover:bg-surface-muted/40")}
                aria-pressed={active}
              >
                <div className="min-w-0">
                  <p className="truncate text-[13px] font-medium text-foreground">{s.name}</p>
                  <p className="mt-1 font-mono text-[10px] text-foreground-subtle">{s.latitude.toFixed(4)}, {s.longitude.toFixed(4)}</p>
                </div>
                <div className="shrink-0 text-right">
                  <p className="font-mono text-[13px] font-semibold" style={{ color: s.latestPm25 === null ? "var(--app-missing)" : s.latestPm25 > 150 ? "var(--app-aqi-very-poor)" : s.latestPm25 > 90 ? "var(--app-aqi-poor)" : "var(--app-observation)" }}>
                    {s.latestPm25 === null ? "?" : `${s.latestPm25}`}
                  </p>
                  <p className="text-[10px] text-foreground-subtle">{s.latestPm25 === null ? "missing" : "µg/m³"}</p>
                </div>
              </button>
            </li>
          );
        })}
      </ul>
    </div>
  );
}

function DemoCoverageSummary({ investigation }: { investigation: InvestigationSummary }) {
  return (
    <div className="space-y-4">
      <div className="grid gap-3">
        <SourceTile name="OpenAQ" status="Referenced in demo" detail="Ground observations context (demo fixture)." tone="ok" />
        <SourceTile name="ERA5" status="Referenced in demo" detail="Meteorological reanalysis context. Not direct observation." tone="ok" />
        <SourceTile name="NASA FIRMS" status="Not included" detail="Fire detections not requested for this dataset; shown as unknown (not zero)." tone="muted" />
      </div>
      <div className="rounded-lg border border-[var(--app-map-border)] bg-[var(--app-map-panel-soft)] px-3 py-3 text-[12px] leading-6 text-foreground-muted">
        <span className="font-medium text-foreground">Window: </span>
        <span className="font-mono text-[11px]">{investigation.windowLabel}</span>
        <span className="mx-2 text-foreground-subtle">·</span>
        Coverage metrics are not fabricated in the demo fixture.
      </div>
    </div>
  );
}

function SourceTile({ name, status, detail, tone }: { name: string; status: string; detail: string; tone: "ok" | "muted" }) {
  return (
    <div className="rounded-lg border border-border bg-panel px-4 py-3">
      <div className="flex items-center gap-2">
        <span className={tone === "ok" ? "size-2 rounded-full bg-aqi-good" : "size-2 rounded-full bg-[var(--app-status-dot-muted)]"} aria-hidden="true" />
        <p className="text-[13px] font-medium text-foreground">{name}</p>
        <span className="ml-auto text-[10px] font-medium uppercase tracking-[0.06em] text-foreground-subtle">{tone === "ok" ? "context" : "unknown"}</span>
      </div>
      <p className={tone === "ok" ? "mt-1.5 text-[12px] text-foreground-muted" : "mt-1.5 text-[12px] text-foreground-subtle"}>{status}</p>
      <p className="mt-1 text-[11px] leading-5 text-foreground-subtle">{detail}</p>
    </div>
  );
}

function HeroChip({ icon, label, value, mono }: { icon: React.ReactNode; label: string; value: string; mono?: boolean }) {
  return (
    <div className="min-w-[140px] rounded-lg border border-[var(--app-hero-glass)] bg-[var(--app-hero-glass)] px-3 py-2 backdrop-blur-[2px]">
      <div className="flex items-center gap-1.5 text-[10px] font-semibold uppercase tracking-[0.12em] text-[var(--app-hero-label)]">
        <span className="text-[var(--app-accent-bright)]">{icon}</span>
        {label}
      </div>
      <p className={mono ? "mt-1 font-mono text-[11px] leading-4 text-[var(--app-hero-text)]/95" : "mt-1 text-[13px] font-medium text-[var(--app-hero-text)]"}>{value}</p>
    </div>
  );
}
